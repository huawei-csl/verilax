"""VER-GOLD-001 and VER-RATE-001: the decoder's Verilog against the golden model.

Every stream of `jpegdec_cases.gold_streams()` — VER-STREAM-001's sixty built
cases, the pictures, the extremes and the syntax variations — is fed back to
back as one byte sequence, Motion-JPEG as IO-IN-001 describes it, and the rows
and frame outputs the decoder presents for each are compared, as an equality,
with what IO-OUT-001 and IO-STAT-001 derive from `golden(stream)`. Then the
same sequence again with `in_valid` and `out_ready` each low in a third of the
cycles. The unstalled run also measures CON-RATE-001's cycle count per stream.
"""

from __future__ import annotations

import re
from pathlib import Path

import jpegdec_cases as cases
import jpegdec_model as gm
import pytest

NDF = Path(__file__).resolve().parents[1] / "ndf"
GOLD = cases.gold_streams()


def rate_bound() -> tuple[int, int, int]:
    """CON-RATE-001's `cycles <= a B + b N + c`, read out of the clause."""
    text = (NDF / "40-constraints" / "constraints.md").read_text()
    m = re.search(r"cycles\s+<=\s+(\d+) B \+ (\d+) N \+ (\d+)", text)
    assert m, "CON-RATE-001's normative bound was not found"
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def stall_share() -> int:
    """VER-GOLD-001's stalls: 'each low in a pseudo-random third of the cycles'."""
    text = (NDF / "50-verification" / "acceptance.md").read_text()
    assert "low in\n             a pseudo-random third of the cycles" in text
    return 33


def feed(sim, streams, **kw):
    """Run the streams back to back; return the run and each stream's frame."""
    data = bytearray()
    marks = []
    for _, s, _ in streams:
        marks.append(len(data) + 1)       # the second byte of its SOI
        data += s
    run = sim.run(bytes(data), marks=marks, **kw)
    assert run.quiet, f"the run did not go quiet in {run.cycles} cycles"
    assert run.taken == len(data)
    frames = run.frames()
    assert len(frames) == len(streams) + 1, \
        f"{len(frames) - 1} frame ends for {len(streams)} streams"
    assert frames[-1] == ([], None), "rows after the last frame_done"
    for (name, s, _), (rows, end) in zip(streams, frames):
        bad = sim.compare(gm.decode(s), rows, end)
        assert not bad, (name, bad[:8])
    return run, frames, marks


@pytest.fixture(scope="module")
def unstalled(sim):
    return feed(sim, GOLD)


def test_every_stream_decodes_exactly(unstalled):
    """VER-GOLD-001: built, pictures, extremes and syntax, back to back."""
    run, frames, _ = unstalled
    assert len(frames) == len(GOLD) + 1


def test_every_stream_decodes_exactly_under_stalls(sim):
    """VER-GOLD-001's stalls: in_valid and out_ready each low a third of the time."""
    share = stall_share()
    feed(sim, GOLD, in_low=share, out_low=share, seed=7)


def test_the_rate_is_within_its_bound(sim, unstalled):
    """VER-RATE-001: CON-RATE-001's bound, stream by stream, with no stall."""
    a, b, c = rate_bound()
    run, frames, marks = unstalled
    worst = 0.0
    total_cycles = total_blocks = 0
    for (name, s, n), (_, end), mark in zip(GOLD, frames, marks):
        cycles = end.cycle - run.marks[mark]
        bound = a * len(s) + b * n + c
        assert cycles <= bound, (name, cycles, bound)
        worst = max(worst, cycles / bound)
        total_cycles += cycles
        total_blocks += n
    sim.TALLY["rate_worst_pct_of_bound"] = round(100 * worst, 1)
    sim.TALLY["rate_cycles_per_block"] = round(total_cycles / total_blocks, 1)
