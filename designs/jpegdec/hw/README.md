# `designs/jpegdec/hw/` — the implementation

pyCircuit 6 source for the decoder, written from [`../ndf/`](../ndf/README.md)
alone (D-0005), against `scripts/ndf2rtl.py`'s acceptance gate. Nothing in the
flow regenerates these files; `hdl/scripts/gen-rtl.sh --design jpegdec` compiles
them into `designs/jpegdec/build/jpegdec_top.v`.

| File | What it is | Clauses |
| --- | --- | --- |
| [`jpegdec_top.py`](jpegdec_top.py) | the root, `JpegdecTop`: the two parts and IO-SIG-001's ports, wiring only | ARCH-TOP-001, IO-SIG-001 |
| [`frontend.py`](frontend.py) | `Frontend`: marker segments one byte per cycle, the tables in flip-flops, Huffman decoding one bit per cycle against stored code limits, DC prediction, one dequantising multiplier (`Dequant`, a module of its own) with the range check, refusal and resynchronisation | ARCH-FE-001, DEC-SCOPE-001, DEC-HUFF/COEF/DC-001, DEC-RANGE-001, DEC-ERR-001, IO-IN-001, IO-STAT-001 |
| [`transform.py`](transform.py) | `Transform`: the coefficient buffer, the two-stage pass unit (`PassFirst`, `PassSecond`, one instance each, shared by both passes), the shifting transposition array, the output register | ARCH-XF-001, DEC-IDCT-001, DEC-ZZ-001, DEC-OUT-001, IO-OUT-001 |

What the language decides here rather than the tree:

* Every store is flip-flops (D-0010): `ac.table` and Module-scope state lower to
  DFF/DFFE leaves, and the physical RTL export admits no memory macro. The
  tables, the coefficient values and the transposition array are declared
  without an initializer, so they have no reset (ARCH-RESET-001); every
  validity bit beside them has one.
* Signed arithmetic is two's complement in unsigned `ac.bits[W]`, extended by
  `(x ^ 2^(n-1)) - 2^(n-1)`; the pass unit computes modulo 2^33 (ARCH-XF-001).
* Capture runs no Python, so DEC-ZZ-001's column selection in `transform.py` is
  written out position by position.
* The arithmetic — the pass unit's two stages and the dequantiser — sits in
  stateless modules of its own, so `lec` proves it apart from the control
  around it: ABC proves each in seconds, where the whole transform with its
  multipliers inside did not finish.
* Inside a Rule a read after an assignment sees the assigned value, so the
  front end compares against snapshots taken at the top of its Rule (`c`,
  `blk_pending`) wherever it also advances the counter.

The harness that drives the emitted Verilog, and the tests, are in
[`../tests/`](../tests/README.md).
