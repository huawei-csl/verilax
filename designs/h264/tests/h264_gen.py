"""VER-STREAM-001's generator: byte streams this repository may redistribute.

Not a good encoder, a thorough one. It never looks at a sample: it chooses
syntax at random — slice layouts, macroblock types, prediction modes,
coefficients, motion vector differences, list modifications, marking
operations — inside the constraints the standard puts on a conforming stream,
and writes it. What a decoder makes of the stream is the golden model's
business and, independently, `ffmpeg`'s (VER-XDEC-001).

To keep the stream conforming it tracks what the syntax depends on and nothing
more: which neighbours are available, each 4x4 block's TotalCoeff (nC), the
Intra_4x4 modes (their prediction), the reference frames and their marking
(list modifications and memory management operations), frame_num and the
picture order count. It also holds every coefficient block to the 16-bit range
the standard requires of the inverse transforms' inputs and intermediates for
8-bit video, so a decoder that keeps them in 16 bits decodes the same frames —
less 32 at the top for the 4x4 transform, where ffmpeg adds its rounding term
in 16 bits: a stream with an output of 32744 is conforming and ffmpeg decodes
it wrong (block_fits). For the same reason it writes no non-reference picture
straight after one with marking operation 5 under POC type 0, and puts
operation 6 last in a marking list (Gen.picture, Gen.choose_marking).
It does not track motion vectors: their differences are small, with rare large
jumps, and a stream whose vectors leave DEC-SCOPE-002's range is refused by the
model and fails the corpus check rather than passing unseen.

It is written from the same clauses as the model, and the code tables come from
the same reader (h264_ndf), so a misreading the two share passes here; VER-XDEC-001
is what catches one.

    stream, meta = generate(Config(...), seed)

Stdlib only.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

import h264_ndf as ndf
from h264_stream import BitWriter, nal, pps as write_pps, sps as write_sps

ZIGZAG = ndf.zigzag()
LUMA_BLK = ndf.block_positions()["luma"]
CHROMA_BLK = ndf.block_positions()["chroma"]
BLK_AT = {xy: i for i, xy in enumerate(LUMA_BLK)}
V = ndf.dequant_v()
QPC = ndf.qpc()

CT_ENC = {col: {v: c for c, v in t.items()} for col, t in ndf.coeff_token().items()}
TZ_ENC = {k: {v: c for c, v in t.items()} for k, t in ndf.total_zeros().items()}
RB_ENC = {k: {v: c for c, v in t.items()} for k, t in ndf.run_before().items()}
CBP_ENC = {k: {cbp: n for n, cbp in enumerate(t)} for k, t in ndf.coded_block_pattern().items()}

# What each prediction mode reads: A left, B above, D above-left (C, above-right,
# is substituted when missing and never makes a mode unusable).
I4_NEEDS = {0: "B", 1: "A", 2: "", 3: "B", 4: "ABD", 5: "ABD", 6: "ABD", 7: "B", 8: "A"}
I16_NEEDS = {0: "B", 1: "A", 2: "", 3: "ABD"}
ICH_NEEDS = {0: "", 1: "A", 2: "B", 3: "ABD"}


@dataclass
class Config:
    W: int = 11
    H: int = 9
    frames: int = 6
    poc_type: int = 2
    log2_mfn: int = 4
    log2_mpl: int = 4
    max_refs: int = 2
    crop: tuple = (0, 0, 0, 0)
    level: int = 30
    pps: list = field(default_factory=lambda: [dict()])   # each: init_qp cqo dfc cip nrl0
    p_idr: float = 0.1          # a later picture is IDR
    p_nonref: float = 0.2       # a non-IDR picture has nal_ref_idc 0
    p_mmco: float = 0.3         # a reference picture marks by operations, not the window
    p_lt_idr: float = 0.3       # an IDR picture is marked long-term
    max_slices: int = 3
    p_islice: float = 0.15      # a slice of a non-IDR picture is an I slice
    p_skip: float = 0.3
    intra_in_p: float = 0.15
    p_pcm: float = 0.03
    p_i16: float = 0.4          # of the intra macroblocks that are not I_PCM
    qp: tuple = (0, 51)         # the QPY a macroblock with a residual picks from
    p_lowqp: float = 0.2        # ... or from 0 .. 8, where large levels fit
    p_coded: float = 0.7        # a coded block has coefficients
    scale: float = 3.0          # level magnitudes
    p_ramp: float = 0.25        # a coded block aims at one (level_prefix, suffixLength)
    mvd: int = 12               # quarter samples
    p_bigmvd: float = 0.02
    p_override: float = 0.5     # num_ref_idx_active_override_flag
    p_mods: float = 0.4         # ref_pic_list_modification_flag_l0
    p_dfc_off: float = 0.5      # with dfc, offsets at the extremes
    # Restrictions, all off by default (and drawing nothing from the random
    # sequence when off, so every stream the defaults give is unchanged): the P
    # mb_types and sub_mb_types drawn from, and a fixed disable_deblocking_filter_idc.
    mb_types: tuple = ()
    sub_types: tuple = ()
    idc: int = -1


@dataclass(eq=False)
class _Ref:
    fn: int
    long: bool = False
    lti: int = 0


class _Mb:
    __slots__ = ("kind", "intra", "modes", "tc", "tc_c")

    def __init__(self, kind: str, intra: bool):
        self.kind, self.intra = kind, intra
        self.modes = [2] * 16
        self.tc = [0] * 16
        self.tc_c = [[0] * 4, [0] * 4]


def _bits(w: BitWriter, code: str):
    for ch in code:
        w.bits.append(1 if ch == "1" else 0)


# ------------------------------------------------------- CAVLC, written

def write_level(w: BitWriter, level: int, suffix: int, plus2: bool) -> int:
    """One level after the trailing ones (DEC-LVL-001, inverted); the next suffixLength."""
    code = 2 * level - 2 if level > 0 else -2 * level - 1
    if plus2:
        code -= 2
    if suffix == 0:
        if code < 14:
            prefix, size, rest = code, 0, 0
        elif code < 30:
            prefix, size, rest = 14, 4, code - 14
        else:
            prefix, size, rest = 15, 12, code - 30
    elif code < (15 << suffix):
        prefix, size, rest = code >> suffix, suffix, code & ((1 << suffix) - 1)
    else:
        prefix, size, rest = 15, 12, code - (15 << suffix)
    if not 0 <= rest < (1 << size) and size or code < 0:
        raise ValueError(f"level {level} does not fit suffixLength {suffix}")
    w.u(prefix, 0).u(1, 1)
    if size:
        w.u(size, rest)
    return _next_suffix(level, suffix)


def _next_suffix(level: int, suffix: int) -> int:
    if suffix == 0:
        suffix = 1
    if abs(level) > (3 << (suffix - 1)) and suffix < 6:
        suffix += 1
    return suffix


def write_block(w: BitWriter, lst: list[int], nc: int, n: int) -> int:
    """DEC-BLK-001, inverted: n coefficients in list order; returns TotalCoeff."""
    nz = [(i, v) for i, v in enumerate(lst) if v]
    tc = len(nz)
    t1 = 0
    for _, v in reversed(nz):
        if abs(v) != 1 or t1 == 3:
            break
        t1 += 1
    col = "-1" if nc < 0 else "0" if nc < 2 else "2" if nc < 4 else "4" if nc < 8 else "8"
    _bits(w, CT_ENC[col][(t1, tc)])
    if tc == 0:
        return 0
    levels = [v for _, v in reversed(nz)]
    for v in levels[:t1]:
        w.u(1, 1 if v < 0 else 0)
    suffix = 1 if tc > 10 and t1 < 3 else 0
    for i in range(t1, tc):
        suffix = write_level(w, levels[i], suffix, i == t1 and t1 < 3)
    tz = nz[-1][0] + 1 - tc
    if tc < n:
        _bits(w, TZ_ENC[(4 if n == 4 else 16, tc)][tz])
    pos = [i for i, _ in reversed(nz)]
    left = tz
    for k in range(tc - 1):
        if left <= 0:
            break
        run = pos[k] - pos[k + 1] - 1
        _bits(w, RB_ENC[left][run])
        left -= run
    return tc


# ------------------------------------------------- the 16-bit range (8-bit video)

def _ok(v: int) -> bool:
    return -32768 <= v <= 32767


def _ok_t(v: int) -> bool:
    """An inverse transform's value: 32 short of the top, since a decoder that
    adds the rounding term (+32, DEC-IT-001) in 16 bits, as ffmpeg's vector code
    does, wraps above 32735 where the standard's arithmetic does not."""
    return -32768 <= v <= 32767 - 32


