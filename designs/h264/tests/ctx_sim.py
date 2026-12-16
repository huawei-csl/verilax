"""The neighbour-context unit (hw-spire/ctx.py, ARCH-CTX-001) held to the golden model.

Run under Spire's interpreter (test_parse_spire.py does). The bench plays
h264_sd: the model decodes each unit, traced as sd_sim.py traces it, and the
tokens h264_sd sends for that slice (sd_sim.expected) go into `Ctx`, with
random gaps; before each coded block but a chroma DC one the bench asks for
its nC and waits for the answer. RefPicList0 is given as dpb would hold it,
each reference frame of the model in a store of its own (the lowest free,
ARCH-FS-001). The unit is held to the model:

- every nC answered equal to the nC the model read the block with;
- for every macroblock the model decodes, its outputs equal to what the model
  derived: each Intra_4x4 mode (MODE), what intra is told of it (MBINFO:
  kind, Intra_16x16 and chroma modes, which neighbours' samples are available
  to intra prediction), each partition's place, vector and
  store, P_Skip's among them (PART), each 4x4 block's vector, store,
  TotalCoeff > 0 and intra, and the bottom row above and right column to the
  left (BLK), its place, its qP and its neighbours' and the slice's filter
  fields (MB);
- a slice the model refuses for a vector out of range (class 8), a
  reference index naming no picture (class 6) or an intra mode reading a
  sample not available (class 5): one pulse on `err_valid` with
  that class, in the cycle the macroblock's last token (MBEND, or SKIP) is
  taken, and nothing of that macroblock's end; any other refusal: none of its
  own, and the bench pulses `restart` once the tokens are in.

The streams are random configurations (sd_sim's, at most 4 x 3 macroblocks,
so every row and column edge is met often), half of their slices given one
fault aimed at the unit: an mvd that puts the vector out of range, a
ref_idx_l0 changed to another value the slice allows (often one naming no
picture), or an Intra_4x4, Intra_16x16 or chroma mode changed to another
(often one reading samples not available); and the corpus streams named on the command line, whole.

    ctx_sim.py <seed> <random streams> [<corpus stream name> ...]   exit 1 on a mismatch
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
import sd_sim as SDS                         # noqa: E402
from h264_stream import BitWriter            # noqa: E402

try:
    import ctx as CX                         # noqa: E402
    import sd as SD                          # noqa: E402
    from ps import PPS_WORD, SPS_WORD        # noqa: E402
    from spire import Reset                  # noqa: E402
    from spire.simulator import Simulator    # noqa: E402
except ModuleNotFoundError as _e:
    # Without Spire (h264_sim.py's Verilator tests) the random streams below
    # are still made, from the constants of hw-spire/'s sources; the rig is not.
    if (_e.name or "").split(".")[0] not in ("spire", "pyosys", "aigverse"):
        raise
    import spire_source
    CX, SD = spire_source.namespace("ctx.py"), spire_source.namespace("sd.py")
    PPS_WORD, SPS_WORD = (spire_source.constants("ps.py")[k] for k in ("PPS_WORD", "SPS_WORD"))

LUMA = CX.LUMA
OWN = (M.E_INTRA, M.E_MV, M.E_REF)
KIND = {"I4": CX.K_I4, "I16": CX.K_I16, "PCM": CX.K_PCM, "P": CX.K_P, "SKIP": CX.K_SKIP}


# ------------------------------------------------------------------ what the model derives

class Seen:
    """Per unit: the slice (its header fields and RefPicList0) and each macroblock
    the model finished, as it was then."""

    def __init__(self):
        self.sl = None
        self.pic = None
        self.mbs: dict = {}            # address -> (Mb, above Mb or None, left Mb or None)


SEEN = Seen()


class capture:
    """The model's _slice_data, _mb and _skip wrapped to fill SEEN, inside sd_sim's tracing."""

    def __enter__(self):
        self.meth = {k: getattr(M.Model, k) for k in ("_slice_data", "_mb", "_skip")}
        meth = self.meth

        def slice_data(model, b, pic, sl):
            SEEN.sl, SEEN.pic = sl, pic
            return meth["_slice_data"](model, b, pic, sl)

        def done(pic, a):
            m = pic.mbs[a]
            W = pic.W
            above = pic.mbs[a - W] if a >= W else None
            left = pic.mbs[a - 1] if a % W else None
            SEEN.mbs[a] = (copy.copy(m), above, left, intra_avail(pic, SEEN.sl, a))

        def mb(model, b, pic, sl, a):
            meth["_mb"](model, b, pic, sl, a)
            done(pic, a)

        def skip(model, pic, sl, a):
            meth["_skip"](model, pic, sl, a)
            done(pic, a)

        M.Model._slice_data, M.Model._mb, M.Model._skip = slice_data, mb, skip
        return self

    def __exit__(self, *exc):
        for k, v in self.meth.items():
            setattr(M.Model, k, v)


class Stores:
    """Each reference frame of the model in a store of its own: the lowest one no
    other frame still referenced holds (ARCH-FS-001)."""

    def __init__(self):
        self.of: dict = {}

    def update(self, refs):
        live = {f: self.of[f] for f in refs if f in self.of}
        for f in refs:
            if f not in live:
                live[f] = min(set(range(6)) - set(live.values()))
        self.of = live

    def __call__(self, f) -> int:
        return 0 if f is None else self.of[f]


def _mv(v) -> int:
    return (v[0] & 0x3FFF) | (v[1] & 0xFFF) << 14


SUBS = {0: [(0, 0, 2, 2)], 1: [(0, 0, 2, 1), (0, 1, 2, 1)], 2: [(0, 0, 1, 2), (1, 0, 1, 2)],
        3: [(0, 0, 1, 1), (1, 0, 1, 1), (0, 1, 1, 1), (1, 1, 1, 1)]}
PARTS = {0: [(0, 0, 4, 4)], 1: [(0, 0, 4, 2), (0, 2, 4, 2)], 2: [(0, 0, 2, 4), (2, 0, 2, 4)]}


def _geometry(mb_type: int, subs: list) -> list:
    if mb_type < 3:
        return PARTS[mb_type]
    out = []
    for i, t in enumerate(subs):
        ox, oy = 2 * (i % 2), 2 * (i // 2)
        out += [(ox + x, oy + y, w, h) for (x, y, w, h) in SUBS[t]]
    return out


def intra_avail(pic, sl, a: int) -> int:
    """A, B, C, D's samples available to intra prediction (DEC-IAVAIL-001), bits 0..3."""
    W = pic.W
    x, y = a % W, a // W
    bits = 0
    for i, (dx, dy) in enumerate(((-1, 0), (0, -1), (1, -1), (-1, -1))):
        nx, ny = x + dx, y + dy
        if 0 <= nx < W and ny >= 0:
            n = ny * W + nx
            nm = pic.mbs[n]
            if n >= sl.first_mb and nm is not None and (not sl.cip or nm.intra):
                bits |= 1 << i
    return bits


