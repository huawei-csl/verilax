"""The intra-prediction and reconstruction units (hw-spire/intra.py, recon.py;
ARCH-INTRA-001, ARCH-RECON-001) held to the golden model.

Run under Spire's interpreter (test_intra_spire.py does). `Pair` wires the two
as the top will: intra's beats into recon, recon's rows back into intra. The
bench plays the units around them from what the model does with each
macroblock it decodes:

- ctx: for an Intra_4x4 macroblock its 16 modes, then for every macroblock
  its MBINFO token (intra.py): kind, address and column, the Intra_16x16 and
  chroma modes, which neighbours' samples are available (DEC-IAVAIL-001);
- resid: the macroblock's 96 residual rows (resid_sim.rows_of; none for
  P_Skip), an I_PCM macroblock's samples as rows in the order they are read;
- inter: a P or P_Skip macroblock's prediction, 96 rows, as the model formed
  it before adding the residual;

each with random gaps, the rows out taken against a random `d_ready`. The
units are held to the model: every row out equal to the model's macroblock
before deblocking (DEC-RECON-001), every macroblock in order, 96 rows each. A
slice the model refuses: the macroblocks it finished as above; for the one it
refused, its tokens and at most 95 rows of random samples, then `restart`, and
fewer than 96 rows of it out.

The streams are sd_sim's random streams (at most 4 x 3 macroblocks, half of
their slices given one fault), and the corpus streams named on the command
line, whole.

    intra_sim.py <seed> <random streams> [<corpus stream name> ...]   exit 1 on a mismatch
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
import intra as IN                           # noqa: E402
import sd_sim as SDS                         # noqa: E402
from recon import Recon                      # noqa: E402
from resid_sim import rows_of                # noqa: E402
from spire import Bool, Component, IORecord, Input, Output, Reset, UInt  # noqa: E402
from spire.simulator import Simulator        # noqa: E402
from spire_hier import block                 # noqa: E402

KIND = {"I4": IN.K_I4, "I16": IN.K_I16, "PCM": IN.K_PCM, "P": IN.K_P, "SKIP": IN.K_SKIP}


class Pair(Component):
    """intra and recon, wired as the top wires them."""

    def __init__(self):
        self.io = IORecord(
            t_valid=Input(Bool()), t_ready=Output(Bool()), t_a=Input(UInt(5)), t_b=Input(UInt(32)),
            restart=Input(Bool()),
            r_valid=Input(Bool()), r_ready=Output(Bool()), r_s=Input(UInt(44)),
            p_valid=Input(Bool()), p_ready=Output(Bool()), p_s=Input(UInt(32)),
            d_valid=Output(Bool()), d_ready=Input(Bool()), d_a=Output(UInt(13)), d_blk=Output(UInt(5)),
            d_row=Output(UInt(2)), d_s=Output(UInt(32)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        it = block(IN.Intra, "h264_intra")
        rc = block(Recon, "h264_recon")
        it.io.t_valid <<= io.t_valid
        it.io.t_a <<= io.t_a
        it.io.t_b <<= io.t_b
        it.io.restart <<= io.restart
        io.t_ready <<= it.io.t_ready
        rc.io.i_valid <<= it.io.o_valid
        it.io.o_ready <<= rc.io.i_ready
        rc.io.i_a <<= it.io.o_a
        rc.io.i_blk <<= it.io.o_blk
        rc.io.i_row <<= it.io.o_row
        rc.io.i_pred <<= it.io.o_pred
        rc.io.i_inter <<= it.io.o_inter
        rc.io.i_res <<= it.io.o_res
        it.io.w_s <<= rc.io.w_s
        rc.io.r_valid <<= io.r_valid
        io.r_ready <<= rc.io.r_ready
        rc.io.r_s <<= io.r_s
        rc.io.p_valid <<= io.p_valid
        io.p_ready <<= rc.io.p_ready
        rc.io.p_s <<= io.p_s
        io.d_valid <<= rc.io.d_valid
        rc.io.d_ready <<= io.d_ready
        io.d_a <<= rc.io.d_a
        io.d_blk <<= rc.io.d_blk
        io.d_row <<= rc.io.d_row
        io.d_s <<= rc.io.d_s


# ------------------------------------------------------------------ what the model does

def _row8(vals) -> int:
    return sum((v & 0xFF) << 8 * x for x, v in enumerate(vals))


def _row11(vals) -> int:
    return sum((v & 0x7FF) << 11 * x for x, v in enumerate(vals))


def _blocks(pic, mbx, mby):
    """The macroblock's samples as 24 4x4 blocks: 16 luma by luma4x4BlkIdx, Cb's
    and Cr's 4 by chroma4x4BlkIdx; each 4 rows of 4."""
    out = []
    for bx, by in M.LUMA_BLK:
        x0, y0 = 16 * mbx + bx, 16 * mby + by
        out.append([[pic.y[(y0 + y) * 16 * pic.W + x0 + x] for x in range(4)] for y in range(4)])
    for plane in (pic.cb, pic.cr):
        for bx, by in M.CHROMA_BLK:
            x0, y0 = 8 * mbx + bx, 8 * mby + by
            out.append([[plane[(y0 + y) * 8 * pic.W + x0 + x] for x in range(4)] for y in range(4)])
    return out


