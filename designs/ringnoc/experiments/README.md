# `designs/ringnoc/experiments/`

Runs this design is **not for**: the flow measures the design at the numbers it
is for and stops there, and an experiment keeps a question and its answer beside
it. Here, the one run that is too long for the suite.

| Experiment | The question | Last answered |
| --- | --- | --- |
| [`ver-out-001/`](ver-out-001/README.md) | VER-OUT-001's full campaign on the RTL: 8 runs of 10⁷ cycles at `Kout = 5` with `Tdrain` 0 and 16, and the control at 12 outstanding | not yet recorded |

```sh
scripts/experiment.py list --design ringnoc
scripts/experiment.py run ringnoc/ver-out-001
```

The tree keeps the question and the answer; `designs/ringnoc/build/experiments/<slug>/`
keeps the evidence and is gitignored.
