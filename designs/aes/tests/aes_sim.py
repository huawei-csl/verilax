"""Build the Verilator harness once, then drive `designs/aes/build/aes128_top.v`.

What is simulated is the generated Verilog — the artifact `gen-rtl.sh` writes —
or, under `hdl/scripts/conform.sh`, the mapped or routed netlist with ASAP7's
cell models. Never a Python re-description of the pyCircuit source: comparing
the reference against a second model of the same source would prove the two
agree and nothing about the hardware.

The four `FIR6_*` variables are `conform.sh`'s interface to a design's golden
suite — named for the design it was written for, read by every design that has
one: which netlist, which extra Verilog (the cell models), where to build, and
which extra verilator flags. Unset, they mean the RTL leg in this design's own
build root.

`run()` drives `aes_stimulus` programs through `sim/aes_sim.cpp` and returns
each program's trace from the cycle after its first reset — the form
`aes_cycle.simulate` and `aes_cycle.check_stream` read — so the hardware's
trace and the reference's are compared cycle for cycle, every port.

Building the model is `hdl/scripts/rtlsim.py`'s (TODO #131c); `model()` is
what is this design's. Stdlib only, plus that builder.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Iterable

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "hdl" / "scripts"))
import rtlsim  # noqa: E402  the shared RTL-simulator builder (TODO #131c)

from aes_cycle import Inputs, Outputs  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
# The build root `design.yaml` names, unless the flow moved it: `scripts/flow.sh
# --hdl spire` builds the Spire variant in designs/aes/build/spire/ and exports
# FLOW_BUILD_ROOT (repository-relative), and a suite that kept reading
# designs/aes/build/ would simulate the pyCircuit Verilog and report it as the
# variant's (rv32i's and fir's suites follow the same rule).
BUILD = ((REPO / os.environ["FLOW_BUILD_ROOT"]) if os.environ.get("FLOW_BUILD_ROOT")
         else Path(__file__).resolve().parents[1] / "build").resolve()
SIM_SRC = Path(__file__).resolve().parent / "sim" / "aes_sim.cpp"
TOP = "aes128_top"

VERILOG = Path(os.environ.get("FIR6_VERILOG") or (BUILD / f"{TOP}.v")).resolve()
EXTRA_V = [Path(p).resolve() for p in os.environ.get("FIR6_EXTRA_V", "").split()]
SIM_DIR = Path(os.environ.get("FIR6_SIM_DIR") or (BUILD / "sim")).resolve()
EXTRA_ARGS = os.environ.get("FIR6_VERILATOR_ARGS", "").split()
SIM_EXE = SIM_DIR / "aes_sim"

# What this session drove, for `conform.sh` and the flow report. `compared` is
# per-cycle port vectors (in_ready, out_valid, ct) compared against the cycle
# reference over the oracle; `matched` the ones with no differing port;
# `results` the ciphertexts taken and checked against golden(key, pt) by
# check_stream; `streams` the programs, `cycles` the clock edges driven.
TALLY = {"streams": 0, "cycles": 0, "compared": 0, "mismatches": 0, "results": 0}


class HarnessError(RuntimeError):
    """The simulator could not be built or run — a failure, never a skip."""


def model() -> rtlsim.Model:
    """The harness as `hdl/scripts/rtlsim.py` builds it: the block, with
    `sim/aes_sim.cpp` as its `main`."""
    return rtlsim.Model(
        top=TOP,
        sources=(VERILOG, *EXTRA_V, SIM_SRC),
        out=SIM_DIR,
        exe=SIM_EXE.name,
        args=("-Wno-WIDTH", "-Wno-UNOPTFLAT", "-Wno-fatal", *EXTRA_ARGS),
        hint="the tests drive the generated Verilog:\n"
             "    bash hdl/scripts/gen-rtl.sh --design aes",
    )


def build_harness() -> Path:
    """No verilator is a HarnessError, never a skip: the conformance tests
    cannot run, and a skip would report green over a hole."""
    try:
        return rtlsim.build(model())
    except rtlsim.RtlsimError as e:
        raise HarnessError(str(e)) from None


def _render(prog: list[Inputs]) -> str:
    lines = [f"P {len(prog)}"]
    lines += [f"{x.rst} {x.in_valid} {x.out_ready} {x.key:032x} {x.pt:032x}" for x in prog]
    return "\n".join(lines) + "\n"


class AesSim:
    def __init__(self, exe: Path):
        self.exe = exe

    def run(self, programs: Iterable[list[Inputs]], *, vcd: Path | None = None,
            half_ticks: int = 0) -> list[list[tuple[Inputs, Outputs]]]:
        """Every program in one harness process; each one's trace from the cycle
        after its first reset (the first cycle whose outputs are defined).

        `vcd` also writes a VCD of the model; `half_ticks` writes it in real time
        for a power annotation (sim/aes_sim.cpp)."""
        programs = [list(p) for p in programs]
        for p in programs:
            if not p or not p[0].rst:
                raise HarnessError("a program starts with a reset cycle")
        env = None
        if vcd:
            env = {**os.environ, "RTLSIM_VCD": str(vcd)}
            if half_ticks:
                env["RTLSIM_HALF_TICKS"] = str(half_ticks)
        proc = subprocess.run([str(self.exe)], input="".join(_render(p) for p in programs),
                              text=True, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE)
        if proc.returncode != 0:
            raise HarnessError(f"the harness exited {proc.returncode}: {proc.stderr[-2000:]}")
        traces, cur = [], []
        it = iter(programs)
        prog = next(it, None)
        for line in proc.stdout.splitlines():
            if line == "E":
                if prog is None or len(cur) != len(prog):
                    raise HarnessError("a program's output does not match its length")
                traces.append(list(zip(prog[1:], cur[1:])))
                cur = []
                prog = next(it, None)
                continue
            r, v, ct = line.split()
            cur.append(Outputs(in_ready=int(r), out_valid=int(v), ct=int(ct, 16)))
        if len(traces) != len(programs):
            raise HarnessError(f"{len(programs)} programs sent, {len(traces)} traces returned")
        TALLY["streams"] += len(traces)
        TALLY["cycles"] += sum(len(p) for p in programs)
        return traces


def compare(dut: list[tuple[Inputs, Outputs]], ref: list[tuple[Inputs, Outputs]],
            limit: int = 20) -> list[str]:
    """Cycle-for-cycle, every port; the differences, at most `limit` of them.
    Counted into the tally as `compared` / `mismatches`."""
    if len(dut) != len(ref):
        return [f"{len(dut)} cycles traced, the reference has {len(ref)}"]
    diffs = []
    bad = 0
    for t, ((inp, got), (_, want)) in enumerate(zip(dut, ref)):
        if got != want:
            bad += 1
            if len(diffs) < limit:
                diffs.append(f"cycle {t}: rst={inp.rst} in_valid={inp.in_valid} "
                             f"out_ready={inp.out_ready} — got in_ready={got.in_ready} "
                             f"out_valid={got.out_valid} ct={got.ct:032x}, reference "
                             f"in_ready={want.in_ready} out_valid={want.out_valid} "
                             f"ct={want.ct:032x}")
    TALLY["compared"] += len(dut)
    TALLY["mismatches"] += bad
    return diffs


_SIM: AesSim | None = None


def sim() -> AesSim:
    global _SIM
    if _SIM is None:
        _SIM = AesSim(build_harness())
    return _SIM


def coverage_dumps(out: Path) -> list[Path]:
    """The `coverage` stage's stimulus (TODO #131d): the three stream programs
    and the eleven reset runs, as conform-rtl drives them, in one VCD."""
    import aes_stimulus as stim
    vcd = out / f"{TOP}.vcd"
    progs = [stim.program_back_to_back(stim.gold_requests()[:300]),
             stim.program_random_valid(), stim.program_random_ready()]
    progs += [p for _, p in stim.programs_reset()]
    traces = sim().run(progs, vcd=vcd)
    print(f"{len(traces)} programs, {sum(len(t) for t in traces)} cycles")
    return [vcd]


def write_tally(passed: int, failed: int) -> Path | None:
    """`key<TAB>value` per line into SIM_DIR/stimulus.tsv, or nothing when this
    session drove nothing (a unit-stage run must not overwrite a leg's tally)."""
    if TALLY["cycles"] == 0:
        return None
    out = SIM_DIR / "stimulus.tsv"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = dict(TALLY)
    rows["oracle"] = "independent"
    rows["subject"] = "per-cycle port vectors"
    rows["matched"] = TALLY["compared"] - TALLY["mismatches"]
    rows["tests_passed"] = passed
    rows["tests_failed"] = failed
    out.write_text("".join(f"{k}\t{v}\n" for k, v in rows.items()))
    return out