def _beats(kind):
    return IN.PCM if kind == "PCM" else [(b, r) for b in range(24) for r in range(4)]


class Mbr:
    """What the bench knows of one macroblock."""

    def __init__(self, a, mbx):
        self.a, self.mbx = a, mbx
        self.kind = None
        self.m16 = self.mc = 0
        self.av = 0
        self.modes = [2] * 16
        self.res = None            # 96 rows of 11-bit samples
        self.inter = None          # 96 rows of 8-bit samples
        self.want = None           # 96 (a, blk, row, samples)
        self.done = False


class Seen:
    def __init__(self):
        self.mbs: list[Mbr] = []
        self.cur: Mbr | None = None


SEEN = Seen()


def _avail(model, pic, sl, mbx, mby) -> int:
    bits = 0
    for i, (dx, dy) in enumerate(((-1, 0), (0, -1), (1, -1), (-1, -1))):
        nm = model._mb_avail(pic, sl, mbx + dx, mby + dy)
        if nm is not None and (not sl.cip or nm.intra):
            bits |= 1 << i
    return bits


class capture:
    METH = ("_mb", "_skip", "_residual", "_inter_pred", "_i16_pred", "_chroma_pred")

    def __enter__(self):
        self.meth = {k: getattr(M.Model, k) for k in self.METH}
        meth = self.meth

        def begin(model, pic, sl, a):
            mbx, mby = a % pic.W, a // pic.W
            r = Mbr(a, mbx)
            r.av = _avail(model, pic, sl, mbx, mby)
            SEEN.cur = r
            SEEN.mbs.append(r)
            return r, mbx, mby

        def finish(r, pic, mbx, mby):
            m = pic.mbs[r.a]
            r.kind = m.kind
            r.modes = list(m.modes)
            blocks = _blocks(pic, mbx, mby)
            r.want = [(r.a, b, row, _row8(blocks[b][row])) for b, row in _beats(r.kind)]
            if r.kind == "PCM":
                r.res = [_row11(blocks[b][row]) for b, row in IN.PCM]
            r.done = True

        def mb(model, b, pic, sl, a):
            r, mbx, mby = begin(model, pic, sl, a)
            try:
                meth["_mb"](model, b, pic, sl, a)
            finally:
                m = pic.mbs[a]
                if m is not None and m.kind:
                    r.kind = m.kind
            finish(r, pic, mbx, mby)

        def skip(model, pic, sl, a):
            r, mbx, mby = begin(model, pic, sl, a)
            r.kind = "SKIP"
            meth["_skip"](model, pic, sl, a)
            finish(r, pic, mbx, mby)

        def residual(model, b, pic, sl, m, mbx, mby, cbp_l, cbp_c):
            res = meth["_residual"](model, b, pic, sl, m, mbx, mby, cbp_l, cbp_c)
            SEEN.cur.res = [s for (_, _, _, s) in rows_of(SEEN.cur.a, res)]
            return res

        def inter_pred(model, pic, mbx, mby, blocks):
            meth["_inter_pred"](model, pic, mbx, mby, blocks)
            bl = _blocks(pic, mbx, mby)
            SEEN.cur.inter = [_row8(bl[b][row]) for b in range(24) for row in range(4)]

        def i16_pred(model, pic, sl, mbx, mby, mode):
            SEEN.cur.m16 = mode
            return meth["_i16_pred"](model, pic, sl, mbx, mby, mode)

        def chroma_pred(model, pic, sl, plane, mbx, mby, mode):
            SEEN.cur.mc = mode
            return meth["_chroma_pred"](model, pic, sl, plane, mbx, mby, mode)

        M.Model._mb, M.Model._skip, M.Model._residual = mb, skip, residual
        M.Model._inter_pred, M.Model._i16_pred, M.Model._chroma_pred = inter_pred, i16_pred, chroma_pred
        return self

    def __exit__(self, *exc):
        for k, v in self.meth.items():
            setattr(M.Model, k, v)


