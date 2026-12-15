"""The golden model of designs/h264: an H.264 Constrained Baseline decoder.

A transcription of designs/h264/ndf/20-behavior/, one function per clause where
a clause is one function, and the oracle VER-MODEL-002 names. It imports no
implementation of this design, not the vendored Bluespec and no video library;
the code tables come out of the tree's own normative blocks (h264_ndf), so a
table is stated once. Every value is an exact integer.

    events = golden(stream)

returns, in order, an `Announce` for each decoded frame (DEC-OUT-002) and a
`Refusal` for each refusal (DEC-ERR-002, IO-ERR-001). Frames are announced in
decoding order with their POC; which frame store held one is the hardware's
business and not the model's (VER-MODEL-002 item 4).

Stdlib only. Slow: it is written to be read against the clauses, not to run
1080p.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import h264_ndf as ndf

# VER-STREAM-001's counts: what the stream reached, keyed by a tuple that names
# the row's item. Model.decode points this at its own Counter while it runs;
# counting changes no decoded value.
_cv: Counter = Counter()

# ------------------------------------------------------------------ IO-ERR-001

E_PARAM, E_UNSUP, E_SYNTAX, E_CAVLC, E_INTRA, E_REF, E_FRAMENUM, E_MV, E_ADDR, E_RBSP = range(1, 11)


class Refused(Exception):
    """A refusal of DEC-ERR-002, with IO-ERR-001's class."""

    def __init__(self, code: int, why: str):
        super().__init__(f"class {code}: {why}")
        self.code, self.why = code, why


@dataclass
class Announce:
    """DEC-OUT-002: one decoded frame, deblocked, uncropped."""
    width: int                  # W, macroblocks
    height: int                 # H
    crop: tuple[int, int, int, int]   # left, right, top, bottom, in luma samples
    poc: int
    idr: bool
    y: bytes                    # 16W x 16H, raster
    cb: bytes                   # 8W x 8H
    cr: bytes


@dataclass
class Refusal:
    code: int
    why: str


# ------------------------------------------------------------------ the tables

ZIGZAG = ndf.zigzag()                       # DEF-MB-001: 4r + c of position k
BLK = ndf.block_positions()                 # DEF-MB-001
LUMA_BLK = BLK["luma"]
CHROMA_BLK = BLK["chroma"]
BLK_AT = {xy: i for i, xy in enumerate(LUMA_BLK)}      # (x, y) of a 4x4 -> luma4x4BlkIdx
CT = ndf.coeff_token()
TZ = ndf.total_zeros()
RB = ndf.run_before()
CBP = ndf.coded_block_pattern()
ALPHA, BETA, TC0 = ndf.deblocking()
QPC = ndf.qpc()
V = ndf.dequant_v()


def clip1(v: int) -> int:
    return 0 if v < 0 else 255 if v > 255 else v


def clip3(lo: int, hi: int, v: int) -> int:
    return lo if v < lo else hi if v > hi else v


# ----------------------------------------------------------------- DEF-NAL-001

def nal_units(stream: bytes) -> list[bytes]:
    """The byte stream's NAL units: after each start code, up to the next
    00 00 00 or 00 00 01 or the end; zero bytes after a unit are not its."""
    out = []
    i = stream.find(b"\x00\x00\x01")
    while i >= 0:
        start = i + 3
        nxt = stream.find(b"\x00\x00\x01", start)
        unit = stream[start:len(stream) if nxt < 0 else nxt]
        cut = unit.find(b"\x00\x00\x00")
        if cut >= 0:
            unit = unit[:cut]
        unit = unit.rstrip(b"\x00")
        if unit:
            out.append(unit)
        i = nxt
    return out


def rbsp(unit: bytes) -> bytes:
    """The bytes after the header, every emulation-prevention byte removed."""
    out = bytearray()
    zeros = 0
    for b in unit[1:]:
        if zeros >= 2 and b == 3:
            zeros = 0
            continue
        out.append(b)
        zeros = zeros + 1 if b == 0 else 0
    return bytes(out)


class Bits:
    """An RBSP read most significant bit first, with DEF-DESC-001's descriptors.
    Reading the stop bit or past it refuses (class 10)."""

    def __init__(self, data: bytes):
        self.val = int.from_bytes(data, "big")
        self.nbits = 8 * len(data)
        last = len(data) - 1
        while last >= 0 and data[last] == 0:
            last -= 1
        self.stop = 0 if last < 0 else 8 * last + 7 - ((data[last] & -data[last]).bit_length() - 1)
        self.pos = 0

    def u(self, n: int) -> int:
        if n == 0:
            return 0
        if self.pos + n > self.stop:
            raise Refused(E_RBSP, "the RBSP ends inside a syntax element")
        v = (self.val >> (self.nbits - self.pos - n)) & ((1 << n) - 1)
        self.pos += n
        return v

    def ue(self) -> int:
        z = 0
        while self.u(1) == 0:
            z += 1
            if z > 31:
                raise Refused(E_SYNTAX, "an Exp-Golomb code with more than 31 leading zeros")
        return (1 << z) - 1 + self.u(z)

    def se(self) -> int:
        k = self.ue()
        return (k + 1) // 2 if k & 1 else -(k // 2)

    def te(self, cmax: int) -> int:
        return 1 - self.u(1) if cmax == 1 else self.ue()

    def more(self) -> bool:
        return self.pos < self.stop

    def aligned(self) -> bool:
        return self.pos % 8 == 0

    def code(self, table: dict, what: str):
        """A prefix code of DEC-CT-001, DEC-TZ-001 or DEC-RB-001."""
        c = ""
        for _ in range(16):
            c += "1" if self.u(1) else "0"
            if c in table:
                return table[c]
        raise Refused(E_CAVLC, f"no {what} code matches")


def _rng(v: int, lo: int, hi: int, what: str, code: int = E_SYNTAX) -> int:
    if not lo <= v <= hi:
        raise Refused(code, f"{what} = {v} is outside {lo} .. {hi}")
    return v


# ------------------------------------------------------- DEC-SPS-001, DEC-PPS-001

class _Unusable(Exception):
    pass


def _need(cond: bool):
    if not cond:
        raise _Unusable()


def parse_sps(b: Bits):
    """(id, fields) — fields["usable"] False for an SPS outside DEC-SCOPE-002;
    None for one whose id is unreadable or above 31 (skipped)."""
    try:
        profile = b.u(8)
        b.u(8)
        b.u(8)
        sid = b.ue()
    except Refused:
        return None
    if sid > 31:
        return None
    f = {"usable": False}
    try:
        _need(profile in (66, 77, 88))
        f["log2_mfn"] = b.ue() + 4
        _need(f["log2_mfn"] <= 16)
        f["poc_type"] = b.ue()
        _need(f["poc_type"] in (0, 2))
        f["log2_mpl"] = b.ue() + 4 if f["poc_type"] == 0 else 0
        _need(f["log2_mpl"] <= 16)
        f["max_refs"] = b.ue()
        _need(f["max_refs"] <= 4)
        f["gaps"] = b.u(1)
        f["W"] = b.ue() + 1
        f["H"] = b.ue() + 1
        _need(f["W"] <= 128 and f["H"] <= 68 and f["W"] * f["H"] <= 8192)
        _need(b.u(1) == 1)                       # frame_mbs_only_flag
        b.u(1)                                   # direct_8x8_inference_flag
        crop = [b.ue() for _ in range(4)] if b.u(1) else [0, 0, 0, 0]
        l, r, t, bo = crop
        _need(2 * (l + r) < 16 * f["W"] and 2 * (t + bo) < 16 * f["H"])
        f["crop"] = tuple(crop)
        f["usable"] = True
    except (Refused, _Unusable):
        f = {"usable": False}
    return sid, f


def parse_pps(b: Bits):
    try:
        pid = b.ue()
    except Refused:
        return None
    if pid > 255:
        return None
    f = {"usable": False}
    try:
        f["sid"] = b.ue()
        _need(f["sid"] <= 31)
        entropy = b.u(1)
        f["bfpo"] = b.u(1)
        _need(b.ue() == 0)                       # num_slice_groups_minus1
        f["nrl0"] = b.ue()
        _need(f["nrl0"] <= 15)
        _need(b.ue() <= 31)
        wp = b.u(1)
        b.u(2)
        f["init_qp"] = b.se()
        _need(-26 <= f["init_qp"] <= 25)
        _need(-26 <= b.se() <= 25)
        f["cqo"] = b.se()
        _need(-12 <= f["cqo"] <= 12)
        f["dfc"] = b.u(1)
        f["cip"] = b.u(1)
        rpc = b.u(1)
        _need(entropy == 0 and wp == 0 and rpc == 0)
        f["usable"] = True
    except (Refused, _Unusable):
        f = {"usable": False}
    return pid, f


# ---------------------------------------------------------------- the pictures

