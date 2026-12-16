"""The deblocking unit (hw-spire/dbf.py; ARCH-DBF-001, ARCH-DBF-002) held to
the golden model.

Run under Spire's interpreter (test_dbf_spire.py does). The bench plays the
units around `dbf` from what the model does with each macroblock it decodes:

- ctx: the macroblock's BLK tokens (its 16 blocks, the bottom row above and
  the right column to the left where they are in the picture) and its MB
  token, exactly as ctx_sim holds ctx to sending them (ctx_sim.mb_token);
  each reference frame in a store of its own (ctx_sim.Stores);
- recon: its 96 rows, the model's macroblock before deblocking, by block and
  row (an I_PCM macroblock's in the order its samples are read);
- dpb: the picture's store on `store`, the lowest one no reference frame
  holds, with every MB token;

each with random gaps, the writes taken against a random `w_ready`. A
picture's next unit is fed once `done` has said the picture before it is
written, as the decoder's next picture waits for it (D-0013). The unit is held
to the model:

- every write inside the frame of the store of a picture in flight, and no
  word of a picture written twice;
- `done` once for each picture the model finishes, in the cycle its last
  write is taken, and then every word of the frame written, equal to the
  model's deblocked frame (DEC-DBF-001), luma and chroma;
- a slice the model refuses: the macroblocks it finished, at most 95 rows of
  random samples of the one it refused, `restart` at a random point (the
  unit may still be on an earlier macroblock), and no `done` for the picture.

The streams are sd_sim's random streams (at most 4 x 3 macroblocks, half of
their slices given one fault) and the corpus streams named on the command
line, whole.

    dbf_sim.py <seed> <random streams> [<corpus stream name> ...]   exit 1 on a mismatch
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

import ctx as CX                             # noqa: E402
import ctx_sim as CXS                        # noqa: E402
import dbf as D                              # noqa: E402
import h264_corpus as C                      # noqa: E402
import h264_gen as G                         # noqa: E402
import h264_model as M                       # noqa: E402
import intra as IN                           # noqa: E402
import sd_sim as SDS                         # noqa: E402
from intra_sim import _blocks, _row8         # noqa: E402
from spire import Reset                      # noqa: E402
from spire.simulator import Simulator        # noqa: E402

CHROMA_BASE = D.CHROMA_BASE
DEBUG = False


# ------------------------------------------------------------------ what the model does

class Mbr:
    """One macroblock as the bench feeds it."""

    def __init__(self, pic, a):
        self.pic, self.a = pic, a
        self.kind = None
        self.toks = []             # (kind, a, b)
        self.rows = []             # (blk, row, samples)
        self.done = False
        self.mbtok = 0


class Seen:
    def __init__(self):
        self.mbs: list[Mbr] = []
        self.sl = None


SEEN = Seen()


class capture:
    """The model's _slice_data, _mb and _skip wrapped to fill SEEN."""

    def __init__(self, stores):
        self.stores = stores

    def __enter__(self):
        self.meth = {k: getattr(M.Model, k) for k in ("_slice_data", "_mb", "_skip")}
        meth, stores = self.meth, self.stores

        def slice_data(model, b, pic, sl):
            SEEN.sl = sl
            return meth["_slice_data"](model, b, pic, sl)

        def finish(r, pic, a):
            m = pic.mbs[a]
            W = pic.W
            mbx, mby = a % W, a // W
            above = pic.mbs[a - W] if a >= W else None
            left = pic.mbs[a - 1] if a % W else None
            r.kind = m.kind

            def blk(mm, k):
                return (CXS._mv(mm.mv[k]) | stores(mm.refpic[k]) << 26 | int(mm.tc[k] != 0) << 29
                        | int(mm.intra) << 30)

            toks = [(CX.O_BLK, k, blk(m, k)) for k in range(16)]
            if above is not None:
                toks += [(CX.O_BLK, 16 + c, blk(above, CX.BOTTOM[c])) for c in range(4)]
            if left is not None:
                toks += [(CX.O_BLK, 20 + q, blk(left, CX.RIGHT[q])) for q in range(4)]
            kind, ta, (tb, _) = CXS.mb_token(a, pic, SEEN.sl, m, above, left)
            r.mbtok = ta
            r.toks = toks + [(kind, ta, tb)]
            bl = _blocks(pic, mbx, mby)
            beats = IN.PCM if m.kind == "PCM" else [(b, q) for b in range(24) for q in range(4)]
            r.rows = [(b, q, _row8(bl[b][q])) for b, q in beats]
            r.done = True

        def mb(model, b, pic, sl, a):
            r = Mbr(pic, a)
            SEEN.mbs.append(r)
            try:
                meth["_mb"](model, b, pic, sl, a)
            finally:
                m = pic.mbs[a]
                if m is not None and m.kind:
                    r.kind = m.kind
            finish(r, pic, a)

        def skip(model, pic, sl, a):
            r = Mbr(pic, a)
            SEEN.mbs.append(r)
            meth["_skip"](model, pic, sl, a)
            finish(r, pic, a)

        M.Model._slice_data, M.Model._mb, M.Model._skip = slice_data, mb, skip
        return self

    def __exit__(self, *exc):
        for k, v in self.meth.items():
            setattr(M.Model, k, v)


