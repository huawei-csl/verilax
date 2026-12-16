"""The slice-data sequencer (hw-spire/sd.py, ARCH-SD-001) held to the golden model.

Run under Spire's interpreter (test_parse_spire.py does). It drives `Parse` —
the front, `h264_expg`, `h264_ps`, `h264_sh` and `h264_sd` with `h264_blk` —
on whole streams, unit by unit, with the model decoding each unit alongside.
What the model reads of a slice's data is traced as it decodes (every read
of DEC-SD-001 and DEC-MBL-001, each block of DEC-CAVLC-001 with the nC it was
read with, each macroblock's QPY, where the slice ends), and the hardware is
held to it:

- its tokens equal, in order, to those the trace names;
- each nC request names the block the model reads next, and is answered with
  the nC the model used;
- a slice the model refuses with a class of parse's own (3, 4, 9, 10): one
  pulse on `err_valid` with that class, the tokens up to the refused read
  (and the coefficients of a block refused part-way), the unit dropped;
- one the model refuses later, in a unit parse does not hold (classes 5 to 8):
  every token up to that point, no refusal before it; then the bench pulses
  `restart`, as that unit would;
- after every unit, the picture in progress (`pic_open`, `pic_done`,
  `pic_idr`) equal to the model's.

The streams are the generator's: small random configurations (h264_corpus's,
at most 4 x 3 macroblocks and six pictures), half of the slices read each
given one fault aimed at one read of the sequencer — the RBSP cut inside it, a
value past its range, an Exp-Golomb code of 32 zeros, a pcm_alignment_zero_bit
of 1, a coeff_token of 16 zeros, bits after a picture's last macroblock, an
mvd that puts the vector out of range (refused beyond parse) —
the one used least so far of those the slice has a read for, so every read
meets every fault it can; and the corpus streams named on the command line,
whole.

    sd_sim.py <seed> <random streams> [<corpus stream name> ...]   exit 1 on a mismatch
"""

from __future__ import annotations

import copy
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
from h264_stream import BitWriter, nal       # noqa: E402

try:
    import sd as SD                          # noqa: E402
    from parse import Parse                  # noqa: E402
    from spire import Reset                  # noqa: E402
    from spire.simulator import Simulator    # noqa: E402
except ModuleNotFoundError as _e:
    # Without Spire (the Verilator harness, h264_sim.py, runs in the plain
    # environment) the random streams below are still made: they need only
    # h264_sd's token numbers, read out of hw-spire/sd.py's source. The rig
    # needs Spire and is not built.
    if (_e.name or "").split(".")[0] not in ("spire", "pyosys", "aigverse"):
        raise
    import spire_source
    SD = spire_source.namespace("sd.py")

PARSE_CLASSES = (M.E_PARAM, M.E_UNSUP, M.E_SYNTAX, M.E_CAVLC, M.E_ADDR, M.E_RBSP)


# ------------------------------------------------------------------ the model's trace

class _Trace:
    on = False
    depth = 0
    recs: list = []
    spans: dict = {}            # record index -> (first bit, bit after) in the RBSP


TR = _Trace()


class TBits(M.Bits):
    """The model's bit reader, recording each read the slice data makes (not
    the reads inside another: ue's u, a block's codes)."""

    def _rec(self, rec, f, *args):
        start = self.pos
        TR.depth += 1
        try:
            v = f(*args)
        finally:
            TR.depth -= 1
        if TR.on and TR.depth == 0:
            TR.spans[len(TR.recs)] = (start, self.pos)
            TR.recs.append(rec + (v,))
        return v

    def u(self, n):
        return self._rec(("u", n), super().u, n)

    def ue(self):
        return self._rec(("ue",), super().ue)

    def se(self):
        return self._rec(("se",), super().se)

    def te(self, cmax):
        return self._rec(("te",), super().te, cmax)


