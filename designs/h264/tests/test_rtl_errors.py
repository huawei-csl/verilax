"""VER-ERR-001: refused streams, against the model, on the decoder's Verilog.

Three sources, together every class of IO-ERR-001:

- sd_sim.py's random streams (the Spire benches' generator, which top_sim.py
  also feeds the Spire decoder): small random configurations, half of the
  slices read each given one fault aimed at one read of the parser — the RBSP
  cut inside it, a value past its range, an Exp-Golomb code of 32 zeros, a bad
  pcm_alignment_zero_bit, a coeff_token of 16 zeros, bits after a picture's
  last macroblock, a vector out of range (classes 3, 4, 8, 9, 10);
- ctx_sim.py's: an intra prediction mode changed to one reading samples not
  available, a reference index past the list, a vector out of range (5, 6, 8);
- one stream per remaining class, built here from a corpus stream: a slice
  naming an absent PPS (1), a data-partitioning NAL unit (2), a reference
  picture's slices dropped, so frame_num jumps (7) — each followed in the same
  stream by a whole corpus stream, so the IDR picture after the defect is
  decoded.

After a refusal the decoder discards slices up to the next IDR picture and
decodes it, so a stream holds the model's refusals and the pictures before and
after them; every one is compared — each refusal's class among them — with the
rates varied. The classes reached are counted into the tally
(`refusal_classes`), and the last test requires all ten.
"""

from __future__ import annotations

import ctx_sim as CXS
import h264_corpus as C
import h264_gen as G
import h264_model as M
import h264_stream as S
import pytest
import sd_sim as SDS

CLEAN = G.generate(*C.STREAMS["wrap-2x2"])[0]


def _slices(units: list[bytes]) -> list[tuple[int, int, int]]:
    """(unit index, first_mb_in_slice, nal_ref_idc) of each non-IDR slice."""
    out = []
    for i, u in enumerate(units):
        if (u[0] & 31) == 1:
            out.append((i, M.Bits(M.rbsp(u)).ue(), u[0] >> 5))
    return out


def absent_pps() -> bytes:
    """Class 1: an IDR slice naming PPS 7, which no unit has set."""
    idr_slice = S.BitWriter().ue(0).ue(7).ue(7).trailing()       # first_mb 0, I, PPS 7
    return S.sps(2, 2) + S.pps() + S.nal(3, 5, idr_slice) + CLEAN


def partition() -> bytes:
    """Class 2: a data-partitioning NAL unit (type 2) between two pictures."""
    units = M.nal_units(CLEAN)
    cut = _slices(units)[0][0]                    # before the first P picture
    head = b"".join(b"\0\0\0\1" + u for u in units[:cut])
    return head + S.nal(2, 2, b"\x80") + b"".join(b"\0\0\0\1" + u for u in units[cut:]) + CLEAN


def frame_num_gap() -> bytes:
    """Class 7: every slice of one reference P picture dropped — the next
    picture's frame_num is then two past the last reference's."""
    units = M.nal_units(G.generate(*C.STREAMS["refs-3x2"])[0])
    sl = _slices(units)
    starts = [k for k, (_, mb, ref) in enumerate(sl) if mb == 0 and ref]
    k = starts[len(starts) // 2]
    drop = {sl[k][0]}
    for i, mb, _ in sl[k + 1:]:
        if mb == 0:
            break
        drop.add(i)
    return b"".join(b"\0\0\0\1" + u for i, u in enumerate(units) if i not in drop) + CLEAN


BUILT = [("absent-pps", absent_pps(), M.E_PARAM), ("partition", partition(), M.E_UNSUP),
         ("frame-num-gap", frame_num_gap(), M.E_FRAMENUM)]
RANDOM = ([(n, b"".join(b"\0\0\0\1" + x for x in u)) for n, u in SDS.streams(1, 24)]
          + [(n.replace("random", "ctx random"), b"".join(b"\0\0\0\1" + x for x in u))
             for n, u in CXS.streams(1, 16)])
CLASSES: set = set()


def _check(sim, k: int, name: str, data: bytes) -> list:
    events = M.Model().decode(data)
    refused = any(isinstance(e, M.Refusal) for e in events)
    r = sim.run(data, sim.VARIED[k % len(sim.VARIED)], seed=200 + k)
    bad = sim.compare(events, r, writes=not refused)
    CLASSES.update(e.code for e in events if isinstance(e, M.Refusal))
    sim.TALLY["refusal_classes"] = ",".join(str(c) for c in sorted(CLASSES))
    assert not bad, (name, bad[:6])
    return events


@pytest.mark.parametrize("name, data, cls", BUILT, ids=[b[0] for b in BUILT])
def test_one_defect_of_a_class_is_refused_and_the_idr_after_it_decodes(sim, name, data, cls):
    events = _check(sim, 0, name, data)
    codes = [e.code for e in events if isinstance(e, M.Refusal)]
    assert codes == [cls], f"{name}: the model refuses {codes}, the defect was meant as class {cls}"
    after = events[[isinstance(e, M.Refusal) for e in events].index(True) + 1:]
    assert any(isinstance(e, M.Announce) and e.idr for e in after), f"{name}: no IDR picture after"


@pytest.mark.parametrize("k, name, data", [(k, n, d) for k, (n, d) in enumerate(RANDOM)],
                         ids=[f"r{k}" for k in range(len(RANDOM))])
def test_a_faulted_stream_is_refused_as_the_model_refuses_it(sim, k, name, data):
    _check(sim, k, name, data)


def test_every_class_is_reached(sim):
    """Every class of IO-ERR-001 among the refusals of the streams this file compares.

    Read from the model over the file's own streams, each compared by its own
    test above, and not from what the tests run before this one left in
    CLASSES: `pytest -n auto` spreads the file over workers, and this test's
    worker saw only its share (3-6 and 8-10 at 46428679).
    """
    streams = [data for _, data, _ in BUILT] + [data for _, data in RANDOM]
    reached = {e.code for data in streams for e in M.Model().decode(data)
               if isinstance(e, M.Refusal)}
    assert reached == set(range(1, 11)), f"classes reached: {sorted(reached)}"
