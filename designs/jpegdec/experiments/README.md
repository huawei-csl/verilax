# `designs/jpegdec/experiments/`

Runs this design is **not for**.

`designs/jpegdec/pnr/constraint.sdc` says 2500 ps and `design.yaml` says RVT, <!-- not measured -->
and CON-TIME-001 / D-0012 are why. The flow measures the design at those
numbers and reports one figure for each; `scripts/flow_report.py` reads
`pnr.txt` and only `pnr.txt`, so an exploration can never become the headline
number. An experiment asks another question, here: how does the design compare
with a decoder that was not written from its tree?

| Experiment | The question | Last answered |
| --- | --- | --- |
| [`core-jpeg/`](core-jpeg/README.md) | ultraembedded's `core_jpeg` (Verilog, AXI-Stream in, RGB out), routed through this design's `config.mk` and SDC beside `jpegdec_top` on the same libjpeg-coded pictures: area, cells, slack, cycles and energy per frame | 2026-12-11, at `37125410` — at 2500 ps the core is 3.4× the area and 3.0× the energy per frame (its reorder buffers and RGB stage, as flip-flops), 26 % fewer cycles per frame, +661 against +151 ps |

```sh
scripts/experiment.py list --design jpegdec
scripts/experiment.py show jpegdec/core-jpeg
scripts/experiment.py run jpegdec/core-jpeg
```

The tree keeps the question and the answer; `designs/jpegdec/build/experiments/<slug>/`
keeps the evidence and is gitignored, so a rerun overwrites it. The number worth
keeping is the one written back into the experiment's `README.md` with the date
and the commit it was measured at. Nothing the flow reads lives here.
