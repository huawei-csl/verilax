"""Build the Verilator harness once, then drive the decoder's Verilog with byte streams.

What is simulated is the emitted Verilog — `designs/jpegdec/build/jpegdec_top.v`,
the artifact `gen-rtl.sh` writes — or, for the gate-level legs of
`hdl/scripts/conform.sh`, the netlist `FIR6_VERILOG` names with the ASAP7 cell
models in `FIR6_EXTRA_V`. Never a Python re-description of the source: a
comparison against a second model of the same source would prove the two
agree and nothing about the hardware. (The `FIR6_*` names are the seam
conform.sh offers every golden-model design, named for the design it was
written for.)

The driver is `sim/jpegdec_sim.cpp`: it offers the bytes on `in_data`,
optionally holds `in_valid` and `out_ready` low in a pseudo-random share of the
cycles, and reports every row taken, every `frame_done` and `frame_error`, and
the cycles at which chosen bytes were taken. This module turns that into
frames and compares them with the golden model (VER-GOLD-001), and counts what
it compared for the flow report (`stimulus.tsv`).

Building it is `hdl/scripts/rtlsim.py`'s, shared with every design that has
Verilog; what is this design's is `model()` — which sources, which flags.
"""

from __future__ import annotations

import os
import struct
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import jpegdec_model as gm
from jpegdec_build import BUILD

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "hdl" / "scripts"))
import rtlsim  # noqa: E402  the shared RTL-simulator builder

SIM_SRC = Path(__file__).resolve().parent / "sim" / "jpegdec_sim.cpp"
VERILOG = Path(os.environ.get("FIR6_VERILOG") or (BUILD / "jpegdec_top.v")).resolve()
EXTRA_V = [Path(p).resolve() for p in os.environ.get("FIR6_EXTRA_V", "").split()]
SIM_DIR = Path(os.environ.get("FIR6_SIM_DIR") or (BUILD / "sim")).resolve()
EXTRA_ARGS = os.environ.get("FIR6_VERILATOR_ARGS", "").split()
SIM_EXE = SIM_DIR / "jpegdec_sim"

# What this session drove and compared, summed over every run; `conform.sh`
# reads it back from stimulus.tsv as the leg's evidence.
TALLY = {
    "streams": 0,       # streams fed
    "bytes": 0,         # bytes taken by the decoder
    "cycles": 0,        # clock cycles simulated
    "samples": 0,       # plane samples compared against the golden model
    "results": 0,       # comparisons: samples, row tags, frame outputs, refusals
    "mismatches": 0,    # of those, the ones that disagreed
}


class HarnessError(RuntimeError):
    """The simulator could not be built or run — a failure, never a skip."""


def model() -> rtlsim.Model:
    """The harness as `hdl/scripts/rtlsim.py` builds it: the Verilog with
    `sim/jpegdec_sim.cpp` as its `main`. The extra sources and the flags are
    part of the model, so a gate-level run never reuses the RTL's binary."""
    return rtlsim.Model(
        top="jpegdec_top",
        sources=(VERILOG, *EXTRA_V, SIM_SRC),
        out=SIM_DIR,
        exe=SIM_EXE.name,
        args=("-Wno-WIDTH", "-Wno-UNOPTFLAT", "-Wno-fatal", *EXTRA_ARGS),
        opt="-O1",
        jobs=8,
        hint="the tests drive the generated Verilog, so it has to be generated first:\n"
             "    bash hdl/scripts/gen-rtl.sh --design jpegdec",
    )


def build_harness() -> Path:
    try:
        return rtlsim.build(model())
    except rtlsim.RtlsimError as e:
        raise HarnessError(str(e)) from None


# ── what a run returns ────────────────────────────────────────────────────

@dataclass
class Row:
    cycle: int
    comp: int
    x: int
    y: int
    mask: int
    samples: list[int]


@dataclass
class Done:
    cycle: int
    width: int
    height: int
    ncomp: int
    h0: int
    v0: int