class tracing:
    """The model's functions wrapped to trace, for the duration."""

    def __enter__(self):
        self.saved = {k: getattr(M, k) for k in ("Bits", "read_block", "_rng", "read_slice_header")}
        self.meth = {k: getattr(M.Model, k) for k in ("_slice_data", "_finish", "_skip", "_mb",
                                                       "_residual", "_nc")}
        orig, meth = self.saved, self.meth

        def read_block(b, nc, n):
            if not TR.on or TR.depth:
                return orig["read_block"](b, nc, n)
            start = b.pos
            TR.depth += 1
            try:
                lst, tc = orig["read_block"](b, nc, n)
            finally:
                TR.depth -= 1
            TR.spans[len(TR.recs)] = (start, b.pos)
            TR.recs.append(("blk", nc, n, lst, tc))
            return lst, tc

        def rng(v, lo, hi, what, code=M.E_SYNTAX):
            if not lo <= v <= hi and TR.on and TR.recs and TR.recs[-1][-1] == v:
                TR.spans.pop(len(TR.recs) - 1, None)
                TR.recs.pop()                           # the read is refused: no token for it
            return orig["_rng"](v, lo, hi, what, code)

        def read_slice_header(b, idr, ref_idc, sps, pps, pic, active, discard):
            h = orig["read_slice_header"](b, idr, ref_idc, sps, pps, pic, active, discard)
            if h is not None:
                TR.recs.append(("slice", h.first_mb, pic is None, h.p, h.n_ref - 1))
            return h

        def slice_data(model, b, pic, sl):
            TR.on = True
            try:
                meth["_slice_data"](model, b, pic, sl)
                if pic.done < pic.W * pic.H:
                    TR.recs.append(("send", pic.done, False))
            finally:
                TR.on = False

        def finish(model, pic):
            if TR.on:
                TR.recs.append(("send", pic.done, True))
            return meth["_finish"](model, pic)

        def skip(model, pic, sl, a):
            TR.recs.append(("skip", a))
            return meth["_skip"](model, pic, sl, a)

        def mb(model, b, pic, sl, a):
            TR.recs.append(("mb", a))
            meth["_mb"](model, b, pic, sl, a)
            TR.recs.append(("mbend", a, pic.mbs[a].qp))

        def residual(model, b, pic, sl, m, mbx, mby, cbp_l, cbp_c):
            TR.recs.append(("qp", m.qp))
            return meth["_residual"](model, b, pic, sl, m, mbx, mby, cbp_l, cbp_c)

        def nc(model, pic, sl, m, mbx, mby, x, y, plane):
            v = meth["_nc"](model, pic, sl, m, mbx, mby, x, y, plane)
            TR.recs.append(("nc", x, y, plane, v))
            return v

        M.Bits, M.read_block, M._rng, M.read_slice_header = TBits, read_block, rng, read_slice_header
        M.Model._slice_data, M.Model._finish, M.Model._skip = slice_data, finish, skip
        M.Model._mb, M.Model._residual, M.Model._nc = mb, residual, nc
        return self

    def __exit__(self, *exc):
        for k, v in self.saved.items():
            setattr(M, k, v)
        for k, v in self.meth.items():
            setattr(M.Model, k, v)


# ------------------------------------------------------------------ the trace, as tokens

class _End(Exception):
    pass


class _Cur:
    """The trace read in order; `tags` names, per record, the state of h264_sd
    that reads it and the macroblock address (for the fault injector)."""

    def __init__(self, recs):
        self.r, self.i = recs, 0
        self.tags: dict = {}
        self.a = 0

    def tag(self, state):
        self.tags[self.i - 1] = (state, self.a)

    def peek(self):
        return self.r[self.i] if self.i < len(self.r) else None

    def take(self, kind=None):
        if self.i >= len(self.r):
            raise _End
        x = self.r[self.i]
        if kind and x[0] != kind:
            raise AssertionError(f"trace: {kind} wanted, {x[:3]} found")
        self.i += 1
        return x


