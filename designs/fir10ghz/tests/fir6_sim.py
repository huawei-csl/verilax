"""Build the Verilator harness once, then drive `designs/fir10ghz/build/fir6_top.v` with it.

What is simulated is the generated Verilog — the artifact `gen-rtl.sh` writes and
`yosys` elaborates — not a Python re-description of the pyCircuit source. A
golden-model comparison against a second model of the same source would prove
the two agree and nothing about the hardware.

Everything this module writes lands under `designs/fir10ghz/build/sim/`, which is the
build root `designs/fir10ghz/design.yaml` gives this design exclusively. The harness
is rebuilt only when the Verilog or the C++ changes, so the cost is paid once
per `gen-rtl.sh` run rather than once per test session. Building it is
`hdl/scripts/rtlsim.py`'s, shared with every design that has Verilog (TODO
#131c); what is this design's is `model()` — which sources, which flags.

`FIR6_VERILOG` and `FIR6_EXTRA_V` point the same suite at a different netlist —
`hdl/scripts/signoff.sh` uses them to re-run every `VER-*` clause through the
ROUTED `6_final.v` plus ASAP7's cell models (TODO #28). See the note beside them.
"""

from __future__ import annotations

import array
import os
import re
import struct
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from fir6_model import Cycle

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "hdl" / "scripts"))
import rtlsim  # noqa: E402  the shared RTL-simulator builder (TODO #131c)

REPO = Path(__file__).resolve().parents[3]
# designs/fir10ghz/tests/ -> designs/fir10ghz/build/, which is what `build:` in
# designs/fir10ghz/design.yaml names, or the root the flow moved it to — one
# derivation, in fir6_build.py, so no two readers can name two roots.
from fir6_build import BUILD  # noqa: E402
SIM_SRC = Path(__file__).resolve().parent / "sim" / "fir6_sim.cpp"

# What is simulated, and where the harness is built. The defaults are the
# generated Verilog and this design's own build root; the overrides exist for
# ONE caller, `hdl/scripts/signoff.sh`, which drives this same suite through the
# ROUTED netlist plus ASAP7's behavioural cell models (TODO #28). A gate-level
# run against the same oracle is the only check in the repository that compares
# the design after placement to something other than a description of itself.
#
# Only the SIMULATION moves. `fir6_netlist.py` keeps reading `fir6_top.v` for
# the structural clauses -- IO-SIG-001's port list, ARCH-BLOCK-001's cell count,
# CON-RES-001's flip-flops -- because those are claims about the emitted
# Verilog, and a netlist of ASAP7 cells cannot answer them either way.
#
# The overrides can only ADD to what is simulated or move where it is built.
# There is deliberately no way to make the suite check LESS: `env_scale` below
# refuses to run fewer streams than its clause states, for the same reason.
VERILOG = Path(os.environ.get("FIR6_VERILOG") or (BUILD / "fir6_top.v")).resolve()
EXTRA_V = [Path(p).resolve() for p in os.environ.get("FIR6_EXTRA_V", "").split()]
SIM_DIR = Path(os.environ.get("FIR6_SIM_DIR") or (BUILD / "sim")).resolve()
EXTRA_ARGS = os.environ.get("FIR6_VERILATOR_ARGS", "").split()
SIM_EXE = SIM_DIR / "fir6_sim"

# The second harness, for IO-RST-001 (D-0026): the same emitted Verilog with
# every register's reset taken through `sim/rst-skew/pyc_rst_skew.v`, so every
# register bit sees `rst` up to N-1 cycles late, on assertion and on release,
# independently of its neighbours. pyCircuit 6 folds its storage primitives
# into the one emitted file (sv2v's `dff_*`/`dffe_*` specialisations), so there
# is no include path to put a test double ahead of: `skewed_verilog` rewrites
# each specialisation's one clocked assignment instead, and nothing else. It
# exists only over the emitted Verilog -- a gate netlist has no `dff_*` to
# rewrite -- so the tests that use it are `needs_rtl`.
SKEW_SRC = Path(__file__).resolve().parent / "sim" / "rst-skew"
SKEW_DIR = SIM_DIR / "rst-skew"