@dataclass
class Run:
    """Everything the decoder did, in cycle order."""

    events: list = field(default_factory=list)      # Row, Done, or ("E", cycle, code)
    marks: dict = field(default_factory=dict)        # byte index -> cycle it was taken
    cycles: int = 0
    taken: int = 0
    quiet: bool = True

    def frames(self) -> list:
        """The run split at each frame_done and frame_error: a list of
        (rows, end), end being a Done or ("E", cycle, code), plus the rows
        after the last one with end None."""
        out, rows = [], []
        for e in self.events:
            if isinstance(e, Row):
                rows.append(e)
            else:
                out.append((rows, e))
                rows = []
        out.append((rows, None))
        return out


def run(data: bytes, *, in_low: int = 0, out_low: int = 0, seed: int = 1,
        marks: list[int] | None = None, max_cycles: int | None = None,
        vcd: Path | None = None, half: int = 1) -> Run:
    """Feed `data` to the decoder and return what it did."""
    exe = build_harness()
    marks = marks or []
    limit = max_cycles if max_cycles is not None else 40 * len(data) + 200_000
    stim = bytearray(struct.pack("<Q", len(data)))
    stim += data
    stim += struct.pack("<IBBQI", seed, in_low, out_low, limit, len(marks))
    for m in marks:
        stim += struct.pack("<Q", m)
    SIM_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SIM_DIR) as tmp:
        sp, ep = Path(tmp) / "stim.bin", Path(tmp) / "events.txt"
        sp.write_bytes(bytes(stim))
        cmd = [str(exe), "run", str(sp), str(ep)]
        if vcd is not None:
            cmd += [str(vcd), str(half)]
        proc = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if proc.returncode != 0:
            raise HarnessError(f"jpegdec_sim exited {proc.returncode}:\n{proc.stdout}")
        text = ep.read_text()
    r = Run()
    for line in text.splitlines():
        f = line.split()
        if f[0] == "R":
            d = int(f[6], 16)
            r.events.append(Row(int(f[1]), int(f[2]), int(f[3]), int(f[4]), int(f[5]),
                                [(d >> (8 * i)) & 255 for i in range(8)]))
        elif f[0] == "D":
            r.events.append(Done(*map(int, f[1:7])))
        elif f[0] == "E":
            r.events.append(("E", int(f[1]), int(f[2])))
        elif f[0] == "M":
            r.marks[int(f[1])] = int(f[2])
        elif f[0] == "END":
            r.cycles, r.taken, r.quiet = int(f[1]), int(f[2]), f[3] == "quiet"
    TALLY["cycles"] += r.cycles
    TALLY["bytes"] += r.taken
    return r


# ── what the model says the rows are, IO-OUT-001 ─────────────────────────

