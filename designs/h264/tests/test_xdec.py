"""VER-XDEC-001: the golden model against an independent decoder, frame for frame.

The independent decoder is `ffmpeg` (h264_oracle.py). The streams are the
vendored archive's samples, fetched under the build root by hw/fetch-upstream.sh
and never committed. Without either, the check is a gap and says so.

The model's frames are taken in output order — ascending POC within each run
that starts at an IDR picture (DEC-OUT-002) — and cropped as the stream says;
every sample of every plane must be equal. The three short streams run by
default; H264_XDEC_ALL=1 runs every stream of the archive (about ten minutes,
the 720p and 1080p ones most of it).
"""

from __future__ import annotations

import os
from pathlib import Path

import h264_model as M
import h264_oracle as O
import pytest

ARCHIVE = Path(__file__).resolve().parents[1] / "build" / "upstream" / "h264" / "test" / "h264"
SHORT = ["intraforeman_qcif1-5.264", "x264foreman_qcif1-5.264", "foreman_qcif1-5_no_deblock.264"]
ALL = SHORT + ["foreman_qcif.h264", "akiyo224x176_1-300_no_deblock.264", "akiyo224x176_1-300.264",
               "ww2.deblock.264", "station.1080p.h264", "720p50_parkrun_ter1-5.264", "ww2.8.264",
               "720p50_parkrun_ter1-20inter.264", "squid.264"]
STREAMS = ALL if os.environ.get("H264_XDEC_ALL") == "1" else SHORT


def output_order(frames):
    runs = []
    for f in frames:
        if f.idr or not runs:
            runs.append([])
        runs[-1].append(f)
    return [f for run in runs for f in sorted(run, key=lambda f: f.poc)]


def cropped(f):
    W, H = 16 * f.width, 16 * f.height
    l, r, t, b = f.crop
    y = b"".join(f.y[(t + j) * W + l:(t + j) * W + W - r] for j in range(H - t - b))
    cw = W // 2
    c = lambda p: b"".join(p[(t // 2 + j) * cw + l // 2:(t // 2 + j) * cw + cw - r // 2]
                           for j in range((H - t - b) // 2))
    return y, c(f.cb), c(f.cr)


@pytest.mark.parametrize("name", STREAMS)
def test_every_frame_equals_ffmpegs(name):
    path = ARCHIVE / name
    if not path.exists():
        pytest.skip("the vendored archive's sample streams are not fetched (hw/fetch-upstream.sh)")
    try:
        O.decoder_path()
    except O.OracleUnavailable as e:
        pytest.skip(f"VER-XDEC-001 is a gap here: {e}")
    events = M.golden(path.read_bytes())
    assert not [e for e in events if isinstance(e, M.Refusal)]
    frames = output_order([e for e in events if isinstance(e, M.Announce)])
    f0 = frames[0]
    w = 16 * f0.width - f0.crop[0] - f0.crop[1]
    h = 16 * f0.height - f0.crop[2] - f0.crop[3]
    gold = O.decode(str(path), w, h)
    assert len(frames) == len(gold)
    for i, (f, g) in enumerate(zip(frames, gold)):
        assert cropped(f) == (g.y, g.cb, g.cr), f"frame {i} (POC {f.poc}) differs"
