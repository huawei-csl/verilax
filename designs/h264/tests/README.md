# h264 — verification harness

| File | What it is | harness.yaml role |
| --- | --- | --- |
| [`h264_oracle.py`](h264_oracle.py) | the oracle driver [VER-MODEL-001](../ndf/50-verification/model.md) names: runs a conforming H.264 decoder (`ffmpeg`, if one is installed) on a stream and returns its frames as 4:2:0 planes | `oracle` |
| [`test_h264_oracle.py`](test_h264_oracle.py) | the driver's frame arithmetic and its refusal when no decoder exists; the vendored sources against their pinned digest; the licence notice on every vendored file | — |
| [`conftest.py`](conftest.py) | puts this directory on `sys.path` | — |

**The oracle has never decoded a stream here.** No conforming decoder is
installed on the machines this repository has run on, and the driver raises
rather than return nothing. That, the missing Bluespec compiler and the absence
of any stream this repository may redistribute are one open question,
[Q-001](../ndf/open/Q-001.md).