def _sat(v: int) -> int:
    return max(-65536, min(65535, v)) & 0x1FFFF


def _mb(c: _Cur, toks: list, ncs: list, a: int, p: bool, nref: int, cover: Counter):
    c.a = a
    t = c.take("ue")[1]
    c.tag("MBT")
    toks.append((SD.T_MB, a, t))
    inter = p and t < 5
    itype = t - 5 if p else t
    cover["mb", "P" if p else "I", "P" if inter else "PCM" if itype == 25 else "I4" if itype == 0 else "I16"] += 1
    if inter:
        cover["P mb_type", t] += 1
        if t < 3:
            npart = 1 if t == 0 else 2
            if nref > 0:
                for i in range(npart):
                    toks.append((SD.T_REF, i, c.take("te")[1]))
                    c.tag("REF")
                    cover["ref", "u(1)" if nref == 1 else "ue(v)"] += 1
            for i in range(npart):
                for k in (0, 1):
                    toks.append((SD.T_MVD, i << 3 | k, _sat(c.take("se")[1])))
                    c.tag("MVD")
        else:
            subs = []
            for i in range(4):
                v = c.take("ue")[1]
                c.tag("SUB")
                subs.append(v)
                toks.append((SD.T_SUB, i, v))
                cover["sub_mb_type", v] += 1
            if t == 3 and nref > 0:
                for i in range(4):
                    toks.append((SD.T_REF, i, c.take("te")[1]))
                    c.tag("REF")
                    cover["ref", "u(1)" if nref == 1 else "ue(v)"] += 1
            for i in range(4):
                for s in range((1, 2, 2, 4)[subs[i]]):
                    for k in (0, 1):
                        toks.append((SD.T_MVD, i << 3 | s << 1 | k, _sat(c.take("se")[1])))
                        c.tag("MVD")
        toks.append((SD.T_CBP, a, M.CBP["inter"][c.take("ue")[1]]))
        c.tag("CBP")
    elif itype == 25:
        while c.peek() is not None and c.peek()[:2] == ("u", 1):
            c.take()
            c.tag("PCMA")
        for i in range(384):
            toks.append((SD.T_PCM, i, c.take("u")[2]))
            c.tag("PCM")
        q = c.take("mbend")[2]
        toks += [(SD.T_QP, a, q), (SD.T_MBEND, a, 0)]
        return
    elif itype == 0:
        for blk in range(16):
            f = c.take("u")[2]
            c.tag("I4")
            if not f:
                f = c.take("u")[2]
                c.tag("I4")
            else:
                f = 8
            toks.append((SD.T_I4, blk, f))
        toks.append((SD.T_CHROMA, a, c.take("ue")[1]))
        c.tag("CHR")
        toks.append((SD.T_CBP, a, M.CBP["intra"][c.take("ue")[1]]))
        c.tag("CBP")
    else:
        toks.append((SD.T_CHROMA, a, c.take("ue")[1]))
        c.tag("CHR")
    if c.peek() is not None and c.peek()[0] == "se":
        c.take()
        c.tag("QPD")
    toks.append((SD.T_QP, a, c.take("qp")[1]))
    i16 = not inter and itype != 0
    first, dcs = True, 0
    while c.peek() is not None and c.peek()[0] in ("nc", "blk"):
        x = c.take()
        if x[0] == "nc":
            _, xx, yy, plane, v = x
            if plane is None:
                bid = 16 if i16 and first else M.BLK_AT[(xx, yy)]
            else:
                bid = 20 + 4 * plane + M.CHROMA_BLK.index((xx, yy))
            ncs.append((bid, v))
            first = False
            x = c.take("blk")
        else:
            bid = 17 + dcs
            dcs += 1
        c.tag("BLK")
        _, _, n, lst, tc = x
        for pos in range(n - 1, -1, -1):
            if lst[pos]:
                toks.append((SD.T_COEF, bid << 4 | pos, lst[pos] & 0x1FFFF))
        toks.append((SD.T_TC, bid, tc))
        cover["block", n] += 1
    c.take("mbend")
    toks.append((SD.T_MBEND, a, 0))


