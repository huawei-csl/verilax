"""Build the Verilator harness once, then drive the decoder's Verilog with byte streams.

What is simulated is the emitted Verilog — `designs/h264/build/spire/h264_top.v`,
the artifact `gen-rtl.sh --hdl spire` writes — or, for the gate-level legs of
`hdl/scripts/conform.sh`, the netlist `FIR6_VERILOG` names with the ASAP7 cell
models in `FIR6_EXTRA_V`. Never a Python re-description of the source: the
Spire interpreter's runs (top_sim.py) are a second model of the same source,
and this is the hardware the flow carries on. (The `FIR6_*` names are the seam
conform.sh offers every golden-model design.)

The driver is `sim/h264_sim.cpp`, top_sim.py's bench in C++: a producer of the
stream's bytes, a memory of six frame stores behind the port and a consumer of
the announcements, each at a rate the caller sets, with the port's rules
checked as it runs. This module turns what it reports into announcements,
frames and refusals and compares them with the golden model's `decode` of the
same stream (VER-GOLD-001), and counts what it compared for the flow report
(`stimulus.tsv`).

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

import h264_model as M

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "hdl" / "scripts"))
import rtlsim  # noqa: E402  the shared RTL-simulator builder

# The build root: the flow's (FLOW_BUILD_ROOT, relative to the repository) or
# the Spire route's own, designs/h264/build/spire — the only Verilog this
# design has (D-0009).
BUILD = ((REPO / os.environ["FLOW_BUILD_ROOT"]) if os.environ.get("FLOW_BUILD_ROOT")
         else HERE.parent / "build" / "spire").resolve()
SIM_SRC = HERE / "sim" / "h264_sim.cpp"
VERILOG = Path(os.environ.get("FIR6_VERILOG") or (BUILD / "h264_top.v")).resolve()
EXTRA_V = [Path(p).resolve() for p in os.environ.get("FIR6_EXTRA_V", "").split()]
# The line buffers' memory macros (D-0017): gen-rtl.sh lists their Verilog
# models in <top>.macros.f, and every build — the RTL's and a netlist's, which
# keeps the macros as instances — simulates them from there.
_MACROS_F = BUILD / "h264_top.macros.f"
MACRO_V = [Path(l.strip()).resolve() for l in
           (_MACROS_F.read_text().splitlines() if _MACROS_F.is_file() else [])
           if l.strip() and not l.strip().startswith("//")]
SIM_DIR = Path(os.environ.get("FIR6_SIM_DIR") or (BUILD / "sim")).resolve()
EXTRA_ARGS = os.environ.get("FIR6_VERILATOR_ARGS", "").split()
SIM_EXE = SIM_DIR / "h264_sim"

# What this session drove and compared, summed over every run; `conform.sh`
# reads it back from stimulus.tsv as the leg's evidence.
TALLY = {
    "streams": 0,       # streams fed
    "bytes": 0,         # bytes taken by the decoder
    "cycles": 0,        # clock cycles simulated
    "frames": 0,        # announcements compared, each with its frame
    "samples": 0,       # frame samples compared against the golden model
    "refusals": 0,      # refusals compared
    "results": 0,       # comparisons: samples, announcement fields, refusals, port checks
    "mismatches": 0,    # of those, the ones that disagreed
}


class HarnessError(RuntimeError):
    """The simulator could not be built or run — a failure, never a skip."""


def model() -> rtlsim.Model:
    """The harness as `hdl/scripts/rtlsim.py` builds it: the Verilog with
    `sim/h264_sim.cpp` as its `main`. The extra sources and the flags are part
    of the model, so a gate-level run never reuses the RTL's binary."""
    return rtlsim.Model(
        top="h264_top",
        sources=(VERILOG, *EXTRA_V, *MACRO_V, SIM_SRC),
        out=SIM_DIR,
        exe=SIM_EXE.name,
        args=("-Wno-WIDTH", "-Wno-UNOPTFLAT", "-Wno-fatal",
              *(("-Wno-SPECIFYIGN",) if MACRO_V else ()), *EXTRA_ARGS),
        opt="-O2",
        jobs=8,
        hint="the tests drive the generated Verilog, so it has to be generated first:\n"
             "    scripts/flow.sh --design h264 --hdl spire rtl",
    )


