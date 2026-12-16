"""The picture unit (hw-spire/dpb.py; ARCH-DPB-001) held to the golden model.

Run under Spire's interpreter (test_dpb_spire.py does). The bench plays the
units around `dpb` from what the model does between pictures, the model's own
`_begin`, `_reflist`, `_mark` and `_finish` deciding every outcome:

- h264_sh: each slice header the model reads — its list modifications and
  marking operations as tokens on `op_*` (in the header's order, with random
  gaps), then `hdr_valid` with the fields, held until the slice is over; a
  header the model refuses has a random prefix of its tokens sent and then
  `restart`;
- h264_sd and ctx: once `go`, the slice's data for a random number of cycles;
  `pic_end` when the model finishes the picture; `restart` for a refusal the
  model makes in the slice data (or at the end of a stream);
- dbf: `done` at a random time after `pic_end`;
- the consumer: `pic_ready` against a random rate, now and then held low for
  long.

It holds the unit to the model:

- a refusal the model makes in `_begin` (class 7), `_reflist` or `_mark`
  (class 6): one pulse on `err_valid` with that class and no `go`; `drop`
  high exactly when the picture being decoded is dropped;
- every other slice: `go`, and for a P slice `rpl` equal to the model's
  RefPicList0 with each frame in the store the unit gave its picture;
- each picture's store the lowest one holding no reference frame of the
  model's and no announcement not yet taken;
- every picture the model announces announced once, in order, with its store,
  size, crop, POC and IDR flag, held unchanged until taken, and nothing else.

Two sources of slices:

- random scenarios, built header by header against the model's state:
  SPSs of small MaxFrameNum and MaxPicOrderCntLsb, frame_num mostly the next
  one and sometimes a gap, list modifications and marking operations mostly
  naming frames the model holds and sometimes none, refusals in headers, in
  slice data, between pictures and right after a picture ends (while its
  marking runs);
- whole streams of `h264_corpus`, decoded by the model alongside.

    dpb_sim.py <seed> <scenarios> [<corpus stream name> ...]   exit 1 on a mismatch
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

import dpb as D                              # noqa: E402
import h264_corpus as C                      # noqa: E402
import h264_gen as G                         # noqa: E402
import h264_model as M                       # noqa: E402
from ps import SPS_WORD                      # noqa: E402
from ps_sim import want_sps                  # noqa: E402
from spire import Reset                      # noqa: E402
from spire.simulator import Simulator        # noqa: E402

DEBUG = False
PIC = ("pic_store", "pic_width", "pic_height", "pic_crop_left", "pic_crop_right", "pic_crop_top",
       "pic_crop_bottom", "pic_poc", "pic_idr")


def sps_word(sps: dict) -> int:
    f = want_sps(sps)
    v = 0
    for name, w in SPS_WORD:
        v = (v << w) | f[name]
    return v


def tokens(h) -> list[tuple[int, int, int, int]]:
    """(mmco, code, a, b) of each modification and marking operation, as h264_sh sends them."""
    out = [(0, idc, v, 0) for idc, v in h.mods]
    if h.marking and h.marking[0] == "mmco":
        for a in h.marking[1]:
            op = a["op"]
            arg = {1: a.get("diff"), 2: a.get("ltpn"), 3: a.get("diff"), 4: a.get("max1"),
                   6: a.get("lti")}.get(op, 0)
            out.append((1, op, arg, a["lti"] if op == 3 else 0))
    return out


def mark_kind(h, ref_idc: int) -> tuple[int, int]:
    if not ref_idc:
        return 0, 0
    if h.marking[0] == "idr":
        return 1, h.marking[1]
    return (3 if h.marking[0] == "mmco" else 2), 0


# ------------------------------------------------------------------ the model, traced

_rsh = M.read_slice_header
_deblock = M.deblock
_CUR: "Trace | None" = None


def _read_slice_header(b, idr, ref_idc, sps_tab, pps_tab, pic, active, discard):
    t = _CUR
    if t.scenario:
        h = t.next_h
        t.next_h = None
        if discard and not (idr and h.first_mb == 0):
            return None
    else:
        h = _rsh(b, idr, ref_idc, sps_tab, pps_tab, pic, active, discard)
    if h is not None:
        t.log.append(("hdr", h, idr, ref_idc))
    return h


def _stub_deblock(pic):
    return [], [], []


M.read_slice_header = _read_slice_header


class Trace(M.Model):
    """The model, with what dpb sees of each step logged in order."""

    def __init__(self, scenario: bool):
        self.log: list = []
        self.tag = "between"
        self.scenario = scenario
        self.next_h = None
        self.next_data = None
        super().__init__()

    def _nal(self, unit):
        self.tag = "hdr"
        try:
            super()._nal(unit)
        finally:
            self.tag = "between"

    def _refuse(self, r):
        self.log.append(("refuse", r.code, self.tag, r.why))
        super()._refuse(r)

    def _begin(self, *a):
        self.log.append(("begin", list(self.refs), self.prev_msb))
        self.tag = "begin"
        pic = super()._begin(*a)
        self.log.append(("opened", pic))
        return pic

    def _reflist(self, pic, n, mods):
        self.tag = "reflist"
        lst = super()._reflist(pic, n, mods)
        self.log.append(("rpl", lst))
        return lst

    def _slice_data(self, b, pic, sl):
        self.tag = "data"
        if self.scenario:
            act, k = self.next_data
            if act == "refuse":
                raise M.Refused(k, "scripted: a refusal in the slice data")
            total = pic.W * pic.H
            if act == "part" and pic.done + k < total:
                pic.done += k
            else:
                pic.done = total
                self._finish(pic)
                return
        else:
            super()._slice_data(b, pic, sl)
            if self.pic is not None:
                self.log.append(("send",))
            return
        self.log.append(("send",))

    def _finish(self, pic):
        self.log.append(("pic_end", pic))
        self.tag = "finish"
        n_ev = len(self.events)
        super()._finish(pic)
        ann = self.events[n_ev]
        cur = self.refs[-1] if pic.ref_idc else None
        self.log.append(("marked", pic, cur, ann))
        self.tag = "data"

    def scripted(self, h, idr: bool, ref_idc: int, data):
        """One slice of a scenario: header h, then the slice data's outcome."""
        global _CUR
        _CUR = self
        M._cv = self.cover
        self.next_h, self.next_data = h, data
        self.tag = "hdr"
        try:
            self._slice(None, idr, ref_idc)
        except M.Refused as r:
            self._refuse(r)
        self.tag = "between"

    def refuse_now(self, tag: str):
        self.tag = tag
        self._refuse(M.Refused(9, f"scripted: a refusal elsewhere ({tag})"))
        self.tag = "between"


