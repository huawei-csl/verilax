"""The residual unit (hw-spire/resid.py, ARCH-RESID-001) held to the golden model.

Run under Spire's interpreter (test_resid_spire.py does). The bench plays
h264_sd: the model decodes each unit, traced as sd_sim.py traces it, and the
tokens h264_sd sends for that slice (sd_sim.expected) go into `Resid`, with
random gaps, while the residual comes out against a random `r_ready`. The
unit is held to the model:

- for every macroblock whose residual the model computes (`_residual`), its 24
  blocks out in order, every row of every block equal to the model's residual
  (DEC-DQ-001, DEC-IT-001; a block the model leaves out is all zero);
- nothing out for P_Skip; an I_PCM macroblock's samples, four a beat in the
  order they are read (intra.py's PCM), each with its block and row;
- a slice the model refuses: the macroblocks whose residual it finished as
  above, then at most part of the one it was reading; the bench pulses
  `restart` once the tokens are in, as parse would.

A macroblock whose values leave the 16 bits DEC-IT-001 bounds inside the
boundary (a level, a dequantised value, a DC transform's f, a pass's result)
is outside the boundary: it is counted and not compared.

The streams are sd_sim's random streams (at most 4 x 3 macroblocks, half of
their slices given one fault, among them CAVLC faults inside the residual),
and the corpus streams named on the command line, whole.

    resid_sim.py <seed> <random streams> [<corpus stream name> ...]   exit 1 on a mismatch
"""

from __future__ import annotations

import random
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hw-spire"))
sys.path.insert(0, str(HERE.parents[2] / "hdl" / "scripts"))      # spire_hier

import h264_corpus as C                      # noqa: E402
import h264_gen as G                         # noqa: E402
import h264_model as M                       # noqa: E402
import resid as RS                           # noqa: E402
from intra import PCM                        # noqa: E402
import sd as SD                              # noqa: E402
import sd_sim as SDS                         # noqa: E402
from ps import PPS_WORD                      # noqa: E402
from spire import Reset                      # noqa: E402
from spire.simulator import Simulator        # noqa: E402

LIM = 1 << 15


# ------------------------------------------------------------------ what the model computes

class Seen:
    def __init__(self):
        self.sl = None
        self.W = 1
        self.res: list = []            # (address, residual, kind, outside)
        self.outside = False


SEEN = Seen()


def _check(*vals):
    if any(not -LIM <= v < LIM for v in vals):
        SEEN.outside = True


