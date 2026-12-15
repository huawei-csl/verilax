"""The independent decoder of designs/h264: a conforming H.264 decoder, driven.

H.264 specifies its decoding process in exact integer arithmetic, so every
conforming decoder produces the same frames from a conforming stream. (`ffmpeg`
6.1.1 falls short at two edges: it adds the 4x4 inverse transform's rounding
term in 16 bits, so an output of 32736 .. 32767, inside the standard's range,
comes out wrong; and it gives a non-reference picture straight after marking
operation 5 the POC from before the reset, so it outputs it late. The generated
corpus has neither: h264_gen.) The
oracle is the golden model written from the tree (VER-MODEL-002); this file is
the driver for VER-XDEC-001's second opinion on it: any conforming decoder,
independent of the tree and of the vendored design, returning its frames in a
fixed shape.

The decoder driven is the `ffmpeg` program, found on PATH or named by
H264_ORACLE_FFMPEG. It is not a dependency this repository installs, and
`decode` raises OracleUnavailable without it — a caller reports that as a gap,
never as a pass (Q-003).

Stdlib only; imports nothing from designs/h264/hw.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass


class OracleUnavailable(RuntimeError):
    """No conforming decoder is installed to act as the oracle."""


@dataclass
class Frame:
    width: int
    height: int
    y: bytes          # width * height samples, raster order
    cb: bytes         # (width / 2) * (height / 2)
    cr: bytes


def frame_bytes(width: int, height: int) -> int:
    """Bytes of one 4:2:0 frame, the only chroma format of the baseline profile."""
    if width <= 0 or height <= 0 or width % 2 or height % 2:
        raise ValueError("a 4:2:0 frame has even, positive dimensions")
    return width * height * 3 // 2


def split_frames(raw: bytes, width: int, height: int) -> list[Frame]:
    """Planar 4:2:0 bytes, frame after frame -> Frames. Refuses a partial frame."""
    n = frame_bytes(width, height)
    if len(raw) % n:
        raise ValueError(f"{len(raw)} bytes is not a whole number of {width}x{height} frames")
    ysz, csz = width * height, width * height // 4
    out = []
    for o in range(0, len(raw), n):
        out.append(Frame(width, height, raw[o:o + ysz], raw[o + ysz:o + ysz + csz],
                         raw[o + ysz + csz:o + n]))
    return out


def decoder_path() -> str:
    path = os.environ.get("H264_ORACLE_FFMPEG") or shutil.which("ffmpeg")
    if not path:
        raise OracleUnavailable(
            "no ffmpeg on PATH and H264_ORACLE_FFMPEG is unset — the oracle is a "
            "conforming decoder this repository does not install")
    return path


def decode(stream_path: str, width: int, height: int) -> list[Frame]:
    """golden(stream) -> frames, in output order, cropped as the stream says."""
    # -flags unaligned: crop exactly where the stream says; without it a left
    # crop is rounded to the decoder's own pointer alignment and the frame changes size.
    cmd = [decoder_path(), "-nostdin", "-v", "error", "-flags", "unaligned", "-f", "h264",
           "-i", stream_path,
           "-f", "rawvideo", "-pix_fmt", "yuv420p", "-vsync", "passthrough", "-"]
    done = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if done.returncode != 0:
        raise RuntimeError(f"the oracle decoder refused {stream_path}: "
                           f"{done.stderr.decode(errors='replace').strip()}")
    return split_frames(done.stdout, width, height)