@dataclass(eq=False)
class RefFrame:
    """A decoded frame that is, or was, a reference (DEC-REF-001)."""
    y: list
    cb: list
    cr: list
    frame_num: int
    long: bool = False
    lt_idx: int = 0


@dataclass(eq=False)
class Slice:
    first_mb: int
    p: bool
    qp: int
    cip: int
    cqo: int
    dbf_idc: int
    alpha_off: int
    beta_off: int
    n_ref: int = 0
    reflist: list = field(default_factory=list)


class Mb:
    """What later macroblocks and the filter read of a decoded macroblock."""
    __slots__ = ("slice", "kind", "intra", "modes", "tc", "tc_c", "mv", "ref", "refpic", "qp")

    def __init__(self, sl: Slice):
        self.slice = sl
        self.kind = ""             # 'I4', 'I16', 'PCM', 'P', 'SKIP'
        self.intra = False
        self.modes = [2] * 16      # Intra_4x4 modes by luma4x4BlkIdx; 2 for any other type
        self.tc = [0] * 16         # TotalCoeff by luma4x4BlkIdx (an AC block's for Intra_16x16)
        self.tc_c = [[0] * 4, [0] * 4]   # Cb, Cr AC blocks by chroma4x4BlkIdx
        self.mv = [(0, 0)] * 16    # by luma4x4BlkIdx
        self.ref = [-1] * 16       # refIdx by luma4x4BlkIdx; -1 intra
        self.refpic = [None] * 16  # the RefFrame each 4x4 predicts from
        self.qp = 0


class Picture:
    def __init__(self, sps: dict, idr: bool, ref_idc: int, frame_num: int):
        self.W, self.H = sps["W"], sps["H"]
        self.sps = sps
        self.idr, self.ref_idc, self.frame_num = idr, ref_idc, frame_num
        self.y = [0] * (256 * self.W * self.H)
        self.cb = [0] * (64 * self.W * self.H)
        self.cr = [0] * (64 * self.W * self.H)
        self.mbs: list[Mb | None] = [None] * (self.W * self.H)
        self.slices = 0
        self.done = 0
        self.marking = None
        self.poc = 0
        self.top = self.bottom = 0
        self.msb = self.lsb = 0
        self.fn_offset = 0


# ------------------------------------------------------------- DEC-SH-001

@dataclass(eq=False)
class SliceHeader:
    """What DEC-SH-001 reads of a slice's header, with the PPS it names, the
    active SPS it decodes with, and the active SPS after it."""
    first_mb: int
    slice_type: int
    p: bool
    pid: int
    pps: dict
    sps: dict
    active: tuple
    frame_num: int
    idr_pic_id: int
    lsb: int
    delta_bottom: int
    n_ref: int
    mods: list                  # (modification_of_pic_nums_idc, its value), the closing 3 left out
    marking: tuple | None       # ("idr", long_term_reference_flag), ("window",) or ("mmco", ops)
    qp: int                     # SliceQPY
    dbf_idc: int
    aoff: int                   # slice_alpha_c0_offset_div2
    boff: int                   # slice_beta_offset_div2


def read_slice_header(b: Bits, idr: bool, ref_idc: int, sps_tab: dict, pps_tab: dict,
                      pic: tuple | None, active: tuple | None, discard: bool) -> SliceHeader | None:
    """DEC-SH-001 on the RBSP of a slice NAL unit (type 5 when `idr`), with the
    parameter sets as stored, the picture in progress as (macroblocks decoded,
    IDR) or None, the active SPS as (id, SPS) or None, and whether slices are
    being discarded (DEC-ERR-002). None when the slice is skipped; a refusal
    raises Refused."""
    if discard:
        if not idr:
            return None
        try:
            first_mb = b.ue()
        except Refused:
            return None
        if first_mb != 0:
            return None
    else:
        first_mb = b.ue()
    if idr and ref_idc == 0:
        raise Refused(E_UNSUP, "an IDR slice with nal_ref_idc 0")
    slice_type = _rng(b.ue(), 0, 9, "slice_type")
    if slice_type % 5 not in (0, 2):
        raise Refused(E_UNSUP, f"slice type {slice_type}")
    p = slice_type % 5 == 0
    pid = _rng(b.ue(), 0, 255, "pic_parameter_set_id")
    pps = pps_tab.get(pid)
    if not pps or not pps["usable"]:
        raise Refused(E_PARAM, "the slice names an absent or unusable PPS")
    sps = sps_tab.get(pps["sid"])
    if not sps or not sps["usable"]:
        raise Refused(E_PARAM, "the PPS names an absent or unusable SPS")
    if pic is None:
        if first_mb != 0:
            raise Refused(E_ADDR, f"first_mb_in_slice {first_mb} starts no picture")
    else:
        if first_mb != pic[0]:
            raise Refused(E_ADDR, f"first_mb_in_slice {first_mb}, expected {pic[0]}"
                          if first_mb else "a picture unfinished when a new one starts")
        if idr != pic[1]:
            raise Refused(E_UNSUP, "IDR and non-IDR slices in one picture")
    if pic is None and idr:
        active = (pps["sid"], dict(sps))
    elif active is None or active != (pps["sid"], sps):
        raise Refused(E_PARAM, "the SPS changed since the last IDR picture")
    sps = active[1]
    frame_num = b.u(sps["log2_mfn"])
    idr_pic_id = 0
    if idr:
        _rng(frame_num, 0, 0, "frame_num of an IDR picture")
        idr_pic_id = _rng(b.ue(), 0, 65535, "idr_pic_id")
    lsb = delta_bottom = 0
    if sps["poc_type"] == 0:
        lsb = b.u(sps["log2_mpl"])
        if pps["bfpo"]:
            delta_bottom = b.se()
    n_ref = pps["nrl0"] + 1
    mods = []
    if p:
        if b.u(1):
            n_ref = _rng(b.ue(), 0, 15, "num_ref_idx_l0_active_minus1") + 1
        if b.u(1):
            while True:                          # at most n_ref modifications, then the 3
                idc = _rng(b.ue(), 0, 3, "modification_of_pic_nums_idc")
                if idc == 3:
                    break
                if len(mods) >= n_ref:
                    raise Refused(E_SYNTAX, "the list modification loop is too long")
                if idc < 2:
                    v = _rng(b.ue(), 0, (1 << sps["log2_mfn"]) - 1, "abs_diff_pic_num_minus1")
                else:
                    v = b.ue()
                mods.append((idc, v))
    marking = None
    if ref_idc:
        if idr:
            b.u(1)
            marking = ("idr", b.u(1))
        elif b.u(1):
            ops = []
            while True:                          # at most 16 operations, then the 0
                op = _rng(b.ue(), 0, 6, "memory_management_control_operation")
                if op == 0:
                    break
                if len(ops) >= 16:
                    raise Refused(E_SYNTAX, "the marking loop is too long")
                a = {"op": op}
                if op in (1, 3):
                    a["diff"] = b.ue()
                if op == 2:
                    a["ltpn"] = b.ue()
                if op in (3, 6):
                    a["lti"] = b.ue()
                if op == 4:
                    a["max1"] = b.ue()
                ops.append(a)
            marking = ("mmco", ops)
        else:
            marking = ("window",)
    qp = 26 + pps["init_qp"] + b.se()
    _rng(qp, 0, 51, "SliceQPY")
    idc, aoff, boff = 0, 0, 0
    if pps["dfc"]:
        idc = _rng(b.ue(), 0, 2, "disable_deblocking_filter_idc")
        if idc != 1:
            aoff = _rng(b.se(), -6, 6, "slice_alpha_c0_offset_div2")
            boff = _rng(b.se(), -6, 6, "slice_beta_offset_div2")
    return SliceHeader(first_mb, slice_type, p, pid, pps, sps, active, frame_num, idr_pic_id, lsb,
                       delta_bottom, n_ref, mods, marking, qp, idc, aoff, boff)


# ------------------------------------------------------------------- the model

