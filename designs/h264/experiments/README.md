# `designs/h264/experiments/`

Runs this design is **not for**.

The flow measures `h264_top` at the numbers its tree states (CON-TIME-001's
period, `design.yaml`'s RVT) and reports one figure for each;
`scripts/flow_report.py` reads `pnr.txt` and only `pnr.txt`, so an
exploration can never become the headline number. An experiment asks another
question, here: how does the design compare with the decoder the tree names
as its baseline (D-0002)?

| Experiment | The question | Last answered |
| --- | --- | --- |
| [`mit-baseline/`](mit-baseline/README.md) | MIT's Bluespec decoder (with `hw/baseline`'s fixes) as a block with its line buffers on FakeRAM macros and its frames outside, routed through this design's `config.mk` settings and SDC beside `h264_top`: area, cells, slack, cycles and energy per frame | not yet |

```sh
scripts/experiment.py list --design h264
scripts/experiment.py show h264/mit-baseline
scripts/experiment.py run h264/mit-baseline
```

The tree keeps the question and the answer; `designs/h264/build/experiments/<slug>/`
keeps the evidence and is gitignored, so a rerun overwrites it. The number worth
keeping is the one written back into the experiment's `README.md` with the date
and the commit it was measured at. Nothing the flow reads lives here.