# What this session drove at the artifact, accumulated across every call below.
#
# `conform.sh` turns this into the flow report's evidence for VER-BULK-001: a
# leg that says "96 passed" has said how many of its tests were asked, not how
# much of the design was exercised, and the two differ by five orders of
# magnitude here — 96 tests, 6.5 million compared results. Counted from what was actually driven rather than from the
# clause's floor, so a leg configured below the floor reports the smaller number
# instead of the number the clause asks for.
#
# `results`/`mismatches` are the bulk engine's own comparison tally
# (VER-GOLD-001) and cover only the comparisons it made in C++. The per-cycle
# tests assert in Python and their verdict is the test's pass or fail, so
# `results` is deliberately NOT a total of every comparison in the suite —
# `stimulus.tsv` names each field for that reason.
TALLY = {
    "traces": 0,        # cycle vectors driven through `run`/`run_packed`
    "streams": 0,       # random streams driven by the bulk engine
    "cycles": 0,        # clock edges, every mode
    "samples": 0,       # accepted samples — x_valid high (DEF-SAMPLE-001)
    "results": 0,       # results the bulk engine compared against its oracle
    "mismatches": 0,    # of those, the ones that disagreed
    "valid_errors": 0,  # y_valid in a cycle IO-RES-001 does not put it in
}

# Measured properties of the block, as opposed to counters of what was driven.
# A second dict rather than more TALLY keys, because the two combine differently
# and silently: TALLY is summed across every call in a session, and summing a
# latency across four measurements gives four times the latency. These are set,
# and a second measurement that disagrees with the first is a contradiction
# rather than an addition — `record_fact` refuses it.
FACTS: dict[str, int | str] = {}


def record_fact(key: str, value) -> None:
    """Record a measured property. Re-recording the same value is fine."""
    if key in FACTS and FACTS[key] != value:
        raise HarnessError(
            f"{key} was measured as {FACTS[key]!r} and then as {value!r} in one "
            f"session — a measured property of one artifact cannot be two things")
    FACTS[key] = value


class HarnessError(RuntimeError):
    """The simulator could not be built or run — a failure, never a skip.

    A skipped golden test reports green over a hole, which is the one outcome
    `scripts/ndf2rtl.py`'s gate exists to prevent.
    """


def model(*, skew_n: int | None = None) -> rtlsim.Model:
    """The harness as `hdl/scripts/rtlsim.py` builds it: `fir6_top.v` with
    `sim/fir6_sim.cpp` as its `main` (TODO #131c).

    The extra sources and the verilator flags are part of the model, and so of
    its stamp: a stale binary built from `fir6_top.v` would otherwise be reused
    for a run that asked for the routed netlist, and the gate-level verdict
    would be the RTL's.

    `skew_n` is the reset-skew harness instead (IO-RST-001, D-0026): the same
    sources with every register's reset rewritten by `skewed_verilog`, so
    `rst` reaches each bit up to `skew_n - 1` cycles late; the rewritten file
    and `sim/rst-skew/pyc_rst_skew.v` are sources, hashed with the rest.
    """
    verilog: tuple[Path, ...] = (VERILOG,)
    skew: tuple[str, ...] = ()
    if skew_n is not None and VERILOG.is_file():
        SKEW_DIR.mkdir(parents=True, exist_ok=True)
        patched = SKEW_DIR / VERILOG.name
        text = skewed_verilog(VERILOG.read_text())
        if not patched.is_file() or patched.read_text() != text:
            patched.write_text(text)
        verilog = (patched, SKEW_SRC / "pyc_rst_skew.v")
        skew = (f"+define+RST_SKEW_N={skew_n}",)
    return rtlsim.Model(
        top="fir6_top",
        sources=(*verilog, *EXTRA_V, SIM_SRC),
        out=SIM_DIR if skew_n is None else SKEW_DIR,
        exe=SIM_EXE.name,
        # The generated Verilog assigns a 16-bit product into a 32-bit sign
        # extension and similar; those are deliberate and checked by the tests,
        # so width warnings must not stop the build.
        args=(*skew, "-Wno-WIDTH", "-Wno-UNOPTFLAT", "-Wno-fatal",
              *EXTRA_ARGS),
        opt="-O2",
        hint="the tests drive the generated Verilog, so it has to be generated first:\n"
             "    bash hdl/scripts/gen-rtl.sh --design fir10ghz",
    )


