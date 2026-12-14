"""ARCH-NAL-001's stage, written in Spire, against the golden model's framing.

Runs tests/nal_sim.py under Spire's own interpreter (Spire needs a venv of its
own; toolchains/README.md). The stream is a synthetic one written here that
reaches every framing case — emulation prevention, three- and four-byte start
codes, trailing zeros, dropped and passed types, a header-only unit, garbage
before the first start code, a stream that ends on a zero — plus one of the
archive's sample streams when fetched. Each runs twice: with every byte offered
and taken at once, and with both handshakes stalled at random.
"""

from __future__ import annotations

import random
import subprocess
from pathlib import Path

import h264_stream as S
import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
TOOL = REPO / "hdl" / "scripts" / "spire-toolchain.sh"
ARCHIVE = HERE.parent / "build" / "upstream" / "h264" / "test" / "h264"


def framing_stream() -> bytes:
    r = random.Random(3)
    out = b"\x00\x05garbage"
    for t in (7, 8, 5, 6, 1, 9, 2, 1, 12, 5, 4, 3):
        payload = bytes(r.choice([0, 0, 0, 1, 2, 3, 0x80, r.randrange(256)])
                        for _ in range(r.randrange(1, 40))) + b"\x80"
        unit = S.nal(3 if t != 6 else 0, t, payload)
        out += (unit if r.random() < 0.5 else unit[1:]) + b"\x00" * r.randrange(0, 4)
    out += S.nal(3, 1, b"")[0:5]                              # a header-only unit
    return out + b"\x00\x00\x01\x65\x42\x00"                  # ends on a zero byte


def _spire_ready() -> str | None:
    done = subprocess.run([str(TOOL), "check"], capture_output=True, text=True)
    return None if done.returncode == 0 else (done.stdout + done.stderr).strip().splitlines()[-1]


def test_the_nal_stage_equals_the_models_framing(tmp_path):
    why = _spire_ready()
    if why:
        pytest.skip(f"Spire is not installed at its pin: {why}")
    streams = [tmp_path / "framing.264"]
    streams[0].write_bytes(framing_stream())
    sample = ARCHIVE / "x264foreman_qcif1-5.264"
    if sample.exists():
        streams.append(sample)
    done = subprocess.run([str(TOOL), "python", str(HERE / "nal_sim.py"), "1", *map(str, streams)],
                          capture_output=True, text=True, timeout=900)
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.count("tokens") == 2 * len(streams)