def expected(recs: list, cover: Counter, tags: dict | None = None) -> tuple[list, list]:
    """(the tokens, the nC requests as (block, nC)) the trace of one unit names;
    `tags`, if given, is filled with _Cur's."""
    toks: list = []
    ncs: list = []
    c = _Cur(recs)
    if tags is not None:
        c.tags = tags
    try:
        if c.peek() is None:
            return toks, ncs
        _, fm, newpic, p, nref = c.take("slice")
        c.a = fm
        toks.append((SD.T_SLICE, fm, int(newpic)))
        while c.peek() is not None:
            x = c.take()
            if x[0] == "skip":
                toks.append((SD.T_SKIP, x[1], 0))
                c.a = x[1] + 1
            elif x[0] == "send":
                toks.append((SD.T_SEND, x[1], int(x[2])))
            elif x[0] == "mb":
                _mb(c, toks, ncs, x[1], p, nref, cover)
                c.a = x[1] + 1
            elif x[0] == "ue" and p:
                c.tag("RUN")
                cover["mb_skip_run", min(x[1], 3)] += 1        # mb_skip_run
            else:
                raise AssertionError(f"trace: {x[:3]} out of place")
    except _End:
        pass
    return toks, ncs


# ------------------------------------------------------------------ the streams

def _bits(data: bytes) -> list[int]:
    return [(x >> (7 - k)) & 1 for x in data for k in range(8)]


def _rebuild(u: bytes, data_bits: list[int]) -> bytes:
    """The unit with these RBSP bits before its stop bit."""
    w = BitWriter()
    w.bits = list(data_bits)
    return nal((u[0] >> 5) & 3, u[0] & 31, w.trailing())[4:]


# the faults, each aimed at a read of one state of h264_sd; tried in turn
FAULTS = ([("cut", st) for st in ("RUN", "MBT", "I4", "CHR", "SUB", "REF", "MVD", "CBP", "QPD", "PCMA", "PCM",
                                   "BLK")]
          + [("range", st) for st in ("MBT", "CHR", "SUB", "REF", "CBP", "QPD", "RUN")]
          + [("long", st) for st in ("MBT", "CHR", "CBP", "MVD")]
          + [("pcmbit", "PCMA"), ("cavlc", "BLK"), ("tail", "MBT"), ("big", "MVD")])


def fault(r: random.Random, u: bytes, recs: list, tags: dict, total: int, kind: str, state: str):
    """The unit with one fault of `kind` at a read of `state`, or None if the
    slice has no such read."""
    rb = M.rbsp(u)
    bits = _bits(rb)[:M.Bits(rb).stop]
    slice_rec = recs[0] if recs and recs[0][0] == "slice" else None
    if slice_rec is None:
        return None
    if kind == "tail":
        if not any(x[0] == "send" and x[2] for x in recs):
            return None
        return _rebuild(u, bits + [1, 1, 0, 1])
    hits = [i for i, (st, _) in tags.items() if st == state and i in TR_SPANS]
    if not hits:
        return None
    i = r.choice(hits)
    start, end = TR_SPANS[i]
    rec, addr = recs[i], tags[i][1]
    if kind == "cut":
        c = start + (r.randint(1, end - start - 1) if end - start > 1 else 0)
        return _rebuild(u, bits[:c])
    if kind == "pcmbit":
        return _rebuild(u, bits[:start] + [1] + bits[end:])
    if kind == "cavlc":
        return _rebuild(u, bits[:start] + [0] * 16 + bits[start + 16:])
    w = BitWriter()
    if kind == "big":                   # a vector out of range: refused beyond parse (class 8)
        w.se(r.choice((9000, -9000, 3000, -3000, 100000, -100000)))
    elif kind == "long":
        w.bits = [0] * 32 + [1] + [r.getrandbits(1) for _ in range(32)]
    else:
        p, nref = slice_rec[3], slice_rec[4]
        if state == "MBT":
            w.ue(r.choice((31 if p else 26, 40, 1000)))
        elif state in ("CHR", "SUB"):
            w.ue(r.randint(4, 9))
        elif state == "REF":
            if rec[0] != "te" or nref < 2:
                return None
            w.ue(nref + r.randint(1, 3))
        elif state == "CBP":
            w.ue(r.randint(48, 60))
        elif state == "QPD":
            w.se(r.choice((26, -27, 40, -100)))
        elif state == "RUN":
            w.ue(total - addr + r.randint(1, 3))
    return _rebuild(u, bits[:start] + w.bits + bits[end:])


