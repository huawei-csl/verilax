"""Build the Verilator harness once, then drive `designs/rv32i/build/rv32i_core.v`.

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

Everything this module writes lands under the build root `design.yaml` names
(`designs/rv32i/build/sim/` by default). The harness is rebuilt only when what
it is a function of changes.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path
from typing import Iterable

REPO = Path(__file__).resolve().parents[3]
BUILD = Path(__file__).resolve().parents[1] / "build"
PRIMITIVES = (Path(os.environ["PYCIRCUIT_ROOT"]).expanduser()
              if os.environ.get("PYCIRCUIT_ROOT")
              else REPO / "toolchains" / "pycircuit") / "runtime" / "verilog"
SIM_SRC = Path(__file__).resolve().parent / "sim" / "rv32i_sim.cpp"
TOP = "rv32i_core"

VERILOG = Path(os.environ.get("FIR6_VERILOG") or (BUILD / f"{TOP}.v")).resolve()
EXTRA_V = [Path(p).resolve() for p in os.environ.get("FIR6_EXTRA_V", "").split()]
SIM_DIR = Path(os.environ.get("FIR6_SIM_DIR") or (BUILD / "sim")).resolve()
EXTRA_ARGS = os.environ.get("FIR6_VERILATOR_ARGS", "").split()
SIM_EXE = SIM_DIR / "rv32i_sim"
STAMP = SIM_DIR / "build.stamp"

# What this session drove, for `conform.sh` and the flow report. `compared` is
# per-cycle port vectors compared against the independent reference
# (rv32i_cycle.py over rv32i_model.py), `matched` the ones with no differing
# port; `streams` the programs, `cycles` the clock edges driven.
TALLY = {"streams": 0, "cycles": 0, "compared": 0, "mismatches": 0}

PORTS = ("rst_n", "imem_addr", "dmem_req", "dmem_we", "dmem_addr", "dmem_be",
         "dmem_wdata", "halt", "fault")


class HarnessError(RuntimeError):
    """The simulator could not be built or run — a failure, never a skip."""


def _stamp() -> str:
    h = hashlib.sha256()
    for path in (VERILOG, SIM_SRC, *EXTRA_V):
        h.update(path.read_bytes())
    for prim in sorted(PRIMITIVES.glob("*.v")):
        h.update(prim.read_bytes())
    h.update(" ".join(EXTRA_ARGS).encode())
    return h.hexdigest()


def build_harness() -> Path:
    if not VERILOG.is_file():
        raise HarnessError(
            f"{VERILOG} does not exist — the tests drive the generated Verilog:\n"
            f"    bash hdl/scripts/gen-rtl.sh --design rv32i")
    for extra in EXTRA_V:
        if not extra.is_file():
            raise HarnessError(f"FIR6_EXTRA_V names {extra}, which does not exist")
    verilator = shutil.which("verilator")
    if verilator is None:
        raise HarnessError("verilator is not on PATH; the conformance tests cannot run, "
                           "and a skip would report green over a hole")
    want = _stamp()
    if SIM_EXE.is_file() and STAMP.is_file() and STAMP.read_text().strip() == want:
        return SIM_EXE
    SIM_DIR.mkdir(parents=True, exist_ok=True)
    cmd = [
        verilator, "--cc", "--exe", "--build",
        "--top-module", TOP,
        "-Mdir", str(SIM_DIR / "obj_dir"),
        "-o", str(SIM_EXE),
        f"+incdir+{PRIMITIVES}",
        "-CFLAGS", "-O1",
        "-Wno-WIDTH", "-Wno-UNOPTFLAT", "-Wno-fatal",
        *EXTRA_ARGS,
        str(VERILOG), *[str(p) for p in EXTRA_V], str(SIM_SRC),
    ]
    proc = subprocess.run(cmd, cwd=SIM_DIR, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if proc.returncode != 0 or not SIM_EXE.is_file():
        raise HarnessError("verilator could not build the harness:\n" + proc.stdout[-4000:])
    STAMP.write_text(want + "\n")
    return SIM_EXE


class Job:
    """One stimulus: a reset schedule, a run-until-halt bound, a memory image."""

    def __init__(self, sched: list, max_after: int, memory: dict):
        self.sched = [1 if r else 0 for r in sched]
        self.max_after = int(max_after)
        self.memory = dict(memory)

    def render(self) -> str:
        lines = [f"JOB {len(self.sched)} {self.max_after} {len(self.memory)}",
                 " ".join(str(r) for r in self.sched)]
        lines += [f"{a & 0xFFFFFFFF:x} {b & 0xFF:x}" for a, b in sorted(self.memory.items())]
        return "\n".join(lines) + "\n"


class Rv32iSim:
    def __init__(self, exe: Path):
        self.exe = exe

    def run(self, jobs: Iterable[Job]) -> list:
        """Every job in one harness process; one list of per-cycle dicts each."""
        jobs = list(jobs)
        text = "".join(j.render() for j in jobs)
        proc = subprocess.run([str(self.exe)], input=text, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if proc.returncode != 0:
            raise HarnessError(f"the harness exited {proc.returncode}: {proc.stderr[-2000:]}")
        traces, cur = [], []
        for line in proc.stdout.splitlines():
            if line == "E":
                traces.append(cur)
                cur = []
            elif line.startswith("C "):
                vals = line.split()[1:]
                cyc = {k: int(v, 16) for k, v in zip(PORTS, vals)}
                cur.append(cyc)
        if len(traces) != len(jobs):
            raise HarnessError(f"{len(jobs)} jobs sent, {len(traces)} traces returned")
        TALLY["streams"] += len(traces)
        TALLY["cycles"] += sum(len(t) for t in traces)
        return traces


_SIM: Rv32iSim | None = None


def sim() -> Rv32iSim:
    global _SIM
    if _SIM is None:
        _SIM = Rv32iSim(build_harness())
    return _SIM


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
