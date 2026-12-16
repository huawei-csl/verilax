"""VER-FUZZ-001: any byte sequence, on the decoder's Verilog.

Corpus streams corrupted at random — bytes overwritten, dropped, repeated —
each followed by a whole corpus stream, the next stream after `in_last`
(IO-IN-001: decoded as after a reset, the parameter sets kept). The decoder
must take every byte, never break the port's rules (no request outside the
frame stores, none to a store announced and not yet taken, a request held
until taken: the harness's checks), go quiet, and then decode the clean
stream as the model does: its announcements, the last of the run, each equal
to the model's with its frame. The corrupted stream itself is not compared:
where it holds several defects the class reported is the first's, and DEC-ERR-002
ties only a stream with one to the model's.
"""

from __future__ import annotations

import random

import h264_corpus as C
import h264_gen as G
import h264_model as M
import pytest

SMALL = ["tiny-1x1", "wrap-2x2", "refs-3x2", "slices-4x3", "column-1x6", "strip-5x1"]
CLEAN = G.generate(*C.STREAMS["wrap-2x2"])[0]
N = 12


def corrupt(r: random.Random, data: bytes) -> bytes:
    b = bytearray(data)
    for _ in range(r.randint(1, 8)):
        i = r.randrange(len(b))
        op = r.random()
        if op < 0.6:
            b[i] = r.randrange(256)
        elif op < 0.8:
            del b[i:i + r.randint(1, 16)]
        else:
            b[i:i] = b[i:i + r.randint(1, 16)]
    return bytes(b)


@pytest.mark.parametrize("k", range(N))
def test_a_corrupted_stream_leaves_the_decoder_able_to_decode(sim, k):
    r = random.Random(f"fuzz {k}")
    name = SMALL[k % len(SMALL)]
    data = [corrupt(r, G.generate(*C.STREAMS[name])[0]), CLEAN]
    run = sim.run(data, sim.VARIED[k % len(sim.VARIED)], seed=300 + k)
    assert run.quiet, f"{name}: the run did not go quiet in {run.cycles} cycles"
    assert run.taken == sum(map(len, data)), f"{name}: {run.taken} bytes taken"
    assert not run.violations, (name, run.violations[:4])
    want = [e for e in M.Model().decode(CLEAN) if isinstance(e, M.Announce)]
    tail = run.pics[-len(want):]
    sim.TALLY["results"] += 1
    assert len(tail) == len(want), f"{name}: {len(run.pics)} announcements in all"
    for g, a in zip(tail, want):
        assert (g.width, g.height, g.y, g.cb, g.cr) == (a.width, a.height, a.y, a.cb, a.cr), name
        sim.TALLY["frames"] += 1
        sim.TALLY["samples"] += len(a.y) + 2 * len(a.cb)
