#!/usr/bin/env python3
"""ultraembedded's `jpeg_core` against a software decoder: the gate before any
layout of it is measured, and the activity run its power is annotated with.

    cj_driver.py --out <dir> [--dht 1|0]              # the RTL, every gate stream
    cj_driver.py --out <dir> --netlist <6_final.v>    # a routed netlist, with ASAP7 cell models
    cj_driver.py --netlist <v> --out <dir> --vcd <vcd> --period-ticks <n> --timescale <ts>
                                                      # hdl/scripts/power.sh --driver

**What is simulated is the core itself**: `src_v/*.v` read in place from the
submodule `core_jpeg/` (bb03cce), top `jpeg_core`, its `SUPPORT_WRITABLE_DHT`
set by `--dht` (1, Huffman tables loaded from the stream as jpegdec loads them,
is the default; 0 is the core's own default, the standard example tables built
in and DHT ignored). With `--netlist` it is a netlist ORFS made of that RTL,
the parameter already bound.

**The streams are libjpeg's, not jpegdec's own.** jpegdec's tests code their
pictures with flat Huffman tables of their own and one table pair for every
component (jpeg_streams.py). The core cannot read those as they are: it looks
up Cb and Cr in table 1 whatever the scan header selects (jpeg_mcu_proc.v,
`lookup_table_r`), and with the tables repeated into slot 1 it still left one
4:2:0 frame in three without its end (no `idle_o`, measured at bb03cce), while
every libjpeg-coded file tried ended. So both decoders here read the same
bytes: VER-XDEC-001's three pictures (ramp, noise, edges; 41 x 27) coded by
Pillow's libjpeg with the standard tables, in the two formats both take —
4:4:4 and 4:2:0 — at quality 10, 75 and 100. The core has no 4:2:2, which
jpegdec decodes, and its greyscale path never ends a frame here (its output
runs on past the picture, on Pillow's own greyscale files too), so neither is
in the gate. Each stream is its own AXI-Stream packet (`last` on its final
word) with TAIL after it, and each waits for the core's `idle_o`, the end of
the frame before it (sim/cj_sim.cpp says why).

**The judgement is jpegdec's golden model's, within a tolerance.** The core
outputs RGB after its own inverse DCT, colour conversion and (4:2:0) chroma
replication; none of those is jpegdec's (libjpeg's slow integer IDCT, planes
of samples out, D-0004/D-0006), so no bit-exact oracle exists. Each frame is
compared with `reference`: the model's planes, chroma replicated as the core
does, converted to RGB by T.871 — within GATE_MAX levels on every sample and
GATE_MEAN on the frame's mean. (Against Pillow's own RGB the 4:4:4 frames agree
as closely; its 4:2:0 interpolates chroma, which on the noise picture puts the
mean at 14 levels, so Pillow is not the 4:2:0 reference.)
Every pixel of the picture must come exactly once; missing, repeated or
wrong pixels fail the run, and no power figure is printed for a netlist that
fails. Pixels outside the picture are counted and not judged.

As power.sh's driver it decodes the power workload — the three pictures in
4:2:0 at quality 75, as jpegdec's own designs/jpegdec/tests/power_driver.py,
in libjpeg's coding — and prints `scope=... cycles=...` last.
"""
from __future__ import annotations

import argparse
import io
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
TESTS = REPO / "designs" / "jpegdec" / "tests"
CORE = HERE / "core_jpeg"
sys.path.insert(0, str(REPO / "hdl" / "scripts"))
sys.path.insert(0, str(TESTS))
import rtlsim  # noqa: E402
import jpegdec_cases as cases  # noqa: E402
import jpegdec_model as gm  # noqa: E402

TOP = "jpeg_core"
SIM_SRC = HERE / "sim" / "cj_sim.cpp"
DFFASR_V = HERE / "sim" / "asap7_dffasr.v"
# The core finishes a picture only when its packet carries bytes after EOI:
# without them it holds the last MCU (one 4:4:4 block, four 4:2:0 ones,
# measured at bb03cce) and never raises idle_o, and the next frame does not
# flush it, because SOI restarts the bit buffer. One zero word is enough; the
# input FSM, back in its idle state after EOI, drops it.
TAIL = bytes(4)
# Measured at the RTL (bb03cce, both SUPPORT_WRITABLE_DHT settings): every gate
# frame within 11 levels of the reference on its worst sample and 1.71 on its
# mean — the core's own inverse DCT against libjpeg's. A wrong or misplaced
# block is tens of levels off; these bounds are the measurement plus a level.
GATE_MAX = 12           # levels, any sample
GATE_MEAN = 2.0         # mean |difference| per sample, per frame


def rtl_sources() -> list[Path]:
    files = sorted((CORE / "src_v").glob("*.v"))
    if not files:
        raise SystemExit(f"cj_driver: no Verilog under {CORE / 'src_v'} — "
                         "git submodule update --init designs/jpegdec/experiments/core-jpeg/core_jpeg")
    return files