def build_harness(*, skew_n: int | None = None) -> Path:
    """Verilate `fir6_top.v` and link `sim/fir6_sim.cpp` against it.

    No verilator is a HarnessError, never a skip: without it VER-GOLD-001
    cannot be checked at all, and a skip would report green over a hole.
    """
    try:
        return rtlsim.build(model(skew_n=skew_n))
    except rtlsim.RtlsimError as e:
        raise HarnessError(str(e)) from None


SPIRE_BANNER = "// Generated by Spire HDL"


def skewed_verilog(text: str) -> str:
    """The emitted Verilog with every register's `rst` skewed per bit (IO-RST-001),
    whichever front end wrote it: pyCircuit's storage primitives
    (`_skewed_pycircuit`) or Spire's flat always blocks (`_skewed_spire`)."""
    if text.lstrip().startswith(SPIRE_BANNER):
        return _skewed_spire(text)
    return _skewed_pycircuit(text)


_SPIRE_RESET_BLOCK = re.compile(
    r"^  (?P<attr>(?:\(\* keep \*\) )?)always @\(posedge clk\) begin\n"
    r"    if \(rst\) begin\n(?P<init>.*?)    end else begin\n(?P<next>.*?)    end\n  end\n",
    re.S | re.M)


def _skewed_spire(text: str) -> str:
    """`skewed_verilog` for Spire's netlist (`designs/fir10ghz/hw-spire/`).

    Spire writes the registers the reset loads into `always @(posedge clk)`
    blocks whose first statement is `if (rst)` — one shared block, and one
    `(* keep *)` block per kept register — and the registers without a reset
    into clock-only blocks, which have nothing to skew. Each reset block is
    replaced, register by register, by one `pyc_rst_skew` instance of the
    register's width and a clock-only block that loads `init` where the skewed
    vector is high and the register's own next state where it is low, its
    `(* keep *)` kept. The next state is first assigned to a wire of the
    register's width, so the Verilog sizes it exactly as the original
    assignment did.

    Checked rather than assumed: a reset block whose two arms do not assign the
    same registers, one statement each, or an asynchronous sensitivity
    anywhere, is refused.
    """
    if re.search(r"(?:posedge|negedge) rst", text):
        raise HarnessError("an asynchronous reset: not the register shape skewed_verilog rewrites")
    widths = {name: int(hi) - int(lo) + 1 if hi else 1 for hi, lo, name in
              re.findall(r"^\s*reg\s+(?:\[(\d+):(\d+)\]\s*)?(\w+)\s*;", text, re.M)}
    stmt = re.compile(r"^\s*(\w+) <= (.*);$", re.M)
    out, pos, seen = [], 0, 0
    for block in _SPIRE_RESET_BLOCK.finditer(text):
        init = dict(stmt.findall(block.group("init")))
        nxt = dict(stmt.findall(block.group("next")))
        lines = [ln for ln in (block.group("init") + block.group("next")).splitlines() if ln.strip()]
        if set(init) != set(nxt) or len(lines) != 2 * len(init) or not init:
            raise HarnessError(f"a reset block assigning {sorted(init)} / {sorted(nxt)}: "
                               "not the register shape skewed_verilog rewrites")
        new = []
        for reg, value in nxt.items():
            n = widths[reg]
            bits, d = f"pyc_rst_bits_{reg}", f"pyc_next_{reg}"
            new += [f"  wire [{n - 1}:0] {bits};\n",
                    f"  wire [{n - 1}:0] {d} = {value};\n",
                    f"  pyc_rst_skew #(.WIDTH({n})) pyc_rst_skew_{reg}(.clk(clk), .rst(rst), .r({bits}));\n",
                    f"  {block.group('attr')}always @(posedge clk)\n",
                    f"    {reg} <= ({bits} & {init[reg]}) | (~{bits} & {d});\n"]
            seen += 1
        out += [text[pos:block.start()], *new]
        pos = block.end()
    if not seen:
        raise HarnessError("no reset block in the Spire netlist to skew")
    out.append(text[pos:])
    return "".join(out)


