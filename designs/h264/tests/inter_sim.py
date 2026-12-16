"""The inter-prediction unit (hw-spire/inter.py, ARCH-INTER-001) held to the
golden model.

Run under Spire's interpreter (test_inter_spire.py does). The bench plays
what is around the unit from what the model does with each P and P_Skip
macroblock it decodes:

- ctx: the macroblock's PART tokens, one per partition or sub-partition in
  decoding order (ctx.py), with the frame's size on `h_sps`;
- the memory: the six frame stores of ARCH-FS-001, each reference frame the
  slice predicts from in a store of its own (a different assignment each
  slice), a read answered in order 1 to 32 cycles after it is taken, the
  request taken against a random `m_ready`;
- recon: the rows taken against a random `o_ready`;

each with random gaps. Every row out MUST equal the model's prediction of
that row (DEC-MC-001, as `_inter_pred` forms it before the residual is added),
every macroblock in order, 96 rows each; every read MUST name a word of the
frame in a store the slice's references are in, and MUST stay on the port
unchanged until it is taken (IO-MEM-001). A slice the model refuses, and now
and then one it reads (a refusal downstream restarts the unit too): the
macroblocks it finished as above, up to a `restart` at a random cycle; for a P
macroblock it refused, partitions of random shape and vector for some of its
blocks first, and fewer than 96 rows of it out; nothing of a macroblock cut
short by the restart comes out after it, and the reads outstanding come back
after it and MUST be dropped.

The streams are sd_sim's random streams (at most 4 x 3 macroblocks, half of
their slices given one fault), and the corpus streams named on the command
line, whole. `--rate` instead runs the named corpus streams, and then eight
macroblocks built to take the most reads a macroblock can (every block its own
partition, fractional in both directions, every row two words), with every
handshake ready and every read answered in exactly 32 cycles (CON-RATE-001's
memory), and reports the cycles between macroblocks.

    inter_sim.py <seed> <random streams> [<corpus stream name> ...]   exit 1 on a mismatch
    inter_sim.py --rate <corpus stream name> ...
"""

from __future__ import annotations

import random
import sys
from collections import Counter, deque
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hw-spire"))
sys.path.insert(0, str(HERE.parents[2] / "hdl" / "scripts"))      # spire_hier

import h264_corpus as C                      # noqa: E402
import h264_gen as G                         # noqa: E402
import h264_model as M                       # noqa: E402
import inter as IT                           # noqa: E402
import sd_sim as SDS                         # noqa: E402
from ctx_sim import _word                    # noqa: E402
from intra_sim import _blocks, _row8         # noqa: E402
from ps import SPS_WORD                      # noqa: E402
from spire import Reset                      # noqa: E402
from spire.simulator import Simulator        # noqa: E402

CHROMA = IT.CHROMA_BASE
BOUND = 800                                  # ARCH-INTER-001: cycles a macroblock, CON-RATE-001's memory


# ------------------------------------------------------------------ what the model does

class Pmb:
    """One P or P_Skip macroblock the model predicted."""

    def __init__(self, pic, mbx, mby, parts, rows):
        self.W, self.H = pic.W, pic.H
        self.mbx, self.mby = mbx, mby
        self.parts = parts          # (x, y, w, h, (mx, my), RefFrame), samples, decoding order
        self.rows = rows            # 96 rows of 8-bit samples


class Seen:
    def __init__(self):
        self.mbs: list[Pmb] = []
        self.late = None            # (pic, mbx, mby) of a P macroblock the model refused


SEEN = Seen()