def tokens(r: Mbr) -> list:
    """What ctx sends intra for the macroblock: (a, b)."""
    out = []
    kind = KIND[r.kind]
    if kind == IN.K_I4:
        out += [(k, r.modes[k]) for k in range(16)]
    info = (r.a | r.mbx << 13 | kind << 20 | r.m16 << 23 | r.mc << 25 | r.av << 27)
    return out + [(16, info)]


# ------------------------------------------------------------------ the rig

class Rig:
    def __init__(self, sim, rnd: random.Random):
        self.sim, self.rnd = sim, rnd
        sim.reset(True); sim.step(); sim.reset(False)
        for k in ("t_valid", "restart", "r_valid", "p_valid", "d_ready"):
            sim.set(k, 0)
        self.cycles = 0

    def step(self):
        self.sim.step()
        self.cycles += 1

    def restart(self):
        self.sim.set("restart", 1)
        self.step()
        self.sim.set("restart", 0)

    def slice(self, toks: list, res: list, inter: list, refused: bool, tag: str):
        """Feed one slice's streams; (rows out, errors)."""
        sim, rnd = self.sim, self.rnd
        got, errors = [], []
        it = ir = ip = 0
        quiet = 0
        budget = 4000 + 4 * (len(res) + len(inter)) + 10 * len(toks)
        stall = rnd.choice((0.0, 0.2, 0.5))
        gap = rnd.choice((0.0, 0.15, 0.5))
        while budget and (it < len(toks) or ir < len(res) or ip < len(inter) or quiet < 4):
            budget -= 1
            sim.set("d_ready", int(rnd.random() >= stall))
            ot = it < len(toks) and rnd.random() >= gap
            sim.set("t_valid", int(ot))
            if ot:
                sim.set("t_a", toks[it][0]); sim.set("t_b", toks[it][1])
            orr = ir < len(res) and rnd.random() >= gap
            sim.set("r_valid", int(orr))
            if orr:
                sim.set("r_s", res[ir])
            op = ip < len(inter) and rnd.random() >= gap
            sim.set("p_valid", int(op))
            if op:
                sim.set("p_s", inter[ip])
            t_go = ot and sim.get("t_ready")
            r_go = orr and sim.get("r_ready")
            p_go = op and sim.get("p_ready")
            if sim.get("d_valid") and sim.get("d_ready"):
                got.append((sim.get("d_a"), sim.get("d_blk"), sim.get("d_row"), sim.get("d_s")))
            st = sim.peek("intra_state")
            done = it >= len(toks) and ir >= len(res) and ip >= len(inter)
            quiet = quiet + 1 if (done and st == IN.IDLE) else 0
            if refused and done and rnd.random() < 0.3:
                break
            self.step()
            it += bool(t_go)
            ir += bool(r_go)
            ip += bool(p_go)
        if not budget:
            errors.append(f"{tag}: did not finish ({it}/{len(toks)} tokens, {ir}/{len(res)} rows, "
                          f"{ip}/{len(inter)} predictions)")
        for k in ("t_valid", "r_valid", "p_valid"):
            sim.set(k, 0)
        if refused:
            self.restart()
        return got, errors


def _show(r):
    a, k, row, s = r
    return f"mb {a} blk {k} row {row} {[(s >> 8 * x) & 0xFF for x in range(4)]}"


def run_units(rig: Rig, name: str, units: list, cover: Counter) -> list[str]:
    errors = _run_units(rig, name, units, cover)
    print(f"{name}: {len(units)} units, {rig.cycles} cycles so far, {len(errors)} errors", file=sys.stderr,
          flush=True)
    return errors


