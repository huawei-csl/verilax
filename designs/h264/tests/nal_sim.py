"""ARCH-NAL-001's stage, simulated in Spire against the golden model.

Run under Spire's interpreter (hdl/scripts/spire-toolchain.sh python), from
test_nal_spire.py. For each stream it drives NalStage with in_valid and
out_ready toggled by a seeded generator, collects every token, and compares
them with what the model's NAL splitting gives: for each unit of a passed type,
its header flagged first, then its RBSP, the last byte flagged last.

    nal_sim.py <seed> <stream> ...      prints one line per stream; exit 1 on a mismatch
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hw-spire"))

import h264_model as M                      # noqa: E402
from nal import NalStage                    # noqa: E402
from spire import Reset                     # noqa: E402
from spire.simulator import Simulator       # noqa: E402

PASSED = {1, 2, 3, 4, 5, 7, 8}


def expected(stream: bytes) -> list[tuple[int, int, int]]:
    out = []
    for unit in M.nal_units(stream):
        if unit[0] & 0x80 or unit[0] & 31 not in PASSED:
            continue
        body = [unit[0]] + list(M.rbsp(unit))
        out += [(v, int(i == 0), int(i == len(body) - 1)) for i, v in enumerate(body)]
    return out


def simulate(sim: Simulator, stream: bytes, rnd: random.Random, p_in: float, p_out: float):
    got, i, idle = [], 0, 0
    sim.reset(True); sim.step(); sim.reset(False)
    while idle < 64:
        offer = i < len(stream) and rnd.random() < p_in
        ready = rnd.random() < p_out
        sim.set("in_valid", int(offer))
        sim.set("in_data", stream[i] if offer else 0)
        sim.set("in_last", int(offer and i == len(stream) - 1))
        sim.set("out_ready", int(ready))
        if offer and sim.get("in_ready"):
            i += 1
        if ready and sim.get("out_valid"):
            got.append((sim.get("out_data"), sim.get("out_first"), sim.get("out_last")))
        idle = idle + 1 if i >= len(stream) else 0
        sim.step()
    return got


def main(argv):
    seed = int(argv[1])
    sim = Simulator(NalStage(), with_reset=Reset.sync())
    bad = 0
    for k, path in enumerate(argv[2:]):
        stream = Path(path).read_bytes()
        rnd = random.Random(seed * 1000 + k)
        want = expected(stream)
        for p_in, p_out in ((1.0, 1.0), (0.6, 0.5)):
            got = simulate(sim, stream, rnd, p_in, p_out)
            ok = got == want
            bad += not ok
            first = next((j for j, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want)))
            print(f"{Path(path).name} in {p_in} out {p_out}: {len(got)} tokens, want {len(want)}"
                  + ("" if ok else f" — FIRST DIFFERENCE at {first}: got {got[first:first+3]} want {want[first:first+3]}"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