def expected_rows(frame: gm.Frame) -> list[tuple[int, int, int, int, list[int]]]:
    """(comp, x, y, mask, samples) for every row IO-OUT-001 sends, in order.

    Samples whose mask bit is clear lie outside the plane and have no value
    in the golden frame; they are listed as None and not compared."""
    comps = frame.planes
    hmax = max(p.h for p in comps)
    vmax = max(p.v for p in comps)
    mcux = -(-frame.width // (8 * hmax))
    mcuy = -(-frame.height // (8 * vmax))
    rows = []
    for my in range(mcuy):
        for mx in range(mcux):
            for ci, p in enumerate(comps):
                for by in range(p.v):
                    for bx in range(p.h):
                        x0 = (mx * p.h + bx) * 8
                        y0 = (my * p.v + by) * 8
                        if x0 >= p.width:
                            continue
                        for yy in range(8):
                            y = y0 + yy
                            if y >= p.height:
                                break
                            n = min(8, p.width - x0)
                            mask = (1 << n) - 1
                            rows.append((ci, x0, y, mask, p.rows[y][x0:x0 + n] + [None] * (8 - n)))
    return rows


def compare(frame: gm.Frame, rows: list[Row], end) -> list[str]:
    """Every difference between the decoder's rows and frame outputs and the
    golden frame, as readable lines; empty when they are equal. Counted into
    the tally as it goes."""
    want = expected_rows(frame)
    bad = []
    TALLY["streams"] += 1
    n = 0
    for i, w in enumerate(want):
        if i >= len(rows):
            bad.append(f"row {i} of {len(want)} missing: want comp/x/y {w[:3]}")
            TALLY["mismatches"] += 1
            break
        g = rows[i]
        n += 1
        if (g.comp, g.x, g.y, g.mask) != w[:4]:
            bad.append(f"row {i}: got comp/x/y/mask {(g.comp, g.x, g.y, g.mask)}, want {w[:4]}")
            TALLY["mismatches"] += 1
        for s in range(8):
            if w[4][s] is None:
                continue
            TALLY["samples"] += 1
            TALLY["results"] += 1
            if g.samples[s] != w[4][s]:
                TALLY["mismatches"] += 1
                if len(bad) < 20:
                    bad.append(f"row {i} (comp {g.comp}, x {g.x + s}, y {g.y}): "
                               f"got {g.samples[s]}, want {w[4][s]}")
        TALLY["results"] += 1
    if len(rows) > len(want):
        bad.append(f"{len(rows) - len(want)} rows beyond the {len(want)} the frame has")
        TALLY["mismatches"] += 1
    TALLY["results"] += 1
    p0 = frame.planes[0]
    want_end = (frame.width, frame.height, len(frame.planes),
                p0.h if len(frame.planes) == 3 else 1, p0.v if len(frame.planes) == 3 else 1)
    if not isinstance(end, Done):
        bad.append(f"the frame ended with {end!r}, not frame_done")
        TALLY["mismatches"] += 1
    elif (end.width, end.height, end.ncomp, end.h0, end.v0) != want_end:
        bad.append(f"frame outputs {(end.width, end.height, end.ncomp, end.h0, end.v0)}, "
                   f"want {want_end}")
        TALLY["mismatches"] += 1
    return bad


def write_tally(passed: int, failed: int, path: Path | None = None) -> Path | None:
    """Record what this session drove, for `conform.sh` and the flow report.
    Nothing when nothing was driven, so a collect-only run cannot overwrite a
    leg's evidence with zeros."""
    if TALLY["cycles"] == 0:
        return None
    out = (path or SIM_DIR) / "stimulus.tsv"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = dict(TALLY)
    # VER-MODEL-001: the golden model imports nothing of the implementation,
    # so a disagreement is a finding about the hardware.
    rows["oracle"] = "independent"
    rows["compared"] = TALLY["results"]
    rows["matched"] = TALLY["results"] - TALLY["mismatches"]
    rows["tests_passed"] = passed
    rows["tests_failed"] = failed
    out.write_text("".join(f"{k}\t{v}\n" for k, v in rows.items()))
    return out


def coverage_dumps(out: Path) -> list[Path]:
    """The `coverage` stage's stimulus: the VER-GOLD-001 syntax streams and one
    refused stream, back to back, with stalls on both sides, as a VCD of the
    top-level ports at two ticks a cycle."""
    import jpegdec_cases as cases
    out.mkdir(parents=True, exist_ok=True)
    vcd = out / "jpegdec_top.vcd"
    streams = [s for _, s, _ in cases.syntax_streams()]
    bad = next(s for n, _, s in cases.refused_streams() if n == "range")
    data = streams[0] + bad + b"".join(streams[1:])
    r = run(data, in_low=25, out_low=25, seed=3, vcd=vcd, half=1)
    if not r.quiet or not vcd.is_file():
        raise HarnessError("the coverage run did not finish")
    print(f"[coverage] {len(streams) + 1} streams, {r.cycles} cycles traced")
    return [vcd]
