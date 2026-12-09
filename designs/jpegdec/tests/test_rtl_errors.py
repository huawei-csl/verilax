"""VER-ERR-001: refused streams, and the decoder's recovery from them.

One stream per class of DEC-ERR-001 that the golden model refuses, each
followed by a stream it accepts: exactly one `frame_error`, no `frame_done`,
and no row after the refusal that does not belong to the next stream, which
must then decode exactly. A stream that is cut short gives neither pulse.
"""

from __future__ import annotations

import random

import jpegdec_cases as cases
import jpegdec_model as gm
import pytest

REFUSED = cases.refused_streams()
GOOD, _, _ = cases.coded_case(random.Random(cases.SEED + 9), 24, 16, cases.C422, 0)


def test_the_model_refuses_every_one():
    for name, _, s in REFUSED:
        with pytest.raises(gm.StreamError):
            gm.decode(s)


@pytest.mark.parametrize("name, cls, stream", REFUSED, ids=[r[0] for r in REFUSED])
def test_a_refused_stream_is_flagged_and_the_next_decodes(sim, name, cls, stream):
    run = sim.run(stream + GOOD)
    assert run.quiet
    frames = run.frames()
    assert len(frames) == 3, [end for _, end in frames]
    (_, first), (rows, second), (tail, last) = frames
    assert isinstance(first, tuple) and first[0] == "E", f"{name}: ended with {first!r}"
    # The class is informative (DEC-ERR-001); this implementation's own.
    assert first[2] == cls, f"{name}: error_code {first[2]}, class {cls}"
    sim.TALLY["results"] += 1
    bad = sim.compare(gm.decode(GOOD), rows, second)
    assert not bad, (name, bad[:5])
    assert (tail, last) == ([], None)


def test_a_truncated_stream_gives_neither_pulse(sim):
    run = sim.run(cases.truncated_stream())
    assert run.quiet
    assert not [e for e in run.events if not isinstance(e, sim.Row)]
    sim.TALLY["results"] += 1
