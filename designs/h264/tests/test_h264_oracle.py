"""What can be checked of the oracle driver without a decoder installed, and of
the vendored sources without a compiler: the frame arithmetic, the refusal when
no decoder exists, and that the vendored tree is the one the pin names.

Nothing here decodes a stream: no conforming decoder is installed (Q-003).
The last two tests are VER-PIN-001.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import h264_oracle as o
import pytest

UPSTREAM = Path(__file__).resolve().parents[1] / "hw" / "upstream"

# sha256 over one `<sha256>  <path>` line per vendored file, sorted by path as a string.
VENDORED_TREE = "1a48f7719aef9c1cf0bdeb7721b955d6ebecfa54a80919eeace000780384d8fe"


def test_frame_arithmetic():
    assert o.frame_bytes(176, 144) == 38016
    raw = bytes(range(256)) * 297                      # two QCIF frames
    frames = o.split_frames(raw, 176, 144)
    assert len(frames) == 2
    f = frames[1]
    assert (len(f.y), len(f.cb), len(f.cr)) == (25344, 6336, 6336)
    assert f.y + f.cb + f.cr == raw[38016:]


def test_a_partial_frame_and_an_odd_size_are_refused():
    with pytest.raises(ValueError):
        o.split_frames(bytes(38015), 176, 144)
    with pytest.raises(ValueError):
        o.frame_bytes(175, 144)


def test_no_decoder_is_an_error_and_never_an_empty_result(monkeypatch):
    monkeypatch.delenv("H264_ORACLE_FFMPEG", raising=False)
    monkeypatch.setenv("PATH", "")
    with pytest.raises(o.OracleUnavailable):
        o.decode("nothing.264", 176, 144)


def test_the_vendored_sources_are_the_pinned_ones():
    files = sorted((p for p in UPSTREAM.rglob("*") if p.is_file()),
                   key=lambda p: p.relative_to(UPSTREAM).as_posix())
    assert len([p for p in files if p.suffix == ".bsv"]) == 53
    lines = "".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(UPSTREAM).as_posix()}\n"
        for p in files)
    assert hashlib.sha256(lines.encode()).hexdigest() == VENDORED_TREE


def test_every_vendored_source_carries_its_licence_notice():
    for p in sorted((UPSTREAM / "release").glob("*.bsv")):
        head = p.read_text(errors="replace")[:1500]
        assert "The MIT License" in head and "Massachusetts Institute of Technology" in head, p.name
