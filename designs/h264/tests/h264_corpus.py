"""VER-STREAM-001's corpus: which streams, and what together they reach.

The corpus is generated, never committed: each stream is a Config and a seed
for h264_gen, so the same commit gives the same bytes. The rows below are
VER-STREAM-001's normative block, each turned into the set of items the golden
model counts while it decodes (h264_model's `cover`); a row with any item
counted zero times is a failure of the corpus, not a pass.

    python3 h264_corpus.py [--write DIR]
    python3 h264_corpus.py --sweep SEED N

The first prints the count per row (and writes the streams to DIR); the whole
corpus decodes in under a minute, most of it the one 1920 x 1088 stream. The
second draws N random configurations from SEED, small frames, and holds every
frame of each to `ffmpeg`'s: the search that found what the corpus avoids.

Stdlib only.
"""

from __future__ import annotations

import random
import sys
import tempfile
from collections import Counter
from pathlib import Path

import h264_gen as G
import h264_model as M
import h264_ndf as ndf

C = G.Config
_low = dict(qp=(0, 12), p_lowqp=0.6, p_ramp=0.5, scale=8.0)
_cqo = [dict(cqo=-12, cip=1, nrl0=3), dict(cqo=12, init_qp=-10), dict(cqo=0, dfc=0, nrl0=15)]

# name -> (Config, seed). Small frames, many pictures: the model is pure Python.
STREAMS: dict[str, tuple[G.Config, int]] = {
    "tiny-1x1": (C(W=1, H=1, frames=40, max_refs=4, max_slices=1, poc_type=0, p_mmco=0.5), 11),
    "strip-5x1": (C(W=5, H=1, frames=30, max_refs=3, max_slices=4, pps=_cqo, p_mmco=0.6), 12),
    "column-1x6": (C(W=1, H=6, frames=24, max_refs=2, max_slices=4, poc_type=0, log2_mpl=6,
                     crop=(0, 3, 2, 5)), 13),
    "slices-4x3": (C(W=4, H=3, frames=30, max_refs=4, max_slices=12, pps=_cqo, p_mmco=0.6), 14),
    "intra-6x4": (C(W=6, H=4, frames=16, intra_in_p=0.7, p_islice=0.4, max_slices=6, p_i16=0.6,
                    pps=[dict(cip=1), dict(cip=0, cqo=-12), dict(cip=1, cqo=12, dfc=0)]), 15),
    "lowqp-5x4": (C(W=5, H=4, frames=12, max_slices=3, pps=_cqo, **_low), 16),
    "dense-4x4": (C(W=4, H=4, frames=12, p_skip=0.05, p_coded=0.95, p_pcm=0.1,
                    poc_type=0, max_refs=4), 17),
    "motion-8x6": (C(W=8, H=6, frames=10, max_refs=4, p_skip=0.2, mvd=40, p_bigmvd=0.05,
                     max_slices=2, crop=(2, 1, 0, 3), pps=_cqo), 18),
    "refs-3x2": (C(W=3, H=2, frames=60, max_refs=4, p_mmco=0.8, p_idr=0.05, p_nonref=0.3,
                   log2_mfn=4, poc_type=0, p_mods=0.8, p_override=0.8), 19),
    "wrap-2x2": (C(W=2, H=2, frames=50, max_refs=1, p_mmco=0.3, log2_mfn=4, poc_type=2,
                   p_nonref=0.4, pps=[dict(nrl0=0), dict(nrl0=7)]), 20),
    "qcif-11x9": (C(W=11, H=9, frames=4, max_refs=2, max_slices=3, pps=_cqo), 21),
    "1080-120x68": (C(W=120, H=68, frames=2, level=40, max_refs=1, max_slices=4, p_skip=0.6,
                      p_coded=0.3, crop=(0, 0, 0, 4)), 22),
}


# --------------------------------------------------------------- the rows

def _ct():
    return [("ct", col, t1, tc) for col, t in ndf.coeff_token().items() for (t1, tc) in t.values()]


def _tz():
    return [("tz", n, tc, tz) for (n, tc), t in ndf.total_zeros().items() for tz in t.values()]


def _rb():
    rb = ndf.run_before()
    return [("rb", left, r) for left in range(1, 7) for r in rb[left].values()] + \
           [("rb", 7, r) for r in rb[14].values()]


def _miss(kind: str, needs: dict, letters: str):
    return [(kind + "miss", m, n) for m, need in needs.items() for n in letters if n not in need]