def cell_models(derive: Path, vt: str) -> list[Path]:
    script = ('REPO_DIR="$1"; . "$1/hdl/scripts/toolchains.sh" >/dev/null 2>&1; '
              '. "$1/hdl/scripts/asap7-cells.sh"; '
              'asap7_cell_models "$1" "$2" "$3" || exit 1; printf "%s\\n" "${ASAP7_CELL_V[@]}"')
    out = subprocess.run(["bash", "-c", script, "cells", str(REPO), str(derive), vt],
                         text=True, capture_output=True)
    if out.returncode != 0:
        raise SystemExit(f"cj_driver: no ASAP7 cell models: {out.stderr.strip()}")
    return [Path(p) for p in out.stdout.split()]


def model(out: Path, netlist: Path | None, timescale: str | None, dht: int = 1) -> rtlsim.Model:
    if netlist is None:
        sources = (*rtl_sources(), SIM_SRC)
        args = (f"-GSUPPORT_WRITABLE_DHT={dht}", "--no-timing", "-Wno-STMTDLY")
    else:
        # the one cell asap7-cells.sh has no model for (sim/asap7_dffasr.v says why)
        sources = (netlist.resolve(), *cell_models(out / "cells", "RVT"), DFFASR_V, SIM_SRC)
        args = ("--trace-underscore", "--x-assign", "0", "--x-initial", "0",
                "-Wno-MULTIDRIVEN", "-Wno-PINMISSING")
    if timescale:
        args = (*args, "--timescale", f"{timescale}/{timescale}")
    # A routed core is ~180 000 cells, ~430 C++ files: compiled one at a time
    # they took over 40 minutes (2026-12-10); in parallel, a fraction of that.
    jobs = min(8, os.cpu_count() or 1) if netlist is not None else 0
    return rtlsim.Model(top=TOP, sources=sources, out=out, exe="cj_sim", jobs=jobs,
                        args=("-Wno-WIDTH", "-Wno-UNOPTFLAT", "-Wno-CASEINCOMPLETE",
                              "-Wno-fatal", *args))


def pictures(formats=("444", "420"), qualities=(10, 75, 100)) -> list[tuple[str, bytes]]:
    """VER-XDEC-001's three pictures (jpegdec_cases.py: ramp, noise, edges;
    41 x 27), coded by Pillow's libjpeg with its standard Huffman tables —
    the one coding both decoders read (see the module docstring)."""
    from PIL import Image
    (w, h), pics = cases._pictures()
    out = []
    for name, rgb in pics.items():
        im = Image.new("RGB", (w, h))
        im.putdata(rgb)
        for fmt in formats:
            for q in qualities:
                b = io.BytesIO()
                im.save(b, "JPEG", quality=q, subsampling={"444": 0, "420": 2}[fmt])
                out.append((f"{name}-{fmt}-q{q}", b.getvalue()))
    return out


def gate_streams() -> list[tuple[str, bytes]]:
    return pictures()


def power_streams() -> list[tuple[str, bytes]]:
    # jpegdec's power workload (designs/jpegdec/tests/power_driver.py): the three
    # pictures, 4:2:0, quality 75 — here in libjpeg's coding
    return pictures(("420",), (75,))


def run(exe: Path, streams, vcd: Path | None, half_ticks: int):
    text = "".join(f"S {(s + TAIL).hex()}\n" for _, s in streams)
    env = dict(os.environ)
    if vcd:
        env["RTLSIM_VCD"] = str(vcd)
        if half_ticks:
            env["RTLSIM_HALF_TICKS"] = str(half_ticks)
    proc = subprocess.run([str(exe)], input=text, text=True, env=env, capture_output=True)
    if proc.returncode != 0:
        raise SystemExit(f"cj_driver: the harness exited {proc.returncode}: {proc.stderr[-2000:]}")
    lines = proc.stdout.splitlines()
    if not lines or not lines[-1].startswith("C "):
        raise SystemExit("cj_driver: the harness printed no cycle count")
    cut = [l for l in lines if l.startswith("T ")]
    if cut:
        raise SystemExit(f"cj_driver: {len(cut)} frame(s) never signalled their end (idle_o)")
    ends = [int(l.split()[1]) for l in lines if l.startswith("I ")]
    if len(ends) != len(streams):
        raise SystemExit(f"cj_driver: {len(ends)} frame ends (idle_o) for {len(streams)} streams")
    pix = [tuple(map(int, l.split())) for l in lines[:-1] if l[0].isdigit()]
    return pix, int(lines[-1].split()[1])


