# h264 — verification harness

| File | What it is | harness.yaml role |
| --- | --- | --- |
| [`h264_oracle.py`](h264_oracle.py) | the driver for [VER-XDEC-001](../ndf/50-verification/acceptance.md)'s independent decoder: runs a conforming H.264 decoder (`ffmpeg`, if one is installed) on a stream and returns its frames as 4:2:0 planes | — |
| [`h264_bsv.py`](h264_bsv.py) | the vendored Bluespec decoder's tables, computed from its source: a small interpreter for the functions that hold its CAVLC codes, and readers for its flat tables | — |
| [`test_tables.py`](test_tables.py) | [VER-TAB-001](../ndf/50-verification/acceptance.md): every code and table entry of the tree's normative blocks against the vendored design's | — |
| [`test_h264_oracle.py`](test_h264_oracle.py) | the driver's frame arithmetic and its refusal when no decoder exists; [VER-PIN-001](../ndf/50-verification/acceptance.md): the vendored sources against their pinned digest, and the licence notice on every vendored file | — |
| [`conftest.py`](conftest.py) | puts this directory on `sys.path` | — |

**Not written yet:** the golden model `h264_model.py`, the oracle
[VER-MODEL-002](../ndf/50-verification/model.md) binds, and the stream
generator of [VER-STREAM-001](../ndf/50-verification/acceptance.md). Until the
first exists, every role the harness binds through it is a gap.

**No decoder has run here.** No conforming decoder is installed on the hosts
this repository has run on, and the driver raises rather than return nothing
([Q-003](../ndf/open/Q-003.md)).
