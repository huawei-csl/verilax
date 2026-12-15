"""VER-STREAM-001 and VER-XDEC-001 on the generated corpus.

The corpus (h264_corpus) is a list of generator configurations and seeds; this
file decodes each stream with the golden model, counts what the streams reach
against every row of VER-STREAM-001, and holds every frame the model announces
to `ffmpeg`'s, sample for sample. Without `ffmpeg` the second half is a gap and
says so (Q-003). About a minute, half of it the 1920 x 1088 stream.
"""

from __future__ import annotations

import random
from collections import Counter
from functools import lru_cache

import h264_corpus as K
import h264_gen as G
import h264_model as M
import h264_oracle as O
import pytest
from test_xdec import cropped

NAMES = list(K.STREAMS)


@lru_cache(maxsize=None)
def _decoded(name: str):
    return K.decode(name)


def test_every_row_of_ver_stream_001_is_reached():
    total = Counter()
    for name in NAMES:
        _, _, events, cover = _decoded(name)
        refused = [e for e in events if isinstance(e, M.Refusal)]
        assert not refused, f"{name}: the model refused it: {refused[0].why}"
        total += cover
    gaps = [(text, miss) for text, _, _, _, miss in K.rows(total) if miss]
    assert not gaps, "rows with an item never reached: " + "; ".join(
        f"{text[:40]}…: {miss[:6]}" for text, miss in gaps)


@pytest.mark.parametrize("name", NAMES)
def test_corpus_stream_equals_ffmpeg(name, tmp_path):
    try:
        O.decoder_path()
    except O.OracleUnavailable as e:
        pytest.skip(f"VER-XDEC-001 is a gap here: {e}")
    stream, meta, events, _ = _decoded(name)
    frames = [e for e in events if isinstance(e, M.Announce)]
    assert len(frames) == len(meta)
    # The generator keeps output order = decoding order: POC rises within each
    # run, and a run starts at an IDR picture or one with operation 5 (DEC-OUT-002).
    for prev, (f, m) in zip([None] + frames, zip(frames, meta)):
        if prev is not None and not (m["idr"] or m["mmco5"]):
            assert f.poc > prev.poc, f"{name}: POC {f.poc} after {prev.poc}"
    path = tmp_path / f"{name}.264"
    path.write_bytes(stream)
    f0 = frames[0]
    gold = O.decode(str(path), 16 * f0.width - f0.crop[0] - f0.crop[1],
                    16 * f0.height - f0.crop[2] - f0.crop[3])
    assert len(gold) == len(frames)
    for i, (f, g) in enumerate(zip(frames, gold)):
        assert cropped(f) == (g.y, g.cb, g.cr), f"{name}: frame {i} (POC {f.poc}) differs"


def test_written_blocks_read_back():
    """The generator's CAVLC writer against the model's reader, block by block."""
    rnd = random.Random(3)
    g = G.Gen(G.Config(p_coded=1.0, p_ramp=0.5, scale=20.0), 5)
    for _ in range(3000):
        n = rnd.choice((4, 15, 16))
        lst = g.coefs(n, 20.0)
        nc = -1 if n == 4 else rnd.randrange(17)
        w = G.BitWriter()
        tc = G.write_block(w, lst, nc, n)
        b = M.Bits(w.trailing())
        assert M.read_block(b, nc, n) == (lst, tc)
        assert not b.more()


class _Q006(G.Gen):
    """Pictures 1 and 2 marked by hand: 1 drops the long-term IDR picture, 2
    carries operations 6, 3 and 2, every index 0 — the list Q-006 asks about."""

    def choose_marking(self, curr):
        if curr == 1:
            return ("mmco", [{"op": 2, "ltpn": 0}])
        if curr == 2:
            return ("mmco", [{"op": 6, "lti": 0}, {"op": 3, "diff": 0, "lti": 0},
                             {"op": 2, "ltpn": 0}])
        return ("mmco", [{"op": 2, "ltpn": 0}])


def test_q006_the_model_and_ffmpeg_read_operation_6_differently(tmp_path):
    """Q-006, open: the model keeps picture 2 as the reference (reading 1);
    ffmpeg unmarks it (reading 2), so picture 3, which predicts from it, differs.
    When this fails, the readings have moved: revisit Q-006."""
    try:
        O.decoder_path()
    except O.OracleUnavailable as e:
        pytest.skip(f"VER-XDEC-001 is a gap here: {e}")
    cfg = G.Config(W=2, H=2, frames=4, max_refs=1, p_idr=0, p_nonref=0, p_lt_idr=1.0,
                   p_islice=0, intra_in_p=0, p_skip=0, max_slices=1, p_mods=0)
    stream = _Q006(cfg, 1).stream()
    events = M.golden(stream)
    assert not [e for e in events if isinstance(e, M.Refusal)]
    frames = [e for e in events if isinstance(e, M.Announce)]
    path = tmp_path / "q006.264"
    path.write_bytes(stream)
    gold = O.decode(str(path), 32, 32)
    same = [cropped(f) == (g.y, g.cb, g.cr) for f, g in zip(frames, gold)]
    assert same[:3] == [True, True, True] and not same[3]