class capture:
    """The model's _slice_data and _residual wrapped to fill SEEN, and its
    transforms wrapped to note a value outside 16 bits."""

    NAMES = ("itrans", "luma_dc", "chroma_dc")

    def __enter__(self):
        self.meth = {k: getattr(M.Model, k) for k in ("_slice_data", "_residual", "_mb")}
        self.fn = {k: getattr(M, k) for k in self.NAMES}
        meth, fn = self.meth, self.fn

        def slice_data(model, b, pic, sl):
            SEEN.sl, SEEN.W = sl, pic.W
            return meth["_slice_data"](model, b, pic, sl)

        def residual(model, b, pic, sl, m, mbx, mby, cbp_l, cbp_c):
            SEEN.outside = False
            res = meth["_residual"](model, b, pic, sl, m, mbx, mby, cbp_l, cbp_c)
            SEEN.res.append((mby * pic.W + mbx, res, m.kind, SEEN.outside, (cbp_l, cbp_c), m.qp,
                             M.QPC[M.clip3(0, 51, m.qp + sl.cqo)]))
            return res

        def mb(model, b, pic, sl, a):
            meth["_mb"](model, b, pic, sl, a)
            if pic.mbs[a].kind == "PCM":
                SEEN.res.append((a, pcm_rows(pic, a), "PCM", False, None, None, None))

        def itrans(d):
            _check(*(v for r in d for v in r))
            g = [list(M._pass(*r)) for r in d]
            _check(*(v for r in g for v in r))
            out = fn["itrans"](d)
            for c in range(4):
                _check(*M._pass(g[0][c], g[1][c], g[2][c], g[3][c]))
            return out

        def luma_dc(lst, qp):
            _check(*lst)
            c = [[0] * 4 for _ in range(4)]
            for k, v in enumerate(lst):
                c[M.ZIGZAG[k] // 4][M.ZIGZAG[k] % 4] = v
            t = [[sum(M.H4[i][m] * c[m][j] for m in range(4)) for j in range(4)] for i in range(4)]
            _check(*(sum(t[i][m] * M.H4[m][j] for m in range(4)) for i in range(4) for j in range(4)))
            return fn["luma_dc"](lst, qp)

        def chroma_dc(lst, qpc):
            _check(*lst)
            c0, c1, c2, c3 = lst
            _check(c0 + c1 + c2 + c3, c0 - c1 + c2 - c3, c0 + c1 - c2 - c3, c0 - c1 - c2 + c3)
            return fn["chroma_dc"](lst, qpc)

        M.Model._slice_data, M.Model._residual, M.Model._mb = slice_data, residual, mb
        M.itrans, M.luma_dc, M.chroma_dc = itrans, luma_dc, chroma_dc
        return self

    def __exit__(self, *exc):
        for k, v in self.meth.items():
            setattr(M.Model, k, v)
        for k, v in self.fn.items():
            setattr(M, k, v)


def _row(vals) -> int:
    return sum((v & 0x7FF) << 11 * x for x, v in enumerate(vals))


def pcm_rows(pic, a: int) -> list:
    """The 96 rows an I_PCM macroblock's samples go out as, in the order they
    are read (intra.py's PCM): (a, blk, row, samples)."""
    mbx, mby = a % pic.W, a // pic.W
    out = []
    for y in range(16):
        for j in range(4):
            r = (16 * mby + y) * 16 * pic.W + 16 * mbx + 4 * j
            out.append(pic.y[r:r + 4])
    for plane in (pic.cb, pic.cr):
        for y in range(8):
            for j in range(2):
                r = (8 * mby + y) * 8 * pic.W + 8 * mbx + 4 * j
                out.append(plane[r:r + 4])
    return [(a, blk, row, _row(s)) for (blk, row), s in zip(PCM, out)]


def rows_of(a: int, res) -> list:
    """The 96 rows the unit owes for one macroblock: (a, blk, row, samples)."""
    blocks = list(res["luma"]) + list(res["chroma"][0]) + list(res["chroma"][1])
    out = []
    for k, blk in enumerate(blocks):
        for r in range(4):
            out.append((a, k, r, _row(blk[r] if blk else [0] * 4)))
    return out


# ------------------------------------------------------------------ the rig

def _word(word, **f) -> int:
    v, hi = 0, sum(w for _, w in word)
    for n, w in word:
        hi -= w
        v |= (f.get(n, 0) & ((1 << w) - 1)) << hi
    return v


class Rig:
    def __init__(self, sim, rnd: random.Random):
        self.sim, self.rnd = sim, rnd
        sim.reset(True); sim.step(); sim.reset(False)
        for k in ("t_valid", "restart", "r_ready", "h_p", "h_pps"):
            sim.set(k, 0)
        self.cycles = 0

    def step(self):
        self.sim.step()
        self.cycles += 1

    def restart(self):
        self.sim.set("restart", 1)
        self.step()
        self.sim.set("restart", 0)

    def slice(self, toks: list, refused: bool, tag: str):
        """Feed one slice's tokens; (rows out, errors)."""
        sim, rnd = self.sim, self.rnd
        got, errors = [], []
        i, quiet = 0, 0
        budget = 3000 + 40 * len(toks)
        stall = rnd.choice((0.0, 0.25, 0.6))
        while budget and (i < len(toks) or quiet < 4):
            budget -= 1
            sim.set("r_ready", int(rnd.random() >= stall))
            sim.set("t_valid", 0)
            took = False
            if i < len(toks) and rnd.random() < 0.85:
                k, ta, tb = toks[i]
                sim.set("t_valid", 1)
                sim.set("t_kind", k); sim.set("t_a", ta); sim.set("t_b", tb)
                took = bool(sim.get("t_ready"))
            if sim.get("r_valid") and sim.get("r_ready"):
                got.append((sim.get("r_a"), sim.get("r_blk"), sim.get("r_row"), sim.get("r_s")))
            st = sim.peek("resid_state")
            quiet = quiet + 1 if (i >= len(toks) and st in (RS.IDLE, RS.COL) and not sim.get("r_valid")) else 0
            self.step()
            if took:
                i += 1
        if not budget:
            errors.append(f"{tag}: did not finish ({i} of {len(toks)} tokens)")
        if refused:
            self.restart()
        return got, errors


def _show(r):
    a, k, row, s = r
    return f"mb {a} blk {k} row {row} " + str([((s >> 11 * x) & 0x7FF) - (((s >> 11 * x) & 0x400) << 1)
                                                for x in range(4)])


def run_units(rig: Rig, name: str, units: list, cover: Counter) -> list[str]:
    errors = _run_units(rig, name, units, cover)
    print(f"{name}: {len(units)} units, {rig.cycles} cycles so far, {len(errors)} errors", file=sys.stderr,
          flush=True)
    return errors


def _run_units(rig: Rig, name: str, units: list, cover: Counter) -> list[str]:
    model = M.Model()
    M._cv = model.cover
    rig.restart()
    errors: list[str] = []
    for k, u in enumerate(units):
        tag = f"{name} unit {k}"
        SDS.TR.recs, SDS.TR.spans = [], {}
        SEEN.__init__()
        code = None
        with SDS.tracing(), capture():
            try:
                model._nal(u)
            except M.Refused as r:
                code = r.code
                model._refuse(r)
        toks, _ = SDS.expected(SDS.TR.recs, Counter())
        if not toks or SEEN.sl is None:
            continue
        sl = SEEN.sl
        sim = rig.sim
        sim.set("h_p", int(sl.p))
        sim.set("h_pps", _word(PPS_WORD, cqo=sl.cqo))
        cover["cqo", "0" if sl.cqo == 0 else "-" if sl.cqo < 0 else "+"] += 1
        got, errs = rig.slice(toks, code is not None, tag)
        errors += errs
        # macroblock by macroblock, 96 rows each
        for j, (a, res, kind, outside, cbp, qp, qpc) in enumerate(SEEN.res):
            want = res if kind == "PCM" else rows_of(a, res)
            have = got[96 * j:96 * j + 96]
            if outside:
                cover["outside the boundary"] += 1
                continue
            if have != want:
                n = next((x for x, (g, w) in enumerate(zip(have, want)) if g != w), len(have))
                errors.append(f"{tag}: mb {a} ({kind}) row {n} of 96 (got {len(have)}): "
                              f"{_show(have[n]) if n < len(have) else None}, want {_show(want[n])}")
                break
            cover["mb", kind] += 1
            if kind == "PCM":
                continue
            cover["QPY / 6", qp // 6] += 1
            cover["QPC / 6", qpc // 6] += 1
            cover["mb", kind, "cbp luma", "none" if cbp[0] == 0 else "all" if cbp[0] == 15 else "some"] += 1
            cover["mb", kind, "cbp chroma", cbp[1]] += 1
            for blk in list(res["luma"]) + list(res["chroma"][0]) + list(res["chroma"][1]):
                cover["block", "zero" if not blk or not any(any(r) for r in blk) else "nonzero"] += 1
                if blk and any(abs(v) >= 256 for r in blk for v in r):
                    cover["block", "|sample| >= 256"] += 1
        extra = got[96 * len(SEEN.res):]
        if extra and code is None:
            errors.append(f"{tag}: {len(extra)} rows past the model's, first {_show(extra[0])}")
        if extra and code is not None:
            if len(extra) >= 96:
                errors.append(f"{tag}: refused, yet a whole macroblock more came out: {_show(extra[0])}")
            cover["refused", "part of a macroblock out"] += 1
        if code is None:
            cover["slice", "read"] += 1
        else:
            cover["slice", "refused"] += 1
        if len(errors) > 5:
            break
    return errors


def main(argv):
    seed, n = int(argv[1]), int(argv[2])
    rnd = random.Random(seed)
    rig = Rig(Simulator(RS.Resid(), with_reset=Reset.sync()), rnd)
    cover: Counter = Counter()
    errors: list[str] = []
    for name, units in SDS.streams(seed, n):
        errors += run_units(rig, name, units, cover)
        if len(errors) > 5:
            break
    for name in argv[3:]:
        cfg, s = C.STREAMS[name]
        stream, _ = G.generate(cfg, s)
        errors += run_units(rig, name, M.nal_units(stream), cover)
        if len(errors) > 5:
            break
    print("what the slices reached:")
    for key, count in sorted(cover.items(), key=str):
        print(f"  {key} {count}")
    want = {("mb", k) for k in ("I4", "I16", "P", "PCM")}
    want |= {("mb", k, "cbp chroma", c) for k in ("I4", "I16", "P") for c in range(3)}
    want |= {("mb", k, "cbp luma", w) for k in ("I4", "P") for w in ("none", "some", "all")}
    want |= {("mb", "I16", "cbp luma", w) for w in ("none", "all")}
    want |= {("block", "zero"), ("block", "nonzero"), ("slice", "read"), ("slice", "refused")}
    want |= {("cqo", s) for s in "0-+"}
    want |= {("QPY / 6", k) for k in range(9)} | {("QPC / 6", k) for k in range(7)}
    missed = sorted(want - set(cover), key=str)
    print(f"{n} random streams{', corpus ' + ' '.join(argv[3:]) if argv[3:] else ''}, {rig.cycles} cycles: "
          f"{len(errors)} errors, {len(missed)} outcomes not reached", *errors[:6], *missed, sep="\n  ")
    return 1 if errors or missed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
