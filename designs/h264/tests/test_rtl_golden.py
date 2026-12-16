"""VER-GOLD-001 and VER-RATE-001: the decoder's Verilog against the golden model.

Every stream of the corpus (h264_corpus.STREAMS, VER-STREAM-001's twelve, 1 x 1
to 1920 x 1088) is fed to the emitted Verilog through h264_sim.py's harness,
and every announcement — its fields and the frame read out of the store it
names — and every refusal is compared, as an equality, with the model's
`decode` of the same stream; the memory model also holds each announced frame
to ARCH-DBF-001 (every word written once, none outside the frame) and the port
to IO-MEM-001 and IO-PIC-001.

Each stream runs twice, as VER-GOLD-001 asks: first with every input offered
and taken at once — the memory taking a request every cycle and returning each
read 32 cycles after taking it, VER-RATE-001's memory, so this run is also the
one whose cycles are held to CON-RATE-001's bound — then with `in_valid`,
`mem_req_ready`, the read latency (1 to 32) and `pic_ready` varied by a seeded
generator.
"""

from __future__ import annotations

import re
from pathlib import Path

import h264_corpus as C
import h264_gen as G
import h264_model as M
import pytest

NDF = Path(__file__).resolve().parents[1] / "ndf"
NAMES = list(C.STREAMS)
_CACHE: dict = {}


def stream(name: str):
    """(bytes, the model's events) of one corpus stream, decoded once."""
    if name not in _CACHE:
        cfg, seed = C.STREAMS[name]
        data = G.generate(cfg, seed)[0]
        _CACHE[name] = (data, M.Model().decode(data))
    return _CACHE[name]


def rate_bound() -> tuple[int, int, int, int]:
    """CON-RATE-001's `cycles <= a B + b M + c P + d S`, read out of the clause."""
    text = (NDF / "40-constraints" / "constraints.md").read_text()
    m = re.search(r"cycles\s+<=\s+(\d+) B \+ (\d+) M \+ (\d+) P \+ (\d+) S", text)
    assert m, "CON-RATE-001's normative bound was not found"
    return tuple(int(g) for g in m.groups())


@pytest.mark.parametrize("name", NAMES)
def test_every_stream_decodes_exactly_and_within_the_rate(sim, name):
    """VER-GOLD-001's first run; VER-RATE-001 on the same cycles."""
    data, events = stream(name)
    r = sim.run(data, sim.RATE, seed=1)
    bad = sim.compare(events, r)
    assert not bad, (name, bad[:6])
    ann = [e for e in events if isinstance(e, M.Announce)]
    slices = sum(1 for u in M.nal_units(data) if u and (u[0] & 31) in (1, 5))
    a, b, c, d = rate_bound()
    bound = a * len(data) + b * sum(e.width * e.height for e in ann) + c * len(ann) + d * slices
    cycles = r.pics[-1].cycle - r.first
    worst = sim.TALLY.get("rate_worst_pct_of_bound", 0.0)
    sim.TALLY["rate_worst_pct_of_bound"] = max(worst, round(100 * cycles / bound, 1))
    assert cycles <= bound, (name, cycles, bound)


@pytest.mark.parametrize("k, name", list(enumerate(NAMES)))
def test_every_stream_decodes_exactly_under_varied_rates(sim, k, name):
    """VER-GOLD-001's second run: every input's rate, and the read latency, varied."""
    data, events = stream(name)
    r = sim.run(data, sim.VARIED[k % len(sim.VARIED)], seed=100 + k)
    bad = sim.compare(events, r)
    assert not bad, (name, bad[:6])
