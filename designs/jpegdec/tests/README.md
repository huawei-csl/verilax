# jpegdec — verification harness

The oracle [VER-MODEL-001](../ndf/50-verification/model.md) names, the tests that
hold it to its clauses, and the tests that hold the implementation's Verilog to
it through its ports.

| File | What it is | harness.yaml role |
| --- | --- | --- |
| [`jpegdec_model.py`](jpegdec_model.py) | the golden model: a baseline JPEG decoder in integers — marker segments, Huffman decoding, DC prediction, dequantisation, DEC-IDCT-001's inverse DCT, component planes out; refuses streams outside DEC-SCOPE-001, oversized Huffman tables and coefficients outside DEC-RANGE-001 included; stdlib only | `oracle` |
| [`jpeg_streams.py`](jpeg_streams.py) | builds a baseline stream from chosen quantised coefficients, with flat Huffman tables of its own; shares no code with the model | — |
| [`jpegdec_cases.py`](jpegdec_cases.py) | the stream sets: VER-STREAM-001's built cases, three pictures through a forward DCT and a quantiser of its own, the 65535 x 1 and 1 x 65535 frames, DEC-RANGE-001's bounds, marker-level variations, and one refused stream per class of DEC-ERR-001 | — |
| [`jpegdec_sim.py`](jpegdec_sim.py), [`sim/jpegdec_sim.cpp`](sim/jpegdec_sim.cpp) | builds the Verilator model of the emitted Verilog (or, under `FIR6_VERILOG`/`FIR6_EXTRA_V`, a gate netlist) once into `<build>/sim/`, feeds it bytes with optional stalls, and compares its rows and frame outputs with the model; writes `stimulus.tsv`; `coverage_dumps()` for the `coverage` stage | `sim-harness` |
| [`power_driver.py`](power_driver.py) | the `power` stage's traced run of the routed netlist: three pictures, checked against the model before the activity is used | — |
| [`test_model.py`](test_model.py) | VER-IDCT-001 (the integer transform against the real-valued one), VER-STREAM-001 (60 built streams decode to exactly the coefficients coded; tables one symbol past their alphabet and coefficients one past DEC-RANGE-001 are refused, the bound itself accepted) and VER-XDEC-001 (36 encoded pictures, every comparable sample equal to Pillow's decoder; skipped where Pillow is not installed), plus refusal and independence | `model-selfcheck` |
| [`test_rtl_golden.py`](test_rtl_golden.py) | VER-GOLD-001: 104 streams back to back, then again with both handshakes stalled a third of the time; VER-RATE-001 against CON-RATE-001's bound, read from the clause | — |
| [`test_rtl_errors.py`](test_rtl_errors.py) | VER-ERR-001: 19 refused streams, each followed by one that must then decode; a truncated stream gives no pulse | — |
| [`test_rtl_ports.py`](test_rtl_ports.py) | VER-SIG-001: the emitted top module's ports against IO-SIG-001's table | — |
| [`jpegdec_params.py`](jpegdec_params.py), [`data/ndf_rtl_surface.yaml`](data/ndf_rtl_surface.yaml) | the hardware's numbers restated once beside their clauses, and the surface map that compares each with the value read out of its clause | `surface` |
| [`test_ndf_surface.py`](test_ndf_surface.py), [`test_params.py`](test_params.py) | the `params` stage: the map's 32 rows against the clauses, every clause bucketed and every constant owned; and each constant found in the hardware source and the SDC | — |
| [`conftest.py`](conftest.py), [`jpegdec_build.py`](jpegdec_build.py) | markers (`needs_sim` derived from the `sim` fixture, `needs_rtl`), the tally, the build root | — |

Pillow is not a dependency of this repository and the model does not import
it: it is the second decoder VER-XDEC-001 asks for, built on libjpeg-turbo,
whose default inverse DCT is the one DEC-IDCT-001 states (D-0004). A wider
comparison run once by hand — 240 streams, 3.4 million samples — found no
difference.
