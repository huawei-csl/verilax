# Constraints and Design-Space Options

What this design's one measurement established, what may be said with it, what
may not be said at all, and the parameters a different elaboration would move.

Every `CON-*` clause here is a constraint on **claims**, not on silicon. That is
unusual for this area and it follows from [[CHR-NG-001]]: there is no physical
implementation of this design anywhere in this project, so there is no period to
close, no area to fit and no power budget to hold. What there is instead is one
measured throughput figure and a great many ways to misreport it.

## Per-clock throughput {#CON-IPC-001}
<!-- ndf: kind=constraint level=should layer=L1 status=draft since=0.1 refines=CHR-GOAL-001
     depends-on=CON-WINDOW-001,CON-SAME-001
     origin=soc-workspace:models/xiangshan/RESULTS.md#L30
     origin-status=verbatim -->

The design's measured per-clock throughput is:

```text ndf:normative
workload            CoreMark 1.0, timed region, 1 iteration, rv64gc -O2
configuration       MinimalConfig, pin a355c552
cycles per iteration    239295
instructions per iteration  333603
instructions per cycle  1.389
CoreMark per MHz        4.18
```

These rows are one iteration of the CoreMark workload in simulation, a
per-clock measurement and **not a CoreMark score**: EEMBC's run rules
(`../../fw/coremark/coremark/README.md`, *Run Rules*) give that name only to a
run of at least 10 seconds reported in their format. *CoreMark per MHz* above is
iterations per million cycles of that one iteration, and SHOULD NOT be quoted as
a score.

A figure quoted for this design SHOULD be one of these five rows, and SHOULD
carry the configuration string with it ([[CFG-SEL-001]]). A regression below the
measured throughput at the same configuration and the same workload SHOULD be
recorded as a decision rather than absorbed, because this number is the only
evidence this tree has that its clauses describe a working machine
([[CHR-EVID-001]]).

Two qualifications travel with the number and are not optional. It was measured
**with instrumentation inside the timed window**, which cost 952 cycles — 0.40 %
of the run — so an IPC computed from this run's instruction count and an
uninstrumented run's cycle count would read 1.394 and be wrong in the direction
that flatters the design. And it is a figure for a small core behind a 4 MiB
last-level cache ([[MEM-LLC-001]], [[BE-ROB-001]]), which is what
[[CON-SAME-001]] and [[Q-005]] are about.

## The measurement window {#CON-WINDOW-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CON-IPC-001
     origin=soc-workspace:models/xiangshan/RESULTS.md#L296
     origin-status=paraphrase -->

A cycle or instruction count attributed to this design MUST state the window it
covers, and MUST NOT mix two windows in one ratio:

```text ndf:normative
program window     the program's own counter reads, around the timed region
whole-run window   the simulator's trap counters, from reset to the trap
difference         the whole-run window includes boot
```

The two are both available and they are not interchangeable: the simulator's
trap counters are whole-run, so comparing them against another core's
program-window counters inflates this design's cycles by its entire boot.

The measurement of record uses the **program window** — the design implements the
cycle and retired-instruction counters, and the console exists to print them
([[SOC-UART-001]]) — so the window is identical to the other cores' *by
construction*, with no warm-up parameter to record and no subtraction to get
wrong. That is the property this clause protects; both windows appear in the
campaign's logs so the two can never be silently swapped.

## The identical-stream precondition {#CON-SAME-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CON-IPC-001
     origin=soc-workspace:models/xiangshan/RESULTS.md#L317
     origin-status=paraphrase -->

A per-clock comparison between this design and another core MUST NOT be made
unless the two ran the same instructions, and the sameness MUST be demonstrated
rather than assumed:

```text ndf:normative
witness         retired instruction count agrees across the compared cores
stronger check  the benchmark objects compare byte-identical
established     all five CoreMark translation units, 2819 instructions
```

The retired-instruction count is the runtime witness; the static comparison is
stronger and was the one actually made. Where a comparison's witness disagrees,
the ratio MUST be suppressed and both counts named — a tool does this in the
repository that owns the measurement, and this clause is why.

A methodological trap is recorded with it, because the first attempt at the
static check reported success while comparing **empty files**: the benchmark is
built with per-function sections, so extracting `.text` yields nothing and two
empty extractions compare equal. A re-run of this check MUST confirm the compared
instruction count is non-zero, not merely that the comparison returned success.

## No operating point {#CON-NOSIGNOFF-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-NG-001
     origin=soc-workspace:models/xiangshan/RESULTS.md#L96
     origin-status=paraphrase -->

No clause, report, figure or comparison MUST state a runtime in seconds, an
energy per run, an area, a power or a frequency for this design.

These are not unmeasured; they are **undefined**. Each is derived from a
signoff — runtime from a period, energy from a power at that period, area from a
layout — and no synthesis, floorplan or layout of this design exists anywhere in
this project ([[CHR-EVID-001]], [[Q-004]]). A number that does not exist must not
be typeable, and the correct output for one of these quantities is a named
absence, not a default.