TR_SPANS: dict = {}


def stream_units(r: random.Random, k: int, used: Counter):
    """(the name, the units) of the k-th random stream: a small random
    configuration's stream, half of the slices it reads each given one fault: of the
    FAULTS the slice has a read for, the one used least so far (`used`)."""
    global TR_SPANS
    seed = r.randrange(1 << 30)
    rr = random.Random(seed)
    cfg = C.random_config(rr)
    cfg.W, cfg.H = min(cfg.W, rr.randint(1, 4)), min(cfg.H, rr.randint(1, 3))
    cfg.crop = (0, 0, 0, 0)
    cfg.frames = min(cfg.frames, rr.randint(2, 6))
    cfg.p_idr = rr.choice((0.3, 0.6))   # a refusal discards the slices up to the next IDR picture
    cfg.p_pcm = rr.choice((0.03, 0.12, 0.25))
    if rr.random() < 0.3:
        cfg.pps[0]["nrl0"] = 1          # two references: ref_idx_l0 is one bit
    stream, _ = G.generate(cfg, seed)
    units = M.nal_units(stream)
    model = M.Model()
    M._cv = model.cover
    out = []
    for u in units:
        bad = None
        if (u[0] & 31) in (1, 5) and r.random() < 0.5:
            # the slice as the model would read it here, on a copy of the model, so
            # a fault is aimed only at a slice that is read, not one discarded
            trial = copy.deepcopy(model)
            M._cv = trial.cover
            TR.recs, TR.spans = [], {}
            with tracing():
                try:
                    trial._nal(u)
                except M.Refused:
                    pass
            M._cv = model.cover
            recs, TR_SPANS = TR.recs, TR.spans
            tags: dict = {}
            expected(recs, Counter(), tags)
            if recs:
                for f in sorted(FAULTS, key=lambda f: (used[f], r.random())):
                    bad = fault(r, u, recs, tags, cfg.W * cfg.H, *f)
                    if bad is not None:
                        used[f] += 1
                        break
        unit = bad if bad is not None else u
        try:
            model._nal(unit)
        except M.Refused as e:
            model._refuse(e)
        out.append(unit)
    return f"random {k} (seed {seed}, {cfg.W}x{cfg.H})", out


def streams(seed: int, n: int):
    """The n random streams of a seed, from a generator of their own (the
    rig's handshakes draw from another), so a model-only run sees the same."""
    r = random.Random(f"sd_sim streams {seed}")
    used: Counter = Counter()
    for k in range(n):
        yield stream_units(r, k, used)


# ------------------------------------------------------------------ the rig

