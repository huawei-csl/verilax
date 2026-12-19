#!/usr/bin/env python3
"""MIT's decoder (Bluesim or its Verilog) held to the golden model, frame for frame.

    designs/h264/hw/baseline/sim.py [--engine E] matrix [--seeds N]   # the partition table below
    designs/h264/hw/baseline/sim.py [--engine E] corpus [name ...]    # VER-STREAM-001's corpus streams
    designs/h264/hw/baseline/sim.py [--engine E] subset [name ...]    # the same, within the baseline's subset
    designs/h264/hw/baseline/sim.py [--engine E] one '<Config kwargs>' <seed>
    designs/h264/hw/baseline/sim.py --th <exe> matrix                  # another Verilog harness (mkTHMit)

`--engine bluesim` (the default) runs `build.sh bluesim`'s executable;
`--engine verilog` runs `build.sh verilator`'s, the Verilog the compiler
emitted for `mkTH` (the decoder `mkH264` and the harness around it) under
Verilator. Both are the same harness, read the same files and print the same
lines.

Each stream is generated (tests/h264_gen.py), decoded by the model
(tests/h264_model.py) and written as upstream's harness `mkTH` reads it
(`input.hex`, `input_size.hex`); `mkTH`'s `OUT <hex>` lines are the decoded
samples, every frame whole (Y, Cb, Cr, uncropped) in decoding order, which is
what the model's announcements hold. A stream matches when every sample does.

`matrix` runs small frames (3 x 2 macroblocks, 3 pictures, one slice, one
reference, no marking operations) with P macroblock types restricted one class
at a time, so a mismatch names the class that causes it. `subset` runs each
corpus stream generated again with the features the baseline does not decode
switched off (SUBSET below), the rest of its configuration and its seed kept. The harness prints
several trace lines a cycle; this reads them from a pipe and keeps none.

Needs that engine's executable (under the build root or H264_BASELINE_OUT)
and the bsc toolchain; it says first which engine and whether the build has
fixes/ (`H264_BASELINE_FIXES`). Stdlib only.
"""

from __future__ import annotations

import argparse
import ast
import dataclasses
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
TESTS = REPO / "designs" / "h264" / "tests"
sys.path.insert(0, str(TESTS))

import h264_gen as G      # noqa: E402
import h264_model as M    # noqa: E402

OUT = Path(os.environ.get("H264_BASELINE_OUT", REPO / "designs" / "h264" / "build" / "baseline"))
ENGINES = {"bluesim": OUT / "bluesim" / "th", "verilog": OUT / "verilator" / "th"}
TH = ENGINES["bluesim"]
TC = REPO / "hdl" / "scripts" / "bsc-toolchain.sh"
CYCLES = 50_000_000

SMALL = dict(W=3, H=2, frames=3, max_refs=1, p_idr=0, p_nonref=0, p_mmco=0, p_lt_idr=0,
             max_slices=1, p_islice=0, p_pcm=0, p_override=0, p_mods=0, poc_type=2, intra_in_p=0)
MATRIX = [
    ("P_L0_16x16", dict(mb_types=(0,))),
    ("P_L0_L0_16x8", dict(mb_types=(1,))),
    ("P_L0_L0_8x16", dict(mb_types=(2,))),
    ("P_8x8 / P_8x8ref0, sub 8x8", dict(mb_types=(3, 4), sub_types=(0,))),
    ("P_8x8 / P_8x8ref0, sub 8x4", dict(mb_types=(3, 4), sub_types=(1,))),
    ("P_8x8 / P_8x8ref0, sub 4x8", dict(mb_types=(3, 4), sub_types=(2,))),
    ("P_8x8 / P_8x8ref0, sub 4x4", dict(mb_types=(3, 4), sub_types=(3,))),
    ("all P types, I in P, P_Skip", dict(intra_in_p=0.15)),
]

# What the baseline does not decode, each found by switching it back on alone
# in the corpus with the rest of SUBSET kept (hw/baseline/README.md): with all
# of these off, every corpus stream equals the model. A second PPS is dropped
# and the first kept with one active reference index (num_ref_idx_l0_default_
# active_minus1 0; the override is off, so every slice has one); several
# reference frames in the DPB are fine. A picture one macroblock wide and more
# than one high is widened to two, its cropping dropped.
SUBSET = dict(p_pcm=0, max_slices=1, p_mmco=0, p_lt_idr=0, p_mods=0, p_override=0)


def subset(cfg: G.Config) -> G.Config:
    """`cfg` within the baseline's subset (SUBSET, one PPS with one active reference
    index, not one macroblock wide)."""
    kw = dict(SUBSET, pps=[{**cfg.pps[0], "nrl0": 0}])
    if cfg.W == 1 and cfg.H > 1:
        kw.update(W=2, crop=(0, 0, 0, 0))
    return dataclasses.replace(cfg, **kw)