class Model:
    def __init__(self):
        self.sps: dict[int, dict] = {}
        self.pps: dict[int, dict] = {}
        self.events: list = []
        self.cover: Counter = Counter()
        self._restart()

    def _restart(self):
        """The state after a reset or a refusal (DEC-ERR-002)."""
        self.discard = True
        self.refs: list[RefFrame] = []
        self.max_lt = None                 # MaxLongTermFrameIdx; None = "no long-term frame indices"
        self.pic: Picture | None = None
        self.active = None                 # (sps id, the SPS as stored at the IDR)
        self.prev_ref_fn = 0
        self.prev_msb = self.prev_lsb = 0
        self.prev_fn = 0
        self.prev_fn_offset = 0

    # ---------------------------------------------------------------- entry

    def decode(self, stream: bytes) -> list:
        global _cv
        _cv = self.cover
        for unit in nal_units(stream):
            try:
                self._nal(unit)
            except Refused as r:
                self._refuse(r)
        if self.pic is not None and not self.discard:
            self._refuse(Refused(E_ADDR, "the stream ends inside a picture"))
        self.pic = None
        self.discard = True
        return self.events

    def _refuse(self, r: Refused):
        self.events.append(Refusal(r.code, r.why))
        sps, pps = self.sps, self.pps
        self._restart()
        self.sps, self.pps = sps, pps

    # ------------------------------------------------------------ DEC-NALT-001

    def _nal(self, unit: bytes):
        hdr = unit[0]
        if hdr & 0x80:
            return
        ref_idc, t = (hdr >> 5) & 3, hdr & 31
        if t == 7:
            got = parse_sps(Bits(rbsp(unit)))
            if got:
                self.sps[got[0]] = got[1]
        elif t == 8:
            got = parse_pps(Bits(rbsp(unit)))
            if got:
                self.pps[got[0]] = got[1]
        elif t in (1, 5):
            self._slice(Bits(rbsp(unit)), t == 5, ref_idc)
        elif t in (2, 3, 4):
            if not self.discard:
                raise Refused(E_UNSUP, f"data partitioning (NAL unit type {t})")

    # -------------------------------------------------------------- DEC-SH-001

    def _slice(self, b: Bits, idr: bool, ref_idc: int):
        pic = self.pic
        h = read_slice_header(b, idr, ref_idc, self.sps, self.pps,
                              None if pic is None else (pic.done, pic.idr), self.active, self.discard)
        if h is None:
            return
        self.discard = False
        self.active = h.active
        sps, pps, frame_num, lsb, delta_bottom, marking = h.sps, h.pps, h.frame_num, h.lsb, h.delta_bottom, h.marking
        p, n_ref, mods, first_mb, qp, idc, aoff, boff = h.p, h.n_ref, h.mods, h.first_mb, h.qp, h.dbf_idc, h.aoff, h.boff
        if pic is None:
            pic = self._begin(sps, idr, ref_idc, frame_num, lsb, delta_bottom, marking)
        pic.slices += 1
        sl = Slice(first_mb, p, qp, pps["cip"], pps["cqo"], idc, 2 * aoff, 2 * boff, n_ref)
        _cv["cqo", pps["cqo"]] += 1
        _cv["dbf_idc", idc] += 1
        _cv["aoff", aoff] += 1
        _cv["boff", boff] += 1
        if p:
            _cv["nref", n_ref - 1] += 1
            for idc_, _ in mods:
                _cv["mod", idc_] += 1
            sl.reflist = self._reflist(pic, n_ref, mods)
        self._slice_data(b, pic, sl)

    def _begin(self, sps, idr, ref_idc, frame_num, lsb, delta_bottom, marking) -> Picture:
        pic = Picture(sps, idr, ref_idc, frame_num)
        max_fn = 1 << sps["log2_mfn"]
        if not idr and frame_num not in (self.prev_ref_fn, (self.prev_ref_fn + 1) % max_fn):  # DEC-FN-001
            raise Refused(E_FRAMENUM, f"frame_num {frame_num} after {self.prev_ref_fn}")
        pic.marking = marking
        _cv["poc_type", sps["poc_type"]] += 1
        _cv["size", pic.W, pic.H] += 1
        # DEC-POC-001
        if sps["poc_type"] == 0:
            max_lsb = 1 << sps["log2_mpl"]
            pm, pl = (0, 0) if idr else (self.prev_msb, self.prev_lsb)
            if lsb < pl and pl - lsb >= max_lsb // 2:
                msb = pm + max_lsb
            elif lsb > pl and lsb - pl > max_lsb // 2:
                msb = pm - max_lsb
            else:
                msb = pm
            pic.msb, pic.lsb = msb, lsb
            pic.top = msb + lsb
            pic.bottom = pic.top + delta_bottom
        else:
            if idr:
                off = 0
            else:
                off = self.prev_fn_offset + (max_fn if self.prev_fn > frame_num else 0)
            pic.fn_offset = off
            if idr:
                t = 0
            elif ref_idc == 0:
                t = 2 * (off + frame_num) - 1
            else:
                t = 2 * (off + frame_num)
            pic.top = pic.bottom = t
        pic.poc = min(pic.top, pic.bottom)
        self.pic = pic
        return pic

    # ------------------------------------------------------------- DEC-RPL-001

    def _picnum(self, f: RefFrame, curr: int, max_fn: int) -> int:
        return f.frame_num - max_fn if f.frame_num > curr else f.frame_num

    def _reflist(self, pic: Picture, n: int, mods) -> list:
        max_fn = 1 << pic.sps["log2_mfn"]
        curr = pic.frame_num
        short = sorted((f for f in self.refs if not f.long),
                       key=lambda f: -self._picnum(f, curr, max_fn))
        longs = sorted((f for f in self.refs if f.long), key=lambda f: f.lt_idx)
        lst = (short + longs)[:n]
        lst += [None] * (n - len(lst))
        pred, idx = curr, 0
        for idc, v in mods:
            if idc < 2:
                if idc == 0:
                    no_wrap = pred - (v + 1)
                    if no_wrap < 0:
                        no_wrap += max_fn
                else:
                    no_wrap = pred + (v + 1)
                    if no_wrap >= max_fn:
                        no_wrap -= max_fn
                pred = no_wrap
                pn = no_wrap - max_fn if no_wrap > curr else no_wrap
                hit = [f for f in self.refs if not f.long and self._picnum(f, curr, max_fn) == pn]
            else:
                hit = [f for f in self.refs if f.long and f.lt_idx == v]
            if not hit:
                raise Refused(E_REF, "a list modification names no frame marked as it requires")
            pic_ = hit[0]
            lst = lst[:idx] + [pic_] + lst[idx:]          # n + 1 entries
            idx += 1
            rest = [e for e in lst[idx:] if e is not pic_]
            lst = (lst[:idx] + rest)[:n + 1]
            lst = lst[:n]
        return lst

    # -------------------------------------------------------------- DEC-SD-001

    def _slice_data(self, b: Bits, pic: Picture, sl: Slice):
        total = pic.W * pic.H
        a = sl.first_mb
        self.qp_pred = sl.qp
        while True:
            if sl.p:
                run = b.ue()
                if a + run > total:
                    raise Refused(E_ADDR, "mb_skip_run runs beyond the frame")
                for _ in range(run):
                    self._skip(pic, sl, a)
                    a += 1
                pic.done = a
                if run > 0 and not b.more():
                    break
            if a >= total:
                raise Refused(E_ADDR, "a macroblock beyond the frame")
            self._mb(b, pic, sl, a)
            a += 1
            pic.done = a
            if not b.more():
                break
        pic.done = a
        if a == total:
            self._finish(pic)

    # ------------------------------------------------------------ neighbours

    def _mb_avail(self, pic: Picture, sl: Slice, mbx: int, mby: int):
        """DEF-NB-001: the macroblock at (mbx, mby) if available, else None."""
        if 0 <= mbx < pic.W and 0 <= mby < pic.H:
            a = mby * pic.W + mbx
            if a >= sl.first_mb and pic.mbs[a] is not None:
                return pic.mbs[a]
        return None

    def _locate(self, pic, sl, cur: Mb, mbx, mby, xn, yn, size=16):
        """DEF-NB-001's table: (macroblock or None, x, y inside it)."""
        if yn > size - 1:
            return None, 0, 0
        if xn > size - 1 and yn >= 0:
            return None, 0, 0
        if 0 <= xn < size and 0 <= yn < size:
            return cur, xn, yn
        dx = -1 if xn < 0 else (1 if xn >= size else 0)
        dy = -1 if yn < 0 else 0
        m = self._mb_avail(pic, sl, mbx + dx, mby + dy)
        return m, xn % size, yn % size

    # ----------------------------------------------------------- DEC-MBL-001

    def _new_mb(self, pic, sl, a) -> Mb:
        m = Mb(sl)
        pic.mbs[a] = m
        return m

    def _skip(self, pic: Picture, sl: Slice, a: int):
        m = self._new_mb(pic, sl, a)
        m.kind = "SKIP"
        m.qp = self.qp_pred
        _cv["skip"] += 1
        mbx, mby = a % pic.W, a // pic.W
        mv = self._skip_mv(pic, sl, m, mbx, mby)                       # DEC-SKIP-001
        ref = self._ref(sl, 0)
        for i in range(16):
            m.mv[i], m.ref[i], m.refpic[i] = mv, 0, ref
        self._inter_pred(pic, mbx, mby, [(0, 0, 16, 16, mv, ref)])
        # residual zero: the prediction is the reconstruction

    def _ref(self, sl: Slice, idx: int) -> RefFrame:
        if idx >= len(sl.reflist) or sl.reflist[idx] is None:
            raise Refused(E_REF, f"reference index {idx} names no picture")
        return sl.reflist[idx]

    def _mb(self, b: Bits, pic: Picture, sl: Slice, a: int):
        mbx, mby = a % pic.W, a // pic.W
        mb_type = _rng(b.ue(), 0, 30 if sl.p else 25, "mb_type")
        _cv["mb", "P" if sl.p else "I", mb_type] += 1
        m = self._new_mb(pic, sl, a)
        if sl.p and mb_type < 5:
            self._mb_inter(b, pic, sl, m, mbx, mby, mb_type)
            return
        itype = mb_type - 5 if sl.p else mb_type
        m.intra = True
        if itype == 25:                                                  # I_PCM
            m.kind = "PCM"
            while not b.aligned():
                if b.u(1):
                    raise Refused(E_SYNTAX, "pcm_alignment_zero_bit is 1")
            x0, y0 = 16 * mbx, 16 * mby
            for y in range(16):
                for x in range(16):
                    pic.y[(y0 + y) * 16 * pic.W + x0 + x] = b.u(8)
            for plane in (pic.cb, pic.cr):
                for y in range(8):
                    for x in range(8):
                        plane[(8 * mby + y) * 8 * pic.W + 8 * mbx + x] = b.u(8)
            m.tc = [16] * 16
            m.tc_c = [[16] * 4, [16] * 4]
            m.qp = self.qp_pred
            return
        if itype == 0:
            m.kind = "I4"
            prev = []
            for _ in range(16):
                flag = b.u(1)
                prev.append(None if flag else b.u(3))
            chroma_mode = _rng(b.ue(), 0, 3, "intra_chroma_pred_mode")
            cbp = CBP["intra"][_rng(b.ue(), 0, 47, "coded_block_pattern")]
            cbp_l, cbp_c = cbp % 16, cbp // 16
        else:
            m.kind = "I16"
            i16_mode = (itype - 1) % 4
            cbp_c = ((itype - 1) // 4) % 3
            cbp_l = 15 if itype >= 13 else 0
            chroma_mode = _rng(b.ue(), 0, 3, "intra_chroma_pred_mode")
        if cbp_l or cbp_c or m.kind == "I16":
            m.qp = (self.qp_pred + _rng(b.se(), -26, 25, "mb_qp_delta") + 52) % 52
        else:
            m.qp = self.qp_pred
        self.qp_pred = m.qp
        _cv["qp", m.qp] += 1
        res = self._residual(b, pic, sl, m, mbx, mby, cbp_l, cbp_c)
        if m.kind == "I4":
            for blk in range(16):                                        # DEC-I4MODE-001
                m.modes[blk] = self._i4_mode(pic, sl, m, mbx, mby, blk, prev[blk])
                pred = self._i4_pred(pic, sl, m, mbx, mby, blk)          # DEC-I4-001
                bx, by = LUMA_BLK[blk]
                self._add(pic.y, 16 * pic.W, 16 * mbx + bx, 16 * mby + by, pred, res["luma"][blk], 4)
        else:
            pred = self._i16_pred(pic, sl, mbx, mby, i16_mode)          # DEC-I16-001
            for blk in range(16):
                bx, by = LUMA_BLK[blk]
                sub = [[pred[by + y][bx + x] for x in range(4)] for y in range(4)]
                self._add(pic.y, 16 * pic.W, 16 * mbx + bx, 16 * mby + by, sub, res["luma"][blk], 4)
        for c, plane in enumerate((pic.cb, pic.cr)):                    # DEC-ICH-001
            pred = self._chroma_pred(pic, sl, plane, mbx, mby, chroma_mode)
            for blk in range(4):
                bx, by = CHROMA_BLK[blk]
                sub = [[pred[by + y][bx + x] for x in range(4)] for y in range(4)]
                self._add(plane, 8 * pic.W, 8 * mbx + bx, 8 * mby + by, sub, res["chroma"][c][blk], 4)

    @staticmethod
    def _add(plane, stride, x0, y0, pred, resid, n):
        for y in range(n):
            row = (y0 + y) * stride + x0
            for x in range(n):
                plane[row + x] = clip1(pred[y][x] + (resid[y][x] if resid else 0))

    # --------------------------------------------------------- inter macroblocks

    PARTS = {0: [(0, 0, 16, 16)], 1: [(0, 0, 16, 8), (0, 8, 16, 8)],
             2: [(0, 0, 8, 16), (8, 0, 8, 16)]}
    SUBS = {0: [(0, 0, 8, 8)], 1: [(0, 0, 8, 4), (0, 4, 8, 4)],
            2: [(0, 0, 4, 8), (4, 0, 4, 8)], 3: [(0, 0, 4, 4), (4, 0, 4, 4), (0, 4, 4, 4), (4, 4, 4, 4)]}

    def _mb_inter(self, b, pic, sl, m, mbx, mby, mb_type):
        m.kind = "P"
        cmax = sl.n_ref - 1
        parts = []                       # (x, y, w, h, predPartWidth, partition kind)
        if mb_type < 3:
            geo = self.PARTS[mb_type]
            refs = [_rng(b.te(cmax), 0, cmax, "ref_idx_l0") if cmax > 0 else 0 for _ in geo]
            mvds = [(b.se(), b.se()) for _ in geo]
            kind = {0: "16x16", 1: "16x8", 2: "8x16"}[mb_type]
            for i, (x, y, w, h) in enumerate(geo):
                parts.append((x, y, w, h, w, kind, i, refs[i], mvds[i]))
        else:
            subs = [_rng(b.ue(), 0, 3, "sub_mb_type") for _ in range(4)]
            for t in subs:
                _cv["sub", t] += 1
            refs = [(_rng(b.te(cmax), 0, cmax, "ref_idx_l0") if cmax > 0 and mb_type == 3 else 0)
                    for _ in range(4)]
            for i in range(4):
                ox, oy = 8 * (i % 2), 8 * (i // 2)
                for (x, y, w, h) in self.SUBS[subs[i]]:
                    mvd = (b.se(), b.se())
                    parts.append((ox + x, oy + y, w, h, w, "sub", i, refs[i], mvd))
        cbp = CBP["inter"][_rng(b.ue(), 0, 47, "coded_block_pattern")]
        cbp_l, cbp_c = cbp % 16, cbp // 16
        if cbp_l or cbp_c:
            m.qp = (self.qp_pred + _rng(b.se(), -26, 25, "mb_qp_delta") + 52) % 52
        else:
            m.qp = self.qp_pred
        self.qp_pred = m.qp
        _cv["qp", m.qp] += 1
        res = self._residual(b, pic, sl, m, mbx, mby, cbp_l, cbp_c)
        decoded = [False] * 16
        blocks = []
        for (x, y, w, h, pw, kind, idx, ref, mvd) in parts:
            mvp = self._mvp(pic, sl, m, mbx, mby, x, y, pw, kind, idx, ref, decoded)  # DEC-MVP-001
            mv = (mvp[0] + mvd[0], mvp[1] + mvd[1])
            if not (-8192 <= mv[0] <= 8191 and -2048 <= mv[1] <= 2047):
                raise Refused(E_MV, f"motion vector {mv} outside the range")
            rp = self._ref(sl, ref)
            for yy in range(y, y + h, 4):
                for xx in range(x, x + w, 4):
                    k = BLK_AT[(xx, yy)]
                    m.mv[k], m.ref[k], m.refpic[k] = mv, ref, rp
                    decoded[k] = True
            blocks.append((x, y, w, h, mv, rp))
        self._inter_pred(pic, mbx, mby, blocks)
        for blk in range(16):
            if res["luma"][blk]:
                bx, by = LUMA_BLK[blk]
                self._add_resid(pic.y, 16 * pic.W, 16 * mbx + bx, 16 * mby + by, res["luma"][blk])
        for c, plane in enumerate((pic.cb, pic.cr)):
            for blk in range(4):
                if res["chroma"][c][blk]:
                    bx, by = CHROMA_BLK[blk]
                    self._add_resid(plane, 8 * pic.W, 8 * mbx + bx, 8 * mby + by, res["chroma"][c][blk])

    @staticmethod
    def _add_resid(plane, stride, x0, y0, resid):
        for y in range(4):
            row = (y0 + y) * stride + x0
            for x in range(4):
                plane[row + x] = clip1(plane[row + x] + resid[y][x])

    def _nb_part(self, pic, sl, m, mbx, mby, xn, yn, decoded):
        """DEC-PART-001: (available, mv, refIdx) of the partition covering (xn, yn)."""
        nm, x, y = self._locate(pic, sl, m, mbx, mby, xn, yn)
        if nm is None:
            return False, (0, 0), -1
        k = BLK_AT[(x - x % 4, y - y % 4)]
        if nm is m and not decoded[k]:
            return False, (0, 0), -1
        if nm.intra:
            return True, (0, 0), -1
        return True, nm.mv[k], nm.ref[k]

    def _mvp(self, pic, sl, m, mbx, mby, x, y, w, kind, idx, ref, decoded):
        aa, mva, ra = self._nb_part(pic, sl, m, mbx, mby, x - 1, y, decoded)
        ab, mvb, rb = self._nb_part(pic, sl, m, mbx, mby, x, y - 1, decoded)
        ac, mvc, rc = self._nb_part(pic, sl, m, mbx, mby, x + w, y - 1, decoded)
        if not ac:
            ac, mvc, rc = self._nb_part(pic, sl, m, mbx, mby, x - 1, y - 1, decoded)
        if kind == "16x8":
            if idx == 0 and rb == ref:
                return mvb
            if idx == 1 and ra == ref:
                return mva
        if kind == "8x16":
            if idx == 0 and ra == ref:
                return mva
            if idx == 1 and rc == ref:
                return mvc
        if not ab and not ac and aa:
            mvb, mvc, rb, rc = mva, mva, ra, ra
        hits = [mv for r, mv in ((ra, mva), (rb, mvb), (rc, mvc)) if r == ref]
        if len(hits) == 1:
            return hits[0]
        return tuple(sorted((mva[i], mvb[i], mvc[i]))[1] for i in range(2))

    def _skip_mv(self, pic, sl, m, mbx, mby):
        decoded = [False] * 16
        if self._mb_avail(pic, sl, mbx - 1, mby) is None or self._mb_avail(pic, sl, mbx, mby - 1) is None:
            return (0, 0)
        _, mva, ra = self._nb_part(pic, sl, m, mbx, mby, -1, 0, decoded)
        _, mvb, rb = self._nb_part(pic, sl, m, mbx, mby, 0, -1, decoded)
        if (ra == 0 and mva == (0, 0)) or (rb == 0 and mvb == (0, 0)):
            return (0, 0)
        mv = self._mvp(pic, sl, m, mbx, mby, 0, 0, 16, "16x16", 0, 0, decoded)
        if not (-8192 <= mv[0] <= 8191 and -2048 <= mv[1] <= 2047):
            raise Refused(E_MV, f"motion vector {mv} outside the range")
        return mv

    # -------------------------------------------------------------- DEC-MC-001

    def _inter_pred(self, pic, mbx, mby, blocks):
        Wl, Hl, Wc, Hc = 16 * pic.W, 16 * pic.H, 8 * pic.W, 8 * pic.H
        for (x, y, w, h, (mx, my), ref) in blocks:
            xp0, yp0 = 16 * mbx + x, 16 * mby + y
            _cv["qpel", mx & 3, my & 3] += 1
            _cv["epel", mx & 7, my & 7] += 1
            X, Y = xp0 + (mx >> 2), yp0 + (my >> 2)
            if X < 0 or Y < 0 or X + w > Wl or Y + h > Hl:
                _cv["outside"] += 1
            for j in range(h):
                for i in range(w):
                    pic.y[(yp0 + j) * Wl + xp0 + i] = luma_sample(ref.y, Wl, Hl, xp0 + i, yp0 + j, mx, my)
            xc0, yc0 = 8 * mbx + x // 2, 8 * mby + y // 2
            for plane_out, plane_ref in ((pic.cb, ref.cb), (pic.cr, ref.cr)):
                for j in range(h // 2):
                    for i in range(w // 2):
                        plane_out[(yc0 + j) * Wc + xc0 + i] = chroma_sample(
                            plane_ref, Wc, Hc, xc0 + i, yc0 + j, mx, my)

    # ----------------------------------------------- DEC-CAVLC-001, DEC-NC-001

    def _nc(self, pic, sl, m, mbx, mby, x, y, plane):
        """nC of the block at (x, y): plane None for luma, 0/1 for Cb/Cr."""
        size = 16 if plane is None else 8
        ns = []
        for xn, yn in ((x - 1, y), (x, y - 1)):
            nm, bx, by = self._locate(pic, sl, m, mbx, mby, xn, yn, size)
            if nm is None:
                continue
            if nm.kind == "SKIP":
                ns.append(0)
            elif nm.kind == "PCM":
                ns.append(16)
            elif plane is None:
                ns.append(nm.tc[BLK_AT[(bx - bx % 4, by - by % 4)]])
            else:
                ns.append(nm.tc_c[plane][(by // 4) * 2 + bx // 4])
        if len(ns) == 2:
            return (ns[0] + ns[1] + 1) >> 1
        return ns[0] if ns else 0

    def _residual(self, b, pic, sl, m, mbx, mby, cbp_l, cbp_c):
        """DEC-CAVLC-001 and DEC-DQ-001, DEC-IT-001: the residual blocks, as
        {'luma': [16 x 4x4 or None], 'chroma': [[4 x 4x4 or None] x 2]}."""
        qp = m.qp
        i16 = m.kind == "I16"
        dc = None
        if i16:
            lst, _ = read_block(b, self._nc(pic, sl, m, mbx, mby, 0, 0, None), 16)
            dc = luma_dc(lst, qp)
        luma = [None] * 16
        for blk in range(16):
            bx, by = LUMA_BLK[blk]
            coef = [0] * 16
            if cbp_l & (1 << (blk // 4)):
                nc = self._nc(pic, sl, m, mbx, mby, bx, by, None)
                if i16:
                    lst, tc = read_block(b, nc, 15)
                    for k, v in enumerate(lst):
                        coef[ZIGZAG[k + 1]] = v
                else:
                    lst, tc = read_block(b, nc, 16)
                    for k, v in enumerate(lst):
                        coef[ZIGZAG[k]] = v
                m.tc[blk] = tc
            if i16:
                d = dequant(coef, qp, keep_dc=dc[by // 4][bx // 4])
                luma[blk] = itrans(d)
            elif any(coef):
                luma[blk] = itrans(dequant(coef, qp))
        qpc = QPC[clip3(0, 51, qp + sl.cqo)]
        dcs = [[0] * 4, [0] * 4]
        if cbp_c:
            for c in range(2):
                lst, _ = read_block(b, -1, 4)
                dcs[c] = chroma_dc(lst, qpc)
        chroma = [[None] * 4, [None] * 4]
        for c in range(2):
            for blk in range(4):
                bx, by = CHROMA_BLK[blk]
                coef = [0] * 16
                if cbp_c == 2:
                    lst, tc = read_block(b, self._nc(pic, sl, m, mbx, mby, bx, by, c), 15)
                    for k, v in enumerate(lst):
                        coef[ZIGZAG[k + 1]] = v
                    m.tc_c[c][blk] = tc
                d0 = dcs[c][blk]
                if d0 or any(coef):
                    chroma[c][blk] = itrans(dequant(coef, qpc, keep_dc=d0))
        return {"luma": luma, "chroma": chroma}

    # ----------------------------------------------------------- intra prediction

    def _sample(self, pic, sl, cur, plane, mbx, mby, xn, yn, size):
        """A neighbouring sample of DEC-IAVAIL-001, or None if not available."""
        nm, _, _ = self._locate(pic, sl, cur, mbx, mby, xn, yn, size)
        if nm is None or (sl.cip and not nm.intra):
            return None
        stride = size * pic.W
        return plane[(size * mby + yn) * stride + size * mbx + xn]

    def _i4_mode(self, pic, sl, m, mbx, mby, blk, rem):
        bx, by = LUMA_BLK[blk]
        modes = []
        dc_only = False
        for xn, yn in ((bx - 1, by), (bx, by - 1)):
            nm, x, y = self._locate(pic, sl, m, mbx, mby, xn, yn)
            if nm is None or (not nm.intra and sl.cip):
                dc_only = True
                modes.append(2)
            elif nm.kind != "I4":
                modes.append(2)
            else:
                modes.append(nm.modes[BLK_AT[(x - x % 4, y - y % 4)]])
        pred = 2 if dc_only else min(modes)
        if rem is None:
            return pred
        return rem if rem < pred else rem + 1

    def _i4_pred(self, pic, sl, m, mbx, mby, blk):
        bx, by = LUMA_BLK[blk]
        s = lambda xn, yn: self._sample(pic, sl, m, pic.y, mbx, mby, xn, yn, 16)
        top = [s(bx + i, by - 1) for i in range(8)]
        if blk in (3, 7, 11, 13, 15):
            top[4:] = [None] * 4
        if top[4] is None and top[3] is not None:
            top[4:] = [top[3]] * 4
        left = [s(bx - 1, by + j) for j in range(4)]
        corner = s(bx - 1, by - 1)
        mode = m.modes[blk]
        has_t, has_l = top[0] is not None, left[0] is not None
        _cv["i4", mode] += 1
        for n, gone in (("A", not has_l), ("B", not has_t),
                        ("C", s(bx + 4, by - 1) is None or blk in (3, 7, 11, 13, 15)),
                        ("D", corner is None)):
            if gone:
                _cv["i4miss", mode, n] += 1
        need = {0: has_t, 1: has_l, 2: True, 3: has_t, 7: has_t, 8: has_l,
                4: has_t and has_l and corner is not None,
                5: has_t and has_l and corner is not None,
                6: has_t and has_l and corner is not None}[mode]
        if not need:
            raise Refused(E_INTRA, f"Intra_4x4 mode {mode} reads a sample not available")

        def P(x, y):
            if y == -1:
                return corner if x == -1 else top[x]
            return left[y]

        out = [[0] * 4 for _ in range(4)]
        for y in range(4):
            for x in range(4):
                if mode == 0:
                    v = P(x, -1)
                elif mode == 1:
                    v = P(-1, y)
                elif mode == 2:
                    if has_t and has_l:
                        v = (sum(top[:4]) + sum(left) + 4) >> 3
                    elif has_l:
                        v = (sum(left) + 2) >> 2
                    elif has_t:
                        v = (sum(top[:4]) + 2) >> 2
                    else:
                        v = 128
                elif mode == 3:
                    if x == 3 and y == 3:
                        v = (P(6, -1) + 3 * P(7, -1) + 2) >> 2
                    else:
                        v = (P(x + y, -1) + 2 * P(x + y + 1, -1) + P(x + y + 2, -1) + 2) >> 2
                elif mode == 4:
                    if x > y:
                        v = (P(x - y - 2, -1) + 2 * P(x - y - 1, -1) + P(x - y, -1) + 2) >> 2
                    elif x < y:
                        v = (P(-1, y - x - 2) + 2 * P(-1, y - x - 1) + P(-1, y - x) + 2) >> 2
                    else:
                        v = (P(0, -1) + 2 * P(-1, -1) + P(-1, 0) + 2) >> 2
                elif mode == 5:
                    z = 2 * x - y
                    if z >= 0 and z % 2 == 0:
                        v = (P(x - (y >> 1) - 1, -1) + P(x - (y >> 1), -1) + 1) >> 1
                    elif z > 0:
                        v = (P(x - (y >> 1) - 2, -1) + 2 * P(x - (y >> 1) - 1, -1) + P(x - (y >> 1), -1) + 2) >> 2
                    elif z == -1:
                        v = (P(-1, 0) + 2 * P(-1, -1) + P(0, -1) + 2) >> 2
                    else:
                        v = (P(-1, y - 1) + 2 * P(-1, y - 2) + P(-1, y - 3) + 2) >> 2
                elif mode == 6:
                    z = 2 * y - x
                    if z >= 0 and z % 2 == 0:
                        v = (P(-1, y - (x >> 1) - 1) + P(-1, y - (x >> 1)) + 1) >> 1
                    elif z > 0:
                        v = (P(-1, y - (x >> 1) - 2) + 2 * P(-1, y - (x >> 1) - 1) + P(-1, y - (x >> 1)) + 2) >> 2
                    elif z == -1:
                        v = (P(-1, 0) + 2 * P(-1, -1) + P(0, -1) + 2) >> 2
                    else:
                        v = (P(x - 1, -1) + 2 * P(x - 2, -1) + P(x - 3, -1) + 2) >> 2
                elif mode == 7:
                    if y % 2 == 0:
                        v = (P(x + (y >> 1), -1) + P(x + (y >> 1) + 1, -1) + 1) >> 1
                    else:
                        v = (P(x + (y >> 1), -1) + 2 * P(x + (y >> 1) + 1, -1) + P(x + (y >> 1) + 2, -1) + 2) >> 2
                else:
                    z = x + 2 * y
                    if z < 5 and z % 2 == 0:
                        v = (P(-1, y + (x >> 1)) + P(-1, y + (x >> 1) + 1) + 1) >> 1
                    elif z < 5:
                        v = (P(-1, y + (x >> 1)) + 2 * P(-1, y + (x >> 1) + 1) + P(-1, y + (x >> 1) + 2) + 2) >> 2
                    elif z == 5:
                        v = (P(-1, 2) + 3 * P(-1, 3) + 2) >> 2
                    else:
                        v = P(-1, 3)
                out[y][x] = v
        return out

    def _edges(self, pic, sl, plane, mbx, mby, size):
        s = lambda xn, yn: self._sample(pic, sl, None, plane, mbx, mby, xn, yn, size)
        top = [s(i, -1) for i in range(size)]
        left = [s(-1, j) for j in range(size)]
        corner = s(-1, -1)
        return (top if top[0] is not None else None), (left if left[0] is not None else None), corner

    def _i16_pred(self, pic, sl, mbx, mby, mode):
        top, left, corner = self._edges(pic, sl, pic.y, mbx, mby, 16)
        _count_edges("i16", mode, top, left, corner)
        ok = {0: top is not None, 1: left is not None, 2: True,
              3: top is not None and left is not None and corner is not None}[mode]
        if not ok:
            raise Refused(E_INTRA, f"Intra_16x16 mode {mode} reads a sample not available")
        if mode == 0:
            return [list(top) for _ in range(16)]
        if mode == 1:
            return [[left[y]] * 16 for y in range(16)]
        if mode == 2:
            if top and left:
                v = (sum(top) + sum(left) + 16) >> 5
            elif left:
                v = (sum(left) + 8) >> 4
            elif top:
                v = (sum(top) + 8) >> 4
            else:
                v = 128
            return [[v] * 16 for _ in range(16)]
        pt = lambda i: corner if i == -1 else top[i]
        pl = lambda j: corner if j == -1 else left[j]
        hs = sum((i + 1) * (pt(8 + i) - pt(6 - i)) for i in range(8))
        vs = sum((j + 1) * (pl(8 + j) - pl(6 - j)) for j in range(8))
        a = 16 * (left[15] + top[15])
        bb = (5 * hs + 32) >> 6
        c = (5 * vs + 32) >> 6
        return [[clip1((a + bb * (x - 7) + c * (y - 7) + 16) >> 5) for x in range(16)] for y in range(16)]

    def _chroma_pred(self, pic, sl, plane, mbx, mby, mode):
        top, left, corner = self._edges(pic, sl, plane, mbx, mby, 8)
        if plane is pic.cb:
            _count_edges("ich", mode, top, left, corner)
        ok = {0: True, 1: left is not None, 2: top is not None,
              3: top is not None and left is not None and corner is not None}[mode]
        if not ok:
            raise Refused(E_INTRA, f"intra chroma mode {mode} reads a sample not available")
        if mode == 1:
            return [[left[y]] * 8 for y in range(8)]
        if mode == 2:
            return [list(top) for _ in range(8)]
        if mode == 0:
            out = [[0] * 8 for _ in range(8)]
            for (xo, yo) in CHROMA_BLK:
                st = sum(top[xo:xo + 4]) if top else None
                sl_ = sum(left[yo:yo + 4]) if left else None
                if (xo, yo) in ((0, 0), (4, 4)):
                    if top and left:
                        v = (st + sl_ + 4) >> 3
                    elif left:
                        v = (sl_ + 2) >> 2
                    elif top:
                        v = (st + 2) >> 2
                    else:
                        v = 128
                elif (xo, yo) == (4, 0):
                    v = (st + 2) >> 2 if top else (sl_ + 2) >> 2 if left else 128
                else:
                    v = (sl_ + 2) >> 2 if left else (st + 2) >> 2 if top else 128
                for y in range(4):
                    for x in range(4):
                        out[yo + y][xo + x] = v
            return out
        pt = lambda i: corner if i == -1 else top[i]
        pl = lambda j: corner if j == -1 else left[j]
        hs = sum((i + 1) * (pt(4 + i) - pt(2 - i)) for i in range(4))
        vs = sum((j + 1) * (pl(4 + j) - pl(2 - j)) for j in range(4))
        a = 16 * (left[7] + top[7])
        bb = (34 * hs + 32) >> 6
        c = (34 * vs + 32) >> 6
        return [[clip1((a + bb * (x - 3) + c * (y - 3) + 16) >> 5) for x in range(8)] for y in range(8)]

    # ------------------------------------------------- the picture is complete

    def _finish(self, pic: Picture):
        if pic.slices > 1:
            _cv["slices>1"] += 1
        y, cb, cr = deblock(pic)                                      # DEC-DBF-001
        cur = RefFrame(y, cb, cr, pic.frame_num)
        mmco5 = False
        if pic.ref_idc:
            mmco5 = self._mark(pic, cur)                               # DEC-REF-001
        if mmco5:
            t = min(pic.top, pic.bottom)
            pic.top, pic.bottom = pic.top - t, pic.bottom - t
            pic.poc = min(pic.top, pic.bottom)
        # the "previous" values for the next picture (DEC-POC-001, DEC-FN-001)
        if pic.ref_idc:
            self.prev_ref_fn = 0 if mmco5 else pic.frame_num
            if mmco5:
                self.prev_msb, self.prev_lsb = 0, pic.top
            else:
                self.prev_msb, self.prev_lsb = pic.msb, pic.lsb
        self.prev_fn = 0 if mmco5 else pic.frame_num
        self.prev_fn_offset = 0 if mmco5 else pic.fn_offset
        c = pic.sps["crop"]
        self.events.append(Announce(pic.W, pic.H, (2 * c[0], 2 * c[1], 2 * c[2], 2 * c[3]),
                                    pic.poc, pic.idr, bytes(y), bytes(cb), bytes(cr)))
        self.pic = None

    def _mark(self, pic: Picture, cur: RefFrame) -> bool:
        max_fn = 1 << pic.sps["log2_mfn"]
        limit = max(pic.sps["max_refs"], 1)
        curr = pic.frame_num
        kind = pic.marking[0]
        mmco5 = False
        cur_long = False
        if kind == "idr":
            self.refs = []
            if pic.marking[1]:
                cur.long, cur.lt_idx, self.max_lt = True, 0, 0
                cur_long = True
            else:
                self.max_lt = None
        elif kind == "window":
            shorts = [f for f in self.refs if not f.long]
            if len(self.refs) >= limit:
                if not shorts:
                    raise Refused(E_REF, "the sliding window has no short-term frame to remove")
                victim = min(shorts, key=lambda f: self._picnum(f, curr, max_fn))
                self.refs.remove(victim)
                _cv["window"] += 1
        else:
            for a in pic.marking[1]:
                op = a["op"]
                _cv["mmco", op] += 1
                if op in (1, 3):
                    pnx = curr - (a["diff"] + 1)
                    hit = [f for f in self.refs if not f.long and self._picnum(f, curr, max_fn) == pnx]
                    if not hit:
                        raise Refused(E_REF, f"operation {op} names no short-term frame")
                    if op == 1:
                        self.refs.remove(hit[0])
                    else:
                        if self.max_lt is None or a["lti"] > self.max_lt:
                            raise Refused(E_REF, "a long-term index above MaxLongTermFrameIdx")
                        self.refs = [f for f in self.refs if not (f.long and f.lt_idx == a["lti"])]
                        hit[0].long, hit[0].lt_idx = True, a["lti"]
                elif op == 2:
                    hit = [f for f in self.refs if f.long and f.lt_idx == a["ltpn"]]
                    if not hit:
                        raise Refused(E_REF, "operation 2 names no long-term frame")
                    self.refs.remove(hit[0])
                elif op == 4:
                    self.max_lt = None if a["max1"] == 0 else a["max1"] - 1
                    self.refs = [f for f in self.refs
                                 if not (f.long and (self.max_lt is None or f.lt_idx > self.max_lt))]
                elif op == 5:
                    self.refs = []
                    self.max_lt = None
                    mmco5 = True
                elif op == 6:
                    if self.max_lt is None or a["lti"] > self.max_lt:
                        raise Refused(E_REF, "a long-term index above MaxLongTermFrameIdx")
                    self.refs = [f for f in self.refs if not (f.long and f.lt_idx == a["lti"])]
                    cur.long, cur.lt_idx = True, a["lti"]
                    cur_long = True
        if mmco5:
            cur.frame_num = 0
        if not cur_long:
            cur.long = False
        self.refs.append(cur)
        if len(self.refs) > limit:
            raise Refused(E_REF, f"{len(self.refs)} reference frames, more than {limit}")
        return mmco5


# ------------------------------------------------------------------ the blocks

def read_level(b: Bits, suffix: int, plus2: bool) -> tuple[int, int]:
    """DEC-LVL-001: one level after the trailing ones, and the next suffixLength."""
    prefix = 0
    while b.u(1) == 0:
        prefix += 1
        if prefix > 15:
            raise Refused(E_CAVLC, "level_prefix above 15")
    if prefix == 14 and suffix == 0:
        size = 4
    elif prefix == 15:
        size = prefix - 3
    else:
        size = suffix
    _cv["lvl", prefix, suffix] += 1
    code = (min(15, prefix) << suffix) + (b.u(size) if size else 0)
    if prefix == 15 and suffix == 0:
        code += 15
    if plus2:
        code += 2
    level = (code + 2) >> 1 if code % 2 == 0 else (-code - 1) >> 1
    if suffix == 0:
        suffix = 1
    if abs(level) > (3 << (suffix - 1)) and suffix < 6:
        suffix += 1
    return level, suffix


def read_block(b: Bits, nc: int, n: int) -> tuple[list[int], int]:
    """DEC-BLK-001: n coefficients in list order, and TotalCoeff."""
    col = "-1" if nc < 0 else "0" if nc < 2 else "2" if nc < 4 else "4" if nc < 8 else "8"
    t1, tc = b.code(CT[col], "coeff_token")
    _cv["ct", col, t1, tc] += 1
    if tc > n:
        raise Refused(E_CAVLC, f"TotalCoeff {tc} in a block of {n}")
    out = [0] * n
    if tc == 0:
        return out, 0
    levels = []
    suffix = 1 if tc > 10 and t1 < 3 else 0
    for i in range(tc):
        if i < t1:
            levels.append(1 - 2 * b.u(1))
            continue
        level, suffix = read_level(b, suffix, i == t1 and t1 < 3)
        levels.append(level)
    if tc < n:
        tz = b.code(TZ[(4 if n == 4 else 16, tc)], "total_zeros")
        _cv["tz", 4 if n == 4 else 16, tc, tz] += 1
        if tc + tz > n:
            raise Refused(E_CAVLC, f"total_zeros {tz} with TotalCoeff {tc} in a block of {n}")
    else:
        tz = 0
    left = tz
    runs = []
    for i in range(tc - 1):
        if left > 0:
            r = b.code(RB[left], "run_before")
            _cv["rb", min(left, 7), r] += 1
            if r > left:
                raise Refused(E_CAVLC, f"run_before {r} with {left} zeros left")
        else:
            r = 0
        runs.append(r)
        left -= r
    runs.append(left)
    pos = -1
    for i in range(tc - 1, -1, -1):
        pos += runs[i] + 1
        out[pos] = levels[i]
    return out, tc


def _v(qp: int, r: int, c: int) -> int:
    row = V[qp % 6]
    if r % 2 == 0 and c % 2 == 0:
        return row[0]
    if r % 2 == 1 and c % 2 == 1:
        return row[1]
    return row[2]


def dequant(coef: list[int], qp: int, keep_dc=None) -> list[list[int]]:
    """DEC-DQ-001's 4x4 rule; position (0, 0) is `keep_dc` when given."""
    k = qp // 6
    d = [[(coef[4 * r + c] * _v(qp, r, c)) << k for c in range(4)] for r in range(4)]
    if keep_dc is not None:
        d[0][0] = keep_dc
    return d


H4 = ((1, 1, 1, 1), (1, 1, -1, -1), (1, -1, -1, 1), (1, -1, 1, -1))


def luma_dc(lst: list[int], qp: int) -> list[list[int]]:
    """DEC-DQ-001: dcY[r][c], the DC of the 4x4 block at x = 4c, y = 4r."""
    c = [[0] * 4 for _ in range(4)]
    for k, v in enumerate(lst):
        c[ZIGZAG[k] // 4][ZIGZAG[k] % 4] = v
    t = [[sum(H4[i][m] * c[m][j] for m in range(4)) for j in range(4)] for i in range(4)]
    f = [[sum(t[i][m] * H4[m][j] for m in range(4)) for j in range(4)] for i in range(4)]
    k = qp // 6
    v0 = V[qp % 6][0]
    return [[(f[r][cc] * v0 * (1 << (k + 4)) + 32) >> 6 for cc in range(4)] for r in range(4)]


def chroma_dc(lst: list[int], qpc: int) -> list[int]:
    """DEC-DQ-001: dcC by chroma4x4BlkIdx 0..3."""
    c0, c1, c2, c3 = lst
    f = (c0 + c1 + c2 + c3, c0 - c1 + c2 - c3, c0 + c1 - c2 - c3, c0 - c1 - c2 + c3)
    k = qpc // 6
    v0 = V[qpc % 6][0]
    return [(x * v0 * (1 << k)) >> 1 for x in f]


def _pass(x0, x1, x2, x3):
    e0, e1 = x0 + x2, x0 - x2
    e2, e3 = (x1 >> 1) - x3, x1 + (x3 >> 1)
    return e0 + e3, e1 + e2, e1 - e2, e0 - e3


def itrans(d: list[list[int]]) -> list[list[int]]:
    """DEC-IT-001: rows, then columns, then (h + 32) >> 6."""
    g = [list(_pass(*row)) for row in d]
    cols = [_pass(g[0][c], g[1][c], g[2][c], g[3][c]) for c in range(4)]
    return [[(cols[c][r] + 32) >> 6 for c in range(4)] for r in range(4)]


# ---------------------------------------------------------------- DEC-MC-001

def _tap(a, b, c, d, e, f):
    return a - 5 * b + 20 * c + 20 * d - 5 * e + f


def luma_sample(ref, W, H, xp, yp, mx, my) -> int:
    X, Y = xp + (mx >> 2), yp + (my >> 2)
    fx, fy = mx & 3, my & 3

    def R(i, j):
        return ref[clip3(0, H - 1, Y + j) * W + clip3(0, W - 1, X + i)]

    def b1(i, j):
        return _tap(*(R(i + t, j) for t in range(-2, 4)))

    def Bh(i, j):
        return clip1((b1(i, j) + 16) >> 5)

    def Bv(i, j):
        return clip1((_tap(*(R(i, j + t) for t in range(-2, 4))) + 16) >> 5)

    def J():
        return clip1((_tap(*(b1(0, t) for t in range(-2, 4))) + 512) >> 10)

    def avg(u, v):
        return (u + v + 1) >> 1

    table = {
        (0, 0): lambda: R(0, 0),
        (0, 1): lambda: avg(R(0, 0), Bv(0, 0)),
        (0, 2): lambda: Bv(0, 0),
        (0, 3): lambda: avg(Bv(0, 0), R(0, 1)),
        (1, 0): lambda: avg(R(0, 0), Bh(0, 0)),
        (1, 1): lambda: avg(Bh(0, 0), Bv(0, 0)),
        (1, 2): lambda: avg(Bv(0, 0), J()),
        (1, 3): lambda: avg(Bv(0, 0), Bh(0, 1)),
        (2, 0): lambda: Bh(0, 0),
        (2, 1): lambda: avg(Bh(0, 0), J()),
        (2, 2): lambda: J(),
        (2, 3): lambda: avg(J(), Bh(0, 1)),
        (3, 0): lambda: avg(Bh(0, 0), R(1, 0)),
        (3, 1): lambda: avg(Bh(0, 0), Bv(1, 0)),
        (3, 2): lambda: avg(J(), Bv(1, 0)),
        (3, 3): lambda: avg(Bv(1, 0), Bh(0, 1)),
    }
    return table[(fx, fy)]()


def chroma_sample(ref, W, H, xc, yc, mx, my) -> int:
    X, Y = xc + (mx >> 3), yc + (my >> 3)
    fx, fy = mx & 7, my & 7

    def R(i, j):
        return ref[clip3(0, H - 1, Y + j) * W + clip3(0, W - 1, X + i)]

    return ((8 - fx) * (8 - fy) * R(0, 0) + fx * (8 - fy) * R(1, 0)
            + (8 - fx) * fy * R(0, 1) + fx * fy * R(1, 1) + 32) >> 6


# --------------------------------------------------------------- DEC-DBF-001

def deblock(pic: Picture):
    """The loop filter over the whole picture, macroblock by macroblock."""
    y, cb, cr = list(pic.y), list(pic.cb), list(pic.cr)
    W = pic.W
    for a, m in enumerate(pic.mbs):
        sl = m.slice
        if sl.dbf_idc == 1:
            continue
        mbx, mby = a % W, a // W
        left = pic.mbs[a - 1] if mbx > 0 else None
        above = pic.mbs[a - W] if mby > 0 else None
        if sl.dbf_idc == 2:
            if left is not None and a - 1 < sl.first_mb:
                left = None
            if above is not None and a - W < sl.first_mb:
                above = None
        # luma: vertical edges, then horizontal
        bs_v = [[0] * 16 for _ in range(4)]
        bs_h = [[0] * 16 for _ in range(4)]
        for e in range(4):
            for k in range(16):
                bs_v[e][k] = _bs(m, left, e, k, vertical=True)
                bs_h[e][k] = _bs(m, above, e, k, vertical=False)
        for vertical, bs, nb in ((True, bs_v, left), (False, bs_h, above)):
            for e in range(4):
                if e == 0 and nb is None:
                    continue
                qpp = _qp(nb if e == 0 else m)
                qpq = _qp(m)
                for k in range(16):
                    _cv["bs", "luma", bs[e][k]] += 1
                    if bs[e][k]:
                        _filter(y, 16 * W, 16 * mbx, 16 * mby, 4 * e, k, vertical, bs[e][k],
                                (qpp + qpq + 1) >> 1, sl, chroma=False)
        for plane in (cb, cr):
            for vertical, bs, nb in ((True, bs_v, left), (False, bs_h, above)):
                for e in (0, 1):
                    if e == 0 and nb is None:
                        continue
                    qpp = QPC[clip3(0, 51, _qp(nb if e == 0 else m) + sl.cqo)]
                    qpq = QPC[clip3(0, 51, _qp(m) + sl.cqo)]
                    for k in range(8):
                        s = bs[2 * e][2 * k]
                        _cv["bs", "chroma", s] += 1
                        if s:
                            _filter(plane, 8 * W, 8 * mbx, 8 * mby, 4 * e, k, vertical, s,
                                    (qpp + qpq + 1) >> 1, sl, chroma=True)
    return y, cb, cr


def _count_edges(kind: str, mode: int, top, left, corner):
    """VER-STREAM-001: an Intra_16x16 or chroma mode, and which neighbours were missing."""
    _cv[kind, mode] += 1
    for n, gone in (("A", left is None), ("B", top is None), ("D", corner is None)):
        if gone:
            _cv[kind + "miss", mode, n] += 1


def _qp(m: Mb) -> int:
    return 0 if m.kind == "PCM" else m.qp


def _bs(m: Mb, nb, e: int, k: int, vertical: bool) -> int:
    """DEC-BS-001 for luma edge e (0..3) at sample k along it."""
    if vertical:
        q = BLK_AT[(4 * e, 4 * (k // 4))]
        if e == 0:
            if nb is None:
                return 0
            pm, p = nb, BLK_AT[(12, 4 * (k // 4))]
        else:
            pm, p = m, BLK_AT[(4 * e - 4, 4 * (k // 4))]
    else:
        q = BLK_AT[(4 * (k // 4), 4 * e)]
        if e == 0:
            if nb is None:
                return 0
            pm, p = nb, BLK_AT[(4 * (k // 4), 12)]
        else:
            pm, p = m, BLK_AT[(4 * (k // 4), 4 * e - 4)]
    if m.intra or pm.intra:
        return 4 if e == 0 else 3
    if m.tc[q] or pm.tc[p]:
        return 2
    if m.refpic[q] is not pm.refpic[p]:
        return 1
    (a0, a1), (b0, b1) = m.mv[q], pm.mv[p]
    if abs(a0 - b0) >= 4 or abs(a1 - b1) >= 4:
        return 1
    return 0


def _filter(plane, stride, x0, y0, e, k, vertical, bs, qpav, sl: Slice, chroma: bool):
    """DEC-DBT-001 and DEC-DBFL-001 on one row (or column) of an edge."""
    if vertical:
        idx = [(y0 + k) * stride + x0 + e + i for i in range(-4, 4)]
    else:
        idx = [(y0 + e + i) * stride + x0 + k for i in range(-4, 4)]
    p3, p2, p1, p0, q0, q1, q2, q3 = (plane[i] for i in idx)
    ia = clip3(0, 51, qpav + sl.alpha_off)
    ib = clip3(0, 51, qpav + sl.beta_off)
    alpha, beta = ALPHA[ia], BETA[ib]
    if not (abs(p0 - q0) < alpha and abs(p1 - p0) < beta and abs(q1 - q0) < beta):
        return
    ap, aq = abs(p2 - p0), abs(q2 - q0)
    out = {}
    if bs < 4:
        tc0 = TC0[ia][bs - 1]
        tc = tc0 + 1 if chroma else tc0 + (ap < beta) + (aq < beta)
        delta = clip3(-tc, tc, (((q0 - p0) << 2) + (p1 - q1) + 4) >> 3)
        out[3], out[4] = clip1(p0 + delta), clip1(q0 - delta)
        if not chroma:
            if ap < beta:
                out[2] = p1 + clip3(-tc0, tc0, (p2 + ((p0 + q0 + 1) >> 1) - (p1 << 1)) >> 1)
            if aq < beta:
                out[5] = q1 + clip3(-tc0, tc0, (q2 + ((p0 + q0 + 1) >> 1) - (q1 << 1)) >> 1)
    elif chroma:
        out[3] = (2 * p1 + p0 + q1 + 2) >> 2
        out[4] = (2 * q1 + q0 + p1 + 2) >> 2
    else:
        if ap < beta and abs(p0 - q0) < (alpha >> 2) + 2:
            out[3] = (p2 + 2 * p1 + 2 * p0 + 2 * q0 + q1 + 4) >> 3
            out[2] = (p2 + p1 + p0 + q0 + 2) >> 2
            out[1] = (2 * p3 + 3 * p2 + p1 + p0 + q0 + 4) >> 3
        else:
            out[3] = (2 * p1 + p0 + q1 + 2) >> 2
        if aq < beta and abs(p0 - q0) < (alpha >> 2) + 2:
            out[4] = (p1 + 2 * p0 + 2 * q0 + 2 * q1 + q2 + 4) >> 3
            out[5] = (p0 + q0 + q1 + q2 + 2) >> 2
            out[6] = (2 * q3 + 3 * q2 + q1 + q0 + p0 + 4) >> 3
        else:
            out[4] = (2 * q1 + q0 + p1 + 2) >> 2
    for i, v in out.items():
        plane[idx[i]] = v


# ------------------------------------------------------------------ the oracle

def golden(stream: bytes) -> list:
    """VER-MODEL-002: the events a byte stream decodes to."""
    return Model().decode(stream)