Cycles are measured ([[CON-IPC-001]]) and seconds are not, so the two must not be
bridged by an assumed clock. A "this design is N times faster" claim in seconds
is unavailable at any effort short of a physical implementation of it.

The build constraints of [[CON-BUILD-001]] are an input to the flow and not
a frequency of this design in this clause's sense.

## The cost of reproducing the measurement {#CON-HOST-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-EVID-001
     origin=soc-workspace:tools/lease-jobs.tsv#L1,soc-workspace:models/xiangshan/RESULTS.md#L119
     origin-status=verbatim -->

Work that reproduces any number in this tree MUST be run against the measured
host budgets, and MUST NOT be started bare on a shared machine:

```text ndf:normative
elaborate       29.633 GiB peak, 5.5 min       declare 36 GiB
build simulator 44.916 GiB peak                declare 48 GiB, and OPT_FAST=-O1 -j3
run simulator    0.034 GiB peak                declare  2 GiB; cost is wall clock
throughput      about 950 guest cycles/s
```

Two of these numbers exist because the estimates were wrong in opposite
directions, and both errors are instructive. Elaboration was estimated at 44 GiB
and 90 minutes from the generator's own JVM heap setting — which is written for
the *default* configuration, the large core ([[CFG-SEL-001]]) — and cost a third
of that. The simulator build was estimated at 24 GiB and cost 45: verilating a
superscalar out-of-order core is not the expensive part, **compiling** the result
is, and the cost is per concurrent compiler process, which is why the job
constraint above names a parallelism and not only a budget.

The simulator run's estimate was a 350-fold over-declaration. What a run actually
costs is time: at ~950 guest cycles per second, the 239,295-cycle measurement of
[[CON-IPC-001]] is minutes of wall clock, and a workload a hundred times longer
is not a bigger machine but a different week.

## Power-grid IR drop {#CON-IR-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001
     depends-on=D-0014 -->

The budget is this tree's ([[D-0014]]):

```text ndf:normative
static IR drop    5 % of VDD   worst drop on any supply net, at the corner pnr analyses
dynamic IR drop  10 % of VDD   worst drop under switching activity
```

Every hardened block's power grid, and the assembled top's, MUST keep its worst
static IR drop, on VDD and as a rise on VSS, below the static row, and its worst
dynamic drop below the dynamic row. Both are fractions of the corner's supply.
`design.yaml`'s `ir-limit:` names this clause and the `ir-em` stage reads the
static row out of it for each block; the dynamic row is not measured yet.

## The configuration point {#PRM-CONFIG-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-003
     unit=named-configuration default=MinimalConfig explore=MinimalConfig,DefaultConfig
     couples-with=PRM-ROB-001,PRM-PRF-001,PRM-L1D-001,PRM-L2-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L77,xiangshan:Makefile#L50
     origin-status=verbatim -->

The single parameter every other option in this tree is subordinate to. It is not
a scalar: selecting it moves the reorder buffer, the register files, every queue,
every cache and the branch predictor's tables at once ([[CFG-DIVERGE-001]]).

That is why it is stated as **one** option rather than as forty independent ones.
The individual `PRM-*` clauses below exist to record which quantity each named
configuration fixes and what the ratio between them is — not to suggest that a
reader may set one of them alone. A configuration that moved `RobSize` and
nothing else is a point neither upstream nor this project has ever elaborated,
and this tree has nothing to say about it.

The generator's default is the other value ([[CFG-SEL-001]]), which makes this
the one option in this repository whose *unstated* value is the wrong one.

## Reorder buffer depth {#PRM-ROB-001}
<!-- ndf: kind=option level=may layer=L1 status=draft since=0.1 refines=PRM-CONFIG-001
     unit=entries default=48 explore=48,352
     couples-with=PRM-CONFIG-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L103,xiangshan:src/main/scala/xiangshan/Parameters.scala#L114
     origin-status=verbatim -->

The retirement window, and the parameter that most changes what this design is
([[BE-ROB-001]]). 48 at the configuration of record, 352 at the default — a
factor of 7.3.

The explore set has exactly two members on purpose. Any value is legal to the
generator; only these two have ever been elaborated in this project, and a
throughput claim at a third would have no evidence behind it ([[CHR-EVID-001]]).

## Decode and rename width {#PRM-DECODE-001}
<!-- ndf: kind=option level=may layer=L1 status=draft since=0.1 refines=PRM-CONFIG-001
     unit=instructions-per-cycle default=8 explore=8
     couples-with=PRM-ROB-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L84,xiangshan:src/main/scala/xiangshan/Parameters.scala#L81
     origin-status=verbatim -->

Eight at both elaborated points, which is what makes the pair comparable at all:
the two configurations are the same pipeline shape at different sizes, not two
different machines ([[FE-DEC-001]], [[BE-RENAME-001]]).

Decode, rename and commit width are three parameters that happen to be equal at
both points. A clause that assumed they must be equal would be assuming a
constraint the generator does not carry.

