"""Build the Verilator harness once, then drive `designs/ringnoc/build/ringnoc_top.v`.

What is simulated is the generated Verilog — the artifact `gen-rtl.sh` writes —
or, under `hdl/scripts/conform.sh`, the mapped or routed netlist with ASAP7's
cell models (the `FIR6_*` variables, conform.sh's interface to every design's
suite). Never a Python re-description of the pyCircuit source.

The driver, `sim/ringnoc_sim.cpp`, is the 24 agents of ARCH-REF-001. It has two
modes, and the oracle in each is independent of the RTL:

* `replay` — a trace of the cycle-level model (`ringnoc_trace.py`), written from
  the clauses before any RTL: the network must accept and deliver what the model
  did, every agent, every cycle, every bit;
* `campaign` — closed-loop request/response traffic at `Kout` outstanding
  (VER-OUT-001), judged by VER-MODEL-001's multiset scoreboard, with a stall
  watchdog.

Building the model is `hdl/scripts/rtlsim.py`'s; `model()` is what is this
design's. Stdlib only, plus that builder.
"""
from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "hdl" / "scripts"))
import rtlsim  # noqa: E402  the shared RTL-simulator builder

REPO = Path(__file__).resolve().parents[3]
BUILD = Path(__file__).resolve().parents[1] / "build"
SIM_SRC = Path(__file__).resolve().parent / "sim" / "ringnoc_sim.cpp"
TOP = "ringnoc_top"

VERILOG = Path(os.environ.get("FIR6_VERILOG") or (BUILD / f"{TOP}.v")).resolve()
EXTRA_V = [Path(p).resolve() for p in os.environ.get("FIR6_EXTRA_V", "").split()]
SIM_DIR = Path(os.environ.get("FIR6_SIM_DIR") or (BUILD / "sim")).resolve()
EXTRA_ARGS = os.environ.get("FIR6_VERILATOR_ARGS", "").split()
SIM_EXE = SIM_DIR / "ringnoc_sim"

# What this session drove, for `conform.sh` and the flow report. `compared`
# counts the replay's per-cycle, per-agent comparisons with the model and every
# delivery a campaign checked against its scoreboard; `mismatches` the ones that
# disagreed; `cycles` the clock edges driven; `flits` the flits delivered.
TALLY = {"traces": 0, "campaigns": 0, "cycles": 0, "flits": 0, "compared": 0, "mismatches": 0}


class HarnessError(RuntimeError):
    """The simulator could not be built or run — a failure, never a skip."""


def model() -> rtlsim.Model:
    """The harness as `hdl/scripts/rtlsim.py` builds it: the network, with
    `sim/ringnoc_sim.cpp` as its `main`."""
    return rtlsim.Model(
        top=TOP,
        sources=(VERILOG, *EXTRA_V, SIM_SRC),
        out=SIM_DIR,
        exe=SIM_EXE.name,
        # the node interfaces are two 12 624-bit ports, past verilator's default
        # 256-bit limit on a traced signal: `coverage` reads them from the dump
        args=("-Wno-WIDTH", "-Wno-UNOPTFLAT", "-Wno-fatal", "--trace-max-width", "16384",
              *EXTRA_ARGS),
        jobs=16,
        hint="the tests drive the generated Verilog:\n"
             "    bash hdl/scripts/gen-rtl.sh --design ringnoc",
    )


def build_harness() -> Path:
    """No verilator is a HarnessError, never a skip."""
    try:
        return rtlsim.build(model())
    except rtlsim.RtlsimError as e:
        raise HarnessError(str(e)) from None


@dataclass
class Replay:
    cycles: int
    compared: int
    mismatches: int
    diffs: list[str]


@dataclass
class Campaign:
    seed: int
    cycles: int
    accepted: int
    delivered: int
    in_flight: int
    stall: int          # the cycle a flit's age passed the watchdog, -1 for none
    max_latency: int
    errors: int


class RingnocSim:
    def __init__(self, exe: Path):
        self.exe = exe

    def _run(self, text: str, *, vcd: Path | None = None, half_ticks: int = 0) -> list[str]:
        env = None
        if vcd:
            env = {**os.environ, "RTLSIM_VCD": str(vcd)}
            if half_ticks:
                env["RTLSIM_HALF_TICKS"] = str(half_ticks)
        proc = subprocess.run([str(self.exe)], input=text, text=True, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if proc.returncode != 0:
            raise HarnessError(f"the harness exited {proc.returncode}: {proc.stderr[-2000:]}")
        return proc.stdout.splitlines()

    def replay(self, trace: str, *, vcd: Path | None = None, half_ticks: int = 0) -> Replay:
        """Drive one model trace (`ringnoc_trace.trace`) and compare."""
        out = self._run(trace, vcd=vcd, half_ticks=half_ticks)
        if not out or not out[0].startswith("replay "):
            raise HarnessError(f"no replay verdict: {out[:3]}")
        _, cyc, cmp_, bad = out[0].split()
        r = Replay(int(cyc), int(cmp_), int(bad), [l[5:] for l in out[1:] if l.startswith("diff ")])
        TALLY["traces"] += 1
        TALLY["cycles"] += r.cycles
        TALLY["flits"] += trace.count("\nD ")
        TALLY["compared"] += r.compared
        TALLY["mismatches"] += r.mismatches
        return r

    def campaign(self, seed: int, cycles: int, kout: int, tdrain: int,
                 stall: int = 50_000) -> Campaign:
        """One closed-loop run (VER-OUT-001)."""
        out = self._run(f"C {seed} {cycles} {kout} {tdrain} {stall}\n")
        last = [l for l in out if l.startswith("campaign ")]
        if not last:
            raise HarnessError(f"no campaign verdict: {out[:3]}")
        c = Campaign(*map(int, last[-1].split()[1:]))
        TALLY["campaigns"] += 1
        TALLY["cycles"] += c.cycles
        TALLY["flits"] += c.delivered
        TALLY["compared"] += c.delivered + c.errors
        TALLY["mismatches"] += c.errors
        return c


_SIM: RingnocSim | None = None


def sim() -> RingnocSim:
    global _SIM
    if _SIM is None:
        _SIM = RingnocSim(build_harness())
    return _SIM


def coverage_dumps(out: Path) -> list[Path]:
    """The `coverage` stage's stimulus: one model trace of uniform traffic below
    saturation and one of closed-loop traffic at Kout, in VCDs."""
    import ringnoc_trace as rt
    dumps = []
    for name, tr in (("uniform", rt.trace("uniform", 2000, seed=1, rate=0.2)),
                     ("closed", rt.trace("closed_loop", 2000, seed=1, outstanding=5))):
        vcd = out / f"{TOP}.{name}.vcd"
        sim().replay(tr, vcd=vcd)
        dumps.append(vcd)
    return dumps


def write_tally(passed: int, failed: int) -> Path | None:
    """`key<TAB>value` per line into SIM_DIR/stimulus.tsv, or nothing when this
    session drove nothing (a unit-stage run must not overwrite a leg's tally)."""
    if TALLY["cycles"] == 0:
        return None
    out = SIM_DIR / "stimulus.tsv"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = dict(TALLY)
    rows["oracle"] = "independent"
    rows["subject"] = "per-cycle node-interface transfers and scoreboard deliveries"
    rows["matched"] = TALLY["compared"] - TALLY["mismatches"]
    rows["tests_passed"] = passed
    rows["tests_failed"] = failed
    out.write_text("".join(f"{k}\t{v}\n" for k, v in rows.items()))
    return out