def build_harness() -> Path:
    try:
        return rtlsim.build(model())
    except rtlsim.RtlsimError as e:
        raise HarnessError(str(e)) from None


# ── what a run returns ────────────────────────────────────────────────────

@dataclass
class Pic:
    cycle: int
    store: int
    width: int
    height: int
    crop: tuple
    poc: int
    idr: int
    y: bytes
    cb: bytes
    cr: bytes
    unwritten: int          # words of the frame its store never had written since it was last announced
    rewritten: int          # ... written more than once
    outside: int            # writes to the store outside the frame


@dataclass
class Run:
    """Everything the decoder did, in cycle order."""

    pics: list = field(default_factory=list)
    refusals: list = field(default_factory=list)     # (cycle, class)
    violations: list = field(default_factory=list)   # (cycle, what)
    first: int | None = None                         # the cycle the first byte was taken
    cycles: int = 0
    taken: int = 0
    quiet: bool = True


@dataclass
class Rates:
    """The bench's side of the boundary: percent of cycles each input is offered or ready."""

    p_in: int = 100
    p_mem: int = 100
    p_pic: int = 100
    lat_min: int = 1
    lat_max: int = 1
    long_stalls: bool = False


AT_ONCE = Rates()                                         # VER-GOLD-001's first run
RATE = Rates(lat_min=32, lat_max=32)                      # VER-RATE-001's memory
VARIED = (Rates(50, 70, 30, 1, 32, True), Rates(100, 40, 100, 1, 32, True),
          Rates(80, 90, 60, 5, 32, False))                # VER-GOLD-001's seeded second run


def run(data: bytes | list[bytes], rates: Rates = AT_ONCE, *, seed: int = 1,
        max_cycles: int | None = None, quiet: int = 3000, vcd: Path | None = None,
        half: int = 1) -> Run:
    """Feed `data` to the decoder — one stream, or several one after another,
    each ending with `in_last` (IO-IN-001) — and return what it did."""
    exe = build_harness()
    streams = [data] if isinstance(data, (bytes, bytearray)) else list(data)
    total = sum(len(s) for s in streams)
    limit = max_cycles if max_cycles is not None else 2000 * total + 4_000_000
    stim = bytearray(struct.pack("<I", len(streams)))
    for s in streams:
        stim += struct.pack("<Q", len(s)) + s
    stim += struct.pack("<IBBBBBBQI", seed, rates.p_in, rates.p_mem, rates.p_pic, rates.lat_min,
                        rates.lat_max, int(rates.long_stalls), limit, quiet)
    SIM_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SIM_DIR) as tmp:
        sp, ep, fp = Path(tmp) / "stim.bin", Path(tmp) / "events.txt", Path(tmp) / "frames.bin"
        sp.write_bytes(bytes(stim))
        cmd = [str(exe), "run", str(sp), str(ep), str(fp)]
        if vcd is not None:
            cmd += [str(vcd), str(half)]
        proc = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if proc.returncode != 0:
            raise HarnessError(f"h264_sim exited {proc.returncode}:\n{proc.stdout}")
        text, frames = ep.read_text(), fp.read_bytes()
    r = Run()
    for line in text.splitlines():
        f = line.split(" ", 2) if line.startswith("V ") else line.split()
        if f[0] == "P":
            v = [int(x) for x in f[1:]]
            W, H, off, n = v[2], v[3], v[10], v[11]
            luma, chroma = 256 * W * H, 64 * W * H
            blob = frames[off:off + n]
            r.pics.append(Pic(v[0], v[1], W, H, tuple(v[4:8]), v[8], v[9], blob[:luma],
                              blob[luma:luma + chroma], blob[luma + chroma:], v[12], v[13], v[14]))
        elif f[0] == "E":
            r.refusals.append((int(f[1]), int(f[2])))
        elif f[0] == "V":
            r.violations.append((int(f[1]), f[2]))
        elif f[0] == "B":
            r.first = int(f[1])
        elif f[0] == "END":
            r.cycles, r.taken, r.quiet = int(f[1]), int(f[2]), f[3] == "quiet"
    TALLY["cycles"] += r.cycles
    TALLY["bytes"] += r.taken
    return r


# ── the comparison, VER-GOLD-001 / VER-ERR-001 ────────────────────────────