class Rig:
    def __init__(self, sim, rnd: random.Random):
        self.sim, self.rnd = sim, rnd
        sim.reset(True); sim.step(); sim.reset(False)
        for k in ("in_valid", "in_last", "sps_rd", "pps_rd", "restart", "op_ready", "nc_valid", "nc", "t_ready"):
            sim.set(k, 0)
        sim.set("go", 1)                         # no dpb here: every header taken at once
        self.cycles = 0

    def restart(self):
        self.sim.set("restart", 1)
        self.sim.step(); self.cycles += 1
        self.sim.set("restart", 0)

    def unit(self, u: bytes, follow: bool, toks: list, ncs: list, later: bool, cover: Counter, tag: str):
        """Feed one unit (and the next start code); hold what comes out to the
        trace's tokens. `later`: the model refuses beyond parse, so restart once
        the tokens are out. What differed."""
        sim, rnd = self.sim, self.rnd
        stream = b"\0\0\0\1" + u + (b"\0\0\0\1" if follow else b"")
        st = {"got": [], "errs": [], "nc": 0, "delay": rnd.randint(0, 3), "restarted": False,
              "ncwait": 0, "fail_state": None}
        errors = []

        def observe():
            sim.set("restart", 0)
            sim.set("op_ready", int(rnd.random() < 0.7))
            ready = rnd.random() < 0.75
            sim.set("t_ready", int(ready))
            sim.set("nc_valid", 0)
            beyond = later and len(st["got"]) >= len(toks)
            if later and beyond and not st["restarted"]:
                if st["delay"] == 0:
                    sim.set("restart", 1)
                    st["restarted"] = True
                    cover["restart after", SD.NAMES[sim.peek("sd_state")]] += 1
                else:
                    st["delay"] -= 1
            if sim.get("nc_req"):
                if st["ncwait"] == 0 and rnd.random() < 0.6:
                    j = st["nc"]
                    if j < len(ncs):
                        want_blk, v = ncs[j]
                        if sim.get("nc_blk") != want_blk and not beyond:
                            errors.append(f"{tag}: nC request {j} for block {sim.get('nc_blk')}, "
                                          f"the model reads block {want_blk}")
                    else:
                        v = 0
                        if not beyond:
                            errors.append(f"{tag}: nC request {j} for block {sim.get('nc_blk')}, "
                                          f"the model reads {len(ncs)} blocks")
                    sim.set("nc_valid", 1)
                    sim.set("nc", v)
                    st["nc"] += 1
                    st["ncwait"] = rnd.randint(0, 2)
                elif st["ncwait"]:
                    st["ncwait"] -= 1
            if sim.get("t_valid") and ready and not st["restarted"]:
                st["got"].append((sim.get("t_kind"), sim.get("t_a"), sim.get("t_b")))
            if sim.get("err_valid") and not st["restarted"] and not beyond:
                st["errs"].append(sim.get("err_code"))
                st["fail_state"] = SD.NAMES[sim.peek("sd_state")]
            sim.step(); self.cycles += 1

        pos = 0
        budget = 20000 + 400 * len(stream) + 600 * len(toks)
        while pos < len(stream) and budget:
            offer = rnd.random() < 0.85
            sim.set("in_valid", int(offer))
            if offer:
                sim.set("in_data", stream[pos]); sim.set("in_last", int(not follow and pos == len(stream) - 1))
            took = offer and sim.get("in_ready")
            observe()
            pos += bool(took)
            budget -= 1
        sim.set("in_valid", 0)
        quiet = 0
        while quiet < 8 and budget:
            quiet = 0 if sim.get("busy") else quiet + 1
            observe()
            budget -= 1
        if not budget:
            errors.append(f"{tag}: did not finish ({len(st['got'])} tokens of {len(toks)})")
        return st, errors


def _show(t):
    return (SD.TOKENS[t[0]],) + tuple(t[1:])


