# `designs/aes/experiments/`

Runs this design is **not for**.

`designs/aes/pnr/constraint.sdc` says 660 ps and `design.yaml` says RVT, and <!-- not measured -->
[`D-0005`](../ndf/decisions/D-0005.md) is why. The flow measures the design at
those numbers and reports one figure for each; `scripts/flow_report.py` reads
`pnr.txt` and only `pnr.txt`, so an exploration can never become the headline
number. An experiment asks the other question, here: how does the design compare
with a reference that was not written from its tree?

| Experiment | The question | Last answered |
| --- | --- | --- |
| [`orfs-baseline/`](orfs-baseline/README.md) | ORFS's own asap7 `aes` (`aes_cipher_top`, the same function, one round per clock) routed through this design's `config.mk` and SDC: how does it compare with `aes128_top` in area, cells, slack and power at the same clock? | 2026-12-10, at `b9b9ad40` — the same size within 4 % at 660 ps; ORFS's core closes at 580 ps against 660, takes 12 cycles a block against 11 and 13 % more energy per block; its own 380 ps is a fast-corner period |

```sh
scripts/experiment.py list --design aes
scripts/experiment.py show aes/orfs-baseline
scripts/experiment.py run aes/orfs-baseline
```

The tree keeps the question and the answer; `designs/aes/build/experiments/<slug>/`
keeps the evidence and is gitignored, so a rerun overwrites it. The number worth
keeping is the one written back into the experiment's `README.md` with the date
and the commit it was measured at. Nothing the flow reads lives here.