def _skewed_pycircuit(text: str) -> str:
    """The emitted Verilog with every register's `rst` skewed per bit (IO-RST-001).

    Each `dff_*`/`dffe_*` module — sv2v's specialisations of pyCircuit's
    storage primitives — gets one `pyc_rst_skew` instance, which turns the
    port's `rst` into a per-bit reset vector, each bit's rise `da` and fall `dr`
    cycles late, drawn from the instance path and `+rst_seed`. The module's
    clocked block, its last statement, is replaced by one that does what the
    primitive's does — under the root's commit, `init` in reset, else `d` when
    enabled (`en` in a `dffe_*`, always in a `dff_*`), else hold — bit by bit
    under that vector. Nothing else in the netlist changes.

    The replacement is checked rather than assumed: a register module whose
    clocked block reads anything but `clk`, `rst`, `en`, `d`, `init` and
    `pyc_root_commit_ok`, or writes anything but `q_current`, is refused, so a
    change in what pyCircuit emits fails the build here instead of being
    skewed into a different register.
    """
    out, pos, seen = [], 0, 0
    for mod in re.finditer(r"^module\s+(dffe?_\w+)\s*\(", text, re.M):
        name = mod.group(1)
        end = text.index("endmodule", mod.end())
        body = text[mod.start():end]
        width = re.search(r"localparam \[31:0\] PAYLOAD_BITS = (\d+);", body)
        clocked = body.find("always @(posedge clk)")
        if width is None or clocked < 0 or body.count("always @(posedge clk)") != 1:
            raise HarnessError(f"{name}: not the register shape skewed_verilog rewrites")
        if re.search(r"parameter \[0:0\] pyc_no_reset = 1;", body):
            # No reset at all (D-0028/D-0029): nothing to skew.
            out.append(text[pos:end])
            pos = end
            continue
        block = body[clocked:]
        words = set(re.findall(r"[A-Za-z_]\w*", block)) - {
            "always", "posedge", "if", "else", "begin", "end", "b1", "next_q"}
        allowed = {"clk", "rst", "en", "d", "init", "q_current", "pyc_root_commit_ok",
                   "pyc_no_reset"}
        if not words <= allowed or "q_current <=" not in block:
            raise HarnessError(f"{name}: its clocked block reads {sorted(words - allowed)}, "
                               "not the register shape skewed_verilog rewrites")
        n = int(width.group(1))
        en = "en" if re.search(r"^\s*input wire en;", body, re.M) else "1'b1"
        body = (body[:clocked]
                + f"wire [{n - 1}:0] pyc_rst_bits;\n"
                + f"\tpyc_rst_skew #(.WIDTH({n})) pyc_rst_skew_i(.clk(clk), .rst(rst), "
                + ".r(pyc_rst_bits));\n"
                + "\talways @(posedge clk)\n"
                + "\t\tif (pyc_root_commit_ok)\n"
                + "\t\t\tq_current <= (pyc_rst_bits & init) | "
                + f"(~pyc_rst_bits & ({en} ? d : q_current));\n")
        out.append(text[pos:mod.start()])
        out.append(body)
        pos = end
        seen += 1
    if not seen:
        raise HarnessError("no dff_*/dffe_* register module in the netlist to skew")
    out.append(text[pos:])
    return "".join(out)


@dataclass
class Trace:
    """What the block presented, cycle by cycle — IO-RES-001's output stream."""

    y_valid: list[int]
    y_data: list[int]
    protocol_violations: int

    def results(self) -> list[int]:
        """`y_data` in the cycles `y_valid` is high, in order.

        IO-RES-001: the correspondence with accepted samples is one-to-one and
        order-preserving, so a consumer that counts `y_valid` cycles knows the
        sample index without any tag on the interface. This is that consumer.
        """
        return [d for v, d in zip(self.y_valid, self.y_data) if v]

    def __len__(self) -> int:
        return len(self.y_valid)


# Power-on contents for every run (D-0028). The data registers have no reset
# since D-0028, so what they hold before the first sample has defined them is
# whatever the silicon powered up with — and a simulator that powers up at zero
# would let a test lean on a zero no clause promises. Verilator's default
# `--x-initial unique` takes the value from these plusargs: 2 is random, from a
# fixed seed so a failure reproduces. A gate leg built with `--x-initial 0`
# (FIR6_VERILATOR_ARGS) ignores them.
POWER_ON = ("+verilator+rand+reset+2", "+verilator+seed+3368")


