"""The slice-header sequencer (hw-spire/sh.py, ARCH-SH-001) held to the golden model.

Run under Spire's interpreter (test_parse_spire.py does). It drives `Parse` —
the front, `h264_expg`, `h264_ps` and `h264_sh` — and for every slice holds the
hardware to the model's `read_slice_header` given the same parameter sets, the
same picture in progress, active SPS and discarding state:

- a header the model reads: `hdr_valid`, every field, and the token stream
  equal to the model's modifications and marking operations, in order;
- one it refuses: one pulse on `err_valid`, with the model's class;
- one it skips: neither;

and after every unit the hardware's discarding state and active SPS equal the
model's. Types 2 to 4 are held to the model's `_nal`.

Two sources of units:

- generated ones: parameter sets as `ps_sim.py` writes them, and slice headers
  written against the stored sets, mostly well formed, with every field
  sometimes one past its range, a loop one past its bound, an RBSP cut short
  anywhere, an Exp-Golomb code of 32 zeros; the picture in progress is drawn
  at random (often the one the header continues), and a refusal elsewhere is
  pulsed on `restart` between units now and then;
- whole streams of `h264_gen`, decoded by the model alongside, so the picture
  in progress is the model's own and a refusal it makes after a header is read
  is pulsed on `restart`.

    sh_sim.py <seed> <units> [<corpus stream name> ...]      exit 1 on a mismatch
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
import sh as SH                              # noqa: E402
from h264_stream import BitWriter, nal       # noqa: E402
from parse import Parse                      # noqa: E402
from ps import PPS_WORD, SPS_WORD, unpack    # noqa: E402
from ps_sim import _finish, _ue, random_pps, random_sps, want_pps, want_sps   # noqa: E402
from spire import Reset                      # noqa: E402
from spire.simulator import Simulator        # noqa: E402


# ------------------------------------------------------------------ the units

def good_sets(r: random.Random) -> list[bytes]:
    """A few usable parameter sets, so most slices find theirs."""
    out = []
    for sid in range(3):
        poc = r.choice((0, 2))
        w = BitWriter().u(8, 66).u(8, 0xC0).u(8, 30).ue(sid).ue(r.randint(0, 12)).ue(poc)
        if poc == 0:
            w.ue(r.randint(0, 12))
        w.ue(r.randint(0, 4)).u(1, r.getrandbits(1)).ue(r.randint(0, 20)).ue(r.randint(0, 20))
        w.u(1, 1).u(1, 1).u(1, 0).u(1, 0)
        out.append(nal(3, 7, w.trailing()))
    for pid in r.sample(range(256), 5):
        w = BitWriter().ue(pid).ue(r.randint(0, 2)).u(1, 0).u(1, r.getrandbits(1)).ue(0)
        w.ue(r.randint(0, 15)).ue(r.randint(0, 31)).u(1, 0).u(2, 0)
        w.se(r.randint(-26, 25)).se(r.randint(-26, 25)).se(r.randint(-12, 12))
        w.u(1, r.getrandbits(1)).u(1, r.getrandbits(1)).u(1, 0)
        out.append(nal(3, 8, w.trailing()))
    return out


class MarkWriter(BitWriter):
    """A bit writer that remembers where each syntax element starts."""

    def __init__(self):
        super().__init__()
        self.starts: list[int] = []
        self._depth = 0

    def _mark(self, write, *args):
        if not self._depth:
            self.starts.append(len(self.bits))
        self._depth += 1
        try:
            return write(*args)
        finally:
            self._depth -= 1

    def u(self, n, v):
        return self._mark(super().u, n, v)

    def ue(self, v):
        return self._mark(super().ue, v)

    def se(self, v):
        return self._mark(super().se, v)


FIELDS = ("stype", "pid", "idrid", "nrl", "idc", "modv", "op", "qp", "didc", "aoff", "boff")


class Faults:
    """At most one field of a header written outside its range: a field chosen
    by name per header (in a loop, its first occurrence), so every field is the
    one now and then and most headers are otherwise well formed."""

    def __init__(self, r: random.Random, p: float = 0.55):
        self.r = r
        self.target = r.choice(FIELDS) if r.random() < p else None

    def hit(self, name: str) -> bool:
        if name != self.target:
            return False
        self.target = None
        return True

    def ue(self, name: str, lo: int, hi: int, bad=None) -> int:
        """In lo..hi, or at the fault one of `bad` (default: just past either end, or huge)."""
        r = self.r
        if not self.hit(name):
            return r.randint(lo, hi)
        bad = bad or [v for v in (lo - 1, hi + 1) if v >= 0] + [2**32 - 2, r.randrange(hi + 1, 2**32 - 1)]
        return r.choice(bad)

    def se(self, name: str, lo: int, hi: int) -> int:
        r = self.r
        if not self.hit(name):
            return r.randint(lo, hi)
        return r.choice((lo - 1, hi + 1, 2**31 - 1, -(2**31 - 1)))


def random_slice(r: random.Random, sps: dict, pps: dict, discard: bool, active) -> tuple[bytes, int]:
    """A slice NAL unit (header and a few bytes after it) and the first_mb_in_slice
    it carries; mostly an IDR picture's first while slices are discarded, and
    mostly naming a PPS of the active SPS while they are not."""
    f = Faults(r)
    idr = r.random() < (0.8 if discard else 0.25)
    ref_idc = r.choice((1, 2, 3)) if r.random() < (0.97 if idr else 0.85) else 0
    usable = [k for k, e in pps.items() if e["usable"] and sps.get(e["sid"], {}).get("usable")]
    if active and not idr and r.random() < 0.8:
        usable = [k for k in usable if pps[k]["sid"] == active[0]] or usable
    pid = r.choice(usable) if usable and r.random() < 0.9 else r.randint(0, 255)
    pf = pps.get(pid) if pps.get(pid, {}).get("usable") else None
    sf = sps.get(pf["sid"]) if pf and sps.get(pf["sid"], {}).get("usable") else None
    log2_mfn = sf["log2_mfn"] if sf else r.randint(4, 16)
    poc0 = sf["poc_type"] == 0 if sf else r.random() < 0.5
    log2_mpl = sf["log2_mpl"] if sf and poc0 else r.randint(4, 16)
    bfpo = pf["bfpo"] if pf else r.getrandbits(1)
    dfc = pf["dfc"] if pf else r.getrandbits(1)
    nrl0 = pf["nrl0"] if pf else r.randint(0, 15)

    w = MarkWriter()
    x = r.random()
    first = 0 if x < 0.5 or (discard and x < 0.9) else r.randint(0, 40) if x < 0.9 else _ue(r, 0, 8191)
    w.ue(first)
    st = r.choice((1, 3, 4, 6, 8, 9, 10, 2**32 - 2)) if f.hit("stype") else r.choice((0, 2, 5, 7))
    w.ue(st)
    p = st % 5 == 0
    w.ue(r.choice((256, 2**32 - 2)) if f.hit("pid") else pid)
    fn = 0 if idr and r.random() < 0.95 else r.getrandbits(log2_mfn)
    w.u(log2_mfn, fn)
    if idr:
        w.ue(f.ue("idrid", 0, 65535))
    if poc0:
        w.u(log2_mpl, r.getrandbits(log2_mpl))
        if bfpo:
            w.se(r.randint(-1000, 1000) if r.random() < 0.9 else r.choice((2**31 - 1, -(2**31 - 1))))
    n_ref = nrl0 + 1
    if p:
        if r.random() < 0.4:
            m1 = f.ue("nrl", 0, 15)
            w.u(1, 1).ue(m1)
            n_ref = min(m1, 15) + 1
        else:
            w.u(1, 0)
        if r.random() < 0.5:
            w.u(1, 1)
            k = r.randint(0, n_ref) if r.random() < 0.9 else n_ref + 1
            for _ in range(k):
                idc = f.ue("idc", 0, 2, [4, 5, 2**32 - 2])
                w.ue(idc)
                if idc < 2:
                    w.ue(f.ue("modv", 0, (1 << log2_mfn) - 1))
                elif idc == 2:
                    w.ue(r.choice((r.randint(0, 100), 2**32 - 2)))
            w.ue(3)
        else:
            w.u(1, 0)
    if ref_idc:
        if idr:
            w.u(2, r.getrandbits(2))
        elif r.random() < 0.7:
            w.u(1, 1)
            k = r.randint(0, 4) if r.random() < 0.85 else r.choice((15, 16, 17))
            for _ in range(k):
                op = f.ue("op", 1, 6, [7, 8, 2**32 - 2]) if r.random() < 0.8 else 3
                w.ue(op)
                for _ in range((op in (1, 2, 3, 4, 6)) + (op == 3)):
                    w.ue(r.choice((r.randint(0, 100), r.randint(0, 2**32 - 2))))
            w.ue(0)
        else:
            w.u(1, 0)
    base = 26 + (pf["init_qp"] if pf else 0)
    w.se(f.se("qp", -base, 51 - base))
    if dfc:
        idc = f.ue("didc", 0, 2)
        w.ue(idc)
        if idc != 1:
            w.se(f.se("aoff", -6, 6)).se(f.se("boff", -6, 6))
    t = 5 if idr else 1
    if r.random() < 0.04:
        t = r.choice((2, 3, 4))
    x = r.random()
    if x < 0.35:                                    # the RBSP ends inside the header: at an
        cut = r.choice(w.starts) if r.random() < 0.7 else r.randrange(0, len(w.bits))   # element, or in one
        w.bits = w.bits[:cut]
        return nal(ref_idc, t, w.trailing()), first
    if x < 0.38:                                    # first_mb_in_slice of 32 zeros
        w.bits = [0] * r.randrange(32, 40) + [1] + w.bits
    w.bits += [r.getrandbits(1) for _ in range(r.randrange(0, 24))]    # what slice data would be
    return nal(ref_idc, t, _finish(r, w)), first


# ------------------------------------------------------------------ the model's side

class Expect:
    """What the model says of one unit, and the state after it."""

    def __init__(self, sps: dict, pps: dict, pic, active, discard: bool, u: bytes):
        self.header, self.code, self.skipped = None, None, False
        t, ref_idc = u[0] & 31, (u[0] >> 5) & 3
        if t in (2, 3, 4):
            self.code = None if discard else M.E_UNSUP
            self.skipped = discard
        elif t in (1, 5):
            try:
                self.header = M.read_slice_header(M.Bits(M.rbsp(u)), t == 5, ref_idc, sps, pps,
                                                  pic, active, discard)
                self.skipped = self.header is None
            except M.Refused as e:
                self.code = e.code
        if self.header is not None:
            self.discard, self.active = False, self.header.active
        elif self.code is not None:
            self.discard, self.active = True, None
        else:
            self.discard, self.active = discard, active


MARK = {None: 0, "idr": 1, "window": 2, "mmco": 3}


def want_fields(h) -> dict:
    return {"h_first_mb": h.first_mb, "h_p": int(h.p), "h_fn": h.frame_num, "h_lsb": h.lsb,
            "h_dbot": h.delta_bottom & 0xFFFFFFFF, "h_nref": h.n_ref - 1,
            "h_mark": MARK[h.marking[0] if h.marking else None],
            "h_ltrf": h.marking[1] if h.marking and h.marking[0] == "idr" else 0,
            "h_qp": h.qp, "h_dbf": h.dbf_idc, "h_aoff": h.aoff & 15, "h_boff": h.boff & 15,
            "h_pps": want_pps(h.pps), "h_sps": want_sps(h.sps)}


def want_ops(h) -> list[tuple]:
    out = [(0, idc, v, 0) for idc, v in h.mods] if h.p else []
    if h.marking and h.marking[0] == "mmco":
        for a in h.marking[1]:
            op = a["op"]
            first = a.get("diff", a.get("ltpn", a.get("max1", a.get("lti", 0))))
            out.append((1, op, first, a.get("lti", 0) if op == 3 else 0))
    return out


# ------------------------------------------------------------------ the hardware's side

def got_fields(sim) -> dict:
    out = {k: sim.get(k) for k in ("h_first_mb", "h_p", "h_fn", "h_lsb", "h_dbot", "h_nref", "h_mark",
                                    "h_ltrf", "h_qp", "h_dbf", "h_aoff", "h_boff")}
    out["h_pps"] = unpack(sim.get("h_pps"), PPS_WORD)
    out["h_sps"] = unpack(sim.get("h_sps"), SPS_WORD)
    return out


class Rig:
    def __init__(self, sim, rnd: random.Random):
        self.sim, self.rnd = sim, rnd
        sim.reset(True); sim.step(); sim.reset(False)
        for k in ("in_valid", "in_last", "sps_rd", "pps_rd", "pic_open", "pic_done", "pic_idr",
                  "restart", "op_ready"):
            sim.set(k, 0)
        self.cycles = 0

    def restart(self):
        self.sim.set("restart", 1)
        self.sim.step(); self.cycles += 1
        self.sim.set("restart", 0)

    def unit(self, data: bytes, follow: bool, pic):
        """Feed one unit (and the next start code, so the NAL stage ends it); what came out."""
        sim, rnd = self.sim, self.rnd
        sim.set("pic_open", int(pic is not None))
        sim.set("pic_done", pic[0] & 8191 if pic else 0)
        sim.set("pic_idr", int(bool(pic and pic[1])))
        stream = data + (b"\0\0\0\1" if follow else b"")
        seen = {"errs": [], "ops": [], "hdr": None, "last": None}

        def observe():
            ready = rnd.random() < 0.7
            sim.set("op_ready", int(ready))
            if sim.get("err_valid"):
                seen["errs"].append(sim.get("err_code"))
            if sim.get("op_valid") and ready:
                seen["ops"].append((sim.get("op_mmco"), sim.get("op_code"), sim.get("op_a"), sim.get("op_b")))
            if sim.get("hdr_valid") and seen["hdr"] is None:
                seen["hdr"] = got_fields(sim)
            st = sim.peek("sh_state")
            if st not in (SH.START, SH.DONE):
                seen["last"] = st
            sim.step(); self.cycles += 1

        pos = 0
        while pos < len(stream):
            offer = rnd.random() < 0.8
            sim.set("in_valid", int(offer))
            if offer:
                sim.set("in_data", stream[pos]); sim.set("in_last", int(not follow and pos == len(stream) - 1))
            took = offer and sim.get("in_ready")
            observe()
            pos += bool(took)
        sim.set("in_valid", 0)
        quiet = 0
        while quiet < 8:
            quiet = 0 if sim.get("busy") else quiet + 1
            observe()
        return seen


def compare(sim, e: Expect, seen: dict) -> list[str]:
    errors = []
    want_errs = [e.code] if e.code is not None else []
    if seen["errs"] != want_errs:
        errors.append(f"refusals {seen['errs']}, want {want_errs}")
    if e.header is not None:
        if seen["hdr"] is None:
            errors.append("no hdr_valid for a header the model reads")
        else:
            want = want_fields(e.header)
            diff = {k: (seen["hdr"][k], want[k]) for k in want if seen["hdr"][k] != want[k]}
            if diff:
                errors.append(f"fields (got, want): {diff}")
        if seen["ops"] != want_ops(e.header):
            errors.append(f"tokens {seen['ops']}, want {want_ops(e.header)}")
    elif seen["hdr"] is not None:
        errors.append("hdr_valid for a header the model does not read")
    got_state = (bool(sim.get("discarding")), sim.get("active_id") if sim.get("active") else None)
    want_state = (e.discard, e.active[0] if e.active else None)
    if got_state != want_state:
        errors.append(f"(discarding, active SPS) {got_state}, want {want_state}")
    elif e.active and unpack(sim.get("h_sps"), SPS_WORD) != want_sps(e.active[1]):
        errors.append("the active SPS's word differs")
    return errors


def outcome(e: Expect) -> str:
    return ("read" if e.header is not None else f"refused {e.code}" if e.code is not None
            else "skipped" if e.skipped else "dropped")


# ------------------------------------------------------------------ the two runs

def run_generated(rig: Rig, rnd: random.Random, n: int, cover: Counter, world: dict) -> list[str]:
    sps, pps = world["sps"], world["pps"]
    active, discard = None, True
    errors = []
    units = good_sets(rnd)
    for k in range(n):
        if k < len(units):
            data = units[k]
        else:
            x = rnd.random()
            data = (random_sps(rnd) if x < 0.04 else random_pps(rnd) if x < 0.08
                    else good_sets(rnd)[rnd.randrange(8)] if x < 0.12 else None)
        pic = None
        if data is None:
            data, first = random_slice(rnd, sps, pps, discard, active)
            y, idr = rnd.random(), (data[4] & 31) == 5
            pic = ((None if first == 0 and rnd.random() < 0.5 else (first, idr)) if y < 0.75 and first < 8192
                   else (first, not idr) if y < 0.85 and first < 8192
                   else None if y < 0.92 else (rnd.randint(0, 50), rnd.random() < 0.5))
        if rnd.random() < 0.04:
            rig.restart()
            active, discard = None, True
            cover["restart"] += 1
        u = M.nal_units(data)[0]
        e = Expect(sps, pps, pic, active, discard, u)
        t = u[0] & 31
        if t == 7:
            got = M.parse_sps(M.Bits(M.rbsp(u)))
            if got:
                sps[got[0]] = got[1]
        elif t == 8:
            got = M.parse_pps(M.Bits(M.rbsp(u)))
            if got:
                pps[got[0]] = got[1]
        seen = rig.unit(data, True, pic)
        if t in (1, 2, 3, 4, 5):
            # the read that ended the unit: the last state it was in (START: its first read)
            last = seen["last"]
            if last is None:
                last = SH.START if t in (2, 3, 4) or (t == 1 and discard) else SH.FMB
            cover[SH.NAMES[last], outcome(e)] += 1
        errors += [f"unit {k} ({data[4:].hex()}, pic {pic}): {m}" for m in compare(rig.sim, e, seen)]
        active, discard = e.active, e.discard
        if len(errors) > 5:
            break
    return errors


def run_stream(rig: Rig, name: str, cover: Counter, world: dict) -> list[str]:
    """One corpus stream, after a restart, on the parameter sets stored so far."""
    cfg, seed = C.STREAMS[name]
    stream, _ = G.generate(cfg, seed)
    model = M.Model()
    model.sps, model.pps = world["sps"], world["pps"]
    M._cv = model.cover
    rig.restart()
    errors = []
    units = M.nal_units(stream)
    for k, u in enumerate(units):
        pic = None if model.pic is None else (model.pic.done, model.pic.idr)
        e = Expect(model.sps, model.pps, pic, model.active, model.discard, u)
        before = len(model.events)
        try:
            model._nal(u)
        except M.Refused as r:
            model._refuse(r)
        refused_later = e.header is not None and any(isinstance(x, M.Refusal) for x in model.events[before:])
        if k + 1 == len(units):
            e.discard = True                     # the stream's end (in_last): discarded up to an IDR (IO-IN-001)
        seen = rig.unit(b"\0\0\0\1" + u, k + 1 < len(units), pic)
        if (u[0] & 31) in (1, 5):
            cover["stream", outcome(e)] += 1
        errors += [f"{name} unit {k}: {m}" for m in compare(rig.sim, e, seen)]
        if refused_later:
            rig.restart()
        if len(errors) > 5:
            break
    return errors


def main(argv):
    seed, n = int(argv[1]), int(argv[2])
    rnd = random.Random(seed)
    rig = Rig(Simulator(Parse(slice_data=False), with_reset=Reset.sync()), rnd)
    cover: Counter = Counter()
    world = {"sps": {}, "pps": {}}
    errors = run_generated(rig, rnd, n, cover, world)
    for name in argv[3:]:
        errors += run_stream(rig, name, cover, world)
    print("the read that ended each slice unit, and the model's verdict:")
    for key, count in sorted(cover.items(), key=str):
        print(f"  {key} {count}")
    # every read can refuse; the reads a header can be refused at with a class of its own
    reached = {k for k in cover if isinstance(k, tuple) and k[0] != "stream"}
    want = {(s, "refused 3") for s in ("FMB", "STYPE", "PID", "IDRID", "NRL", "MODIDC", "MODV",
                                        "MMOP", "QPD", "DIDC", "AOFF", "BOFF")}
    want |= {(s, "refused 10") for s in ("FMB", "STYPE", "PID", "FN", "IDRID", "LSB", "DBOT", "OVR", "NRL",
                                         "MODF", "MODIDC", "MODV", "IDRM", "ADAPT", "MMOP", "ARG1", "ARG2",
                                         "QPD", "DIDC", "AOFF", "BOFF")}
    want |= {("FMB", "refused 2"), ("STYPE", "refused 2"), ("PPSC", "refused 1"), ("SPSC", "refused 1"),
             ("SPSC", "refused 9"), ("SPSC", "refused 2"), ("FN", "refused 3"), ("START", "refused 2"),
             ("START", "skipped"), ("FMB", "skipped"), ("QPD", "read"), ("DIDC", "read"), ("BOFF", "read")}
    missed = sorted(want - reached)
    print(f"{n} generated units{', streams ' + ' '.join(argv[3:]) if argv[3:] else ''}, {rig.cycles} cycles: "
          f"{len(errors)} errors, {len(missed)} outcomes not reached", *errors[:6], *missed, sep="\n  ")
    return 1 if errors or missed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