# ------------------------------------------------------------------ the memory

class Pic:
    """A picture in flight: its store, size and the words written of it."""

    def __init__(self, store, W, H):
        self.store, self.W, self.H = store, W, H
        self.words: dict = {}
        self.when: dict = {}
        self.abandoned = False

    def where(self, addr):
        """(plane, row, byte column) of a word of this store, or None outside the frame."""
        if addr >> 19 != self.store:
            return None
        off = addr & ((1 << 19) - 1)
        if off < CHROMA_BASE:
            row, col = off >> 8, 8 * (off & 255)
            return ("y", row, col) if row < 16 * self.H and col + 8 <= 16 * self.W else None
        off -= CHROMA_BASE
        row, col = off >> 8, 8 * (off & 255)
        return ("c", row, col) if row < 8 * self.H and col + 8 <= 16 * self.W else None

    def check(self, ann) -> list[str]:
        """Every word of the frame written once, equal to the announced frame."""
        errs = []
        W, H = self.W, self.H
        for row in range(16 * H):
            for h in range(2 * W):
                addr = self.store << 19 | (256 * row + h)
                want = sum(ann.y[16 * W * row + 8 * h + i] << 8 * i for i in range(8))
                got = self.words.get(addr)
                if got != want:
                    errs.append(f"luma row {row} word {h}: {got and hex(got)}, want {hex(want)}")
        for row in range(8 * H):
            for h in range(2 * W):
                addr = self.store << 19 | (CHROMA_BASE + 256 * row + h)
                want = 0
                for i in range(4):
                    want |= ann.cb[8 * W * row + 4 * h + i] << 16 * i
                    want |= ann.cr[8 * W * row + 4 * h + i] << 16 * i + 8
                got = self.words.get(addr)
                if got != want:
                    errs.append(f"chroma row {row} word {h}: {got and hex(got)}, want {hex(want)}")
        return errs


# ------------------------------------------------------------------ the rig