def compare(st: dict, toks: list, ncs: list, code, later: bool, tag: str) -> list[str]:
    errors = []
    got = st["got"]
    if later:
        if st["errs"]:
            errors.append(f"{tag}: refused {st['errs']} before the model's later refusal {code}")
        got = got[:len(toks)]
    elif code in (M.E_CAVLC, M.E_RBSP):
        while got and got[-1][0] == SD.T_COEF and len(got) > len(toks):
            got = got[:-1]
    if not later:
        want_errs = [code] if code is not None else []
        if st["errs"] != want_errs:
            errors.append(f"{tag}: refusals {st['errs']}, want {want_errs}")
        if st["nc"] != len(ncs):
            errors.append(f"{tag}: {st['nc']} nC requests, the model reads {len(ncs)} blocks")
    if got != toks:
        k = next((i for i, (x, y) in enumerate(zip(got, toks)) if x != y), min(len(got), len(toks)))
        errors.append(f"{tag}: token {k} of {len(toks)} (got {len(got)}): "
                      f"{_show(got[k]) if k < len(got) else None}, want {_show(toks[k]) if k < len(toks) else None}")
    return errors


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
        TR.recs, TR.spans = [], {}
        code = None
        with tracing():
            try:
                model._nal(u)
            except M.Refused as r:
                code = r.code
                model._refuse(r)
        recs = TR.recs
        toks, ncs = expected(recs, cover)
        later = code is not None and code not in PARSE_CLASSES
        if later and not toks:
            later, toks = False, []                 # refused beyond parse with nothing of parse's to show
        st, errs = rig.unit(u, k + 1 < len(units), toks, ncs, later, cover, f"{name} unit {k}")
        errs += compare(st, toks, ncs, code, later, f"{name} unit {k}")
        sim = rig.sim
        got_pic = (sim.get("pic_done"), bool(sim.get("pic_idr"))) if sim.get("pic_open") else None
        want_pic = None if model.pic is None else (model.pic.done, model.pic.idr)
        if got_pic != want_pic:
            errs.append(f"{name} unit {k}: picture in progress {got_pic}, want {want_pic}")
        if (u[0] & 31) in (1, 5) and toks:
            if code is None:
                cover["slice", "read"] += 1
            elif later:
                cover["slice", f"refused {code} later"] += 1
            elif code in (M.E_SYNTAX, M.E_CAVLC, M.E_ADDR, M.E_RBSP):
                cover["refused", code, st["fail_state"]] += 1
        for t in st["got"]:
            cover["token", SD.TOKENS[t[0]]] += 1
        errors += errs
        if len(errors) > 5:
            break
    return errors


def main(argv):
    seed, n = int(argv[1]), int(argv[2])
    rnd = random.Random(seed)
    rig = Rig(Simulator(Parse(), with_reset=Reset.sync()), rnd)
    cover: Counter = Counter()
    errors: list[str] = []
    for name, units in streams(seed, n):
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
    want = {("refused", 10, s) for s in ("RUN", "MBT", "I4", "CHR", "SUB", "REF", "MVD", "CBP", "QPD",
                                          "PCMA", "PCM", "BLK")}
    want |= {("refused", 3, s) for s in ("MBT", "CHR", "SUB", "REF", "CBP", "QPD", "PCMA")}
    want |= {("refused", 4, "BLK"), ("refused", 9, "RUN"), ("refused", 9, "MBT")}
    want |= {("mb", "I", k) for k in ("I4", "I16", "PCM")} | {("mb", "P", k) for k in ("P", "I4", "I16", "PCM")}
    want |= {("P mb_type", t) for t in range(5)} | {("sub_mb_type", t) for t in range(4)}
    want |= {("ref", "u(1)"), ("ref", "ue(v)"), ("slice", "read"), ("slice", "refused 8 later")}
    want |= {("token", t) for t in SD.TOKENS}
    missed = sorted(want - set(cover), key=str)
    print(f"{n} random streams{', corpus ' + ' '.join(argv[3:]) if argv[3:] else ''}, {rig.cycles} cycles: "
          f"{len(errors)} errors, {len(missed)} outcomes not reached", *errors[:6], *missed, sep="\n  ")
    return 1 if errors or missed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