def run(stream: bytes, want_bytes: int) -> tuple[bytes, list[str]]:
    """mkTH on `stream`: the samples it printed (at most `want_bytes` + 1) and its
    first ERROR lines."""
    if not TH.exists():
        what = "verilator" if TH == ENGINES["verilog"] else "bluesim"
        raise SystemExit(f"sim.py: no {TH} — run designs/h264/hw/baseline/build.sh {what}")
    # Bluesim stops itself at CYCLES. The Verilog has no such switch (mkTH's own
    # time-out is 600 M cycles), so for both the run is also ended here at the
    # first `CCLCycleCount` line (mkTH prints one every 32 cycles) past CYCLES:
    # a decoder that stalls is stopped at the same cycle under either engine.
    cmd = [str(TC), "run", str(TH), "-m", str(CYCLES)] if TH == ENGINES["bluesim"] else [str(TH)]
    with tempfile.TemporaryDirectory(prefix="h264-baseline-") as wd:
        Path(wd, "input.hex").write_text("".join(f"{b:02x}\n" for b in stream))
        Path(wd, "input_size.hex").write_text(f"{len(stream):08x}\n")
        p = subprocess.Popen(cmd, cwd=wd,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=1 << 20)
        out, errs = bytearray(), []
        assert p.stdout is not None
        for line in p.stdout:
            if line.startswith(b"OUT "):
                out.append(int(line[4:6], 16))
                if len(out) > want_bytes:
                    break
            elif line.startswith(b"ERROR") and len(errs) < 5:
                errs.append(line.decode(errors="replace").strip())
            elif line.startswith(b"CCLCycleCount ") and int(line[14:]) > CYCLES:
                break
        p.kill()
        p.wait()
    return bytes(out), errs


def check(cfg: G.Config, seed: int) -> tuple[bool, str]:
    stream, _ = G.generate(cfg, seed)
    return check_stream(stream)


def check_stream(stream: bytes) -> tuple[bool, str]:
    frames = [e for e in M.Model().decode(stream) if isinstance(e, M.Announce)]
    want = b"".join(f.y + f.cb + f.cr for f in frames)
    got, errs = run(stream, len(want))
    if got[:len(want)] == want and len(got) == len(want):
        return True, f"{len(frames)} frames equal"
    n = min(len(got), len(want))
    first = next((i for i in range(n) if got[i] != want[i]), n)
    size = len(want) // max(len(frames), 1)
    return False, (f"{len(got)} of {len(want)} samples; first difference in frame {first // size}, "
                   f"sample {first % size}" + (f"; {errs[0]}" if errs else ""))


def main(argv=None) -> int:
    global TH
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--engine", choices=sorted(ENGINES), default="bluesim")
    ap.add_argument("--th", type=Path, help="run this Verilog harness executable instead of the "
                    "engine's (it is run as --engine verilog's is): experiments/mit-baseline's mkTHMit")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("matrix")
    m.add_argument("--seeds", type=int, default=8)
    c = sub.add_parser("corpus")
    c.add_argument("names", nargs="*")
    c = sub.add_parser("subset")
    c.add_argument("names", nargs="*")
    o = sub.add_parser("one")
    o.add_argument("kwargs")
    o.add_argument("seed", type=int)
    a = ap.parse_args(argv)
    TH = ENGINES[a.engine]
    fx = OUT / "src" / ".fixes"
    if a.th:
        TH = ENGINES["verilog"] = a.th.resolve()
        fx = TH.parents[1] / "bsc" / "src" / ".fixes"
        a.engine = f"verilog ({a.th})"
    state = fx.read_text().strip() if fx.exists() else "?"
    print(f"engine: {a.engine}; " + {"1": "build: with fixes/", "0": "build: WITHOUT fixes/ (upstream as written)"}.get(
        state, "build: fixes/ state not recorded"), flush=True)

    if a.cmd == "matrix":
        bad = 0
        print(f"{'P macroblocks':32s} {'streams equal':>14s}")
        for name, extra in MATRIX:
            ok = sum(check(G.Config(**{**SMALL, **extra}), s)[0] for s in range(1, a.seeds + 1))
            bad += ok < a.seeds
            print(f"{name:32s} {ok:>7d} of {a.seeds}", flush=True)
        return 1 if bad else 0
    if a.cmd in ("corpus", "subset"):
        import h264_corpus as C
        names = a.names or list(C.STREAMS)
        bad = 0
        for n in names:
            cfg, seed = C.STREAMS[n]
            ok, why = check(subset(cfg) if a.cmd == "subset" else cfg, seed)
            bad += not ok
            print(f"{n:14s} {'equal' if ok else 'DIFFER'}  {why}", flush=True)
        return 1 if bad else 0
    call = ast.parse(f"f({a.kwargs})", mode="eval").body
    kw = {k.arg: ast.literal_eval(k.value) for k in call.keywords}     # literals only
    ok, why = check(G.Config(**{**SMALL, **kw}), a.seed)
    print("equal" if ok else "DIFFER", why)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