class Rig:
    def __init__(self, sim, rnd: random.Random):
        self.sim, self.rnd = sim, rnd
        sim.reset(True); sim.step(); sim.reset(False)
        for k in ("t_valid", "r_valid", "restart", "w_ready", "store"):
            sim.set(k, 0)
        self.cycles = 0
        self.flight: list[Pic] = []          # pictures whose writes may come
        self.dones = 0
        self.errors: list[str] = []
        self.held = 0                        # cycles a write was offered and not taken
        self.rate = None                     # --rate: cycles between macroblocks
        self.since = self.last_state = None

    def step(self):
        self.sim.step()
        self.cycles += 1

    def _write(self, addr, data, tag):
        pic = next((p for p in self.flight if p.store == addr >> 19), None)
        if pic is None:
            self.errors.append(f"{tag}: a write to word {addr:#x}, no picture in flight in store {addr >> 19}")
            return
        if pic.where(addr) is None:
            self.errors.append(f"{tag}: a write to word {addr:#x}, outside the {pic.W}x{pic.H} frame")
            return
        if addr in pic.words and not pic.abandoned:
            self.errors.append(f"{tag}: word {addr:#x} written twice (cycles {pic.when[addr]} and "
                               f"{self.cycles})")
        pic.words[addr] = data
        pic.when[addr] = self.cycles

    def cycle(self, tag):
        """One cycle's port: a write taken, `done`. Returns whether done pulsed."""
        sim = self.sim
        ready = int(self.rnd.random() >= self.wstall)
        sim.set("w_ready", ready)
        done = False
        if sim.get("w_valid"):
            if ready:
                self._write(sim.get("w_addr"), sim.get("w_data"), tag)
            else:
                self.held += 1
        if sim.get("done"):
            done = True
            self.dones += 1
        return done

    def feed(self, mbs: list, stores: list, rows_extra: list, tag: str, refused: bool,
             finish: bool, cover: Counter):
        """Feed macroblocks' tokens and rows; with `finish`, run until `done`."""
        sim, rnd = self.sim, self.rnd
        toks = [(k, a, b, s) for r, s in zip(mbs, stores) for (k, a, b) in r.toks]
        rows = [x for r in mbs for x in r.rows] + rows_extra
        it = ir = 0
        gap = 0.0 if self.rate else rnd.choice((0.0, 0.15, 0.5))
        self.wstall = 0.0 if self.rate else rnd.choice((0.0, 0.2, 0.6))
        budget = 3000 + 6 * len(rows) + 400 * len(mbs)
        quiet = 0
        saw_done = 0
        while budget:
            budget -= 1
            ot = it < len(toks) and rnd.random() >= gap
            sim.set("t_valid", int(ot))
            if ot:
                k, a, b, s = toks[it]
                sim.set("t_kind", k); sim.set("t_a", a); sim.set("t_b", b); sim.set("store", s)
            orr = ir < len(rows) and rnd.random() >= gap
            sim.set("r_valid", int(orr))
            if orr:
                bk, q, s8 = rows[ir]
                sim.set("r_blk", bk); sim.set("r_row", q); sim.set("r_s", s8)
            if self.rate is not None:
                s = sim.peek("dbf_state")
                if s == D.LOAD and self.last_state != D.LOAD:
                    if self.since is not None:
                        self.rate.append(self.cycles - self.since)
                    self.since = self.cycles
                self.last_state = s
            t_go = ot and sim.get("t_ready")
            r_go = orr and sim.get("r_ready")
            if self.cycle(tag):
                saw_done += 1
            fed = it >= len(toks) and ir >= len(rows)
            if refused and fed and rnd.random() < 0.05:
                break
            if refused and rnd.random() < 0.002:
                cover["restart", "before the macroblocks are all in"] += 1
                break
            idle = (sim.peek("dbf_state") == D.LOAD and sim.peek("dbf_rows") == 0
                    and not sim.peek("dbf_got_mb") and not sim.get("w_valid"))
            quiet = quiet + 1 if (fed and idle) else 0
            if quiet >= 3 and (not finish or saw_done):
                break
            self.step()
            it += bool(t_go)
            ir += bool(r_go)
        sim.set("t_valid", 0); sim.set("r_valid", 0)
        if not budget:
            self.errors.append(f"{tag}: did not finish ({it}/{len(toks)} tokens, {ir}/{len(rows)} rows, "
                               f"state {D.NAMES[sim.peek('dbf_state')]})")
        if refused:
            cover["restart in", D.NAMES[sim.peek("dbf_state")]] += 1
            if DEBUG:
                print(f"{tag}: restart at cycle {self.cycles} in {D.NAMES[sim.peek('dbf_state')]}")
            sim.set("restart", 1)                     # in the cycle the loop left (its port seen)
            self.step()
            sim.set("restart", 0)
            n = 0
            while sim.get("w_valid") and n < 200:     # a write held across the restart drains
                self.cycle(tag)
                self.step()
                n += 1
            if n:
                cover["a write held across a restart"] += 1
        return saw_done