def reference(stream: bytes):
    """jpegdec's own golden model's samples, as RGB the way the core makes it.

    designs/jpegdec/tests/jpegdec_model.py decodes the stream to planes
    (libjpeg's slow integer IDCT, D-0004 — the tree's oracle); each chroma
    sample is replicated over the luma samples it covers (the core's 4:2:0
    upsampling, jpeg_output.v), and T.871's YCbCr -> RGB, in real arithmetic,
    rounded and clamped, gives the picture. What is left between the core and
    this reference is the core's own inverse DCT and its fixed-point colour
    conversion."""
    f = gm.decode(stream)
    y, cb, cr = f.planes
    w, h = f.width, f.height
    out = bytearray()
    for r in range(h):
        for c in range(w):
            Y = y.rows[r][c]
            B = cb.rows[r * cb.v // y.v][c * cb.h // y.h] - 128
            R = cr.rows[r * cr.v // y.v][c * cr.h // y.h] - 128
            for v in (Y + 1.402 * R, Y - 0.344136 * B - 0.714136 * R, Y + 1.772 * B):
                out.append(min(255, max(0, round(v))))
    return (w, h), bytes(out)


def frames(pix):
    """The trace split into frames: every frame's first pixel is (0, 0), the
    first pixel of its first block, and (0, 0) occurs once per frame."""
    out = []
    for p in pix:
        if p[1] == 0 and p[2] == 0:
            out.append([])
        if not out:
            raise SystemExit("cj_driver: the trace does not start at pixel (0, 0)")
        out[-1].append(p)
    return out


def check(streams, pix) -> tuple[list[str], list[str]]:
    """Each frame against Pillow's decode of the same stream. Every pixel of the
    picture must come exactly once; pixels outside it (MCU padding, and the
    extra MCU row the core emits on some 4:2:0 frames whose height is not a
    multiple of 16) are counted, not judged. Returns (failures, notes)."""
    bad, notes = [], []
    got = frames(pix)
    if len(got) != len(streams):
        return [f"{len(got)} frames out for {len(streams)} streams in"], notes
    outside = 0
    for (name, s), frame in zip(streams, got):
        (w, h), ref = reference(s)
        seen = {}
        for _, x, y, r, g, b in frame:
            if x >= w or y >= h:
                outside += 1
                continue
            if (x, y) in seen:
                bad.append(f"{name}: pixel ({x},{y}) twice")
                break
            seen[(x, y)] = (r, g, b)
        if len(seen) != w * h:
            bad.append(f"{name}: {len(seen)} of {w * h} pixels")
            continue
        diffs = [abs(seen[(x, y)][c] - ref[3 * (y * w + x) + c])
                 for y in range(h) for x in range(w) for c in range(3)]
        worst, mean = max(diffs), sum(diffs) / len(diffs)
        notes.append(f"{name}: {len(frame)} pixels out, max |d| {worst}, mean |d| {mean:.3f}")
        if worst > GATE_MAX or mean > GATE_MEAN:
            bad.append(f"{name}: max |d| {worst}, mean {mean:.3f} — bounds {GATE_MAX}, {GATE_MEAN}")
    notes.append(f"{outside} pixels outside the pictures, not judged")
    return bad, notes


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--netlist", type=Path)
    ap.add_argument("--vcd", type=Path)
    ap.add_argument("--period-ticks", type=int, default=0)
    ap.add_argument("--timescale")
    ap.add_argument("--workload", default="pictures", choices=("pictures",))
    ap.add_argument("--dht", type=int, default=1, choices=(0, 1),
                    help="SUPPORT_WRITABLE_DHT for the RTL (a netlist has it bound)")
    a = ap.parse_args(argv)
    if a.vcd and (a.period_ticks <= 0 or a.period_ticks % 2):
        raise SystemExit(f"cj_driver: --period-ticks {a.period_ticks} is not an even tick count")

    a.out.mkdir(parents=True, exist_ok=True)
    try:
        exe = rtlsim.build(model(a.out, a.netlist, a.timescale if a.vcd else None, a.dht))
    except rtlsim.RtlsimError as e:
        raise SystemExit(f"cj_driver: {e}") from None
    streams = power_streams() if a.vcd else gate_streams()
    pix, cycles = run(exe, streams, a.vcd, a.period_ticks // 2)
    bad, notes = check(streams, pix)
    for n in notes:
        print(f"cj_driver: {n}")
    if bad:
        for b in bad[:10]:
            print(f"cj_driver: {b}", file=sys.stderr)
        raise SystemExit("cj_driver: the core's pictures are not the software decoder's; "
                         "no figure for a block that decodes something else")
    nbytes = sum(len(s) for _, s in streams)
    what = "netlist" if a.netlist else "rtl"
    # scope= first: power.sh reads it as the line's leading field.
    print(f"scope=TOP/{TOP} workload={a.workload} frames={len(streams)} bytes={nbytes} "
          f"cycles={cycles} pixels={len(pix)} of={what}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
