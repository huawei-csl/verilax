# `designs/fir/experiments/`

Runs this design is **not for**.

`designs/fir/pnr/constraint.sdc` says 250 ps, `design.yaml` says SLVT, and <!-- not measured -->
[`CON-TIME-001`](../ndf/40-constraints/constraints.md),
[`D-0015`](../ndf/decisions/D-0015.md) and
[`D-0009`](../ndf/decisions/D-0009.md) are why. The flow measures the design at
those numbers and reports one figure for each, which is what a flow is for: the
headline number has to be the design's own, and
[`scripts/flow_report.py`](../../../scripts/flow_report.py) reads `pnr.txt` and
only `pnr.txt` so that an exploration can never become it.

An experiment is the other question — what the design would do at numbers it was
not built for, and what the curve through them looks like. Each one lives in its
own directory here with the question it asks, the script that answers it, and
the answer it recorded:

| Experiment | The question | Last answered |
| --- | --- | --- |
| [`clock-sweep/`](clock-sweep/README.md) | What does frequency cost this block in area and in energy per sample, and does 500 ps sit anywhere near the energy-delay minimum? (asked at 500 ps) | 2026-10-14, at `91c7d82` |
| [`arith-routes/`](arith-routes/README.md) | Which structural change moves the block past its ~551 ps wall, how far, and at what area — without touching FIR-LAT-001? (the wall is the clock sweep's at `f21a93b`) | 2026-09-28, on the design tree of `29464ab` |
| [`pipeline-routes/`](pipeline-routes/README.md) | With FIR-LAT-001 released up to twenty cycles, which pipelining route closes 250 ps, with what margin, at the fewest cycles and least area — and what binds on each? | 2026-10-13, at `e5ac37e` |
| [`spire/`](spire/README.md) | Written in Spire HDL — a second Python front end with ABC inside the generator — and proven the same FIR, does it beat the pyCircuit block in area, slack and power through the same flow? | 2026-11-12, at `06685a8` — no: as the same carry-save circuit it is the same layout within 1 %; its optimisation passes help only a textbook cell that cannot reach 250 ps (best 379 ps) |

```sh
scripts/experiment.py list --design fir        # this table, and when each last ran
scripts/experiment.py show fir/clock-sweep     # its question and its last run
scripts/experiment.py run fir/clock-sweep      # run it
```

## What belongs here, and what does not

**Here:** a question about this design that a run can answer, whose script
somebody else could re-run. A period sweep, a threshold-flavour comparison, a
utilisation scan, a rewrite measured against the version it replaces.

**Not here:** anything the design is *judged* by. A number this tree states as
true belongs in a clause with [`D-*`](../ndf/decisions/) behind it, and a check
that has to pass belongs in a stage. The distinction is load-bearing in one
direction: an experiment may inform a clause — `clock-sweep` is evidence for
[`Q-010`](../ndf/open/Q-010.md), which owns what the 3 % margin does not cover —
but it never *is* one, and nothing in the flow reads anything under this
directory.

## Where a run puts things

The tree keeps the question and the answer; `designs/fir/build/experiments/<slug>/`
keeps the evidence — logs, TSVs, figures — and is gitignored like the rest of
the build root. So **a rerun overwrites its own evidence**, and the number worth
keeping is the one written back into the experiment's `README.md`, with the date
and the commit it was measured at. An experiment whose README says only what it
would do has not been run yet.