def _cover(cover: Counter, r: Mbr):
    cover["mb", r.kind] += 1
    A, B, C_, D = (bool(r.av >> i & 1) for i in range(4))
    if r.kind == "I4":
        for k, m in enumerate(r.modes):
            bx, by = IN.LUMA4[k]
            cover["I4 mode", m] += 1
            if not ((by != 0) or B) and not ((bx != 0) or A):
                cover["I4 mode", m, "neither above nor left"] += 1
            if k not in IN.NO_RIGHT and by == 0 and not (C_ if bx == 3 else B) and ((by != 0) or B):
                cover["I4 mode", m, "above right copied"] += 1
            if k in IN.NO_RIGHT:
                cover["I4 above right never"] += 1
    if r.kind in ("I4", "I16"):
        cover["chroma mode", r.mc, "A" if A else "-", "B" if B else "-"] += 1
    if r.kind == "I16":
        cover["I16 mode", r.m16, "A" if A else "-", "B" if B else "-"] += 1


def _run_units(rig: Rig, name: str, units: list, cover: Counter) -> list[str]:
    model = M.Model()
    M._cv = model.cover
    rig.restart()
    errors: list[str] = []
    rnd = rig.rnd
    for k, u in enumerate(units):
        tag = f"{name} unit {k}"
        SEEN.__init__()
        code = None
        with capture():
            try:
                model._nal(u)
            except M.Refused as e:
                code = e.code
                model._refuse(e)
        if not SEEN.mbs:
            continue
        toks, res, inter, want = [], [], [], []
        done = [r for r in SEEN.mbs if r.done]
        for r in done:
            toks += tokens(r)
            res += r.res or []
            inter += r.inter or []
            want += r.want
            _cover(cover, r)
        late = [r for r in SEEN.mbs if not r.done]
        if late and code is not None and late[0].kind:
            r = late[0]
            toks += tokens(r)
            n = rnd.randrange(96)
            if r.kind != "SKIP":
                res += [rnd.randrange(1 << 44) for _ in range(n)]
            if r.kind in ("P", "SKIP"):
                inter += [rnd.randrange(1 << 32) for _ in range(n)]
            cover["refused", "in a macroblock of kind", r.kind] += 1
        got, errs = rig.slice(toks, res, inter, code is not None, tag)
        errors += errs
        have = got[:len(want)]
        if have != want:
            n = next((x for x, (g, w) in enumerate(zip(have, want)) if g != w), len(have))
            r = done[n // 96] if n // 96 < len(done) else None
            errors.append(f"{tag}: row {n} of {len(want)} (got {len(got)}), mb kind {r and r.kind} "
                          f"modes {r and (r.modes, r.m16, r.mc, r.av)}: "
                          f"{_show(have[n]) if n < len(have) else None}, want {_show(want[n])}")
        extra = got[len(want):]
        if extra and code is None:
            errors.append(f"{tag}: {len(extra)} rows past the model's, first {_show(extra[0])}")
        if code is not None:
            if len(extra) >= 96:
                errors.append(f"{tag}: refused, yet a whole macroblock more came out: {_show(extra[0])}")
            cover["slice", "refused"] += 1
            if extra:
                cover["refused", "part of a macroblock out"] += 1
        else:
            cover["slice", "read"] += 1
        if len(errors) > 5:
            break
    return errors


def main(argv):
    seed, n = int(argv[1]), int(argv[2])
    rnd = random.Random(seed)
    rig = Rig(Simulator(Pair(), with_reset=Reset.sync()), rnd)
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
    print("what the macroblocks reached:")
    for key, count in sorted(cover.items(), key=str):
        print(f"  {key} {count}")
    want = {("mb", k) for k in KIND}
    want |= {("I4 mode", m) for m in range(9)}
    want |= {("I16 mode", m, "A", "B") for m in range(4)}
    want |= {("chroma mode", m, "A", "B") for m in range(4)}
    want |= {("I16 mode", 2, a, b) for a in "A-" for b in "B-"}
    want |= {("chroma mode", 0, a, b) for a in "A-" for b in "B-"}
    want |= {("slice", "read"), ("slice", "refused"), ("refused", "part of a macroblock out")}
    missed = sorted(want - set(cover), key=str)
    print(f"{n} random streams{', corpus ' + ' '.join(argv[3:]) if argv[3:] else ''}, {rig.cycles} cycles: "
          f"{len(errors)} errors, {len(missed)} outcomes not reached", *errors[:6], *missed, sep="\n  ")
    return 1 if errors or missed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