def _run_units(rig: Rig, name: str, units: list, cover: Counter) -> list[str]:
    model = M.Model()
    M._cv = model.cover
    stores = CXS.Stores()
    rig.sim.set("restart", 1); rig.step(); rig.sim.set("restart", 0)
    rig.flight = []
    rnd = rig.rnd
    cur = None                                   # (model picture, Pic)
    for k, u in enumerate(units):
        tag = f"{name} unit {k}"
        SEEN.__init__()
        stores.update(model.refs)
        n_ev = len(model.events)
        code = None
        with capture(stores):
            try:
                model._nal(u)
            except M.Refused as e:
                code = e.code
                model._refuse(e)
        if not SEEN.mbs:
            continue
        pic = SEEN.mbs[0].pic
        if DEBUG:
            print(f"{tag}: cycle {rig.cycles} mbs {[(r.a, r.done) for r in SEEN.mbs]} code {code} "
                  f"new pic {cur is None or cur[0] is not pic}")
        if cur is None or cur[0] is not pic:
            used = set(stores.of.values()) | {p.store for p in rig.flight}
            s = min(set(range(6)) - used)
            cur = (pic, Pic(s, pic.W, pic.H))
            rig.flight.append(cur[1])
            cover["picture", f"{pic.W}x{pic.H}"] += 1
        p = cur[1]
        done = [r for r in SEEN.mbs if r.done]
        extra = []
        late = [r for r in SEEN.mbs if not r.done]
        if late and code is not None:
            extra = [(rnd.randrange(24), rnd.randrange(4), rnd.randrange(1 << 32))
                     for _ in range(rnd.randrange(96))]
            cover["refused", "rows of the refused macroblock"] += bool(extra)
        anns = [e for e in model.events[n_ev:] if isinstance(e, M.Announce)]
        for r in done:
            cover["mb", r.kind] += 1
            mt = r.mbtok
            x, y = mt & 127, mt >> 7 & 127
            cover["mb", "left", "filtered" if mt >> 16 & 1 else "not filtered" if x else "none"] += 1
            cover["mb", "top", "filtered" if mt >> 17 & 1 else "not filtered" if y else "none"] += 1
            cover["mb", "filtered" if mt >> 18 & 1 else "not filtered"] += 1
            cover["mb", "last column" if mt >> 14 & 1 else "-", "last row" if mt >> 15 & 1 else "-"] += 1
        before = rig.dones
        rig.feed(done, [p.store] * len(done), extra, tag, code is not None, bool(anns), cover)
        got = rig.dones - before
        if code is not None:
            # a refusal: the picture is dropped (one finished before it was written whole)
            if got:
                rig.errors.append(f"{tag}: refused, yet `done` pulsed {got} times")
            p.abandoned = True
            rig.flight = [q for q in rig.flight if not q.abandoned]
            cur = None
            cover["slice", "refused"] += 1
        else:
            cover["slice", "read"] += 1
            if anns:
                if got != 1:
                    rig.errors.append(f"{tag}: the picture is finished, `done` pulsed {got} times")
                errs = p.check(anns[0])
                if errs:
                    rig.errors.append(f"{tag}: {len(errs)} words differ, first {errs[0]}")
                cover["picture", "written and equal"] += 1
                rig.flight.remove(p)
                cur = None
            elif got:
                rig.errors.append(f"{tag}: `done` pulsed {got} times inside a picture")
        if len(rig.errors) > 5:
            break
    for key, n in model.cover.items():
        if key[0] == "bs":
            cover[key] += n
    rig.errors, errors = [], rig.errors
    return errors


def run_units(rig: Rig, name: str, units: list, cover: Counter) -> list[str]:
    errors = _run_units(rig, name, units, cover)
    print(f"{name}: {len(units)} units, {rig.cycles} cycles so far, {len(errors)} errors", file=sys.stderr,
          flush=True)
    return errors


def rate(argv):
    """--rate <stream> ...: every handshake ready, the cycles from one macroblock's
    start to the next's, the most and the mean."""
    rig = Rig(Simulator(D.Dbf(), with_reset=Reset.sync()), random.Random(0))
    rig.rate = []
    errors: list[str] = []
    for name in argv:
        cfg, s = C.STREAMS[name]
        stream, _ = G.generate(cfg, s)
        rig.since = None
        errors += run_units(rig, name, M.nal_units(stream), Counter())
    r = rig.rate
    print(f"--rate {' '.join(argv)}: {len(r)} macroblocks, at most {max(r)} cycles apart, "
          f"mean {sum(r) / len(r):.1f}; {len(errors)} errors", *errors[:6], sep="\n  ")
    return 1 if errors else 0


def main(argv):
    if argv[1] == "--rate":
        return rate(argv[2:])
    seed, n = int(argv[1]), int(argv[2])
    rnd = random.Random(seed)
    rig = Rig(Simulator(D.Dbf(), with_reset=Reset.sync()), rnd)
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
    cover["write held", "yes" if rig.held else "no"] += 1
    print("what the macroblocks reached:")
    for key, count in sorted(cover.items(), key=str):
        print(f"  {key} {count}")
    want = {("mb", k) for k in ("I4", "I16", "PCM", "P", "SKIP")}
    want |= {("bs", "luma", b) for b in range(5)} | {("bs", "chroma", b) for b in range(5)}
    want |= {("mb", e, f) for e in ("left", "top") for f in ("filtered", "not filtered", "none")}
    want |= {("mb", "filtered"), ("mb", "not filtered")}
    want |= {("mb", "last column", "last row"), ("mb", "-", "-")}
    want |= {("slice", "read"), ("slice", "refused"), ("picture", "written and equal"),
             ("write held", "yes"), ("refused", "rows of the refused macroblock")}
    want |= {("restart in", s) for s in ("LOAD", "FILT", "OL")}
    missed = sorted(want - set(cover), key=str)
    print(f"{n} random streams{', corpus ' + ' '.join(argv[3:]) if argv[3:] else ''}, {rig.cycles} cycles: "
          f"{len(errors)} errors, {len(missed)} outcomes not reached", *errors[:6], *missed, sep="\n  ")
    return 1 if errors or missed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