def compare(events: list, r: Run, *, writes: bool = True) -> list[str]:
    """Every difference between the decoder's run and the model's events, as
    readable lines; empty when they are equal. Counted into the tally.

    `writes`: also hold each announced frame's store to ARCH-DBF-001 — every
    word of the frame written exactly once since the store was last announced,
    none outside it. Only meaningful where no picture was dropped part-way: a
    refusal leaves the dropped picture's writes in a store the next picture
    takes, so a stream the model refuses is checked without it."""
    bad: list[str] = []
    want_ann = [e for e in events if isinstance(e, M.Announce)]
    want_err = [e.code for e in events if isinstance(e, M.Refusal)]
    TALLY["streams"] += 1

    def check(ok: bool, what: str):
        TALLY["results"] += 1
        if not ok:
            TALLY["mismatches"] += 1
            bad.append(what)

    check(r.quiet, f"the run did not go quiet in {r.cycles} cycles")
    check(not r.violations, f"the port broke its rules: {r.violations[:4]}")
    for k in range(max(len(want_ann), len(r.pics))):
        if k >= len(r.pics):
            check(False, f"announcement {k} of {len(want_ann)} missing")
            break
        g = r.pics[k]
        if k >= len(want_ann):
            check(False, f"announcement {k} (store {g.store}, {g.width}x{g.height}) the model does not make")
            break
        a = want_ann[k]
        TALLY["frames"] += 1
        got = (g.width, g.height, g.crop, g.poc, g.idr)
        poc = ((a.poc + (1 << 31)) % (1 << 32)) - (1 << 31)       # pic_poc: 32 bits, two's complement
        want = (a.width, a.height, tuple(a.crop), poc, int(a.idr))
        check(got == want, f"announcement {k}: {got}, the model's {want}")
        if (g.width, g.height) != (a.width, a.height):
            continue
        frame, model_frame = g.y + g.cb + g.cr, a.y + a.cb + a.cr
        TALLY["samples"] += len(model_frame)
        if frame != model_frame:
            i = next(i for i, (u, v) in enumerate(zip(frame, model_frame)) if u != v)
            check(False, f"frame {k} (store {g.store}) differs from the model's, first at sample {i} "
                         f"of luma {len(g.y)}, chroma 2 x {len(g.cb)}")
        else:
            TALLY["results"] += 1
        if writes:
            check(g.unwritten == 0 and g.rewritten == 0 and g.outside == 0,
                  f"frame {k} (store {g.store}): {g.unwritten} words never written, {g.rewritten} "
                  f"written more than once, {g.outside} writes outside the frame (ARCH-DBF-001)")
    got_err = [c for _, c in r.refusals]
    TALLY["refusals"] += len(want_err)
    check(got_err == want_err, f"refusals {got_err}, the model's {want_err}")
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
    # VER-MODEL-002: the golden model imports nothing of the implementation,
    # so a disagreement is a finding about the hardware.
    rows["oracle"] = "independent"
    rows["compared"] = TALLY["results"]
    rows["matched"] = TALLY["results"] - TALLY["mismatches"]
    rows["tests_passed"] = passed
    rows["tests_failed"] = failed
    out.write_text("".join(f"{k}\t{v}\n" for k, v in rows.items()))
    return out


def coverage_dumps(out: Path) -> list[Path]:
    """The `coverage` stage's stimulus: a small corpus stream and a refused
    one, back to back as one byte sequence, with stalls on every side, as a VCD
    of the top-level ports at two ticks a cycle."""
    import h264_corpus as C
    import h264_gen as G
    import sd_sim as SDS
    out.mkdir(parents=True, exist_ok=True)
    vcd = out / "h264_top.vcd"
    cfg, s = C.STREAMS["wrap-2x2"]
    clean = G.generate(cfg, s)[0]
    _, units = next(iter(SDS.streams(1, 1)))
    data = [b"".join(b"\0\0\0\1" + u for u in units), clean]
    r = run(data, VARIED[0], seed=3, vcd=vcd, half=1)
    if not r.quiet or not vcd.is_file():
        raise HarnessError("the coverage run did not finish")
    print(f"[coverage] 2 streams, {r.cycles} cycles traced")
    return [vcd]