def _pass(x0, x1, x2, x3):
    e = (x0 + x2, x0 - x2, (x1 >> 1) - x3, x1 + (x3 >> 1))
    return e, (e[0] + e[3], e[1] + e[2], e[1] - e[2], e[0] - e[3])


def _v(qp: int, r: int, c: int) -> int:
    row = V[qp % 6]
    return row[0] if r % 2 == 0 and c % 2 == 0 else row[1] if r % 2 and c % 2 else row[2]


def block_fits(raster: list[int], qp: int, dc=None) -> bool:
    """The scaled coefficients and every intermediate of the 4x4 inverse
    transform inside 16 bits; `dc`, when given, is position (0, 0) already scaled."""
    k = qp // 6
    d = [[(raster[4 * r + c] * _v(qp, r, c)) << k for c in range(4)] for r in range(4)]
    if dc is not None:
        d[0][0] = dc
    vals = [v for row in d for v in row]
    rows = []
    for row in d:
        e, f = _pass(*row)
        vals += e + f
        rows.append(f)
    for c in range(4):
        e, h = _pass(rows[0][c], rows[1][c], rows[2][c], rows[3][c])
        vals += e + h
    return all(map(_ok_t, vals))


def luma_dc_scaled(lst: list[int], qp: int):
    """The Intra_16x16 DC transform and scaling; None when it leaves 16 bits."""
    c = [[0] * 4 for _ in range(4)]
    for k, v in enumerate(lst):
        c[ZIGZAG[k] // 4][ZIGZAG[k] % 4] = v
    h = ((1, 1, 1, 1), (1, 1, -1, -1), (1, -1, -1, 1), (1, -1, 1, -1))
    t = [[sum(h[i][m] * c[m][j] for m in range(4)) for j in range(4)] for i in range(4)]
    f = [[sum(t[i][m] * h[m][j] for m in range(4)) for j in range(4)] for i in range(4)]
    k = qp // 6
    dc = [[(f[r][q] * V[qp % 6][0] * (1 << (k + 4)) + 32) >> 6 for q in range(4)] for r in range(4)]
    if not all(_ok(v) for m in (c, t, f, dc) for row in m for v in row):
        return None
    return dc


def chroma_dc_scaled(lst: list[int], qpc: int):
    c0, c1, c2, c3 = lst
    f = (c0 + c1 + c2 + c3, c0 - c1 + c2 - c3, c0 + c1 - c2 - c3, c0 - c1 - c2 + c3)
    dc = [(x * V[qpc % 6][0] * (1 << (qpc // 6))) >> 1 for x in f]
    if not all(_ok(v) for v in list(lst) + list(f) + dc):
        return None
    return dc


def _raster(lst: list[int], first: int) -> list[int]:
    out = [0] * 16
    for k, v in enumerate(lst):
        out[ZIGZAG[k + first]] = v
    return out


# ------------------------------------------------------------- the generator

class Gen:
    def __init__(self, cfg: Config, seed: int):
        self.c = cfg
        self.r = random.Random(seed)
        self.max_fn = 1 << cfg.log2_mfn
        self.limit = max(cfg.max_refs, 1)
        self.refs: list[_Ref] = []
        self.max_lt = None
        self.prev_ref_fn = 0
        self.idr_id = 0
        self.poc = 0
        self.prev_nonref = False
        self.prev_mmco5 = False
        self.ref_age: dict[int, int] = {}
        self.meta: list[dict] = []

    # ----------------------------------------------------------- the stream

    def stream(self) -> bytes:
        c = self.c
        out = bytearray(write_sps(c.W, c.H, log2_mfn=c.log2_mfn, poc_type=c.poc_type,
                                  log2_mpl=c.log2_mpl, max_refs=c.max_refs, crop=c.crop,
                                  level=c.level))
        self.pps = []
        for i, p in enumerate(c.pps):
            q = dict(init_qp=0, cqo=0, dfc=1, cip=0, nrl0=0)
            q.update(p)
            self.pps.append(q)
            out += write_pps(pid=i, init_qp=q["init_qp"], cqo=q["cqo"], dfc=q["dfc"],
                             cip=q["cip"], nrl0=q["nrl0"])
        for k in range(c.frames):
            out += self.picture(k == 0 or self.r.random() < c.p_idr)
        return bytes(out)

    def picture(self, idr: bool) -> bytes:
        c, r = self.c, self.r
        # Never two non-reference pictures in a row (type 2 would give them one
        # POC), and none straight after operation 5 with type 0: ffmpeg then takes
        # prevPicOrderCntLsb from before the reset, so its POC and output order
        # differ from the standard's although every sample is the same.
        nonref = (not idr and r.random() < c.p_nonref and not self.prev_nonref
                  and not (self.prev_mmco5 and c.poc_type == 0))
        ref_idc = 0 if nonref else 3 if idr else r.choice((1, 2, 3))
        fn = 0 if idr else (self.prev_ref_fn + 1) % self.max_fn
        if idr:
            self.poc = 0
            self.idr_id = (self.idr_id + 1) % 65536
        else:
            self.poc += r.randint(1, 3)
        lsb = self.poc % (1 << c.log2_mpl)
        pid = r.randrange(len(self.pps))
        pp = self.pps[pid]
        marking = None
        if ref_idc:
            marking = (("idr", int(r.random() < c.p_lt_idr)) if idr else self.choose_marking(fn))
        total = c.W * c.H
        k = r.randint(1, min(c.max_slices, total))
        cuts = sorted(r.sample(range(1, total), k - 1)) if k > 1 else []
        bounds = list(zip([0] + cuts, cuts + [total]))
        types = ["I" if idr or r.random() < c.p_islice else "P" for _ in bounds]
        same = len(set(types)) == 1 and r.random() < 0.5
        self.mbs: list[_Mb | None] = [None] * total
        out = bytearray()
        for (first, end), t in zip(bounds, types):
            w = BitWriter()
            sl = self.slice_header(w, first, t == "P", same, idr, ref_idc, fn, lsb, pid, pp, marking)
            self.slice_data(w, sl, first, end)
            out += nal(ref_idc, 5 if idr else 1, w.trailing())
        mmco5 = bool(marking and marking[0] == "mmco" and any(a["op"] == 5 for a in marking[1]))
        self.meta.append(dict(idr=idr, mmco5=mmco5, ref=bool(ref_idc), slices=len(bounds)))
        if ref_idc:
            self.mark(idr, fn, marking)
            self.prev_ref_fn = 0 if mmco5 else fn
        if mmco5:
            self.poc = 0
        self.prev_nonref = nonref
        self.prev_mmco5 = mmco5
        return bytes(out)

    # ------------------------------------------------- reference marking

    def _picnum(self, f: _Ref, curr: int) -> int:
        return f.fn - self.max_fn if f.fn > curr else f.fn

    def choose_marking(self, curr: int):
        r = self.r
        shorts = [f for f in self.refs if not f.long]
        stale = [f for f in shorts if (curr - f.fn) % self.max_fn >= self.max_fn // 2]
        window_ok = (len(self.refs) < self.limit or shorts) and not stale
        if window_ok and r.random() >= self.c.p_mmco:
            return ("window",)
        if r.random() < 0.08:
            return ("mmco", [{"op": 5}])
        refs = list(self.refs)
        max_lt = self.max_lt
        ops = []

        def drop_short(f):
            ops.append({"op": 1, "diff": curr - self._picnum(f, curr) - 1})
            refs.remove(f)

        for f in stale:
            drop_short(f)
        wanted = r.sample([1, 2, 3, 4, 6], r.randint(1, 3))
        if 4 in wanted and r.random() < 0.7:          # an index ceiling first, so 3 and 6 can use it
            wanted.remove(4)
            wanted.insert(0, 4)
        for op in wanted:
            sh = [f for f in refs if not f.long]
            lo = [f for f in refs if f.long]
            if op == 1 and sh:
                drop_short(r.choice(sh))
            elif op == 2 and lo:
                f = r.choice(lo)
                ops.append({"op": 2, "ltpn": f.lti})
                refs.remove(f)
            elif op == 3 and sh and max_lt is not None:
                f = r.choice(sh)
                lti = r.randint(0, max_lt)
                ops.append({"op": 3, "diff": curr - self._picnum(f, curr) - 1, "lti": lti})
                refs = [g for g in refs if not (g.long and g.lti == lti)]
                i = refs.index(f)
                refs[i] = _Ref(f.fn, True, lti)
            elif op == 4:
                m1 = r.randint(0, self.limit)
                ops.append({"op": 4, "max1": m1})
                max_lt = None if m1 == 0 else m1 - 1
                refs = [g for g in refs if not (g.long and (max_lt is None or g.lti > max_lt))]
        while len(refs) + 1 > self.limit:
            sh = [f for f in refs if not f.long]
            if sh:
                drop_short(r.choice(sh))
            else:
                f = r.choice(refs)
                ops.append({"op": 2, "ltpn": f.lti})
                refs.remove(f)
        # Operation 6 last: an operation 3 or 4 after it could unmark the current
        # picture itself, which leaves it a reference picture marked as none.
        if 6 in wanted and max_lt is not None:
            ops.append({"op": 6, "lti": r.randint(0, max_lt)})
        if not ops:
            return ("window",) if window_ok else ("mmco", [{"op": 5}])
        return ("mmco", ops)

    def mark(self, idr: bool, curr: int, marking):
        cur = _Ref(curr)
        if idr:
            self.refs = []
            if marking[1]:
                cur.long, cur.lti, self.max_lt = True, 0, 0
            else:
                self.max_lt = None
        elif marking[0] == "window":
            shorts = [f for f in self.refs if not f.long]
            if len(self.refs) >= self.limit:
                self.refs.remove(min(shorts, key=lambda f: self._picnum(f, curr)))
        else:
            for a in marking[1]:
                op = a["op"]
                if op in (1, 3):
                    pn = curr - (a["diff"] + 1)
                    f = next(f for f in self.refs if not f.long and self._picnum(f, curr) == pn)
                    if op == 1:
                        self.refs.remove(f)
                    else:
                        self.refs = [g for g in self.refs if not (g.long and g.lti == a["lti"])]
                        f.long, f.lti = True, a["lti"]
                elif op == 2:
                    self.refs.remove(next(f for f in self.refs if f.long and f.lti == a["ltpn"]))
                elif op == 4:
                    self.max_lt = None if a["max1"] == 0 else a["max1"] - 1
                    self.refs = [g for g in self.refs
                                 if not (g.long and (self.max_lt is None or g.lti > self.max_lt))]
                elif op == 5:
                    self.refs, self.max_lt = [], None
                    cur.fn = 0
                elif op == 6:
                    self.refs = [g for g in self.refs if not (g.long and g.lti == a["lti"])]
                    cur.long, cur.lti = True, a["lti"]
        self.refs.append(cur)
        assert len(self.refs) <= self.limit

    # ------------------------------------------------------- slice header

    def slice_header(self, w, first, p, same, idr, ref_idc, fn, lsb, pid, pp, marking):
        c, r = self.c, self.r
        w.ue(first).ue((0 if p else 2) + (5 if same else 0)).ue(pid).u(c.log2_mfn, fn)
        if idr:
            w.ue(self.idr_id)
        if c.poc_type == 0:
            w.u(c.log2_mpl, lsb)
        n_ref = pp["nrl0"] + 1
        mods = []
        if p:
            if r.random() < c.p_override:
                n_ref = r.randint(1, 16)
                w.u(1, 1).ue(n_ref - 1)
            else:
                w.u(1, 0)
            if r.random() < c.p_mods:
                w.u(1, 1)
                pred = fn
                for _ in range(r.randint(1, n_ref)):
                    f = r.choice(self.refs)
                    if f.long:
                        w.ue(2).ue(f.lti)
                        mods.append(2)
                        continue
                    idc = r.randrange(2)
                    d = (pred - f.fn) if idc == 0 else (f.fn - pred)
                    v = d % self.max_fn - 1
                    w.ue(idc).ue(self.max_fn - 1 if v < 0 else v)
                    pred = f.fn
                    mods.append(idc)
                w.ue(3)
            else:
                w.u(1, 0)
        if ref_idc:
            if idr:
                w.u(1, 0).u(1, marking[1])
            elif marking[0] == "window":
                w.u(1, 0)
            else:
                w.u(1, 1)
                for a in marking[1]:
                    w.ue(a["op"])
                    if a["op"] in (1, 3):
                        w.ue(a["diff"])
                    if a["op"] == 2:
                        w.ue(a["ltpn"])
                    if a["op"] in (3, 6):
                        w.ue(a["lti"])
                    if a["op"] == 4:
                        w.ue(a["max1"])
                w.ue(0)
        qp = r.randint(*c.qp) if r.random() > c.p_lowqp else r.randint(0, 8)
        w.se(qp - 26 - pp["init_qp"])
        if pp["dfc"]:
            idc = c.idc if c.idc >= 0 else r.randrange(3)
            w.ue(idc)
            if idc != 1:
                for _ in range(2):
                    w.se(r.choice((-6, 6)) if r.random() < c.p_dfc_off else r.randint(-6, 6))
        return dict(p=p, first=first, n_ref=n_ref, n_real=min(n_ref, len(self.refs)),
                    qp=qp, cip=pp["cip"], cqo=pp["cqo"])

    # --------------------------------------------------------- slice data

    def slice_data(self, w, sl, first, end):
        c, r = self.c, self.r
        self.qp_pred = sl["qp"]
        run = 0
        for a in range(first, end):
            self.addr = a
            if sl["p"] and r.random() < c.p_skip:
                self.mbs[a] = _Mb("SKIP", False)
                run += 1
                continue
            if sl["p"]:
                w.ue(run)
                run = 0
            self.macroblock(w, sl, a)
        if run:
            w.ue(run)

    def _mb_at(self, sl, mbx, mby):
        c = self.c
        if 0 <= mbx < c.W and 0 <= mby < c.H:
            a = mby * c.W + mbx
            if sl["first"] <= a < self.addr:
                return self.mbs[a]
        return None

    def _nb(self, sl, cur, xn, yn, size=16):
        if 0 <= xn < size and 0 <= yn < size:
            return cur, xn, yn
        if yn >= size or (xn >= size and yn >= 0):
            return None, 0, 0
        dx = -1 if xn < 0 else (1 if xn >= size else 0)
        m = self._mb_at(sl, self.mbx + dx, self.mby + (-1 if yn < 0 else 0))
        return m, xn % size, yn % size

    def _usable(self, sl, m) -> bool:
        """For intra prediction: present, and intra if constrained_intra_pred."""
        return m is not None and (m.intra or not (sl["cip"] and sl["p"]))

    def _mb_edges(self, sl) -> str:
        cur = None
        return "".join(n for n, (xn, yn) in (("A", (-1, 0)), ("B", (0, -1)), ("D", (-1, -1)))
                       if self._usable(sl, self._nb(sl, cur, xn, yn)[0]))

    def _nc(self, sl, cur, x, y, plane):
        size = 16 if plane is None else 8
        ns = []
        for xn, yn in ((x - 1, y), (x, y - 1)):
            m, bx, by = self._nb(sl, cur, xn, yn, size)
            if m is None:
                continue
            if m.kind == "SKIP":
                ns.append(0)
            elif m.kind == "PCM":
                ns.append(16)
            elif plane is None:
                ns.append(m.tc[BLK_AT[(bx - bx % 4, by - by % 4)]])
            else:
                ns.append(m.tc_c[plane][(by // 4) * 2 + bx // 4])
        return (ns[0] + ns[1] + 1) >> 1 if len(ns) == 2 else ns[0] if ns else 0

    def _pick_qp(self, sl) -> int:
        c, r = self.c, self.r
        qp = r.randint(0, 8) if r.random() < c.p_lowqp else r.randint(*c.qp)
        delta = (qp - self.qp_pred + 26) % 52 - 26
        return delta

    def macroblock(self, w, sl, a):
        c, r = self.c, self.r
        self.mbx, self.mby = a % c.W, a // c.W
        p = sl["p"]
        if p and r.random() >= c.intra_in_p:
            return self.inter_mb(w, sl, a)
        base = 5 if p else 0
        if r.random() < c.p_pcm:
            m = self.mbs[a] = _Mb("PCM", True)
            m.tc, m.tc_c = [16] * 16, [[16] * 4, [16] * 4]
            w.ue(base + 25).align_zero()
            flat = r.random() < 0.3
            v0 = r.randrange(256)
            for _ in range(384):
                w.u(8, v0 if flat else r.randrange(256))
            return
        edges = self._mb_edges(sl)
        chroma = r.choice([m for m, need in ICH_NEEDS.items() if all(n in edges for n in need)])
        if r.random() < c.p_i16:
            mode = r.choice([m for m, need in I16_NEEDS.items() if all(n in edges for n in need)])
            cbp_c = r.randrange(3)
            cbp_l = 15 if r.random() < 0.5 else 0
            m = self.mbs[a] = _Mb("I16", True)
            w.ue(base + 1 + mode + 4 * cbp_c + (12 if cbp_l else 0))
            w.ue(chroma)
            delta = self._pick_qp(sl)
            w.se(delta)
            self.qp_pred = (self.qp_pred + delta + 52) % 52
            self.residual(w, sl, m, cbp_l, cbp_c, i16=True)
            return
        m = self.mbs[a] = _Mb("I4", True)
        w.ue(base)
        for blk in range(16):
            bx, by = LUMA_BLK[blk]
            have = "".join(n for n, (xn, yn) in (("A", (bx - 1, by)), ("B", (bx, by - 1)),
                                                 ("D", (bx - 1, by - 1)))
                           if self._usable(sl, self._nb(sl, m, xn, yn)[0]))
            mode = r.choice([k for k, need in I4_NEEDS.items() if all(n in have for n in need)])
            m.modes[blk] = mode
            pred = self._i4_pred_mode(sl, m, bx, by)
            if mode == pred:
                w.u(1, 1)
            else:
                w.u(1, 0).u(3, mode if mode < pred else mode - 1)
        w.ue(chroma)
        cbp = r.randrange(48)
        cbp_l, cbp_c = cbp % 16, cbp // 16
        w.ue(CBP_ENC["intra"][cbp])
        if cbp:
            delta = self._pick_qp(sl)
            w.se(delta)
            self.qp_pred = (self.qp_pred + delta + 52) % 52
        self.residual(w, sl, m, cbp_l, cbp_c, i16=False)

    def _i4_pred_mode(self, sl, m, bx, by) -> int:
        modes = []
        for xn, yn in ((bx - 1, by), (bx, by - 1)):
            nm, x, y = self._nb(sl, m, xn, yn)
            if nm is None or (not nm.intra and sl["cip"] and sl["p"]):
                return 2
            modes.append(nm.modes[BLK_AT[(x - x % 4, y - y % 4)]] if nm.kind == "I4" else 2)
        return min(modes)

    def inter_mb(self, w, sl, a):
        c, r = self.c, self.r
        m = self.mbs[a] = _Mb("P", False)
        mb_type = r.choice(c.mb_types) if c.mb_types else r.randrange(5)
        w.ue(mb_type)
        cmax = sl["n_ref"] - 1

        def ref_idx():
            v = r.randrange(sl["n_real"])
            if cmax == 1:
                w.u(1, 1 - v)
            elif cmax > 1:
                w.ue(v)

        def mvd():
            for _ in range(2):
                if r.random() < c.p_bigmvd:
                    w.se(r.choice((-1, 1)) * r.randint(40, 400))
                else:
                    w.se(r.randint(-c.mvd, c.mvd))

        if mb_type < 3:
            n = 1 if mb_type == 0 else 2
            for _ in range(n):
                ref_idx()
            for _ in range(n):
                mvd()
        else:
            subs = [r.choice(c.sub_types) if c.sub_types else r.randrange(4) for _ in range(4)]
            for s in subs:
                w.ue(s)
            if mb_type == 3:
                for _ in range(4):
                    ref_idx()
            for s in subs:
                for _ in range((1, 2, 2, 4)[s]):
                    mvd()
        cbp = r.randrange(48)
        cbp_l, cbp_c = cbp % 16, cbp // 16
        w.ue(CBP_ENC["inter"][cbp])
        if cbp:
            delta = self._pick_qp(sl)
            w.se(delta)
            self.qp_pred = (self.qp_pred + delta + 52) % 52
        self.residual(w, sl, m, cbp_l, cbp_c, i16=False)

    # ------------------------------------------------------------ residual

    def coefs(self, n: int, scale: float) -> list[int]:
        """One block's coefficients in list order."""
        c, r = self.c, self.r
        if r.random() >= c.p_coded:
            return [0] * n
        if r.random() < c.p_ramp:
            got = self._ramp(n)
            if got:
                return got
        tc = r.randint(1, n) if r.random() < 0.5 else min(n, r.choice((1, 1, 2, 2, 3, 4, 5, 6)))
        t1 = r.randint(0, min(3, tc))
        levels = []
        for i in range(tc):
            if i < t1:
                levels.append(r.choice((-1, 1)))
                continue
            mag = 1 + int(r.expovariate(1 / scale))
            if i == t1 and t1 < 3:
                mag = max(mag, 2)
            levels.append(r.choice((-1, 1)) * mag)
        return self._place(levels, n)

    def _place(self, levels: list[int], n: int) -> list[int]:
        """Levels, highest frequency first, at random positions."""
        r = self.r
        tc = len(levels)
        tz = r.randint(0, n - tc)
        if r.random() < 0.1 and tc == 2 and n == 16:
            tz = 14                                    # run_before 14
        span = tc + tz
        pos = sorted(r.sample(range(span - 1), tc - 1)) + [span - 1]
        out = [0] * n
        for p, v in zip(reversed(pos), levels):
            out[p] = v
        return out

    def _ramp(self, n: int):
        """Levels that reach one (level_prefix, suffixLength) chosen at random."""
        r = self.r
        s, p = r.randint(0, 6), r.randint(0, 15)
        t1 = r.randint(0, 3)
        levels = [r.choice((-1, 1)) for _ in range(t1)]
        suffix = 0
        plus2 = t1 < 3
        while suffix < s:
            if suffix == 0:
                mag = r.randint(2, 3) if plus2 else r.randint(1, 3)
            else:
                mag = (3 << (suffix - 1)) + 1 + r.randint(0, 2)
            lv = r.choice((-1, 1)) * mag
            levels.append(lv)
            suffix = _next_suffix(lv, suffix)
            plus2 = False
        if s == 0:
            lo, hi = (p, p) if p < 14 else (14, 29) if p == 14 else (30, 30 + 300)
        else:
            lo, hi = ((p << s, (p << s) + (1 << s) - 1) if p < 15 else (15 << s, (15 << s) + 300))
        code = r.randint(lo, hi) + (2 if plus2 else 0)
        levels.append((code + 2) >> 1 if code % 2 == 0 else -((code + 1) >> 1))
        for _ in range(r.randint(0, 2)):
            levels.append(r.choice((-1, 1)) * r.randint(1, 3))
        if len(levels) > n or (len(levels) > 10 and t1 < 3):
            return None
        return self._place(levels, n)

    def residual(self, w, sl, m, cbp_l, cbp_c, i16: bool):
        qp = self.qp_pred
        qpc = QPC[max(0, min(51, qp + sl["cqo"]))]
        for attempt in range(6):
            scale = self.c.scale / (1 << attempt)
            got = self._residual_try(sl, cbp_l, cbp_c, i16, qp, qpc, scale, zero=attempt == 5)
            if got:
                break
        dc, luma, cdc, cac = got
        if i16:
            write_block(w, dc, self._nc(sl, m, 0, 0, None), 16)
        for blk in range(16):
            if cbp_l & (1 << (blk // 4)):
                bx, by = LUMA_BLK[blk]
                m.tc[blk] = write_block(w, luma[blk], self._nc(sl, m, bx, by, None), 15 if i16 else 16)
        if cbp_c:
            for c in range(2):
                write_block(w, cdc[c], -1, 4)
        if cbp_c == 2:
            for c in range(2):
                for blk in range(4):
                    bx, by = CHROMA_BLK[blk]
                    m.tc_c[c][blk] = write_block(w, cac[c][blk], self._nc(sl, m, bx, by, c), 15)

    def _residual_try(self, sl, cbp_l, cbp_c, i16, qp, qpc, scale, zero):
        blank = lambda n: [0] * n
        gen = blank if zero else (lambda n: self.coefs(n, scale))
        dc = gen(16) if i16 else None
        luma = [gen(15 if i16 else 16) if cbp_l & (1 << (b // 4)) else None for b in range(16)]
        cdc = [gen(4) if cbp_c else blank(4) for _ in range(2)]
        cac = [[gen(15) if cbp_c == 2 else blank(15) for _ in range(4)] for _ in range(2)]
        if i16:
            dcs = luma_dc_scaled(dc, qp)
            if dcs is None:
                return None
        for blk in range(16):
            bx, by = LUMA_BLK[blk]
            lst = luma[blk]
            if i16:
                if not block_fits(_raster(lst or blank(15), 1), qp, dcs[by // 4][bx // 4]):
                    return None
            elif lst and not block_fits(_raster(lst, 0), qp):
                return None
        for c in range(2):
            dcc = chroma_dc_scaled(cdc[c], qpc)
            if dcc is None:
                return None
            for blk in range(4):
                if not block_fits(_raster(cac[c][blk], 1), qpc, dcc[blk]):
                    return None
        return dc, luma, cdc, cac


def generate(cfg: Config, seed: int) -> tuple[bytes, list[dict]]:
    """A stream and, per picture in decoding order, what the generator chose:
    idr, mmco5 (a run of DEC-OUT-002 starts at either), ref, slices."""
    g = Gen(cfg, seed)
    s = g.stream()
    return s, g.meta