# ------------------------------------------------------------------ random scenarios

def random_sps(r: random.Random) -> dict:
    poc = r.choice((0, 2))
    W, H = r.randint(1, 4), r.randint(1, 3)
    crop = (r.randint(0, 7), r.randint(0, 7 * W - 7) if W > 1 else 0, r.randint(0, 3), 0) \
        if r.random() < 0.4 else (0, 0, 0, 0)
    if 2 * (crop[0] + crop[1]) >= 16 * W or 2 * (crop[2] + crop[3]) >= 16 * H:
        crop = (0, 0, 0, 0)
    return {"usable": True, "log2_mfn": r.choice((4, 4, 5, 6, 16)), "poc_type": poc,
            "log2_mpl": r.choice((4, 5, 6, 16)) if poc == 0 else 0,
            "max_refs": r.choice((0, 1, 2, 3, 4, 4, 4)), "gaps": 0, "W": W, "H": H, "crop": crop}


def _picnums(m: Trace, curr: int, max_fn: int):
    return [(f, m._picnum(f, curr, max_fn)) for f in m.refs if not f.long]


def random_slice(r: random.Random, m: Trace, spss: list[dict]):
    """(header, idr, ref_idc) for the model's state: the picture it has open, or a new one."""
    pic = m.pic
    if pic is None:
        idr = m.discard or r.random() < 0.1
        if m.discard and r.random() < 0.1:
            idr = False                                   # skipped while discarding
        sps = r.choice(spss) if idr or m.active is None else m.active[1]
        active = (spss.index(sps), dict(sps)) if idr else m.active
        if active is None:
            active = (0, dict(sps))
        max_fn = 1 << sps["log2_mfn"]
        if idr:
            fn = 0
        else:
            u = r.random()
            fn = (m.prev_ref_fn + 1) % max_fn if u < 0.75 else (m.prev_ref_fn if u < 0.93
                                                                   else r.randrange(max_fn))
        ref_idc = r.randint(1, 3) if idr or r.random() < 0.7 else 0
        first_mb = 0
    else:
        idr, sps, active = pic.idr, pic.sps, m.active
        max_fn = 1 << sps["log2_mfn"]
        fn = pic.frame_num if r.random() < 0.9 else r.randrange(max_fn)
        ref_idc = pic.ref_idc if r.random() < 0.9 else r.randint(0, 3)
        first_mb = pic.done
    curr = pic.frame_num if pic is not None else fn
    lsb = 0
    dbot = 0
    if sps["poc_type"] == 0:
        max_lsb = 1 << sps["log2_mpl"]
        u = r.random()
        lsb = (r.randrange(max_lsb) if u < 0.4 else
               (m.prev_lsb + r.randint(-max_lsb // 2 - 2, max_lsb // 2 + 2)) % max_lsb)
        dbot = r.choice((0, 0, r.randint(-8, 8), r.randint(-(1 << 20), 1 << 20)))
    p = r.random() < 0.75
    n_ref = r.choice((1, 1, 2, 3, 4, 5, r.randint(1, 16)))
    mods = []
    if p and r.random() < (0.6 if m.refs else 0.05):
        pred = curr
        for _ in range(r.randint(1, n_ref)):
            u = r.random()
            shorts = _picnums(m, curr, max_fn)
            longs = [f.lt_idx for f in m.refs if f.long]
            if longs and u >= 0.6 and u < 0.85:
                u = 0.7
            elif u < 0.95:
                u = 0.0 if shorts else 0.7
            if u < 0.6 and shorts:
                _, pn = r.choice(shorts)
                if r.random() < 0.04:
                    pn = pn - r.randint(1, 3)
                # the code and value that reach picture number pn from pred
                nw = pn + max_fn if pn < 0 else pn
                if r.random() < 0.5:
                    idc, v = 0, (pred - nw) % max_fn - 1
                else:
                    idc, v = 1, (nw - pred) % max_fn - 1
                if v < 0:
                    idc, v = 1 - idc, max_fn - 1
                pred = nw
                mods.append((idc, v))
            elif u < 0.8:
                v = r.choice(longs) if longs and r.random() < 0.95 else r.randint(0, 6)
                mods.append((2, v))
            else:
                idc, v = r.randrange(2), r.randrange(max_fn)
                pred = (pred - v - 1) % max_fn if idc == 0 else (pred + v + 1) % max_fn
                mods.append((idc, v))
    marking = None
    if ref_idc:
        if idr:
            marking = ("idr", r.randrange(2))
        elif r.random() < 0.45:
            marking = ("window",)
        else:
            ops = []
            mlt = m.max_lt                       # MaxLongTermFrameIdx as the operations so far leave it
            for _ in range(r.choice((0, 1, 1, 2, 3, 5, 16))):
                op = r.choice((1, 1, 2, 3, 3, 4, 5, 6, 6))
                if op in (3, 6) and mlt is None and r.random() < 0.7:
                    ops.append({"op": 4, "max1": r.randint(1, 5)})
                    mlt = ops[-1]["max1"] - 1
                shorts = _picnums(m, curr, max_fn)
                longs = [f.lt_idx for f in m.refs if f.long]
                a = {"op": op}
                if op in (1, 3):
                    if shorts and r.random() < 0.85:
                        a["diff"] = curr - r.choice(shorts)[1] - 1
                    else:
                        a["diff"] = r.choice((r.randrange(max_fn + 2), 2**32 - 2))
                    if a["diff"] < 0:
                        a["diff"] = 0
                if op == 2:
                    a["ltpn"] = r.choice(longs) if longs and r.random() < 0.8 else r.randint(0, 5)
                if op in (3, 6):
                    a["lti"] = (r.randint(0, min(mlt, 4)) if mlt is not None and r.random() < 0.85
                                else r.choice((0, 1, 2, 3, r.randint(0, 6), 2**32 - 2)))
                if op == 4:
                    a["max1"] = r.choice((0, 1, 2, 3, 4, 5, 2**32 - 2))
                    mlt = None if a["max1"] == 0 else a["max1"] - 1
                if op == 5:
                    mlt = None
                ops.append(a)
            ops = ops[:16]
            marking = ("mmco", ops)
    h = M.SliceHeader(first_mb, 0 if p else 2, p, 0, {"cip": 0, "cqo": 0}, sps, active, fn, 0, lsb, dbot, n_ref, mods,
                      marking, 26, 0, 0, 0)
    return h, idr, ref_idc


def scenario(seed: int, n: int) -> Trace:
    r = random.Random(seed)
    m = Trace(scenario=True)
    spss = [random_sps(r) for _ in range(3)]
    for _ in range(n):
        u = r.random()
        if u < 0.02 and m.pic is None:
            m.refuse_now("between")
            continue
        h, idr, ref_idc = random_slice(r, m, spss)
        if u < 0.05:
            m.log.append(("hdr_refused", h, r.randint(0, len(tokens(h)))))
            m.refuse_now("hdr")
            continue
        v = r.random()
        data = (("refuse", r.choice((3, 4, 5, 8, 9, 10))) if v < 0.03 else
                ("part", r.randint(1, 3)) if v < 0.45 else ("whole", 0))
        m.scripted(h, idr, ref_idc, data)
        if m.log and m.log[-1][0] == "marked" and r.random() < 0.05:
            m.refuse_now("after_end")
    return m


def stream_trace(name: str) -> Trace:
    global _CUR
    cfg, s = C.STREAMS[name]
    stream, _ = G.generate(cfg, s)
    m = Trace(scenario=False)
    _CUR = m
    M.deblock = _deblock
    m.decode(stream)
    return m


def describe(e) -> str:
    k = e[0]
    if k == "hdr":
        h = e[1]
        return (f"hdr idr={int(e[2])} ref={e[3]} p={int(h.p)} fn={h.frame_num} lsb={h.lsb} dbot={h.delta_bottom} "
                f"n={h.n_ref} mods={h.mods} marking={h.marking} sps(mfn={h.sps['log2_mfn']} "
                f"poc={h.sps['poc_type']} refs={h.sps['max_refs']})")
    if k == "begin":
        return f"begin refs={[(f.frame_num, f.long, f.lt_idx) for f in e[1]]}"
    if k == "opened":
        return f"opened poc={e[1].poc}"
    if k == "rpl":
        return f"rpl {[None if f is None else (f.frame_num, f.long, f.lt_idx) for f in e[1]]}"
    if k == "marked":
        return f"marked poc={e[3].poc}"
    if k == "refuse":
        return f"refuse {e[1]} at {e[2]}: {e[3]}"
    return k


# ------------------------------------------------------------------ the bench

class Bench:
    def __init__(self, sim: Simulator, rnd: random.Random, cover: Counter):
        self.sim, self.rnd, self.cover = sim, rnd, cover
        self.errors: list[str] = []
        self.t = 0

    def start(self):
        sim = self.sim
        sim.reset(True); sim.step(); sim.reset(False)
        for k in ("hdr_valid", "op_valid", "pic_end", "done", "restart", "pic_ready", "h_p", "h_idr",
                  "h_ref", "h_fn", "h_lsb", "h_dbot", "h_nref", "h_mark", "h_ltrf", "h_sps",
                  "op_mmco", "op_code", "op_a", "op_b"):
            sim.set(k, 0)
        self.ann = deque()                 # announcements expected, in order
        self.done_at = deque()             # cycles at which to pulse done
        self.errs = deque()                # (cycle, code, drop) seen
        self.go_seen = False
        self.offered = None
        self.store_of = {}                 # id(RefFrame) -> (RefFrame, store)
        self.pic_store = {}                # id(Picture) -> (Picture, store)
        self.alloc_refs = set()
        self.cur_pic = None
        self.pic_open = False
        self.hdr_up = False
        self.p_ready = 1.0
        self.stall = 0

    def bad(self, what: str):
        self.errors.append(f"cycle {self.t}: {what}")
        if DEBUG:
            print("MISMATCH", self.errors[-1])

    def cycle(self):
        sim, r = self.sim, self.rnd
        if self.stall:
            self.stall -= 1
            ready = False
        else:
            if r.random() < 0.002:
                self.stall = r.randint(50, 400)
            ready = r.random() < self.p_ready
        sim.set("pic_ready", int(ready))
        pulse = bool(self.done_at) and self.done_at[0] <= self.t
        if pulse:
            self.done_at.popleft()
        sim.set("done", int(pulse))
        st = sim.peek("dpb_state")
        if st == D.BEGIN:
            pend = sim.get("pic_store") if sim.get("pic_valid") else None
            want = min(s for s in range(6) if s not in self.alloc_refs and s != pend)
        if st == D.IDLE and sim.get("hdr_valid") and sim.peek("dpb_phase") == D.FIN:
            self.cover["a header waits for the announcement"] += 1
        err = sim.get("err_valid")
        if err:
            self.errs.append((self.t, sim.get("err_code"), sim.get("drop")))
        if sim.get("go"):
            self.go_seen = True
        if sim.get("pic_valid"):
            got = tuple(sim.get(f) for f in PIC)
            if self.offered is not None and got != self.offered:
                self.bad(f"the announcement changed while offered: {self.offered} -> {got}")
            if ready:
                if not self.ann:
                    self.bad(f"an announcement the model does not make: {got}")
                else:
                    want_a = self.ann.popleft()
                    if got != want_a:
                        self.bad(f"announcement {got}, the model's {want_a}")
                    self.cover["announced"] += 1
                    if self.stall_seen:
                        self.cover["announced after pic_ready held low"] += 1
                self.offered = None
                self.stall_seen = False
            else:
                self.offered = got
                self.stall_seen = getattr(self, "stall_seen", False) or self.stall > 0
        sim.step()
        self.t += 1
        if st == D.BEGIN and not err:
            got_s = sim.peek("dpb_p_store")
            if got_s != want:
                self.bad(f"the picture took store {got_s}, the lowest free is {want}")
            if self.cur_pic is not None:
                self.pic_store[id(self.cur_pic)] = (self.cur_pic, got_s)
            self.cover["store", got_s] += 1

    def idle(self, k: int):
        for _ in range(k):
            self.cycle()

    def gap(self):
        r = self.rnd.random()
        self.idle(0 if r < 0.5 else self.rnd.randint(1, 3) if r < 0.9 else self.rnd.randint(4, 30))

    def send_tokens(self, toks):
        sim = self.sim
        for mm, code, a, b in toks:
            self.gap()
            sim.set("op_valid", 1)
            sim.set("op_mmco", mm); sim.set("op_code", code)
            sim.set("op_a", a); sim.set("op_b", b)
            for _ in range(200):
                took = sim.get("op_ready")
                self.cycle()
                if took:
                    break
            else:
                self.bad("a token never taken")
            sim.set("op_valid", 0)

    def present(self, h, idr: bool, ref_idc: int):
        sim = self.sim
        kind, ltrf = mark_kind(h, ref_idc)
        vals = dict(h_p=int(h.p), h_idr=int(idr), h_ref=ref_idc, h_fn=h.frame_num, h_lsb=h.lsb,
                    h_dbot=h.delta_bottom & 0xFFFFFFFF, h_nref=h.n_ref - 1 if h.p else 0, h_mark=kind,
                    h_ltrf=ltrf, h_sps=sps_word(h.active[1]))
        for k, v in vals.items():
            sim.set(k, v)
        sim.set("hdr_valid", 1)
        self.hdr_up = True
        self.go_seen = False

    def end_header(self):
        if self.hdr_up:
            self.gap()
            self.sim.set("hdr_valid", 0)
            self.hdr_up = False
            self.cycle()

    def wait_go(self):
        for _ in range(20000):
            if self.go_seen or self.errs:
                break
            self.cycle()
        if self.errs:
            t, code, _ = self.errs.popleft()
            self.bad(f"refused with class {code} where the model goes on")
            return False
        if not self.go_seen:
            self.bad("no go")
            return False
        return True

    def wait_err(self, code: int, drop: bool, no_go: bool = True):
        for _ in range(20000):
            if self.errs:
                break
            self.cycle()
        if not self.errs:
            self.bad(f"no refusal where the model refuses with class {code}")
            return
        t, got, dr = self.errs.popleft()
        if got != code or bool(dr) != drop:
            self.bad(f"refused with class {got} (drop {dr}), the model's class {code} (drop {int(drop)})")
        if no_go and self.go_seen:
            self.bad("go for a slice the model refuses")

    def restart(self, drop: bool):
        sim = self.sim
        sim.set("restart", 1)
        dr = sim.get("drop")
        if bool(dr) != drop:
            self.bad(f"drop {dr} at a restart, want {int(drop)}")
        st = sim.peek("dpb_state")
        self.cover["restart in", D.NAMES[st]] += 1
        self.cycle()
        sim.set("restart", 0)

    def ref_store(self, f) -> int:
        return self.store_of[id(f)][1]

    def play(self, log: list):
        sim, r = self.sim, self.rnd
        self.stall_seen = False
        i = 0
        while i < len(log):
            e = log[i]
            kind = e[0]
            if DEBUG:
                print(self.t, describe(e), "| state", D.NAMES[sim.peek("dpb_state")], "phase",
                      sim.peek("dpb_phase"), "refs", sim.peek("dpb_nrefs"))
            if kind == "hdr":
                _, h, idr, ref_idc = e
                self.end_header()
                self.gap()
                self.send_tokens(tokens(h))
                self.gap()
                self.present(h, idr, ref_idc)
                self.cover["mods", min(len(h.mods), 3)] += 1
            elif kind == "hdr_refused":
                _, h, k = e
                self.end_header()
                self.send_tokens(tokens(h)[:k])
            elif kind == "begin":
                _, refs, _ = e
                self.alloc_refs = {self.ref_store(f) for f in refs}
                self.cur_pic = None
            elif kind == "opened":
                self.cur_pic = e[1]
                self.pic_open = True
                self.cover["poc_type", e[1].sps["poc_type"]] += 1
            elif kind == "rpl":
                if not self.wait_go():
                    return
                lst = e[1]
                want = [(8 | self.ref_store(f)) if f is not None else 0 for f in lst]
                want += [0] * (16 - len(want))
                got = sim.get("rpl")
                got = [(got >> (4 * q)) & 15 for q in range(16)]
                if got != want:
                    self.bad(f"RefPicList0 {got}, the model's {want}")
                if any(f is not None and f.long for f in lst):
                    self.cover["a long-term frame in the list"] += 1
            elif kind == "send":
                if not self.wait_go():
                    return
                self.idle(r.randint(0, 20))
                self.end_header()
            elif kind == "pic_end":
                if not self.wait_go():
                    return
                self.idle(r.randint(0, 20))
                if r.random() < 0.3:
                    self.end_header()
                sim.set("pic_end", 1)
                self.cycle()
                sim.set("pic_end", 0)
                self.pic_open = False
                if r.random() < 0.7:
                    self.end_header()
            elif kind == "marked":
                _, pic, cur, ann = e
                store = self.pic_store[id(pic)][1]
                if cur is not None:
                    self.store_of[id(cur)] = (cur, store)
                w = (store, ann.width, ann.height, *ann.crop, ann.poc & 0xFFFFFFFF, int(ann.idr))
                self.ann.append(w)
                self.done_at.append(self.t + r.choice((1, 2, r.randint(3, 60), r.randint(60, 900))))
                self.done_at = deque(sorted(self.done_at))
                mk = pic.marking
                self.cover["marking", mk[0] if mk else "none"] += 1
                if mk and mk[0] == "mmco":
                    for a in mk[1]:
                        self.cover["mmco", a["op"]] += 1
            elif kind == "refuse":
                _, code, tag, why = e
                self.cover["refuse", tag] += 1
                if tag == "begin":
                    self.wait_err(code, False)
                    self.end_header()
                elif tag in ("reflist", "finish"):
                    self.wait_err(code, True, tag == "reflist")
                    self.pic_open = False
                    self.end_header()
                    if tag == "finish":
                        self.cover["refused marking", "too many" if why[0].isdigit() else why.split(" ")[0]] += 1
                elif tag == "data":
                    if not self.wait_go():
                        return
                    self.idle(r.randint(0, 10))
                    self.restart(True)
                    self.pic_open = False
                    self.end_header()
                elif tag == "after_end":
                    self.idle(r.randint(0, 3))
                    self.restart(False)
                    self.end_header()
                else:                        # hdr, between, the end of a stream
                    self.end_header()
                    self.gap()
                    self.restart(self.pic_open)
                    self.pic_open = False
            i += 1
        self.end_header()
        for _ in range(20000):
            if not self.ann and not self.done_at:
                break
            self.cycle()
        self.idle(50)
        if self.ann:
            self.bad(f"{len(self.ann)} announcements never made")
        if self.errs:
            self.bad(f"refusals the model does not make: {list(self.errs)}")


def run(sim, log, seed, cover, label) -> int:
    b = Bench(sim, random.Random(seed), cover)
    b.start()
    b.p_ready = random.Random(seed).choice((1.0, 0.5, 0.1))
    b.play(log)
    pics = sum(1 for e in log if e[0] == "marked")
    refs = sum(1 for e in log if e[0] == "refuse")
    print(f"{label}: {sum(1 for e in log if e[0] == 'hdr')} headers, {pics} pictures, {refs} refusals, "
          f"{b.t} cycles, {len(b.errors)} errors")
    for x in b.errors[:5]:
        print("  ", x)
    return len(b.errors), b.t


OUTCOMES = ([("refuse", t) for t in ("begin", "reflist", "finish", "data", "hdr", "between", "after_end")]
            + [("mmco", o) for o in range(1, 7)] + [("marking", k) for k in ("idr", "window", "mmco", "none")]
            + [("store", s) for s in range(6)] + [("poc_type", 0), ("poc_type", 2)]
            + [("mods", k) for k in range(4)]
            + [("restart in", s) for s in ("IDLE", "GO", "MARK")]
            + ["a header waits for the announcement", "a long-term frame in the list",
               "announced after pic_ready held low"]
            + [("refused marking", w) for w in ("operation", "a", "the", "too many")])


def main(argv):
    seed, n = int(argv[1]), int(argv[2])
    names = argv[3:]
    sim = Simulator(D.Dpb(), with_reset=Reset.sync())
    cover = Counter()
    bad = cycles = 0
    for k in range(n):
        M.deblock = _stub_deblock
        m = scenario(seed * 1000 + k, 160)
        e, t = run(sim, m.log, seed * 1000 + k, cover, f"scenario {seed}/{k}")
        bad += e
        cycles += t
    for j, name in enumerate(names):
        m = stream_trace(name)
        e, t = run(sim, m.log, seed * 7919 + j, cover, name)
        bad += e
        cycles += t
    missing = [o for o in OUTCOMES if cover[o] == 0]
    print(f"dpb: {cycles} cycles, {bad} errors, {len(missing)} outcomes not reached")
    if missing:
        print("  not reached:", missing)
    if DEBUG:
        for k_, v in sorted(cover.items(), key=str):
            print("  ", k_, v)
    return 1 if bad or missing else 0


if __name__ == "__main__":
    if "-v" in sys.argv:
        sys.argv.remove("-v")
        DEBUG = True
    sys.exit(main(sys.argv))