class Fir6Sim:
    """A session-lifetime handle on the built harness."""

    def __init__(self, exe: Path, plusargs: Sequence[str] = ()) -> None:
        self.exe = exe
        # Verilog plusargs for every run -- `+rst_seed=<n>` on the reset-skew
        # harness, which draws each register bit's reset delays from it.
        self.plusargs = list(plusargs)

    def with_plusargs(self, *plusargs: str) -> "Fir6Sim":
        """The same harness, run with these plusargs."""
        return Fir6Sim(self.exe, plusargs)

    # ── driving ──────────────────────────────────────────────────────
    def run(self, cycles: Sequence[Cycle], *, allow_protocol_violation: bool = False) -> Trace:
        """Drive one cycle vector and return what came back.

        `y_valid`/`y_data` at index `t` are what the block presents *during*
        cycle `t`, i.e. the state left by the edge at the end of cycle `t-1` —
        so a sample accepted at `t` has its result at `t+L` (FIR-LAT-001).
        """
        records = bytearray(5 * len(cycles))
        for i, c in enumerate(cycles):
            off = 5 * i
            records[off + 0] = c.rst & 1
            records[off + 1] = c.x_valid & 1
            records[off + 2] = c.x_data & 0xFF
            records[off + 3] = c.c_shift & 1
            records[off + 4] = c.c_in & 0xFF
        return self.run_packed(records, allow_protocol_violation=allow_protocol_violation)

    def run_packed(self, records: bytes, *, allow_protocol_violation: bool = False) -> Trace:
        """`run()` over pre-packed 5-byte records — `rst, x_valid, x_data, c_shift, c_in`.

        VER-STREAM-001 drives 10^6 consecutive cycles, and a million `Cycle`
        tuples is a hundred megabytes of Python objects for a five-megabyte
        stimulus. A test that needs that scale builds the records directly.
        """
        if len(records) % 5:
            raise HarnessError("a cycle record is 5 bytes")
        n = len(records) // 5
        # One power-on reset edge the caller never sees, driven ahead of every
        # trace and dropped from the result.
        #
        # `y_valid`/`y_data` at index t are defined as the state left by the
        # edge at the end of cycle t-1 — and at t=0 there is no such edge, so
        # what a caller reads there is whatever the flip-flops came up in. On
        # the generated Verilog that is zero and the question never arose. On
        # the ROUTED netlist it is not: ASAP7's flops are DFFHQN, Q comes out
        # inverted, and a power-up of all-QN-low is a design whose `y_valid` is
        # HIGH before it has been clocked. The suite then read one extra result
        # per stream and every comparison shifted by one (TODO #28).
        #
        # Both readings are honest models of an undefined power-up; the
        # comparison between them is what is not well posed. Real silicon has
        # the same hole and closes it the same way — hold reset, clock once,
        # then start looking. So the harness does that, once, for every trace,
        # and index 0 means the same thing in both builds. It is a no-op for
        # the RTL, where the reset state and the power-up state coincide.
        por = bytes((1, 0, 0, 0, 0))                  # rst, x_valid, x, c_shift, c
        stim = bytearray(8 + len(por) + len(records))
        stim[0:8] = struct.pack("<q", n + 1)
        stim[8:8 + len(por)] = por
        stim[8 + len(por):] = records

        with tempfile.TemporaryDirectory(dir=SIM_DIR) as tmp:
            stim_path = Path(tmp) / "stim.bin"
            out_path = Path(tmp) / "out.bin"
            stim_path.write_bytes(bytes(stim))
            self._exec(["run", str(stim_path), str(out_path)])
            blob = out_path.read_bytes()

        (violations,) = struct.unpack_from("<q", blob, 0)
        # IO-COEF-003: `c_shift` and `x_valid` MUST NOT be high in the same
        # cycle. This is the interface assertion VER-COEF-001 asks for — every
        # test in this directory trips over it rather than reading a result the
        # clause says has no defined value, and the one test that means to
        # violate the protocol says so explicitly.
        if violations and not allow_protocol_violation:
            raise HarnessError(
                f"{violations} cycle(s) drove c_shift and x_valid together — "
                "IO-COEF-003 forbids it, and a cell that shifts and multiplies "
                "at one edge has no defined coefficient for that product")
        # What this trace drove, before the results are unpacked. The power-on
        # reset edge is counted: it is a cycle the artifact was clocked through,
        # and VER-BULK-001's figure is cycles simulated rather than cycles a
        # caller asked for. `records[1::5]` is the `x_valid` column, so the
        # sample count is the accepted ones (DEF-SAMPLE-001) and not the
        # `load`, `idle` or `reset` cycles around them.
        TALLY["traces"] += 1
        TALLY["cycles"] += n + 1
        TALLY["samples"] += sum(records[1::5])

        # The harness answered n+1 cycles; the first is the power-on reset above
        # and belongs to nobody.
        total = n + 1
        y_valid = list(blob[9:9 + n])
        y_data = array.array("i")
        base = 8 + total + 4
        y_data.frombytes(blob[base:base + 4 * n])
        if sys.byteorder != "little":
            y_data.byteswap()
        return Trace(y_valid=y_valid, y_data=list(y_data), protocol_violations=violations)

    # ── the bulk engine, VER-GOLD-001 ────────────────────────────────
    def random_golden(self, seed: int, streams: int, min_len: int, max_len: int) -> dict:
        """Drive `streams` random streams and check every result in C++.

        Returns the harness's own tally plus, when something failed, the whole
        of the first failing stream so the caller can re-derive it against
        `fir6_model.fir6` and print the disagreement in full.
        """
        with tempfile.TemporaryDirectory(dir=SIM_DIR) as tmp:
            fail_path = Path(tmp) / "fail.bin"
            out = self._exec(["golden", str(seed), str(streams),
                              str(min_len), str(max_len), str(fail_path)],
                             allow_failure=True)
            report = dict(kv.split("=", 1) for kv in out.split() if "=" in kv)
            report = {k: int(v) for k, v in report.items()}
            report["failing"] = _read_failure(fail_path.read_bytes(), max_len)
        # The engine's own counts, not a re-derivation of them: `cycles` is what
        # its DUT was clocked through and `results` what it compared, so a
        # change to the trace VER-BULK-001 fixes shows up here instead of being
        # papered over by a `7 + L + len` computed on this side.
        for key in ("streams", "results", "mismatches", "valid_errors", "cycles"):
            TALLY[key] += report.get(key, 0)
        # One accepted sample per compared result (IO-RES-001, one-to-one).
        TALLY["samples"] += report.get("results", 0)
        return report

    def stimulus(self, seed: int, streams: int, min_len: int, max_len: int) -> list[tuple]:
        """The harness's own PRNG output — no DUT involved.

        Exists so `test_golden.py` can check its Python transcription of
        splitmix64 against the C++ one before believing the bulk verdict.
        """
        with tempfile.TemporaryDirectory(dir=SIM_DIR) as tmp:
            out_path = Path(tmp) / "stim.bin"
            self._exec(["stimulus", str(seed), str(streams),
                        str(min_len), str(max_len), str(out_path)])
            blob = out_path.read_bytes()
        return _read_stimulus(blob)

    # ── plumbing ─────────────────────────────────────────────────────
    def _exec(self, args: list[str], *, allow_failure: bool = False) -> str:
        proc = subprocess.run([str(self.exe), *args, *POWER_ON, *self.plusargs], text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if proc.returncode != 0 and not allow_failure:
            raise HarnessError(f"fir6_sim {args[0]} exited {proc.returncode}:\n{proc.stdout}")
        if proc.returncode not in (0, 1):
            raise HarnessError(f"fir6_sim {args[0]} exited {proc.returncode}:\n{proc.stdout}")
        return proc.stdout


def _read_stimulus(blob: bytes) -> list[tuple]:
    (streams,) = struct.unpack_from("<q", blob, 0)
    off = 8
    out = []
    for _ in range(streams):
        (length,) = struct.unpack_from("<i", blob, off)
        off += 4
        coefs = [b - 256 if b > 127 else b for b in blob[off:off + 6]]
        off += 6
        xs = [b - 256 if b > 127 else b for b in blob[off:off + length]]
        off += length
        out.append((coefs, xs))
    return out


def _read_failure(blob: bytes, max_len: int) -> dict | None:
    (stream,) = struct.unpack_from("<q", blob, 0)
    if stream < 0:
        return None
    (length,) = struct.unpack_from("<i", blob, 8)
    coefs = [b - 256 if b > 127 else b for b in blob[12:18]]
    xs = [b - 256 if b > 127 else b for b in blob[18:18 + length]]
    got = array.array("i")
    got.frombytes(blob[18 + length:18 + length + 4 * length])
    if sys.byteorder != "little":
        got.byteswap()
    return {"stream": stream, "coefs": coefs, "xs": xs, "got": list(got)}


_CACHED: Fir6Sim | None = None


def sim() -> Fir6Sim:
    """The one harness for the session — building it costs ~10 s, running it does not."""
    global _CACHED
    if _CACHED is None:
        _CACHED = Fir6Sim(build_harness())
    return _CACHED


def coverage_dumps(out: Path) -> list[Path]:
    """The `coverage` stage's stimulus (TODO #131d), as the common per-cycle dump.

    `activity` mode: VER-BULK-001's trace — reset, coefficient load, samples,
    tail — over random streams from the same generator `golden` proves the
    design over, written as a VCD at two ticks a cycle. 256 streams: every port
    that can move has moved long before that, and the dump stays small.
    """
    exe = build_harness()
    vcd = out / "fir6_top.vcd"
    proc = subprocess.run([str(exe), "activity", "1", "256", "1", "12", str(vcd), "2"],
                          text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if proc.returncode != 0 or not vcd.is_file():
        raise HarnessError(f"fir6_sim activity exited {proc.returncode}:\n{proc.stdout}")
    print(proc.stdout.strip())
    return [vcd]


_SKEWED: Fir6Sim | None = None


def skewed_sim(skew_n: int) -> Fir6Sim:
    """The reset-skew harness (IO-RST-001), built once per session."""
    global _SKEWED
    if _SKEWED is None:
        _SKEWED = Fir6Sim(build_harness(skew_n=skew_n))
    return _SKEWED


def env_scale(name: str, default: int) -> int:
    """A normative count, unless the environment deliberately raises it.

    The defaults here are the numbers the VER-* clauses state. The override
    exists for running *more* than the clause asks — it refuses to run less,
    because a gate that can be told to check less than its clause is a gate that
    reports green over a hole.
    """
    raw = os.environ.get(name)
    if raw is None:
        return default
    value = int(raw)
    if value < default:
        raise ValueError(f"{name}={value} is below the normative {default}; "
                         "the clause is the floor, not a suggestion")
    return value


def write_tally(passed: int, failed: int, path: Path | None = None) -> Path | None:
    """Record what this session drove, for `conform.sh` and the flow report.

    Returns the path written, or `None` when nothing was driven — a
    `--collect-only` call or a `-m "not needs_sim"` run has no tally to state,
    and writing zeros would let it overwrite a leg's real evidence with a row
    saying the artifact was never exercised.

    One `key<TAB>value` per line rather than a positional row: the reader is a
    shell script and a report, and a named field can be added without either of
    them counting columns.
    """
    if TALLY["cycles"] == 0:
        return None
    out = (path or SIM_DIR) / "stimulus.tsv"
    out.parent.mkdir(parents=True, exist_ok=True)
    # Of the comparisons the bulk engine made, the ones that agreed. Reported
    # separately from the test count because they answer different questions:
    # this is how much of the design agreed with the oracle, `tests_passed` is
    # how many of the clauses were asked at all.
    compared = TALLY["results"]
    bad = TALLY["mismatches"] + TALLY["valid_errors"]
    rows = dict(TALLY)
    # What the comparisons were made against. `independent` is a claim about the
    # oracle, and VER-MODEL-001 is what licenses it: the golden model imports
    # nothing that resolves under `designs/fir10ghz/hw/` and takes no constant from
    # the generated Verilog, so a disagreement here is a finding about the
    # design rather than two descriptions of one source drifting apart. Stated
    # rather than left to the reader's default, so the claim stays traceable to
    # the clause that backs it.
    rows["oracle"] = "independent"
    rows["compared"] = compared
    rows["matched"] = compared - bad
    rows["tests_passed"] = passed
    rows["tests_failed"] = failed
    # Measured facts last, so a counter and a property never collide on a name.
    rows.update(FACTS)
    out.write_text("".join(f"{k}\t{v}\n" for k, v in rows.items()))
    return out