## Integer physical register file {#PRM-PRF-001}
<!-- ndf: kind=option level=may layer=L1 status=draft since=0.1 refines=PRM-CONFIG-001
     unit=entries default=64 explore=64,224
     couples-with=PRM-ROB-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L168,xiangshan:src/main/scala/xiangshan/Parameters.scala#L122
     origin-status=verbatim -->

64 at the configuration of record against 224 at the default ([[BE-PRF-001]]).
Named as the representative of the five files rather than as the only one that
moves — and deliberately not as "the register files scale together", because the
vector file moves the other way ([[BE-PRF-001]]).

## L1 data cache capacity {#PRM-L1D-001}
<!-- ndf: kind=option level=may layer=L1 status=draft since=0.1 refines=PRM-CONFIG-001
     unit=KiB default=32 explore=32,64
     couples-with=PRM-L2-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L80,xiangshan:src/main/scala/top/Configs.scala#L544
     origin-status=verbatim -->

32 KiB at the configuration of record against **64 KiB** at `DefaultConfig`,
which sets it with the same helper and a different argument
(`WithNKBL1D(64, ways = 4, numMemChannels = 2)`). A factor of two — much the
smallest ratio in this configuration, and worth noticing beside the reorder
buffer's 7.3 ([[PRM-ROB-001]]): the core shrinks far harder than its L1 data
cache does ([[MEM-DC-001]]).

The capacity was settled first; the geometry that reaches it — 128 sets of 4
ways — was settled by elaborating ([[MEM-DC-002]], [[Q-001]] closed), and is
not a range here.

## L2 cache capacity {#PRM-L2-001}
<!-- ndf: kind=option level=may layer=L1 status=draft since=0.1 refines=PRM-CONFIG-001
     unit=KiB default=128 explore=128,2048
     couples-with=PRM-L1D-001,PRM-LLC-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L79,xiangshan:src/main/scala/top/Configs.scala#L543
     origin-status=verbatim -->

128 KiB, inclusive, one bank ([[MEM-L2-001]]) against **2 MiB**, inclusive, four
banks at `DefaultConfig` — a factor of sixteen, and a different bank count, so a
clause reasoning about L2 bandwidth at one point says nothing about the other.
Inside the tile, and therefore the last cache level inside this tree's boundary
([[CHR-SCOPE-001]]).

## Last-level cache capacity {#PRM-LLC-001}
<!-- ndf: kind=option level=may layer=L1 status=draft since=0.1 refines=PRM-CONFIG-001
     unit=MiB default=4 explore=4,32
     couples-with=PRM-L2-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L78,xiangshan:src/main/scala/top/Configs.scala#L542
     origin-status=verbatim -->

4 MiB, 8 ways, 4 banks, outside the tile ([[MEM-LLC-001]]), against **32 MiB**,
16 ways, 4 banks at `DefaultConfig`.

So the last-level cache is cut eightfold like everything else — but it is cut
from something enormous, and 4 MiB is still very large *relative to the core in
front of it* and to the cores this design gets compared with. That relation, not
any claim that the cache was left alone, is what a per-clock comparison has to
account for ([[CON-SAME-001]], [[Q-005]]).

## Core count {#PRM-CORES-001}
<!-- ndf: kind=option level=may layer=L1 status=draft since=0.1 refines=PRM-CONFIG-001
     unit=cores default=1 explore=1
     origin=xiangshan:Makefile#L51,xiangshan:src/main/scala/top/Configs.scala#L77
     origin-status=verbatim -->

One, at every point this project has elaborated ([[ARCH-HART-001]]). The
generator parametrizes it and this tree does not project a multi-core
elaboration: a second tile brings coherence behavior no clause here states, and
every number in [[CON-IPC-001]] was measured at one ([[CHR-NG-001]]).

## Build constraints {#CON-BUILD-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-NOSIGNOFF-001 -->

Every implementation of this design MUST be synthesised, placed and routed against these constraints, and MUST report its timing against them ([[D-0015]]):

```text ndf:normative
clock period         500 ps    on io_clock   the target D-0012 chose, not a measurement
input delay          100 ps    20 % of the period, on every non-clock input
output delay         100 ps    20 % of the period, on every output
other clock          jtag_tck on io_systemjtag_jtag_TCK    10000 ps   the debug module's TCK
other clock          rtc_clock on io_rtc_clock             100000 ps  CLINT's time base
asynchronous groups  every clock its own group: each enters its own synchroniser domain
false path           from io_reset, io_systemjtag_reset   -- synchronised inside, not timed
max transition       320 ps    a design rule on every net, not a path requirement
```

500 ps is the user's target of 2026-10-16 ([[D-0012]]). The JTAG and RTC periods only have to be plausible: no path between them and `io_clock` is timed. The resets are synchronised inside the design. They are what the flow aims at, an input to it. They are not a frequency of this design in [[CON-NOSIGNOFF-001]]'s sense: a slack measured against them is a measurement of one layout, and that clause still governs what may be said with it. `scripts/ndf2constraints.py` writes an SDC from these rows, and
its `--gate` holds `pnr/constraint.sdc` to them constraint for constraint.