class capture:
    def __enter__(self):
        self.meth = {k: getattr(M.Model, k) for k in ("_inter_pred", "_mb_inter", "_skip")}
        meth = self.meth

        def inter_pred(model, pic, mbx, mby, blocks):
            meth["_inter_pred"](model, pic, mbx, mby, blocks)
            bl = _blocks(pic, mbx, mby)
            SEEN.mbs.append(Pmb(pic, mbx, mby, list(blocks),
                                [_row8(bl[b][r]) for b in range(24) for r in range(4)]))

        def mb_inter(model, b, pic, sl, m, mbx, mby, mb_type):
            n = len(SEEN.mbs)
            try:
                meth["_mb_inter"](model, b, pic, sl, m, mbx, mby, mb_type)
            except M.Refused:
                if len(SEEN.mbs) == n:
                    SEEN.late = (pic, mbx, mby)
                raise

        def skip(model, pic, sl, a):
            n = len(SEEN.mbs)
            try:
                meth["_skip"](model, pic, sl, a)
            except M.Refused:
                if len(SEEN.mbs) == n:
                    SEEN.late = (pic, a % pic.W, a // pic.W)
                raise

        M.Model._inter_pred, M.Model._mb_inter, M.Model._skip = inter_pred, mb_inter, skip
        return self

    def __exit__(self, *exc):
        for k, v in self.meth.items():
            setattr(M.Model, k, v)


def _mv(mx, my) -> int:
    return (mx & 0x3FFF) | (my & 0xFFF) << 14


def tokens(m: Pmb, store: dict) -> list:
    """What ctx sends inter for the macroblock: (a, b, h_sps)."""
    sps = _word(SPS_WORD, wm1=m.W - 1, hm1=m.H - 1)
    at = m.mbx << 8 | m.mby << 15
    return [(x // 4 | (y // 4) << 2 | (w // 4 - 1) << 4 | (h // 4 - 1) << 6 | at,
             _mv(*mv) | store[id(ref)] << 26, sps) for (x, y, w, h, mv, ref) in m.parts]


GEOM = [(0, 0, 4, 4), (0, 0, 4, 2), (0, 2, 4, 2), (0, 0, 2, 4), (2, 0, 2, 4),
        (0, 0, 2, 2), (2, 0, 2, 2), (0, 2, 2, 2), (2, 2, 2, 2), (0, 0, 2, 1), (1, 1, 1, 1), (3, 3, 1, 1)]


def late_tokens(rnd, pic, mbx, mby, stores: list) -> list:
    """Partitions of random shape and vector for a macroblock the model refused,
    the first covering block 0: never all 16 blocks, so the unit is still at
    them when the restart comes."""
    sps = _word(SPS_WORD, wm1=pic.W - 1, hm1=pic.H - 1)
    at = mbx << 8 | mby << 15
    out = []
    for n in range(rnd.randint(1, 3)):
        x, y, w, h = rnd.choice([g for g in GEOM[1:] if g[:2] == (0, 0)] if n == 0 else GEOM[1:])
        mv = (rnd.randint(-8192, 8191), rnd.randint(-2048, 2047))
        out.append((x | y << 2 | (w - 1) << 4 | (h - 1) << 6 | at, _mv(*mv) | rnd.choice(stores) << 26, sps))
    return out


# ------------------------------------------------------------------ the memory

class Memory:
    """The six frame stores (ARCH-FS-001) as the slice's references fill them."""

    def __init__(self):
        self.frames: dict[int, tuple] = {}         # store -> (RefFrame, W, H)

    def word(self, addr: int):
        """(the 64-bit word, or None with why it may not be read)."""
        st, lo = addr >> 19, addr & 0x7FFFF
        if st not in self.frames:
            return None, f"store {st} holds no reference of this slice"
        f, W, H = self.frames[st]
        chroma = lo >= CHROMA
        row, w = (lo - CHROMA if chroma else lo) >> 8, lo & 0xFF
        if row >= (8 if chroma else 16) * H or w >= 2 * W:
            return None, f"{'chroma' if chroma else 'luma'} row {row} word {w} outside the {W}x{H} frame"
        v = 0
        for i in range(8):
            if chroma:
                x = (8 * w + i) // 2
                s = (f.cr if i & 1 else f.cb)[row * 8 * W + x]
            else:
                s = f.y[row * 16 * W + 8 * w + i]
            v |= s << 8 * i
        return v, None


# ------------------------------------------------------------------ the rig

class Rig:
    def __init__(self, sim, rnd: random.Random, rate: bool = False):
        self.sim, self.rnd, self.rate = sim, rnd, rate
        sim.reset(True); sim.step(); sim.reset(False)
        for k in ("t_valid", "restart", "m_ready", "q_valid", "o_ready"):
            sim.set(k, 0)
        self.cycles = 0
        self.mem = Memory()
        self.queue: deque = deque()                # (due cycle, data)
        self.last_due = 0
        self.held = None                           # the request offered and not taken last cycle
        self.out = self.max_out = 0
        self.errors: list[str] = []
        self.cover: Counter = Counter()
        self.stall = 0.0
        self.taken = 0

    def step(self):
        sim = self.sim
        cov = self.cover
        if sim.peek("inter_issue") == IT.I_LAST:
            cov["a request held across a restart"] += 1
        if sim.peek("inter_discard"):
            cov["a read discarded"] += 1
        sim.step()
        self.cycles += 1

    def memory_cycle(self, tag):
        """This cycle's memory side: the request taken or not, a response or not."""
        sim, rnd = self.sim, self.rnd
        ready = 1 if self.rate else int(rnd.random() >= self.stall)
        sim.set("m_ready", ready)
        valid = sim.get("m_valid")
        addr = sim.get("m_addr") if valid else None
        if self.held is not None and (not valid or addr != self.held):
            self.errors.append(f"{tag}: the request {self.held:#x} was withdrawn or changed before taken "
                               f"(now {'%#x' % addr if valid else 'none'})")
        took = valid and ready
        self.held = addr if valid and not ready else None
        if took:
            data, why = self.mem.word(addr)
            if why:
                self.errors.append(f"{tag}: read {addr:#x}: {why}")
                data = 0
            lat = 32 if self.rate else rnd.randint(1, 32)
            due = max(self.last_due + 1, self.cycles + lat)
            self.last_due = due
            self.queue.append((due, data))
            self.out += 1
            self.taken += 1
            self.max_out = max(self.max_out, self.out)
            self.cover["read", "a row of two words" if sim.peek("inter_in2") else "a row of one word"] += 1
        if self.queue and self.queue[0][0] <= self.cycles:
            sim.set("q_valid", 1)
            sim.set("q_data", self.queue.popleft()[1])
            self.out -= 1
        else:
            sim.set("q_valid", 0)

    def restart(self, tag):
        self.sim.set("restart", 1)
        self.memory_cycle(tag)
        self.step()
        self.sim.set("restart", 0)

    def run(self, toks: list, want: list, late: list, refused: bool, tag: str, anytime: bool = False):
        """Feed one unit's tokens; (rows out, cycles at which each macroblock's last row went).
        A refused unit is restarted at a random cycle once its tokens are in."""
        sim, rnd = self.sim, self.rnd
        got, ends = [], []
        it = 0
        self.stall = 0.0 if self.rate else rnd.choice((0.0, 0.2, 0.5))
        gap = 0.0 if self.rate else rnd.choice((0.0, 0.15, 0.5))
        ostall = 0.0 if self.rate else rnd.choice((0.0, 0.2, 0.5))
        allt = toks + late
        budget = 3000 + 1200 * (len(want) // 96 + 1)
        quiet = 0
        soon = rnd.choice((0.02, 0.1, 0.5))
        # most refused macroblocks are restarted only once the ones before are out,
        # and some time after
        wait_rows = bool(late) and rnd.random() < 0.75
        if wait_rows:
            soon = 0.005
        while budget:
            budget -= 1
            fed = it >= len(allt)
            if refused and (fed or anytime) and (not wait_rows or len(got) >= len(want)) \
                    and rnd.random() < soon:
                break
            if fed and len(got) >= len(want) and not self.queue:
                quiet += 1
                if quiet > 4:
                    break
            ot = it < len(allt) and rnd.random() >= gap
            sim.set("t_valid", int(ot))
            if ot:
                a, b, s = allt[it]
                sim.set("t_a", a); sim.set("t_b", b); sim.set("h_sps", s)
            sim.set("o_ready", int(rnd.random() >= ostall))
            self.memory_cycle(tag)
            t_go = ot and sim.get("t_ready")
            if sim.get("o_valid") and sim.get("o_ready"):
                got.append(sim.get("o_s"))
                if len(got) % 96 == 0:
                    ends.append(self.cycles)
            self.step()
            it += bool(t_go)
        if not budget:
            self.errors.append(f"{tag}: did not finish ({it}/{len(allt)} tokens, {len(got)}/{len(want)} rows)")
        sim.set("t_valid", 0)
        if refused:
            self.restart(tag)
            # the reads outstanding come back; the unit drops them
            n = 0
            while (self.queue or n < 4) and n < 200:
                sim.set("o_ready", 1)
                self.memory_cycle(tag)
                if sim.get("o_valid"):
                    got.append(sim.get("o_s"))
                self.step()
                n += 1
        return got, ends


def _show(rowv):
    return [(rowv >> 8 * x) & 0xFF for x in range(4)]


def _cover(cover: Counter, m: Pmb):
    cover["mb", "P_Skip" if len(m.parts) == 1 and m.parts[0][2:4] == (16, 16) else "P"] += 1
    for (x, y, w, h, (mx, my), ref) in m.parts:
        cover["partition", f"{w}x{h}"] += 1
        cover["luma fraction", mx & 3, my & 3] += 1
        cover["chroma fraction x", mx & 7] += 1
        cover["chroma fraction y", my & 7] += 1
        X, Y = 16 * m.mbx + x + (mx >> 2), 16 * m.mby + y + (my >> 2)
        if X - 2 < 0:
            cover["window over the edge", "left"] += 1
        if X + w + 3 > 16 * m.W:
            cover["window over the edge", "right"] += 1
        if Y - 2 < 0:
            cover["window over the edge", "top"] += 1
        if Y + h + 3 > 16 * m.H:
            cover["window over the edge", "bottom"] += 1
        if X + w < 0 or X >= 16 * m.W or Y + h < 0 or Y >= 16 * m.H:
            cover["window wholly outside"] += 1


def _assign(rnd, mbs: list, memory: Memory) -> dict:
    """A store for each reference frame the unit's macroblocks read: id -> store."""
    refs = []
    for m in mbs:
        for p in m.parts:
            if all(p[5] is not r for r in refs):
                refs.append(p[5])
    stores = rnd.sample(range(6), len(refs))
    out = {}
    memory.frames = {}
    for r, s in zip(refs, stores):
        out[id(r)] = s
        memory.frames[s] = (r, mbs[0].W, mbs[0].H)
    return out


def worst_mbs(rnd, n: int = 8) -> list:
    """n macroblocks in a row of an 8 x 6 frame, every 4x4 block a partition of
    its own with fractions in both directions and in both chroma directions,
    every luma row of its window and every chroma row two words: the most reads
    a macroblock can take (D-0012)."""
    W, H = 8, 6
    ref = M.RefFrame([rnd.randrange(256) for _ in range(256 * W * H)],
                     [rnd.randrange(256) for _ in range(64 * W * H)],
                     [rnd.randrange(256) for _ in range(64 * W * H)], 0)

    class Pic:
        pass

    pic = Pic()
    pic.W, pic.H = W, H
    pic.y, pic.cb, pic.cr = [0] * (256 * W * H), [0] * (64 * W * H), [0] * (64 * W * H)
    out = []
    for a in range(n):
        mbx, mby = 2 + a % 4, 1 + a // 4
        parts = []
        for k in range(16):
            bx, by = M.LUMA_BLK[k]
            while True:
                mx, my = rnd.randint(-64, 64), rnd.randint(-64, 64)
                xc = (8 * mbx + bx // 2) + (mx >> 3)
                if mx & 7 and my & 7 and mx & 3 and my & 3 and xc % 4 >= 2:
                    break
            parts.append((bx, by, 4, 4, (mx, my), ref))
        model = M.Model()
        M._cv = model.cover
        model._inter_pred(pic, mbx, mby, parts)
        bl = _blocks(pic, mbx, mby)
        out.append(Pmb(pic, mbx, mby, parts, [_row8(bl[b][r]) for b in range(24) for r in range(4)]))
    return out


def run_worst(rig: Rig) -> None:
    mbs = worst_mbs(rig.rnd)
    store = _assign(rig.rnd, mbs, rig.mem)
    toks, want = [], []
    for m in mbs:
        toks += tokens(m, store)
        want += m.rows
    reads = rig.taken
    got, ends = rig.run(toks, want, [], False, "worst case")
    if got != want:
        n = next((x for x, (g, w) in enumerate(zip(got, want)) if g != w), min(len(got), len(want)))
        rig.errors.append(f"worst case: row {n} of {len(want)} (got {len(got)})")
    rig.cover["rate", "worst case, reads a macroblock"] = (rig.taken - reads) // len(mbs)
    gap = max(e1 - e0 for e0, e1 in zip(ends, ends[1:]))
    rig.cover["rate", "worst case, cycles between macroblocks"] = gap
    if gap > BOUND:
        rig.errors.append(f"worst case: {gap} cycles between macroblocks, ARCH-INTER-001 allows {BOUND}")
    if rig.max_out > 36:
        rig.errors.append(f"{rig.max_out} reads outstanding, ARCH-INTER-001 allows 36")


def run_units(rig: Rig, name: str, units: list) -> None:
    model = M.Model()
    M._cv = model.cover
    rig.restart(name)
    rnd = rig.rnd
    cover = rig.cover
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
        if not SEEN.mbs and SEEN.late is None:
            if code is not None:
                rig.restart(tag)
            continue
        store = _assign(rnd, SEEN.mbs, rig.mem) if SEEN.mbs else {}
        toks, want = [], []
        want_all = want
        for m in SEEN.mbs:
            toks += tokens(m, store)
            want += m.rows
            _cover(cover, m)
        late = []
        if SEEN.late is not None and code is not None:
            pic, mbx, mby = SEEN.late
            if not SEEN.mbs:
                rig.mem.frames = {s: (pic, pic.W, pic.H) for s in range(6)}  # any frame will do
            late = late_tokens(rnd, pic, mbx, mby, sorted(rig.mem.frames))
            cover["refused", "in a P macroblock"] += 1
        # a slice the model reads is cut short now and then as well: a refusal
        # anywhere downstream restarts the unit wherever it is
        cut = code is None and bool(SEEN.mbs) and not rig.rate and rnd.random() < 0.3
        got, ends = rig.run(toks, want, late, code is not None or cut, tag, anytime=cut)
        if rig.rate and len(ends) > 1:
            for e0, e1 in zip(ends, ends[1:]):
                cover["rate", "cycles between macroblocks"] = max(cover["rate", "cycles between macroblocks"],
                                                                  e1 - e0)
        have = got[:len(want)]
        if code is not None or cut:
            want = want[:len(have)]                # restarted: what came out before it
        if have != want:
            n = next((x for x, (g, w) in enumerate(zip(have, want)) if g != w), len(have))
            m = SEEN.mbs[n // 96] if n // 96 < len(SEEN.mbs) else None
            rig.errors.append(
                f"{tag}: row {n} of {len(want)} (got {len(got)}), mb ({m and m.mbx}, {m and m.mby}) "
                f"block {(n % 96) // 4} row {n % 4}: {_show(have[n]) if n < len(have) else None}, "
                f"want {_show(want[n])}; partitions {m and [(p[:5]) for p in m.parts]}")
        extra = got[len(want):]
        if cut:
            if extra:
                rig.errors.append(f"{tag}: cut short, yet {len(extra)} rows past the model's")
            if len(have) < len(want_all):
                cover["restarted inside a macroblock read"] += 1
            cover["slice", "cut short"] += 1
        elif code is None:
            if extra:
                rig.errors.append(f"{tag}: {len(extra)} rows past the model's, first {_show(extra[0])}")
            cover["slice", "read"] += 1
        else:
            if len(extra) >= 96:
                rig.errors.append(f"{tag}: refused, yet a whole macroblock more came out")
            if late and extra:
                cover["refused", "part of a macroblock out"] += 1
            if len(have) < len(want_all):
                cover["restarted inside a macroblock read"] += 1
            cover["slice", "refused"] += 1
        if len(rig.errors) > 5:
            break
    print(f"{name}: {len(units)} units, {rig.cycles} cycles so far, {len(rig.errors)} errors",
          file=sys.stderr, flush=True)


def main(argv):
    rate = argv[1] == "--rate"
    if rate:
        seed, n, names = 0, 0, argv[2:]
    else:
        seed, n, names = int(argv[1]), int(argv[2]), argv[3:]
    rnd = random.Random(seed)
    rig = Rig(Simulator(IT.Inter(), with_reset=Reset.sync()), rnd, rate)
    for name, units in SDS.streams(seed, n):
        run_units(rig, name, units)
        if len(rig.errors) > 5:
            break
    for name in names:
        cfg, s = C.STREAMS[name]
        stream, _ = G.generate(cfg, s)
        run_units(rig, name, M.nal_units(stream))
        if len(rig.errors) > 5:
            break
    if rate:
        run_worst(rig)
    cover = rig.cover
    cover["reads outstanding, at most"] = rig.max_out
    print("what the macroblocks reached:")
    for key, count in sorted(cover.items(), key=str):
        print(f"  {key} {count}")
    if rate:
        print(f"rate: {', '.join(names)}, {rig.cycles} cycles: {len(rig.errors)} errors", *rig.errors[:6],
              sep="\n  ")
        return 1 if rig.errors else 0
    want = {("mb", "P"), ("mb", "P_Skip")}
    want |= {("partition", g) for g in ("16x16", "16x8", "8x16", "8x8", "8x4", "4x8", "4x4")}
    want |= {("luma fraction", fx, fy) for fx in range(4) for fy in range(4)}
    want |= {("window over the edge", e) for e in ("left", "right", "top", "bottom")}
    want |= {("slice", "read"), ("slice", "refused"), ("refused", "in a P macroblock"),
             ("refused", "part of a macroblock out"), ("restarted inside a macroblock read",),
             ("a read discarded",),
             ("a request held across a restart",)}
    have = {k if isinstance(k, tuple) else (k,) for k in cover}
    missed = sorted(want - have, key=str)
    print(f"{n} random streams{', corpus ' + ' '.join(names) if names else ''}, {rig.cycles} cycles: "
          f"{len(rig.errors)} errors, {len(missed)} outcomes not reached", *rig.errors[:6], *missed, sep="\n  ")
    return 1 if rig.errors or missed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
