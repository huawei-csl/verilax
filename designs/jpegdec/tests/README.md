# jpegdec — verification harness

The oracle [VER-MODEL-001](../ndf/50-verification/model.md) names, and the tests
that hold it to its clauses. There is no implementation to run it against yet.

| File | What it is | harness.yaml role |
| --- | --- | --- |
| [`jpegdec_model.py`](jpegdec_model.py) | the golden model: a baseline JPEG decoder in integers — marker segments, Huffman decoding, DC prediction, dequantisation, DEC-IDCT-001's inverse DCT, component planes out; refuses streams outside DEC-SCOPE-001, oversized Huffman tables and coefficients outside DEC-RANGE-001 included; stdlib only | `oracle` |
| [`jpeg_streams.py`](jpeg_streams.py) | builds a baseline stream from chosen quantised coefficients, with flat Huffman tables of its own; shares no code with the model | — |
| [`test_jpegdec_model.py`](test_jpegdec_model.py) | VER-IDCT-001 (the integer transform against the real-valued one), VER-STREAM-001 (60 built streams across formats, sizes and restart intervals decode to exactly the coefficients coded; tables one symbol past their alphabet and coefficients one past DEC-RANGE-001 are refused, the bound itself accepted) and VER-XDEC-001 (36 encoded pictures, every comparable sample equal to Pillow's decoder; skipped where Pillow is not installed), plus refusal and independence | the self-check every later test rests on |
| [`conftest.py`](conftest.py) | puts this directory on `sys.path` | — |

Pillow is not a dependency of this repository and the model does not import
it: it is the second decoder VER-XDEC-001 asks for, built on libjpeg-turbo,
whose default inverse DCT is the one DEC-IDCT-001 states (D-0004). A wider
comparison run once by hand — 240 streams, 3.4 million samples — found no
difference. Streams built with coefficients beyond what 8-bit pictures give do
differ, because that library's vectorised transform is 16 bits wide
(Q-001, item 7).
