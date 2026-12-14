"""The bit reader of hw-spire/bitreader.py, simulated against the model's view of the RBSP.

Run under Spire's interpreter (test_parse_spire.py does). Tokens are what
ARCH-NAL-001 sends — each passed unit's header, then its RBSP, the last byte
marked — fed with random gaps. A consumer takes a random number of bits each
cycle it can, and at every step the window, `left` (once the unit has ended),
`aligned` and `hdr` are compared with the model's Bits over the same RBSP;
some units are dropped part way through, the rest read to their end.

    bitreader_sim.py <seed> <stream> ...      exit 1 on a mismatch
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hw-spire"))

import h264_model as M                       # noqa: E402
from bitreader import BitReader              # noqa: E402
from spire import Reset                      # noqa: E402
from spire.simulator import Simulator        # noqa: E402

PASSED = {1, 2, 3, 4, 5, 7, 8}


def units(stream: bytes):
    for u in M.nal_units(stream):
        if not u[0] & 0x80 and u[0] & 31 in PASSED:
            yield u[0], M.rbsp(u)


def run(sim, stream, rnd, max_units=None):
    us = list(units(stream))[:max_units]
    toks = []
    for h, body in us:
        b = [h] + list(body)
        toks += [(v, int(i == 0), int(i == len(b) - 1)) for i, v in enumerate(b)]
    sim.reset(True); sim.step(); sim.reset(False)
    ti, cur, errors, checks = 0, -1, [], 0
    bits = pos = stop = None
    drop_at = None
    for cycle in range(60 * len(toks) + 1000):
        offer = ti < len(toks) and rnd.random() < 0.8
        sim.set("in_valid", int(offer))
        if offer:
            d, f, l = toks[ti]
            sim.set("in_data", d); sim.set("in_first", f); sim.set("in_last", l)
        take, n, drop = 0, 0, 0
        if sim.get("unit"):
            if bits is None or sim.get("hdr") != us[cur][0] or pos is None:
                cur += 1
                bits = M.Bits(us[cur][1]); pos = 0; stop = bits.stop
                drop_at = rnd.randrange(0, max(1, stop)) if rnd.random() < 0.2 else None
                if sim.get("hdr") != us[cur][0]:
                    errors.append(f"unit {cur}: hdr {sim.get('hdr'):02x}, want {us[cur][0]:02x}")
            avail, ended, left = sim.get("avail"), sim.get("ended"), sim.get("left")
            if ended and left != stop - pos:
                errors.append(f"unit {cur} at bit {pos}: left {left}, want {stop - pos}")
            if sim.get("aligned") != (pos % 8 == 0):
                errors.append(f"unit {cur} at bit {pos}: aligned wrong")
            k = min(avail, 64)
            if k:
                # the 64 bits from `pos` on, zeros past the RBSP's end
                want = ((bits.val << 64) >> (bits.nbits - pos)) & ((1 << 64) - 1)
                got = sim.get("win") >> (64 - k)
                if got != want >> (64 - k):
                    errors.append(f"unit {cur} at bit {pos}: window {got:x}, want {want >> (64 - k):x}")
                checks += 1
            if ended:
                k = min(k, stop - pos)             # the parser never reads the stop bit
            done = ended and pos == stop
            if done or (drop_at is not None and pos >= drop_at):
                drop = 1
                bits = None; pos = None
            elif k and rnd.random() < 0.7:
                n = rnd.randint(1, k)
                take = 1
                pos += n
        sim.set("take", take); sim.set("n", n); sim.set("drop", drop)
        if offer and sim.get("in_ready"):
            ti += 1
        sim.step()
        if ti >= len(toks) and not sim.get("unit") and cur == len(us) - 1:
            break
        if len(errors) > 5:
            break
    if cur != len(us) - 1:
        errors.append(f"read {cur + 1} of {len(us)} units")
    return errors, checks


def main(argv):
    seed = int(argv[1])
    sim = Simulator(BitReader(), with_reset=Reset.sync())
    bad = 0
    for k, path in enumerate(argv[2:]):
        rnd = random.Random(seed * 100 + k)
        errors, checks = run(sim, Path(path).read_bytes(), rnd)
        bad += bool(errors)
        print(f"{Path(path).name}: {checks} windows checked, {len(errors)} errors", *errors[:5], sep="\n  ")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
