# h264 — verification harness

| File | What it is | harness.yaml role |
| --- | --- | --- |
| [`h264_model.py`](h264_model.py) | the golden model [VER-MODEL-002](../ndf/50-verification/model.md) binds: a transcription of the behaviour clauses, `golden(stream)` → announcements and refusals | `oracle` |
| [`h264_ndf.py`](h264_ndf.py) | the one reader of the tree's tables: code tables, thresholds, QPC, zig-zag, block positions, dequantisation factors, out of the clauses' normative blocks | — |
| [`h264_stream.py`](h264_stream.py) | writing byte streams: a bit writer, NAL framing with emulation prevention, parameter sets, a slice header, I_PCM — the start of [VER-STREAM-001](../ndf/50-verification/acceptance.md)'s generator | — |
| [`test_model.py`](test_model.py) | the model on streams whose frames are known by construction, on one refusal per class it can be made to show, on the descriptors and transforms, and — when the archive is fetched — on three of its sample streams, whose output is pinned | — |
| [`test_xdec.py`](test_xdec.py) | [VER-XDEC-001](../ndf/50-verification/acceptance.md): every frame of the archive's sample streams, model against `ffmpeg`, sample for sample (three short streams by default, all twelve with `H264_XDEC_ALL=1`) | — |
| [`nal_sim.py`](nal_sim.py), [`test_nal_spire.py`](test_nal_spire.py) | the Spire NAL stage ([`../hw-spire/nal.py`](../hw-spire/nal.py)) simulated under Spire's interpreter with stalled handshakes, every token against the model's framing | — |
| [`codes_check.py`](codes_check.py), [`bitreader_sim.py`](bitreader_sim.py), [`test_parse_spire.py`](test_parse_spire.py) | the parser's Spire blocks: three code decoders proven equal to their clauses' tables and two held to the model (VER-CODES-001), the bit reader held to the model's RBSP, the front's hierarchy proven equal to its flat emission (VER-HIER-001) | — |
| [`h264_oracle.py`](h264_oracle.py) | the driver for [VER-XDEC-001](../ndf/50-verification/acceptance.md)'s independent decoder: runs a conforming H.264 decoder (`ffmpeg`, if one is installed) on a stream and returns its frames as 4:2:0 planes | — |
| [`h264_bsv.py`](h264_bsv.py) | the vendored Bluespec decoder's tables, computed from its source: a small interpreter for the functions that hold its CAVLC codes, and readers for its flat tables | — |
| [`test_tables.py`](test_tables.py) | [VER-TAB-001](../ndf/50-verification/acceptance.md): every code and table entry of the tree's normative blocks against the vendored design's | — |
| [`test_h264_oracle.py`](test_h264_oracle.py) | the driver's frame arithmetic and its refusal when no decoder exists; [VER-PIN-001](../ndf/50-verification/acceptance.md): the vendored sources against their pinned digest, and the licence notice on every vendored file | — |
| [`conftest.py`](conftest.py) | puts this directory on `sys.path` | — |

**What the model has decoded.** Every sample stream of the vendored archive,
fetched under the build root by `hw/fetch-upstream.sh` and never committed —
twelve streams from QCIF to 1080p, 300 P pictures among them — and every frame
equals `ffmpeg`'s ([`test_xdec.py`](test_xdec.py)). The streams reach what
their encoders used, which is not every clause: that is VER-STREAM-001's corpus
to do ([Q-003](../ndf/open/Q-003.md)).

**Not written yet:** the stream generator of
[VER-STREAM-001](../ndf/50-verification/acceptance.md) beyond I_PCM and skip
pictures, and its coverage count.

**No decoder has run here.** No conforming decoder is installed on the hosts
this repository has run on, and the driver raises rather than return nothing
([Q-003](../ndf/open/Q-003.md)).
