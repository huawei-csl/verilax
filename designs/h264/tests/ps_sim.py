"""The parameter-set sequencer (hw-spire/ps.py, ARCH-PS-002) held to the golden model.

Run under Spire's interpreter (test_parse_spire.py does). It drives `Parse` —
the front, `h264_expg` and `h264_ps` — with byte streams of parameter sets and
the odd slice, and after each unit compares the entry the model's
`parse_sps` / `parse_pps` left under that id (usable or not, and every field
of a usable one) with the hardware's read ports; every entry of both tables is
compared every 25 units and at the end.

The units are written at random by a seeded generator: usable ones across each
field's range, and ones that are not — a field one past its range, a profile,
POC type, slice-group count or flag outside the boundary, an Exp-Golomb code
with 32 leading zeros or a value near 2^32, an RBSP cut short anywhere, random
bytes — and, when given, the parameter sets of real streams.

    ps_sim.py <seed> <units> [<stream> ...]      exit 1 on a mismatch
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

import h264_model as M                       # noqa: E402
from h264_stream import BitWriter, nal       # noqa: E402
from parse import Parse                      # noqa: E402
import ps as PS                              # noqa: E402
from ps import PPS_WORD, SPS_WORD, unpack    # noqa: E402
from spire import Reset                      # noqa: E402
from spire.simulator import Simulator        # noqa: E402


# ------------------------------------------------------------------ the units

def _ue(r: random.Random, lo: int, hi: int) -> int:
    """Mostly inside lo..hi, sometimes just past either end, rarely huge."""
    x = r.random()
    if x < 0.80:
        return r.randint(lo, hi)
    if x < 0.93:
        return max(0, r.choice((lo - 1, hi + 1)))
    return r.choice((2**31 - 1, 2**32 - 2, r.randrange(hi + 1, 2**32 - 1)))


def _se(r: random.Random, lo: int, hi: int) -> int:
    x = r.random()
    if x < 0.80:
        return r.randint(lo, hi)
    if x < 0.95:
        return r.choice((lo - 1, hi + 1))
    return r.choice((2**31 - 1, -(2**31 - 1)))


def _flag(r: random.Random, bad: float = 0.1) -> int:
    return int(r.random() < bad)


def _finish(r: random.Random, w: BitWriter) -> bytes:
    """Trailing bits, sometimes after junk (what is not read), sometimes cut short."""
    if r.random() < 0.3:
        w.bits += [r.getrandbits(1) for _ in range(r.randrange(1, 40))]
    if r.random() < 0.15:
        w.bits = w.bits[:r.randrange(0, len(w.bits) + 1)]
    if r.random() < 0.05:
        w.bits += [0] * r.randrange(32, 40) + [1]          # a code with too many zeros
    return w.trailing()


def random_sps(r: random.Random) -> bytes:
    w = BitWriter()
    w.u(8, r.choice((66, 66, 77, 88, 100, 0)) if r.random() < 0.9 else r.getrandbits(8))
    w.u(8, r.getrandbits(8)).u(8, r.getrandbits(8))
    w.ue(r.choice((r.randint(0, 31), r.randint(0, 3), 32, 2**32 - 2)) if r.random() < 0.1
         else r.randint(0, 31))
    w.ue(_ue(r, 0, 12))
    poc = r.choice((0, 0, 2, 2, 2, 1)) if r.random() < 0.95 else _ue(r, 3, 3)
    w.ue(poc)
    if poc == 0:
        w.ue(_ue(r, 0, 12))
    w.ue(_ue(r, 0, 4)).u(1, r.getrandbits(1))
    W, H = (_ue(r, 0, 127), _ue(r, 0, 67)) if r.random() < 0.7 else (r.randint(0, 20), r.randint(0, 20))
    w.ue(W).ue(H)
    fmo = 1 - _flag(r)
    w.u(1, fmo)
    if not fmo:
        w.u(1, r.getrandbits(1))
    w.u(1, r.getrandbits(1))
    if r.random() < 0.5:
        w.u(1, 1)
        for size in (W, W, H, H):
            lim = 8 * (min(size, 127) + 1)            # a sum at or past it crops every sample
            x = r.random()
            w.ue(r.randint(0, lim // 2) if x < 0.75 else r.randint(0, lim) if x < 0.9
                 else r.choice((1023, 1024, 2**32 - 2, r.randrange(1024, 2**32 - 1))))
    else:
        w.u(1, 0)
    return nal(3, 7, _finish(r, w))


def random_pps(r: random.Random) -> bytes:
    w = BitWriter()
    w.ue(r.randint(0, 255) if r.random() < 0.95 else _ue(r, 0, 255))
    w.ue(_ue(r, 0, 31))
    w.u(1, _flag(r)).u(1, r.getrandbits(1))
    nsg = _ue(r, 0, 0) if r.random() < 0.1 else 0
    w.ue(nsg)
    if nsg:
        w.bits += [r.getrandbits(1) for _ in range(r.randrange(0, 30))]
    else:
        w.ue(_ue(r, 0, 15)).ue(_ue(r, 0, 31)).u(1, _flag(r)).u(2, r.getrandbits(2))
        w.se(_se(r, -26, 25)).se(_se(r, -26, 25)).se(_se(r, -12, 12))
        w.u(1, r.getrandbits(1)).u(1, r.getrandbits(1)).u(1, _flag(r))
    return nal(3, 8, _finish(r, w))


def random_junk(r: random.Random) -> bytes:
    body = bytes(r.getrandbits(8) for _ in range(r.randrange(1, 24)))
    body = body[:-1] + bytes([body[-1] | 1])
    return nal(3, r.choice((7, 8, 1)), body)


def units_of(r: random.Random, n: int, streams: list[bytes]) -> list[bytes]:
    real = []
    for s in streams:
        real += [b"\0\0\0\1" + u for u in M.nal_units(s) if u[0] & 31 in (7, 8)]
    out = []
    for _ in range(n):
        x = r.random()
        if real and x < 0.1:
            out.append(r.choice(real))
        elif x < 0.5:
            out.append(random_sps(r))
        elif x < 0.9:
            out.append(random_pps(r))
        else:
            out.append(random_junk(r))
    return out


# ------------------------------------------------------------------ the checks

STATE_NAME = {getattr(PS, n): n for n in ("HDR", "ID", "MFN", "POC", "MPL", "REFS", "GAPS", "W", "H", "FL",
                                          "CL", "CR", "CT", "CB", "FIN", "PID", "PSID", "PF2", "NSG",
                                          "NRL0", "NRL1", "WP", "QP", "QS", "CQO", "TAIL")}


def want_sps(f: dict | None) -> dict | None:
    if not f or not f["usable"]:
        return None
    l, rr, t, b = f["crop"]
    return {"mfn": f["log2_mfn"] - 4, "poc2": int(f["poc_type"] == 2),
            "mpl": f["log2_mpl"] - 4 if f["poc_type"] == 0 else 0, "refs": f["max_refs"],
            "gaps": f["gaps"], "wm1": f["W"] - 1, "hm1": f["H"] - 1, "cl": l, "cr": rr, "ct": t, "cb": b}


def want_pps(f: dict | None) -> dict | None:
    if not f or not f["usable"]:
        return None
    return {"sid": f["sid"], "bfpo": f["bfpo"], "nrl0": f["nrl0"], "qp": f["init_qp"] & 63,
            "cqo": f["cqo"] & 31, "dfc": f["dfc"], "cip": f["cip"]}


def check(sim, sps: dict, pps: dict, sids, pids) -> list[str]:
    errors = []
    for i in sids:
        sim.set("sps_rd", i)
        got = unpack(sim.get("sps_word"), SPS_WORD) if sim.get("sps_usable") else None
        want = want_sps(sps.get(i))
        if got != want:
            errors.append(f"SPS {i}: {got}, want {want}")
    for i in pids:
        sim.set("pps_rd", i)
        got = unpack(sim.get("pps_word"), PPS_WORD) if sim.get("pps_usable") else None
        want = want_pps(pps.get(i))
        if got != want:
            errors.append(f"PPS {i}: {got}, want {want}")
    return errors


def run(sim, units: list[bytes], rnd: random.Random):
    sim.reset(True); sim.step(); sim.reset(False)
    sim.set("in_valid", 0); sim.set("in_last", 0); sim.set("sps_rd", 0); sim.set("pps_rd", 0)
    sim.set("go", 1)                             # no dpb here: every header taken at once
    sps: dict = {}
    pps: dict = {}
    errors, cycles = [], 0
    cover: Counter = Counter()
    stream = b"".join(units)
    starts = [sum(map(len, units[:k])) for k in range(len(units) + 1)]
    pos = 0
    for k, unit in enumerate(units):
        last = 0
        # feed this unit and the next one's start code (or in_last), so the NAL stage ends it
        end = starts[k + 1] + (4 if k + 1 < len(units) else 0)
        while pos < end:
            offer = rnd.random() < 0.8
            sim.set("in_valid", int(offer))
            if offer:
                sim.set("in_data", stream[pos]); sim.set("in_last", int(pos == len(stream) - 1))
            took = offer and sim.get("in_ready")
            last = sim.peek("ps_state") or last
            sim.step(); cycles += 1
            pos += bool(took)
        sim.set("in_valid", 0)
        quiet = 0
        while quiet < 8:
            quiet = 0 if sim.get("busy") else quiet + 1
            last = sim.peek("ps_state") or last
            sim.step(); cycles += 1
        u = M.nal_units(unit)[0]
        t, got = u[0] & 31, None
        if t == 7:
            got = M.parse_sps(M.Bits(M.rbsp(u)))
            if got:
                sps[got[0]] = got[1]
        elif t == 8:
            got = M.parse_pps(M.Bits(M.rbsp(u)))
            if got:
                pps[got[0]] = got[1]
        if t in (7, 8):
            # the read that ended the unit: the last state it was in (START = its first read)
            end_at = STATE_NAME[last or (PS.HDR if t == 7 else PS.PID)]
            cover[end_at, "skipped" if not got else "usable" if got[1]["usable"] else "unusable"] += 1
        sids = [got[0]] if got and t == 7 else []
        pids = [got[0]] if got and t == 8 else []
        if k % 25 == 24 or k == len(units) - 1:
            sids, pids = range(32), range(256)
        errors += [f"unit {k} ({unit[4:].hex()}): {e}" for e in check(sim, sps, pps, sids, pids)]
        if len(errors) > 5:
            break
    usable = sum(f["usable"] for f in sps.values()) + sum(f["usable"] for f in pps.values())
    return errors, cycles, usable, cover


def main(argv):
    seed, n = int(argv[1]), int(argv[2])
    streams = [Path(p).read_bytes() for p in argv[3:]]
    rnd = random.Random(seed)
    units = units_of(rnd, n, streams)
    sim = Simulator(Parse(), with_reset=Reset.sync())
    errors, cycles, usable, cover = run(sim, units, rnd)
    print("the read that ended each unit, and the model's verdict:")
    for (state, verdict), count in sorted(cover.items()):
        print(f"  {state:5} {verdict:9} {count}")
    # every read but the SPS's last flags can end a unit unusable (or skip it, for an id)
    want = {(STATE_NAME[s], "unusable") for s in range(PS.ID, PS.FIN + 1) if s not in (PS.GAPS, PS.MPL)}
    want |= {(STATE_NAME[s], "unusable") for s in range(PS.PSID, PS.TAIL + 1) if s != PS.PF2 or True}
    want |= {("HDR", "skipped"), ("ID", "skipped"), ("PID", "skipped"), ("FIN", "usable"), ("TAIL", "usable")}
    missed = sorted(want - set(cover))
    print(f"{len(units)} units, {usable} entries usable at the end, {cycles} cycles: "
          f"{len(errors)} errors, {len(missed)} outcomes not reached", *errors[:6], *missed, sep="\n  ")
    return 1 if errors or missed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