ROWS = [
    ("every mb_type and sub_mb_type of both slice types, and P_Skip",
     [("mb", "I", t) for t in range(26)] + [("mb", "P", t) for t in range(31)]
     + [("sub", t) for t in range(4)] + ["skip"]),
    ("every Intra_4x4, Intra_16x16 and chroma mode, with each neighbour missing in turn",
     [("i4", m) for m in range(9)] + [("i16", m) for m in range(4)] + [("ich", m) for m in range(4)]
     + _miss("i4", G.I4_NEEDS, "ABCD") + _miss("i16", G.I16_NEEDS, "ABD")
     + _miss("ich", G.ICH_NEEDS, "ABD")),
    ("every coeff_token, total_zeros and run_before code; level_prefix 0 .. 15 with every "
     "suffixLength", _ct() + _tz() + _rb() + [("lvl", p, s) for p in range(16) for s in range(7)]),
    ("every QPY 0 .. 51 and chroma_qp_index_offset -12 and 12",
     [("qp", q) for q in range(52)] + [("cqo", -12), ("cqo", 12)]),
    ("every quarter-sample position, luma and chroma, and vectors that reach outside the frame",
     [("qpel", x, y) for x in range(4) for y in range(4)]
     + [("epel", x, y) for x in range(8) for y in range(8)] + ["outside"]),
    ("every bS 0 .. 4 on luma and chroma, each disable_deblocking_filter_idc, offsets -6 and 6",
     [("bs", p, s) for p in ("luma", "chroma") for s in range(5)]
     + [("dbf_idc", i) for i in range(3)] + [(k, v) for k in ("aoff", "boff") for v in (-6, 6)]),
    ("picture order count types 0 and 2; every marking operation 1 .. 6; the sliding window; "
     "list modification codes 0, 1, 2; num_ref_idx_l0_active_minus1 up to 15",
     [("poc_type", 0), ("poc_type", 2)] + [("mmco", o) for o in range(1, 7)] + ["window"]
     + [("mod", i) for i in range(3)] + [("nref", n) for n in range(16)]),
    ("several slices a picture, the smallest frame (1 x 1) and the largest (1920 x 1088)",
     ["slices>1", ("size", 1, 1), ("size", 120, 68)]),
]


def decode(name: str):
    """(stream, generator meta, model events, model counts) of one corpus stream."""
    cfg, seed = STREAMS[name]
    s, meta = G.generate(cfg, seed)
    m = M.Model()
    events = m.decode(s)
    return s, meta, events, m.cover


def rows(cover: Counter):
    """[(row, reached, of, fewest, missing items)]."""
    out = []
    for text, items in ROWS:
        counts = [cover[i] for i in items]
        miss = [i for i, n in zip(items, counts) if n == 0]
        out.append((text, len(items) - len(miss), len(items), min(counts), miss))
    return out


def random_config(r: random.Random) -> G.Config:
    W, H = r.randint(1, 8), r.randint(1, 6)
    pps = [dict(init_qp=r.randint(-26, 25), cqo=r.choice((-12, 12, 0, r.randint(-12, 12))),
                dfc=r.randrange(2), cip=r.randrange(2), nrl0=r.randrange(16))
           for _ in range(r.randint(1, 3))]
    crop = ((r.randint(0, W * 8 - 1) // 4, r.randint(0, 2), r.randint(0, H * 8 - 1) // 4, 0)
            if r.random() < 0.3 else (0, 0, 0, 0))
    return G.Config(W=W, H=H, frames=r.randint(3, 20), poc_type=r.choice((0, 2)),
                    log2_mfn=r.choice((4, 5, 8)), log2_mpl=r.choice((4, 6)),
                    max_refs=r.randint(1, 4), crop=crop, pps=pps, max_slices=r.randint(1, 6),
                    p_mmco=r.choice((0.3, 0.7)))


def sweep(seed: int, n: int) -> int:
    """Random configurations, each stream's frames against ffmpeg's; the failures."""
    import h264_oracle as O
    from test_xdec import cropped
    r = random.Random(seed)
    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        for k in range(n):
            cfg = random_config(r)
            s, _ = G.generate(cfg, k)
            events = M.golden(s)
            refused = [e for e in events if isinstance(e, M.Refusal)]
            frames = [e for e in events if isinstance(e, M.Announce)]
            path = Path(tmp) / f"{k}.264"
            path.write_bytes(s)
            w = 16 * cfg.W - 2 * (cfg.crop[0] + cfg.crop[1])
            h = 16 * cfg.H - 2 * (cfg.crop[2] + cfg.crop[3])
            gold = O.decode(str(path), w, h)
            diff = [i for i, (f, g) in enumerate(zip(frames, gold)) if cropped(f) != (g.y, g.cb, g.cr)]
            if refused or diff or len(frames) != len(gold):
                bad += 1
                print(f"seed {seed} #{k}: {cfg}\n  refused {refused[:1]}, frames {len(frames)} vs "
                      f"{len(gold)}, differing {diff[:8]}")
    print(f"sweep {seed}: {n} streams, {bad} differ")
    return bad


def main(argv: list[str]) -> int:
    if "--sweep" in argv:
        i = argv.index("--sweep")
        return 1 if sweep(int(argv[i + 1]), int(argv[i + 2])) else 0
    out_dir = Path(argv[argv.index("--write") + 1]) if "--write" in argv else None
    total = Counter()
    for name in STREAMS:
        s, meta, events, cover = decode(name)
        refused = [e for e in events if isinstance(e, M.Refusal)]
        frames = sum(isinstance(e, M.Announce) for e in events)
        print(f"{name:14s} {len(s):8d} bytes {frames:4d} frames"
              + (f"  REFUSED: {refused[0].why}" if refused else ""))
        if out_dir:
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / f"{name}.264").write_bytes(s)
        total += cover
    bad = 0
    for text, got, of, fewest, miss in rows(total):
        bad += bool(miss)
        print(f"\n{'ok  ' if not miss else 'GAP '} {got:4d}/{of:<4d} fewest {fewest:6d}  {text}")
        if miss:
            print("      missing:", ", ".join(map(str, miss[:24])) + (" ..." if len(miss) > 24 else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
