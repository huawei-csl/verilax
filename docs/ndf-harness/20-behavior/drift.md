# Drift — how far an early estimate lands from the routed result

[[CHR-GOAL-002]] applied to the figures a flow produces before the layout
exists. The ESL model predicts cycles before the RTL runs; synthesis states an
area and an fmax before anything is placed; an agent predicts what its change
will gain before it runs the flow. Each of those is an estimate of a figure the
routed layout, or the RTL, later measures, and a step taken on an estimate that
lands far from the measurement was taken on the wrong number. A published agent
benchmark found agents' own performance predictions off by a median of 81–99 %
without a simulator to check them against. Nothing in the flow joined an
estimate to the figure that later replaced it, so none was ever wrong by a
recorded amount ([[D-0041]]).

The error is a ratio, measured over early, and each limit is a band on that
ratio. The limits are wide on purpose: they are set from the spread measured on
every routed design when they were written, with margin, and a noise floor
([[HAR-NOISE-001]]) is measured on one design only, so a tighter band could not
yet be told apart from the tools' own motion.

## Every early estimate is held to the figure that replaced it {#HAR-DRIFT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-002 -->

Each pair this file states MUST be checked by one checker, `scripts/drift.py`,
which names the clause each check implements, and the stage that measures the
later figure MUST report the result with one of four verdicts per pair:

```text ndf:normative
within    the ratio is inside its limit
OUTSIDE   the ratio is outside its limit
unchecked a figure exists and the other end's does not, with the reason
n/a       neither end is written for this design, with the reason
```

A limit's band MUST include its ends. A pair OUTSIDE its limit MUST make the
stage PARTIAL (exit 2), not FAIL, and MUST name the clause and both figures in
the stage's output. `unchecked` MUST NOT read as `within`: no evidence is never
a pass. A pair whose early end no stage before the layout writes — power, for
every design today — MUST be `n/a` with that reason, and MUST be checked once a
stage writes it.

## Routed area within half and one and a half of synthesis {#HAR-DRIFT-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-DRIFT-001 -->

For a design that runs `synth` and `pnr`, the `drift` stage MUST check the
ratio of the routed design area to the synthesised cell area:

```text ndf:normative
ratio = pnr.txt design_area_um2 / synth area_um2
limit 0.5 <= ratio <= 1.5
```

The synthesised area MUST be `synth/area.txt`'s `area_um2` where `synth.sh`
mapped the design itself, and `synth_stat.txt`'s chip area where `synth` is
ORFS's own front end. The routed area MUST be read from the variant's own
`pnr.txt`. Measured when this limit was written, over the seven designs with a
routed record: 0.56 to 1.11 on six, and 1.88 on `aes`, whose `synth.sh` netlist
is 931.7 µm² where ORFS's own synthesis of the same RTL is 1 610.6 µm².

## Routed fmax within half and ten times synthesis {#HAR-DRIFT-003}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-DRIFT-001 -->

For a design that runs `synth` and `pnr`, the `drift` stage MUST check the
ratio of the routed fmax to the synthesised fmax:

```text ndf:normative
ratio = pnr.txt fmax_mhz / synth area.txt fmax_mhz
limit 0.5 <= ratio <= 10
```

`synth.sh` inserts no buffers and sets no fanout limit, so a broadcast net
lands its whole load on one hop and the synthesised fmax sits below the routed
one; the upper limit is ten times for that reason, and a ratio above it says
the synthesised timing is not an estimate of the layout at all. A design whose
`synth` is ORFS's own front end writes no pre-layout fmax, and its pair MUST be
`n/a` with that reason. Measured when this limit was written, over the six
designs with both figures: 1.45 to 7.4 on four, 14.5 on `jpegdec`, and 257 on one
whose unbuffered fanout put a 509 ns hop on its synthesised path.

## Each drained trace's ESL cycle count within a quarter and four times the RTL's {#HAR-DRIFT-004}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-DRIFT-001 -->

For a design with an ESL model, the `perf` stage MUST check, per trace, the
ratio of the model's cycle count to the RTL's last retire:

```text ndf:normative
ratio = esl cycles / RTL last-retire cycle
limit 0.25 <= ratio <= 4      on every drained trace
```

The band MUST hold on each trace, not on a mean of them. A trace the RTL did
not drain — capped at its budget, or still retiring when the budget ran out —
MUST be listed with its state and MUST NOT be scored, since its last retire is
a lower bound and not the cycle it finished on. Measured when this limit was
written: 0.12 to 4.14 over 14 drained traces of one design, two of them
outside.

## A prediction is recorded before the run and scored after it {#HAR-DRIFT-005}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-DRIFT-001 -->

A figure an agent or a person predicts for a change before running the flow
SHOULD be written into the design's iteration log (`designs/<name>/ITERATIONS.md`)
or the experiment's README, in the section for that step, before the run, as
one line:

```text ndf:normative
predicted (YYYY-MM-DD): <figure> <value>[, <figure> <value>]...
scored (<run or record>): <figure> <predicted> vs <measured> (<+-error> %)[, ...]
figures   area_um2  fmax_mhz  setup_slack_ns  power_mw
error     predicted / measured - 1, in percent; setup_slack_ns as predicted - measured, in ps
```

The figures are those the routed records state (`pnr.txt`, `power.txt`). The
`scored` line MUST be written by `scripts/predictions.py score` from the build
the run wrote, MUST name that run, and MUST follow its `predicted` line. A prediction MUST NOT
be edited after its run: a wrong one is the measurement. A `predicted` line
with no `scored` line in a section that names a run (`status_<design>_…`) is a
warning, not an error: the run exists and nobody read the prediction against
it. A malformed `predicted` or `scored` line is an error.