def mbinfo(a: int, W: int, m, toks_mb: list, av: int):
    """intra's MBINFO token for the macroblock, (b, mask) over the fields the
    kind decides."""
    kind = KIND[m.kind]
    b = a | (a % W) << 13 | kind << 20 | av << 27
    mask = (1 << 31) - 1 & ~(3 << 23 | 3 << 25)
    if m.kind in ("I4", "I16"):
        b |= next(t[2] for t in toks_mb if t[0] == SD.T_CHROMA) << 25
        mask |= 3 << 25
    if m.kind == "I16":
        mbt = next(t[2] for t in toks_mb if t[0] == SD.T_MB)
        itype = mbt - 5 if SEEN.sl.p else mbt
        b |= ((itype - 1) % 4) << 23
        mask |= 3 << 23
    return (CX.O_MODE, 16, (b, mask))


def mb_token(a: int, pic, sl, m, above, left) -> tuple:
    """dbf's MB token for the macroblock: (kind, a, (b, mask)), the neighbours'
    qP checked only where they are in the picture."""
    W, H = pic.W, pic.H
    x, y = a % W, a // W
    idc = sl.dbf_idc
    f_left = x > 0 and idc != 1 and (idc != 2 or a - 1 >= sl.first_mb)
    f_top = y > 0 and idc != 1 and (idc != 2 or a - W >= sl.first_mb)
    ta = (x | y << 7 | int(x == W - 1) << 14 | int(y == H - 1) << 15 | int(f_left) << 16
          | int(f_top) << 17 | int(idc != 1) << 18)
    qp_of = lambda mm: 0 if mm.kind == "PCM" else mm.qp
    b = qp_of(m) | ((sl.alpha_off // 2) & 15) << 18 | ((sl.beta_off // 2) & 15) << 22 | (sl.cqo & 31) << 26
    mask = 0x3F | 0xFFFF << 18
    if above is not None:
        b |= qp_of(above) << 6
        mask |= 0x3F << 6
    if left is not None:
        b |= qp_of(left) << 12
        mask |= 0x3F << 12
    return (CX.O_MB, ta, (b, mask))


def outputs(a: int, pic, sl, seen, toks_mb: list, store) -> list:
    """The outputs the unit owes for macroblock `a`: (kind, a, b) with None for
    a field the model does not decide."""
    m, above, left, av = seen
    W = pic.W
    out = []
    info = mbinfo(a, W, m, toks_mb, av)
    at = (a % W) << 8 | (a // W) << 15              # PART's macroblock column and row
    if m.kind == "I4":
        out += [(CX.O_MODE, k, m.modes[k]) for k in range(16)]
    if m.kind != "SKIP":
        out.append(info)
    if m.kind == "SKIP":
        out.append((CX.O_PART, 0 | 0 << 2 | 3 << 4 | 3 << 6 | at, _mv(m.mv[0]) | store(m.refpic[0]) << 26))
        out.append(info)
    elif m.kind == "P":
        mbt = next(t[2] for t in toks_mb if t[0] == SD.T_MB)
        subs = [t[2] for t in toks_mb if t[0] == SD.T_SUB]
        for (x, y, w, h) in _geometry(mbt, subs):
            k = CX.AT[(x, y)]
            out.append((CX.O_PART, x | y << 2 | (w - 1) << 4 | (h - 1) << 6 | at,
                        _mv(m.mv[k]) | store(m.refpic[k]) << 26))

    def blk(mm, k):
        return (_mv(mm.mv[k]) | store(mm.refpic[k]) << 26 | int(mm.tc[k] != 0) << 29
                | int(mm.intra) << 30)

    out += [(CX.O_BLK, k, blk(m, k)) for k in range(16)]
    if a >= W:
        out += [(CX.O_BLK, 16 + c, blk(above, CX.BOTTOM[c])) for c in range(4)]
    if a % W:
        out += [(CX.O_BLK, 20 + r, blk(left, CX.RIGHT[r])) for r in range(4)]
    out.append(mb_token(a, pic, SEEN.sl, m, above, left))
    return out


def _same(got, want) -> bool:
    if got[:2] != want[:2]:
        return False
    if isinstance(want[2], tuple):
        b, mask = want[2]
        return (got[2] & mask) == b
    return got[2] == want[2]


# ------------------------------------------------------------------ the streams

FAULTS = [("big", "MVD"), ("refx", "REF"), ("imode", "I4"), ("imode", "CHR"), ("imode", "MBT")]


def _ifault(r, u, recs, tags, state):
    """An intra prediction mode changed to another the syntax allows (often one
    reading samples not available, class 5): an Intra_4x4 rem_intra4x4_pred_mode
    (or a prev flag of 1 made 0 with a rem after it), intra_chroma_pred_mode,
    or the Intra_16x16 mode inside mb_type."""
    rb = M.rbsp(u)
    bits = SDS._bits(rb)[:M.Bits(rb).stop]
    if not recs or recs[0][0] != "slice":
        return None
    p = recs[0][3]
    hits = []
    for i, (st, _) in tags.items():
        if st != state or i not in SDS.TR_SPANS:
            continue
        rec = recs[i]
        if state == "I4" and rec[:2] in (("u", 3),) or state == "I4" and rec[:2] == ("u", 1) and rec[-1] == 1:
            hits.append(i)
        elif state == "CHR" and rec[0] == "ue":
            hits.append(i)
        elif state == "MBT" and rec[0] == "ue" and 1 <= rec[-1] - (5 if p else 0) <= 24:
            hits.append(i)
    if not hits:
        return None
    i = r.choice(hits)
    start, end = SDS.TR_SPANS[i]
    rec = recs[i]
    w = BitWriter()
    if state == "I4" and rec[1] == 1:
        w.bits = [0] + [r.getrandbits(1) for _ in range(3)]
    elif state == "I4":
        w.bits = [int(c) for c in format(r.choice([v for v in range(8) if v != rec[-1]]), "03b")]
    elif state == "CHR":
        w.ue(r.choice([v for v in range(4) if v != rec[-1]]))
    else:
        itype = rec[-1] - (5 if p else 0)
        new = itype - (itype - 1) % 4 + r.choice([m for m in range(4) if m != (itype - 1) % 4])
        w.ue(new + (5 if p else 0))
    return SDS._rebuild(u, bits[:start] + w.bits + bits[end:])


def _fault(r, u, recs, tags, kind, state):
    rb = M.rbsp(u)
    bits = SDS._bits(rb)[:M.Bits(rb).stop]
    if not recs or recs[0][0] != "slice":
        return None
    hits = [i for i, (st, _) in tags.items() if st == state and i in SDS.TR_SPANS]
    if not hits:
        return None
    i = r.choice(hits)
    start, end = SDS.TR_SPANS[i]
    w = BitWriter()
    if kind == "big":
        w.se(r.choice((9000, -9000, 3000, -3000, 2100, -2100, 100000, -100000)))
    else:
        cmax = recs[0][4]
        rec = recs[i]
        if cmax < 1:
            return None
        old = rec[-1]
        if cmax == 1:
            w.bits = [1 - old]                        # te(v) with cMax 1 is one inverted bit
        else:
            w.ue(r.choice([v for v in range(cmax + 1) if v != old]))
    return SDS._rebuild(u, bits[:start] + w.bits + bits[end:])


def stream_units(r: random.Random, k: int, used: Counter):
    seed = r.randrange(1 << 30)
    rr = random.Random(seed)
    cfg = C.random_config(rr)
    cfg.W, cfg.H = min(cfg.W, rr.randint(1, 4)), min(cfg.H, rr.randint(1, 3))
    cfg.crop = (0, 0, 0, 0)
    cfg.frames = min(cfg.frames, rr.randint(2, 6))
    cfg.p_idr = rr.choice((0.3, 0.6))
    cfg.p_pcm = rr.choice((0.03, 0.12))
    stream, _ = G.generate(cfg, seed)
    units = M.nal_units(stream)
    model = M.Model()
    M._cv = model.cover
    out = []
    for u in units:
        bad = None
        if (u[0] & 31) in (1, 5) and r.random() < 0.5:
            trial = copy.deepcopy(model)
            M._cv = trial.cover
            SDS.TR.recs, SDS.TR.spans = [], {}
            with SDS.tracing():
                try:
                    trial._nal(u)
                except M.Refused:
                    pass
            M._cv = model.cover
            recs, SDS.TR_SPANS = SDS.TR.recs, SDS.TR.spans
            tags: dict = {}
            SDS.expected(recs, Counter(), tags)
            if recs:
                for f in sorted(FAULTS, key=lambda f: (used[f], r.random())):
                    bad = _ifault(r, u, recs, tags, f[1]) if f[0] == "imode" else _fault(r, u, recs, tags, *f)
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
    r = random.Random(f"ctx_sim streams {seed}")
    used: Counter = Counter()
    for k in range(n):
        yield stream_units(r, k, used)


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
        for k in ("t_valid", "nc_req", "restart", "o_ready", "rpl", "h_p", "h_qp", "h_sps", "h_pps",
                  "h_dbf", "h_aoff", "h_boff"):
            sim.set(k, 0)
        self.cycles = 0

    def step(self):
        self.sim.step()
        self.cycles += 1

    def restart(self):
        self.sim.set("restart", 1)
        self.step()
        self.sim.set("restart", 0)

    def slice(self, events: list, later: bool, cover: Counter, tag: str):
        """Feed one slice's events; (outputs, refusals as (code, event index), nC answers, errors)."""
        sim, rnd = self.sim, self.rnd
        got, errs, ncs, errors = [], [], [], []
        i = 0
        budget = 2000 + 60 * len(events)
        quiet = 0
        while budget and (i < len(events) or quiet < 4):
            budget -= 1
            sim.set("o_ready", int(rnd.random() < 0.75))
            sim.set("t_valid", 0)
            sim.set("nc_req", 0)
            ev = events[i] if i < len(events) else None
            took = False
            if ev is not None and ev[0] == "nc":
                sim.set("nc_req", 1)
                sim.set("nc_blk", ev[1])
                if sim.get("nc_valid"):
                    ncs.append((ev[1], sim.get("nc")))
                    took = True
            elif ev is not None and rnd.random() < 0.85:
                sim.set("t_valid", 1)
                sim.set("t_kind", ev[1]); sim.set("t_a", ev[2]); sim.set("t_b", ev[3])
                took = bool(sim.get("t_ready"))
            if sim.get("o_valid") and sim.get("o_ready"):
                got.append((sim.get("o_kind"), sim.get("o_a"), sim.get("o_b")))
            if sim.get("err_valid"):
                errs.append((sim.get("err_code"), i))
                cover["refused", sim.get("err_code"), SD.TOKENS[ev[1]] if ev and ev[0] == "tok" else None] += 1
            st = sim.peek("ctx_state")
            quiet = quiet + 1 if (ev is None and st == CX.RUN and not sim.get("o_valid")) else 0
            self.step()
            if took:
                i += 1
            if errs and i < len(events) and not later:
                break                                   # refused: the unit is dropped
        if not budget:
            errors.append(f"{tag}: did not finish ({i} of {len(events)} events)")
        if later or errs:
            self.restart()
        return got, errs, ncs, errors


def events_of(toks: list, ncs: list) -> list:
    """The tokens, with an nC request before each coded block but a chroma DC one."""
    out, j, seen = [], 0, set()
    for t in toks:
        if t[0] in (SD.T_MB, SD.T_SKIP):
            seen = set()
        if t[0] in (SD.T_COEF, SD.T_TC):
            bid = t[1] >> 4 if t[0] == SD.T_COEF else t[1]
            if bid not in seen:
                seen.add(bid)
                if bid not in (17, 18):
                    out.append(("nc", bid, ncs[j][1] if j < len(ncs) else None))
                    j += 1
        out.append(("tok",) + tuple(t))
    return out


def run_units(rig: Rig, name: str, units: list, cover: Counter) -> list[str]:
    errors = _run_units(rig, name, units, cover)
    print(f"{name}: {len(units)} units, {rig.cycles} cycles so far, {len(errors)} errors", file=sys.stderr,
          flush=True)
    return errors


def _run_units(rig: Rig, name: str, units: list, cover: Counter) -> list[str]:
    model = M.Model()
    M._cv = model.cover
    stores = Stores()
    rig.restart()
    errors: list[str] = []
    for k, u in enumerate(units):
        tag = f"{name} unit {k}"
        SDS.TR.recs, SDS.TR.spans = [], {}
        SEEN.__init__()
        stores.update(model.refs)
        code = None
        with SDS.tracing(), capture():
            try:
                model._nal(u)
            except M.Refused as r:
                code = r.code
                model._refuse(r)
        toks, ncs = SDS.expected(SDS.TR.recs, Counter())
        if not toks or SEEN.sl is None:
            continue
        sl, pic = SEEN.sl, SEEN.pic
        if code in OWN and toks[-1][0] != SD.T_SKIP:
            last_mb = max(t[1] for t in toks if t[0] == SD.T_MB)
            toks = toks + [(SD.T_MBEND, last_mb, 0)]
        later = code is not None and code not in OWN
        sim = rig.sim
        sim.set("h_p", int(sl.p)); sim.set("h_qp", sl.qp)
        sim.set("h_sps", _word(SPS_WORD, wm1=pic.W - 1, hm1=pic.H - 1))
        sim.set("h_pps", _word(PPS_WORD, cip=sl.cip, cqo=sl.cqo))
        sim.set("h_dbf", sl.dbf_idc)
        sim.set("h_aoff", (sl.alpha_off // 2) & 15); sim.set("h_boff", (sl.beta_off // 2) & 15)
        sim.set("rpl", sum((8 | stores(f)) << 4 * i for i, f in enumerate(sl.reflist[:16]) if f is not None))
        events = events_of(toks, ncs)
        got, errs, got_ncs, errs_run = rig.slice(events, later, cover, tag)
        errors += errs_run
        # nC
        want_ncs = [(b, v) for b, v in ncs]
        if got_ncs != want_ncs[:len(got_ncs)] or (code is None and len(got_ncs) != len(want_ncs)):
            j = next((i for i, (x, y) in enumerate(zip(got_ncs, want_ncs)) if x != y), len(got_ncs))
            errors.append(f"{tag}: nC answer {j}: {got_ncs[j] if j < len(got_ncs) else None}, "
                          f"want {want_ncs[j] if j < len(want_ncs) else None}")
        cover["nc"] += len(got_ncs)
        # refusals
        n_ev = len(events)
        if code in OWN:
            if errs != [(code, n_ev - 1)]:
                errors.append(f"{tag}: refusals {errs}, want class {code} at the last token ({n_ev - 1})")
            cover["refused", code, "slice"] += 1
        elif errs:
            errors.append(f"{tag}: refused {errs}, the model {'refuses ' + str(code) if code else 'does not'}")
        # outputs, macroblock by macroblock
        want = []
        cur: list = []
        for t in toks:
            if t[0] in (SD.T_MB, SD.T_SKIP):
                cur = [t]
            else:
                cur.append(t)
            if t[0] in (SD.T_MBEND, SD.T_SKIP) and t[1] in SEEN.mbs:
                want += outputs(t[1], pic, sl, SEEN.mbs[t[1]], cur, stores)
                mt, x, y = want[-1][1], t[1] % pic.W, t[1] // pic.W
                for name, there, bit in (("left", x > 0, 16), ("top", y > 0, 17)):
                    if there:
                        cover["MB edge", name, f"idc {sl.dbf_idc}",
                              "filtered" if mt >> bit & 1 else "not filtered"] += 1
                m = SEEN.mbs[t[1]][0]
                cover["mb", m.kind] += 1
                if m.kind == "P":
                    cover["P mb_type", next(x[2] for x in cur if x[0] == SD.T_MB)] += 1
        k_bad = next((i for i, (g, w) in enumerate(zip(got, want)) if not _same(g, w)), None)
        if k_bad is not None or len(got) < len(want):
            j = k_bad if k_bad is not None else len(got)
            errors.append(f"{tag}: output {j} of {len(want)} (got {len(got)}): "
                          f"{_show(got[j]) if j < len(got) else None}, want {_show(want[j]) if j < len(want) else None}")
        extra = got[len(want):]
        if extra and (code is None or any(g[0] in (CX.O_BLK, CX.O_MB) for g in extra)):
            errors.append(f"{tag}: {len(extra)} outputs past the model's, first {_show(extra[0])}")
        for g in got:
            cover["out", CX.OKINDS[g[0]]] += 1
        if code is None:
            cover["slice", "read"] += 1
        elif later:
            cover["slice", f"refused {code} later"] += 1
        if len(errors) > 5:
            break
    return errors


def _show(t):
    return (CX.OKINDS[t[0]], t[1], t[2] if not isinstance(t[2], int) else hex(t[2]))


def main(argv):
    seed, n = int(argv[1]), int(argv[2])
    rnd = random.Random(seed)
    rig = Rig(Simulator(CX.Ctx(), with_reset=Reset.sync()), rnd)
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
    want = {("refused", M.E_MV, "MBEND"), ("refused", M.E_REF, "MBEND"), ("refused", M.E_INTRA, "MBEND")}
    want |= {("mb", k) for k in ("I4", "I16", "PCM", "P", "SKIP")}
    want |= {("P mb_type", t) for t in range(5)} | {("out", k) for k in CX.OKINDS}
    want |= {("slice", "read")}
    want |= {("MB edge", e, "idc 0", "filtered") for e in ("left", "top")}
    want |= {("MB edge", e, "idc 1", "not filtered") for e in ("left", "top")}
    want |= {("MB edge", e, "idc 2", f) for e in ("left", "top") for f in ("filtered", "not filtered")}
    missed = sorted(want - set(cover), key=str)
    print(f"{n} random streams{', corpus ' + ' '.join(argv[3:]) if argv[3:] else ''}, {rig.cycles} cycles: "
          f"{len(errors)} errors, {len(missed)} outcomes not reached", *errors[:6], *missed, sep="\n  ")
    return 1 if errors or missed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
