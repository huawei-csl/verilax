# jpegdec — verification harness

The oracle [VER-MODEL-001](../ndf/50-verification/model.md) names, and the tests
that hold it to its clauses. There is no implementation to run it against yet.

| File | What it is | harness.yaml role |
| --- | --- | --- |
| [`jpegdec_model.py`](jpegdec_model.py) | the golden model: a baseline JPEG decoder in integers — marker segments, Huffman decoding, DC prediction, dequantisation, DEC-IDCT-001's inverse DCT, component planes out; refuses streams outside DEC-SCOPE-001; stdlib only | `oracle` |
| [`jpeg_streams.py`](jpeg_streams.py) | builds a baseline stream from chosen quantised coefficients, with flat Huffman tables of its own; shares no code with the model | — |
| [`test_jpegdec_model.py`](test_jpegdec_model.py) | VER-IDCT-001 (the integer transform against the real-valued one) and VER-STREAM-001 (60 built streams across formats, sizes and restart intervals decode to exactly the coefficients coded), plus refusal and independence | the self-check every later test rests on |
| [`conftest.py`](conftest.py) | puts this directory on `sys.path` | — |

The model was also compared once by hand with a common software decoder on five
images it encoded (4:4:4, 4:2:0 and greyscale, two qualities): every sample
within one level, 2 to 6 % of samples differing. That is not a test here: the
library is not a dependency of this repository, and the difference is the
expected one between two inverse DCTs (D-0002), not an equality to assert.
