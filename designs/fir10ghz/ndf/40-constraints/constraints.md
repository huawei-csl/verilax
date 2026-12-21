# Constraints and Design-Space Parameters

Rate, timing and resource constraints, then the three `kind=option` parameters
that define the design space. The frequency and area figures here were ⟨TBD⟩
markers until [[Q-005]] closed on 2026-09-18: a technology is now named
([[CON-TECH-001]]), both accumulator options have been built against it, and
[[CON-TIME-001]] and [[CON-RES-001]] state measurements rather than placeholders.
Every number they state is a measurement at that technology and at no other; a
different library re-opens them.

## Sustained rate {#CON-RATE-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 -->

Throughput MUST be one sample per clock cycle sustained indefinitely: initiation
interval 1, no bubble, no periodic gap, no dependence on the data or on the
coefficient set ([[FIR-RATE-001]]). At the default 8-bit sample width this is one
byte per cycle in and one 32-bit result per cycle out.

Six multiply-accumulates are performed per accepted sample, one in each cell
([[MAC-REC-001]]), so the arithmetic rate is 6 multiplies and 6 adds per cycle
and every multiplier is occupied on every accepted sample. There is no
configuration of this block in which a multiplier idles while samples are
flowing — that is the utilisation claim of [[D-0001]], and it is a structural
property rather than a scheduling result.

## Critical path {#CON-TIME-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-RATE-001 depends-on=CON-TECH-001 -->

The clock period MUST cover the longest of these paths. Each starts at a
register output or at an input port and ends at a register input or at an output
port; a path that touches a port carries that port's external delay, stated
below:

```text ndf:normative
sample path             x_data port -> cell 5's sample register setup;
                        x[k+1] -> cell k's sample register setup (D-0031)

row path                x[k], c[k] (Booth-encoded) -> the digit's select of x or 2x
                                    and its inversion -> row register setup

product stage paths     row register -> one 3:2 layer -> product stage register
                                    setup, and the same from each product
                                    stage register to the next

accumulate paths        last product stage register, s[k+1] -> one 3:2 layer
                                    -> stage A register setup;
                        stage A register -> one 3:2 layer and the enable mux
                                    -> sum/carry register setup

enable path             v4 or e[k+1] -> each cell's four enable registers;
                        each -> the enables of its quarter of the pair

output adder path       s[0], k[0] -> six chunk-wide carry-propagate adders
                                    side by side (the low chunk, and the other
                                    five each without and with a carry in)
                                    -> output adder stage register setup;
                        each stage register -> two, two, then one 2:1 mux
                                    level -> the next, then the output register

output path             output register -> y_data port

control path            x_valid port -> v0;  v0 -> v1 -> v2 -> v3 -> v4
                                    -> the cells' enables -> u0 .. u3
                                    -> y_valid register -> y_valid port

reset path              rst port -> the reset tree -> every register's reset
                                    gate: an N-cycle path (IO-RST-001), setup
                                    at the Nth edge, hold at the launch edge
```

The reset path is the one path the period does not have to cover by itself.
Since [[D-0026]] (2026-10-23) [[IO-RST-001]] holds `rst` for `N` cycles and keeps
the block idle for `N` after it, so the tree from the port is timed as an
`N`-cycle path, `N = 2`; until then it was a single-cycle port path and from
[[D-0023]] to [[D-0025]] the one that bound.

Four terms are worth naming. Since [[D-0031]] there is no broadcast: the sample
travels cell to cell, so no wire grows with the tap count; until then the sample
net was the only non-local wire in the block, the term that would have bound
[[PRM-TAPS-001]] at large `N`, ending since [[D-0015]] at a register two layers
into the tree and since [[D-0021]] at each cell's sample register. The tree's
depth grows with the logarithm of its row count, no carry crosses more than one
bit anywhere in it, and since [[D-0031]] it is cut after every 3:2 layer and after
the Booth rows ([[MAC-CELL-001]]); from [[D-0017]] to [[D-0031]] it was cut twice,
every stage two 3:2 layers but the first, which since [[D-0023]] was a Booth
digit's select and one layer. The output adder is the one
carry-propagate adder in the block, `W` bits wide ([[PRM-ACCW-001]]); since
[[D-0015]] it runs between two registers and no port, since [[D-0017]] in
two halves with a register between them, and since [[D-0019]] as a
conditional-sum adder cut between its two levels: no carry chain is longer
than a third of `W`, and since [[D-0022]] a quarter of it, rounded up. The enable net fanned out to every bit of every accumulator
pair, `2 x 6 x W` loads, and was the path a further cut in the tree exposed
first ([[D-0015]], alternative (b)); since [[D-0019]] each cell has its own
enable register driving its own `2 x W`.

Until 2026-10-14 there was no stage or output register ([[D-0015]]): the sample
path ran the whole tree to the accumulator pair and the output path ran from cell
0's registers through the adder to the `y_data` port, behind the output delay —
the critical path, and at 250 ps a path no adder could close.

Until 2026-10-05 this list read differently in two ways ([[D-0014]]). The sample
path ran through an `8x8` multiplier and then a `W(k)`-bit adder — two
carry-propagate adders in series, the wall the block could not be clocked past —
and the clause said every path started at a register output, which the dominant
one never did: it starts at the `x_data` port, behind the input delay.

**Target period.** The clock period MUST be 113 ps — 8.85 GHz — at the technology
[[CON-TECH-001]] names. The number is a requirement on the block and not a report
of what one build achieved, so an implementation that closes only slower is
non-conforming however small the miss.

```text ndf:normative
clock period      113 ps          = 8.85 GHz, one accepted sample per cycle
input delay       22.6 ps         20 % of the period, on every non-clock input
output delay      22.6 ps         20 % of the period, on every output
reference clock   the external delays are measured from the edge of a clock of
                  the same period whose SOURCE latency is 50 ps (early) to
                  77 ps (late): this block's own clock-tree insertion at TT and
                  FF, as measured, rounded outward
pre-CTS latency   70 ps           on the block's own clock, until its tree exists:
                  the TT mean of the tree D-0020 measured (Q-014, D-0036)
```

**The I/O delays assume an environment clocked like this block** ([[D-0020]],
2026-10-21, [[Q-012]]'s option 2). The registers outside the block that launch
its inputs and capture its outputs are assumed to see the clock edge within the
same 50–77 ps of latency as this block's own registers do — the same
distribution, as at block level they normally would. That is an assumption
about the environment and not a property of the block, and the closure of
every port path rests on it: an integrator whose registers see a different
insertion re-reads them against the number above. The range is used at its
pessimistic end in every check (an input launched at 77 ps and an output
captured at 50 ps at setup, the reverse at hold). It is a measurement of this
block's tree — 66.79–76.23 ps at TT and 50.88–58.17 ps at FF over the layouts
of [[D-0020]] — stated as a requirement on the reading, so every routed step
reports its measured range beside it and a tree that leaves it re-states it.
Until 2026-10-21 the delays were measured from the *ideal* edge at the `clk`
port, while every register here sees the edge one insertion later: the inputs
were credited and the outputs charged ~70 ps, and no port path could close
below ~174 ps ([[D-0018]], [[Q-012]]).

It is 113 ps since 2026-10-28: the user asked to go past 137 ps by changing the
architecture (TODO #146), [[D-0031]] retimed the chain one cycle a cell and
took one level of arithmetic a stage, and its sweep found 113 ps the fastest
period that closes — 118, 116 and 113 ps close, 112, 111 and 110 ps miss by one
to four picoseconds. It was 137 ps from 2026-10-27 to 2026-10-28: the user asked
for the fastest period the design closed at as it stood (TODO #145), and
[[D-0030]] is the sweep that found it — 138 and 137 ps close, 136 ps misses by
less than half a picosecond on one endpoint, with no change to the
implementation. It was 140 ps from 2026-10-26 to
2026-10-27: [[D-0028]]'s registers without reset measured it closing by
3.29 ps, the user set it (TODO #139), and [[D-0029]] takes the coefficient
registers' reset too. It was 153.8 ps from 2026-10-23 to
2026-10-26: the user set 6.5 GHz as the step after 6 GHz (TODO #134), and
[[D-0026]] (the `rst` port a two-cycle path) and [[D-0027]] (the first product
stage's signs as one held parity) are the steps that closed it. It was 166.7 ps from 2026-10-21 to 2026-10-23: the user set 6 GHz (TODO
#133) on [[D-0020]]'s reading of the I/O delays, and [[D-0021]]–[[D-0025]] are
the steps that close it. It was 181.8 ps from 2026-10-20 to 2026-10-21: the user set 5.5 GHz in place
of the 10 GHz this design was forked for ([[D-0018]]), with the 20 % I/O delays
above kept, and [[D-0019]] closed it. It was 500 ps from 2026-09-18, 600 ps from
2026-09-28 ([[D-0013]]), 400 ps from 2026-10-05 by [[D-0014]], and 250 ps from
2026-10-14 to 2026-10-20 (in `fir`, and in this tree from the fork, [[D-0016]]): the user set 4 GHz as
the goal and released [[FIR-LAT-001]] for it, and [[D-0015]] moved the structure
first — one cut in every cell's tree and an output register, latency three — and
the period with it, on the evidence of a probe of that structure (`s2o@250`,
+27 ps at 430 µm²).

**This clause is met by the current build, by 0.86 ps.** Place-and-route on
2026-11-13 at [[CON-TECH-001]]'s technology with the implementation of
[[D-0031]] written in pyCircuit 6 (TODO #159b) and the coefficient ports
registered ([[D-0032]]), placement density 0.85, otherwise the settings below;
the I/O delays at 20 % of 113 ps against [[D-0020]]'s reference, setup read at
TT and hold at FF (`flow.sh --design fir10ghz` at `0c8a99ac`, measured on its
branch, run `status_fir10ghz_506a3ef`; the run at `1b8ad364` reproduces it,
`../../RESULTS.tsv`):

```text ndf:normative
setup   TT   +0.86 ps worst slack, TNS 0 ps, 0 violating endpoints      MET
hold    FF   +13.09 ps worst slack, 0 violating endpoints               MET
Fmax    TT   8917.12 MHz   = 112.14 ps minimum period, register to register
area         861 um^2 at 51 % utilisation
DRC          0 over the abstract LEF the router routes against
```

The worst path is register to register, into a Booth row register: cell 3's
sample register through an inverter and a buffer, the digit select (`AO22`) and
the sign's `XNOR2`, 39.08 ps of clock-to-Q, 61.5 ps of logic and wire and
7.22 ps of setup, the clock 75.56 ps to the launch and 67.75 ps to the capture.
Without [[D-0032]] the same RTL on pyCircuit 6 missed by 2.72 ps on the
`c_shift` port into the coefficient enables, and 25 implementation settings at
[[D-0025]]'s margin did not close it; with it, densities 0.60 to 0.80 missed by
0.8–4.5 ps on paths inside the cells and 0.85 closed. The density is the one
that closes, not a trend. As before the margin is below [[Q-010]]'s missing
derate.

**What [[D-0031]] measured at 113 ps on pyCircuit 4: met by 0.66 ps.** Place-and-route on
2026-10-28 at [[CON-TECH-001]]'s technology with the implementation of
[[D-0031]] — the chain retimed one cycle a cell, one 3:2 layer a stage, four
pair enables a cell, the output adder over four stages (`L = 16`), the
registers' resets as [[D-0028]] and [[D-0029]] left them, [[D-0025]]'s
implementation settings and the `rst` port a two-cycle path ([[D-0026]]) — the
I/O delays at 20 % of 113 ps against [[D-0020]]'s reference, setup read at TT
and hold at FF:

```text ndf:normative
setup   TT   +0.66 ps worst slack, TNS 0 ps, 0 violating endpoints      MET
hold    FF   0 violating endpoints                                      MET
Fmax    TT   8901.54 MHz   = 112.34 ps minimum period, register to register
area         833 um^2 at 50 % utilisation
DRC          0 over the abstract LEF the router routes against
```

The worst path at 113 ps is register to register, into a Booth row register: a
coefficient register through a buffer, the digit select (`AO21`) and the sign's
`XNOR2`, 43.28 ps of clock-to-Q, 55.66 ps of logic and 7.20 ps of setup, with
the clock 75.47 ps to the launch and 68.58 ps to the capture. The next limits are
within 4 ps of it: the pair's high half of `s` (+1.88 ps) and the `c_shift`
port into the coefficient registers (+3.74 ps); the worst output path has
+6.04 ps. As at 137 ps the margin is below [[Q-010]]'s missing derate.

**What [[D-0030]] measured at 137 ps: met by 1.93 ps.** Place-and-route on
2026-10-27 at [[CON-TECH-001]]'s technology with the implementation of [[D-0029]]
unchanged — the pipeline of [[D-0027]] (`L = 6`), its coefficient registers,
data registers and accumulators without reset ([[D-0028]], [[D-0029]]),
[[D-0025]]'s implementation settings and the `rst` port a two-cycle path
([[D-0026]]) — the I/O delays at 20 % of 137 ps against [[D-0020]]'s
reference, setup read at TT and hold at FF ([[D-0030]]):

```text ndf:normative
setup   TT   +1.93 ps worst slack, TNS 0 ps, 0 violating endpoints      MET
hold    FF   0 violating endpoints                                      MET
Fmax    TT   7403.54 MHz   = 135.07 ps minimum period, register to register
area         569 um^2 at 50 % utilisation
DRC          0 over the abstract LEF the router routes against
```

The worst path at 137 ps is register to register, in cell 4's first product
stage: an enabled register through an inverter, the digit select (`AO22`) and
two XOR levels into a stage register. The clock tree measured 65.0–75.1 ps at
TT on that path, inside [[D-0020]]'s 50–77 ps; the worst port path has
+19.50 ps. The margin is the smallest this clause has carried: the period
is 1.9 ps above what the routed build reaches, and [[Q-010]]'s missing derate
is larger than that.

**What [[D-0029]] measured at 140 ps: met by 5.84 ps.** Place-and-route on
2026-10-26 at [[CON-TECH-001]]'s technology with the pipeline of [[D-0027]]
(`L = 6`), its coefficient registers, data registers and accumulators without
reset ([[D-0028]], [[D-0029]]), [[D-0025]]'s implementation settings and the
`rst` port a two-cycle path ([[D-0026]]), the I/O delays at 20 % of 140 ps
against [[D-0020]]'s reference, setup read at TT and hold at FF:

```text ndf:normative
setup   TT   +5.84 ps worst slack, TNS 0 ps, 0 violating endpoints      MET
hold    FF   0 violating endpoints                                      MET
Fmax    TT   7453.79 MHz   = 134.16 ps minimum period, register to register
area         564 um^2 at 49 % utilisation
DRC          0 over the abstract LEF the router routes against
```

The worst path at 140 ps is register to register, the accumulate path: cell
1's second stage register through three XNOR levels and an `OA21` into its sum
register. The `c_shift` port that bound 153.8 ps through the coefficient
registers' reset gate no longer does: [[D-0028]]'s build asked for 140 ps closed
by 3.29 ps, and without that gate it closes by 5.84. The clock tree measured
64.66–73.99 ps at TT, inside [[D-0020]]'s 50–77 ps; the output path has
+20.90 ps.

**What [[D-0028]] measured at 153.8 ps: met by 11.21 ps.** Place-and-route on
2026-10-26 at [[CON-TECH-001]]'s technology with the pipeline of [[D-0027]]
(`L = 6`) and its data registers and accumulators without reset ([[D-0028]]),
[[D-0025]]'s implementation settings and the `rst` port a two-cycle path
([[D-0026]]), the I/O delays at 20 % of 153.8 ps against [[D-0020]]'s
reference, setup read at TT and hold at FF:

```text ndf:normative
setup   TT   +11.21 ps worst slack, TNS 0 ps, 0 violating endpoints     MET
hold    FF   0 violating endpoints                                      MET
Fmax    TT   7067.98 MHz   = 141.48 ps minimum period, register to register
area         553 um^2 at 48 % utilisation
DRC          0 over the abstract LEF the router routes against
```

The worst path at 153.8 ps is now a port path: `c_shift`, 77 ps of reference
latency and 30.76 ps of input delay, then a cell's coefficient enable and the
coefficient register's reset gate — the one data path [[D-0028]] left a reset
on. Register to register, every path closes by more. Asked for less
(`--clock-ns`, 2026-10-26, `ITERATIONS.md` I11b–I11e), the build closes 145 ps
(+7.16) and 140 ps (+3.29, cell 0's pair into the output adder's first stage),
misses 135 ps by 0.49 ps on one endpoint and reaches 133.75 ps asked for
130 ps: its wall is ~134–136 ps, from [[D-0027]]'s ~145–147 ps.

**What the pipeline of [[D-0027]] measured, with every register reset: met by
9.52 ps.** Place-and-route on 2026-10-23 at [[CON-TECH-001]]'s technology with the pipeline of [[D-0027]]
(`L = 6`), [[D-0025]]'s implementation settings and the `rst` port a two-cycle
path ([[D-0026]]), the I/O delays at 20 % of 153.8 ps against [[D-0020]]'s
reference, setup read at TT and hold at FF:

```text ndf:normative
setup   TT   +9.52 ps worst slack, TNS 0 ps, 0 violating endpoints      MET
hold    FF   +17.64 ps worst slack, 0 violating endpoints               MET
Fmax    TT   6931.11 MHz   = 144.28 ps minimum period, register to register
area         612 um^2 at 49 % utilisation
DRC          0 over the abstract LEF the router routes against
```

The worst path at 153.8 ps is register to register, the first product stage: a
coefficient register's Booth digit through the digit's select, two XOR levels
and pyCircuit's reset gate into a stage register. Five classes lie within 2 ps
of it: the `c_shift` port (+10.08: 77 ps of reference latency and 30.76 ps of
input delay, then the coefficient registers' enables), the pair (+10.18), the
output adder's first stage (+11.09) and the output register (+11.33); then the
second stage (+14.06), `c_in` (+22.92) and `y_data` (+33.43). The `rst` port,
a two-cycle path since [[D-0026]], has +97.79 ps. The clock tree measured
62.99–73.82 ps at TT and 51.38–60.67 ps at FF, inside [[D-0020]]'s 50–77 ps.
The clock sweep of this build (`experiments/clock-sweep`, 2026-10-23) closes
every target from 175 to 150 ps, misses 147 and 145 ps by under 0.5 ps, and
reaches 145–147 ps asked for 147 ps or less: its wall.

**What 166.7 ps measured: met by 2.58 ps.** Place-and-route on
2026-10-21 at [[CON-TECH-001]]'s technology with the pipeline of [[D-0023]]
(`L = 6`) and the implementation settings of [[D-0025]], the I/O delays at 20 %
of 166.7 ps against [[D-0020]]'s reference, setup read at TT and hold at FF:

```text ndf:normative
setup   TT   +2.58 ps worst slack, TNS 0 ps, 0 violating endpoints      MET
hold    FF   +20.23 ps worst slack, 0 violating endpoints               MET
Fmax    TT   6408.42 MHz   = 156.05 ps minimum period, register to register
area         597 um^2 at 49 % utilisation
DRC          0 over the abstract LEF the router routes against
```

The worst path at 166.7 ps is the `rst` port: 77 ps of reference latency and
33.34 ps of input delay, then the reset tree to a pair register's reset gate.
Register to register every path closes by 10.66 ps or more — the first product
stage, then the output register (+15.82) and the second stage (+17.16). The
port paths after `rst`: `c_shift` +22.35, `y_data` +33.67, `c_in` +39.20. The
clock tree measured 68.55–74.12 ps at TT and 52.23–56.82 ps at FF, inside
[[D-0020]]'s 50–77 ps. The clock sweep of this build (`experiments/clock-sweep`,
2026-10-21) closes every target from 190 to 167 ps and 160 ps, misses 165 and
155 ps by 1–2 ps, and reaches 157–159 ps asked for 155 ps or less: its wall.

**What the steps to it measured at 181.8 ps** ([[D-0021]], 2026-10-21): every
register-to-register path closed, by +5.18 ps, and the `rst` port missed by
4.01 ps; under [[D-0020]] the structure of [[D-0019]] had missed by 15.39 ps,
on `x_data` (I4a). The figures below are that structure's under the reading of
the ideal edge, the clause until [[D-0020]].

**It was met by 3.68 ps under the ideal-edge reading.** Place-and-route on
2026-10-20 at [[CON-TECH-001]]'s technology with the pipeline of [[D-0019]] and
[[PRM-ACCW-001]]'s 18-bit pairs, the I/O delays at 20 % of 181.8 ps from the
ideal edge, setup read at TT and hold at FF:

```text ndf:normative
setup   TT   +3.68 ps worst slack, TNS 0 ps, 0 violating endpoints      MET
hold    FF   +7.12 ps worst slack, 0 violating endpoints                MET
Fmax    TT   5614.29 MHz   = 178.12 ps minimum period
area         551 um^2 at 50 % utilisation
DRC          0 over the abstract LEF the router routes against
```

The worst path at 181.8 ps is the accumulate stage: a second stage register of
the upstream cell (launch 69.7 ps, clk-to-q 38.3 ps) through an inverter at
fan-out 6, two `FAx1` layers and the enable/reset `NAND2`/`OA211` into cell 0's
pair (129 ps of logic, setup 7.2 ps). Every other class is within 3 ps of it:
the first product stage +4.03, the output adder's first stage +4.99, the
`y_data` port +6.43 — the balance of [[D-0019]]. The clock sweep of this
structure (`experiments/clock-sweep`, 2026-10-20) closes every target from 220
to 182 ps and no target below, and reaches 174–176 ps asked for 175 ps or less:
its wall.

**What the pipeline of [[D-0017]] measured at 250 ps** — the clause from
2026-10-20 (the fork's 250 ps) until [[D-0019]] the same day, met by 39 ps:
+39.0 ps at TT, Fmax 4730.35 MHz (211 ps), 529 µm² at 48 %, hold met at FF,
0 router DRC; the worst path a port path, `x_data[5]` into cell 3's first stage
register. Asked for 190 ps it closed every path (+8.46 ps); asked for 175 ps
it reached 212.9 ps, on the single `v2` enable net. Port paths at 100 ps were
[[Q-012]]'s question, which [[D-0018]] closed by the retarget, with the 20 %
I/O delays above kept.

**What the pipeline of [[D-0015]] measured at 250 ps** — the clause from
2026-10-14 to 2026-10-20, met by 10 ps: +10 ps at TT, Fmax 4160.69 MHz
(240 ps), 454 µm² at 48 %, hold met at FF, 0 router DRC. The worst path was the output adder: from cell 0's sum register, bit 13, through
the adder into the output register's bit 14, arriving at 307 ps against the
316 ps the capture clock leaves — the path class the probe found binding, with
two things on it the probe did not have. **The output register has a
synchronous reset** (12 ps, an AND2 in front of the flip-flop): pyCircuit gives
every register one, where the probe's output register had none and
[[ARCH-RESET-001]] does not ask for it. And the half-adder at the head of the
adder drives fan-out 7 in 70 ps where the probe's drove 6 in 58. So the
implementation lands **17 ps short of the probe's +27 ps** (`s2o@250`) and
24 µm² above its 430 µm², and still closes.

**Its margin was 10 ps — 4 % — the same share as at 400 ps and a smaller
absolute one.** [[Q-010]] holds what that figure does not cover; at 4 GHz a few
picoseconds of on-chip variation or clock uncertainty is a larger share of the
period than it was. Its wall was about **208 ps**: the clock sweep asks for 225
and 200 ps and gets 233 and 208 ps, both missing by 8 ps (TODO #124e,
[`clock-sweep`](../../experiments/clock-sweep/README.md)). 275 ps closes with
+15 ps and 300 ps with +18 ps, so 250 ps is not at the wall but its margin is
not much more than the faster targets' miss.

**What the one-cycle structure measured at 400 ps** — the clause from
2026-10-05 to 2026-10-14, met by 16 ps. Place-and-route on
2026-10-05 at [[CON-TECH-001]]'s technology with [[PRM-ACCW-001]]'s 18-bit
carry-save accumulators, setup read at TT and hold at FF:

```text ndf:normative
setup   TT   +16 ps worst slack, TNS 0 ps, 0 violating endpoints        MET
hold    FF     0 violating endpoints                                     MET
Fmax    TT   2603.53 MHz   = 384 ps minimum period
area         327 um^2 at 47 % utilisation
DRC          0 over the abstract LEF the router routes against
```

The worst path is the output path: from cell 0's carry register, bit 6, through
the output adder to `y_data[28]`, arriving at 304 ps against the 320 ps the
80 ps output delay leaves. The probe the decision was taken on predicted +18 ps
at 323 µm² for this point (`cs@400`); the implementation lands 2 ps and 4 µm²
from it.

**The margin is 16 ps — 4 % — and it is still thin.** [[Q-010]] holds what that
figure does not cover — no on-chip variation, no derate, one RC corner under both
timing corners — unchanged by the move. The carry-save structure's wall is
about 351–357 ps, measured on the probe the decision rests on (TODO #117), so
400 ps sits about 45 ps above it, not at it.

**What the clause read before, at 600 ps.** The previous structure met 600 ps by
+15 ps at TT (Fmax 1710.53 MHz, 585 ps, 358 µm² at 52 %), and missed 500 ps by
63 ps (TNS −1203 ps over 33 endpoints, 379 µm²); both stay true of that
structure and neither is a statement about this clause any longer. Before
2026-09-23 the clause read a +15 ps at **500 ps** that was measured at the FF
corner, which this clause does not name ([[D-0012]]); the digits coincide with
the 600 ps figure and nothing else does.

Setup is read at TT and hold at FF, each at the corner that bounds it.

**Two DRC counts, and this clause claims only the first.** The router reports
no design-rule violation over the abstract LEF it routes against. An independent
KLayout run of the platform's own deck over the drawn shapes reports 27 on this
layout — 13 in this design's routing and 14 inside vendored ASAP7 cells — and
reported 29 on the previous structure — 20 in this design's routing and 9 inside vendored ASAP7
cells — every rule family in it one the platform's own reference design violates
under the same deck, which makes it the deck disagreeing with the library rather
than a fault in this floorplan. [[Q-010]] holds what would make it a clean
layout.

Two routes to a faster period were rejected and their records say why, and one
of them has since been taken. Pipelining the tree would break [[FIR-LAT-001]]'s
one-cycle latency ([[D-0009]]) — and on 2026-10-14 the user released that clause
for a 250 ps target, so [[D-0015]] took the route: one cut in every cell's tree
and a register on the output, latency three. No synthesis option moves a
structure's wall ([[D-0014]]): Booth multipliers with prefix adders and operator
swapping land within 6 ps of the previous structure's for 15 % and 29 % more
area, and a hand-written prefix output adder is 60–70 ps slower than `+`
([[D-0015]]).

## Reference technology {#CON-TECH-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-RATE-001 -->

Every timing and area figure this tree states MUST be read against exactly this
technology, and an implementation claims conformance to [[CON-TIME-001]] or
[[CON-RES-001]] only at it:

```text ndf:normative
library        ASAP7, 7.5-track predictive PDK
corner         TT, nominal voltage and temperature
threshold      SLVT   (the library also ships RVT and LVT)
```

**Threshold flavour** is [[DEF-VT-001]], which also records what makes the three
interchangeable in function and only in function.

This clause exists because a period is not a fact about a design. Until
2026-09-18 this tree stated none, and [[Q-005]] gave the reason: with no library
there is no multiplier delay, no flip-flop area and no way to tell a frequency
that is demanding from one that is trivial. Naming a technology is what turns
[[CON-TIME-001]]'s 500 ps into a claim a reader can check and an implementation
can fail.

**SLVT is a choice and it is not free.** Mapped from one netlist to each of the
three flavours in turn — same cells, same count, only the library changing — the
pre-layout arrival is 1.285 ns (RVT), 0.984 ns (LVT) and 0.834 ns (SLVT) on the
uniform accumulator chain, and 0.838 / 0.663 / 0.573 ns on the tapered one.
SLVT is 1.54x faster than RVT on both, and is what brings 500 ps within reach at
all. What it costs is leakage. [[CON-PWR-001]] now states that figure —
34.6 µW, 0.5 % of this block's total at its own traffic — where this clause said
until 2026-09-18 that nothing in the repository measured one. What is still
unmeasured is the *comparison*: the leakage of the same design at RVT was never
built, so the flavours' delta is [[Q-011]] rather than a number. [[D-0009]] is
the decision and [[D-0010]] is why the figure is annotated rather than assumed.

TT is the corner every number here was measured at, and it is a nominal corner
rather than a signoff one. An implementation that must close across SS and FF as
well is making a stronger claim than this clause states, and [[Q-010]] owns what
that would take.

## Power, and what a power figure has to be measured from {#CON-PWR-001}
<!-- ndf: kind=constraint level=should layer=L2 status=draft since=0.1 refines=CON-TECH-001 -->

This tree states no power budget: nobody has given this block one, and a limit
invented here would be a requirement with no source. What it states instead is
how a power figure for this block is to be obtained, because the obvious way
produces a number that looks the same and means something else.

A reported power figure SHOULD be annotated from a recorded trace of the block
being driven, and SHOULD name the stimulus it was driven with. A figure taken
from a tool's default switching assumption is not a measurement of this design
and MUST NOT be reported as one.

A trace does not reach a netlist uniformly, and a figure annotated from one that
reaches part of it is part measurement and part the tool's model of the rest. So
a reported figure SHOULD also state **what fraction of the netlist's pins the
trace seeded**, measured rather than assumed. [[D-0011]] is why: the figure this
clause carried until 2026-09-21 was seeded at 12 % of the pins, and nothing in
the tool's output said so.

```text ndf:normative
measured 2026-10-28, at CON-TECH-001's technology and CON-TIME-001's 113 ps,
on the implementation of D-0031, annotated from a simulated trace of
VER-STIM-001's own vocabulary (IO-RST-001's reset, a load, the drain), in
100 fs ticks:

  internal     28.6 mW    81 %
  switching    6.39 mW    18 %
  leakage      69.8 uW     0.2 %
  total        35.1 mW    = 3.97 pJ per cycle

  by group     sequential 19.7 mW, combinational 3.13 mW, clock 12.2 mW
  driven       40 streams, 1555 cycles, 515 accepted samples
  seeded       14261 of 14261 pins, 100 % of the netlist
```

**113 ps cost 73 % more energy per sample than 137 ps** ([[D-0031]]): 21 % more
samples a second, from 755 more routed flip-flops clocked every cycle — the
sequential and clock groups grew from 13.4 to 31.9 mW. At 137 ps on 2026-10-27
it measured:

```text ndf:normative
measured 2026-10-27, at CON-TECH-001's technology and CON-TIME-001's 137 ps,
on the implementation of D-0029 unchanged (D-0030), annotated from a simulated trace of
VER-STIM-001's own vocabulary (IO-RST-001's reset, a load, the drain), in
100 fs ticks:

  internal     13.4 mW    80 %
  switching    3.41 mW    20 %
  leakage      46.8 uW     0.3 %
  total        16.8 mW    = 2.30 pJ per cycle

  by group     sequential 8.72 mW, combinational 3.41 mW, clock 4.70 mW
  driven       40 streams, 1155 cycles, 515 accepted samples
  seeded       11027 of 11027 pins, 100 % of the netlist
```

**137 ps cost 2 % less energy per sample than 140 ps** ([[D-0030]]): the same
implementation, a different build. At 140 ps on 2026-10-26 it measured:

```text ndf:normative
measured 2026-10-26, at CON-TECH-001's technology and CON-TIME-001's 140 ps,
on the pipeline of D-0027 with its coefficient, data registers and
accumulators without reset (D-0028, D-0029) and D-0025's settings, annotated
from a simulated trace of VER-STIM-001's own vocabulary (IO-RST-001's reset,
a load, the drain), in 100 fs ticks:

  internal     13.3 mW    80 %
  switching    3.35 mW    20 %
  leakage      46.0 uW     0.3 %
  total        16.7 mW    = 2.34 pJ per cycle

  by group     sequential 8.53 mW, combinational 3.25 mW, clock 4.97 mW
  driven       40 streams, 1155 cycles, 515 accepted samples
  seeded       10911 of 10911 pins, 100 % of the netlist
```

**7.14 GHz cost 4 % more energy per sample than 6.5 GHz** ([[D-0029]]). At
153.8 ps, with the coefficient registers still reset, the pipeline measured
14.6 mW on 2026-10-26 — **2.25 pJ per cycle**, sequential 7.67 mW,
combinational 2.64 mW, clock 4.32 mW, 10799 pins seeded over the same 1155
cycles. The step paid a faster clock tree and the sizing a tighter period
buys: the clock group is 4.32 → 4.97 mW, the sequential 7.67 → 8.53 mW.

**Dropping the reset gates saved 13 % of the energy per sample** ([[D-0028]]).
With every register reset the same pipeline measured 16.7 mW at 153.8 ps on
2026-10-23 — **2.57 pJ per cycle**, sequential 7.96 mW, combinational 3.70 mW,
clock 5.05 mW, 12712 pins seeded over 955 cycles. The combinational group lost
the gates themselves, and the clock group a smaller tree over 59 µm² less area.
The trace is 200 cycles longer since D-0028 — the drain after every load — and
its accepted samples include the drains'.

**6.5 GHz cost 1 % more energy per sample than 6 GHz** ([[D-0027]]). The
pipeline of [[D-0023]] with [[D-0025]]'s settings measured 15.3 mW at 166.7 ps
on 2026-10-21 — **2.55 pJ per cycle**, sequential 7.39 mW, combinational
3.86 mW, clock 4.01 mW, 12366 pins seeded, in 10 fs ticks over 835 cycles.
The step paid three parity bits in each coefficient register and a faster clock
tree's share: the clock group is 4.01 → 5.05 mW.

**6 GHz cost 11 % more energy per sample than 5.5 GHz** ([[D-0025]]). The
pipeline of [[D-0019]] measured 12.6 mW at 181.8 ps on 2026-10-20 — **2.29 pJ
per cycle**, sequential 6.10 mW, combinational 2.73 mW, clock 3.77 mW, 12553
pins seeded. The step paid a cycle of sample and valid registers, a Booth
coefficient of 12 bits a cell, and 3:2 layers in ABC's cells rather than
`FAx1`.

**5.5 GHz cost 4 % more energy per sample than 4 GHz on the pipeline before
it** ([[D-0019]]). The pipeline of [[D-0017]] measured 8.84 mW at 250 ps on
2026-10-20 — **2.21 pJ per cycle**, sequential 4.39 mW, combinational 1.80 mW,
clock 2.65 mW, 12357 pins seeded. The clock sweep of [[D-0019]]'s structure
puts the same layout family at 2.22 pJ asked for 220 ps and 2.34 pJ asked for
182 ps: the energy per sample is nearly flat in the period, and the power
rises with the frequency.

**The second cut cost a quarter more energy per sample** ([[D-0017]]). The
pipeline of [[D-0015]] measured 7.03 mW on 2026-10-14 — **1.76 pJ per cycle**,
sequential 3.22 mW, combinational 1.89 mW, clock 1.92 mW, 11309 pins seeded.
The 0.45 pJ added is the 198 more routed flip-flops (708 against 510) and
their clock: sequential +1.17 mW, clock +0.73 mW, combinational −0.09 mW.

**Energy per sample rose by half for the 4 GHz.** The one-cycle carry-save block
measured 2.94 mW at 400 ps on 2026-10-05 — **1.18 pJ per cycle**, sequential
1.00 mW, clock 588 µW, 8784 pins seeded. The pipeline spends **1.76 pJ**, and
almost all of the 0.58 pJ it adds is registers and their clock: sequential power
is 3.2x and clock power 3.3x at 1.6x the frequency, where combinational power
rose 1.4x. The stage registers load in every cycle, idle or not, and carry a
synchronous reset each ([[D-0015]]). The clock sweep finds the figure flat —
1.75 to 1.81 pJ at every target from 1000 ps to 200 ps — so it is the
structure's cost and not the period's.

The previous structure measured 2.42 mW at 500 ps on 2026-09-21 (seeded 9556 of
9556 pins) and 2.12 mW at 600 ps on 2026-09-28 — 1.21 and 1.27 pJ per cycle. The
one-cycle carry-save block spent less energy per sample than either, at a faster
clock; what grew is the sequential share, from 524 µW to 1.00 mW, which is the
112 extra flip-flops [[D-0014]] names.

The difference the clause is about is not small and is not conservative. On the
previous structure, at 500 ps, the same netlist under the same tool reports **5.29 mW** from the default toggle
rate against **2.42 mW** annotated — the default is 119 % high here, and on
another design it would be low. Neither number bounds the other, so a figure
that does not say which it is cannot be compared with anything.

Three things this measurement does not settle. It is one stimulus: uniformly
random samples over the whole `int8` alphabet ([[VER-PRNG-001]]), which is the
traffic the oracle checks and not a workload anybody promised, and a filter's
switching depends on its input statistics. And the leakage figure is SLVT's
alone — [[D-0009]] took that flavour for speed and named leakage as its cost, and
0.5 % of total is what the cost comes to at this activity, but the RVT
comparison was never built so the delta between the flavours is still unmeasured
([[Q-011]]). And the trace is zero-delay, so the seeded activity counts the
transitions the logic requires and not the glitches a real layout adds
([[D-0011]]).

## Resource count {#CON-RES-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=ARCH-CHAIN-001 depends-on=CON-TECH-001 -->

The block MUST instantiate exactly the following, and an implementation that
needs more has departed from [[ARCH-CHAIN-001]]:

```text ndf:normative
                                    W = 18              W = 32
                                    (the default)       (PRM-ACCW-001's
                                                         other option)
  multiply-add compressor trees            6                 6     (cut after every 3:2 layer, D-0031)
  carry-propagate adders                   1                 1     (the output adder, four stages)
  carry-propagate adder width             18                32 bits
  accumulator flip-flops         6 x 2 x 18 = 216    6 x 2 x 32 = 384 bits
  stage flip-flops              6 x 17 x 18 = 1836  6 x 17 x 32 = 3264 bits  (5 + 4 + 3 + 2 rows, stage A's 3)
  coefficient flip-flops              6 x 15 =  90    6 x 15 =  90 bits     (Booth-encoded, D-0023, D-0027)
  enable flip-flops                    6 x 4 =  24     6 x 4 =  24 bits     (four per cell, D-0031)
  sample flip-flops                    6 x 8 =  48     6 x 8 =  48 bits     (one per cell, D-0021)
  output adder flip-flops         42 + 32 + 22 = 96   67 + 53 + 39 = 159 bits   (stage 1, then each cut)
  output register flip-flops            18 + 3 = 21              32 bits     (and its sign's copies, D-0031)
  valid pipeline flip-flops                    10              10 bits     (five ahead of the chain, five behind)
  coefficient port flip-flops                  14              14 bits     (c_in's 8, and c_shift once a cell, D-0032)
  total flip-flops                            2355            4025

  Cell 5's upstream pair is the constant (0, 0) (MAC-REC-001 line 1); an
  implementation MAY fold those two rows out of cell 5's tree.  Bits of a stage
  row that are constant by the arithmetic MAY be folded likewise, and a flat
  place-and-route does fold them; the table counts the registers as written.
```

The left column is the requirement, because [[PRM-ACCW-001]] defaults to 18. The
right column is the explore point the same clause admits.

Area, at [[CON-TECH-001]]'s technology and no other: **861 µm²** post-route at
51 % utilisation, measured 2026-11-13 against 113 ps on the pyCircuit 6
implementation with [[D-0032]]'s fourteen coefficient-port registers, 1542
flip-flops routed of 2355 — 28 µm² over the pyCircuit 4 build below, the new
registers and the denser placement's sizing. Before it, **833 µm²** post-route at
50 % utilisation, measured 2026-10-28 against the 113 ps period
[[CON-TIME-001]] states, on the implementation of [[D-0031]], 1528 flip-flops
routed of 2341 — the four enable copies a cell, the sample registers and the
sign's copies kept, the rows' constant bits folded. That is 264 µm² (46 %)
over the 137 ps design, all of it the step's registers and the sizing the
period buys; area rises from 813 µm² at 118 ps to 840 µm² at 110 ps across
[[D-0031]]'s sweep. At 137 ps it was **569 µm²** post-route at
50 % utilisation, measured 2026-10-27 against the 137 ps period
[[CON-TIME-001]] states, on the implementation of [[D-0029]] unchanged ([[D-0030]]), 773
flip-flops routed of 1068 — 5 µm² over 140 ps, the sizing the tighter period
buys. At 140 ps it was **564 µm²** at 49 % utilisation, measured 2026-10-26, on the pipeline of [[D-0027]] with its coefficient
registers, data registers and accumulators without reset ([[D-0028]],
[[D-0029]]) and [[D-0025]]'s settings. The routed netlist holds **773**
flip-flops of the 1068 above — the six enable and six sample registers kept,
the constant bits folded; synthesis maps 1068 sequential cells. The 11 µm² over
153.8 ps are the sizing the tighter period buys, net of the coefficient
registers' reset gates: [[D-0028]]'s build asked for 140 ps measured 569 µm².
At 153.8 ps with the coefficients reset it was **553 µm²** at 48 %, 773
flip-flops routed, the 59 µm² below I10 the reset gates in front of ~690
register bits. With every register reset it was **612 µm²** at 49 %, 777 flip-flops routed, on 2026-10-23. On the pipeline of [[D-0023]] at 166.7 ps it was
**597 µm²**, 759 flip-flops routed of 1050. On the pipeline of [[D-0021]] at 181.8 ps it was
**569 µm²**, 768 flip-flops routed of 1023. On the pipeline of [[D-0019]] it was
**551 µm²** at 50 %, 719 flip-flops routed of 974. On the pipeline of [[D-0017]] at
250 ps it was **529 µm²** at 48 %, 708 flip-flops routed of 963. The figures
from here to the next paragraph are the pipeline of [[D-0015]]'s: **454 µm²** post-route at
48 % utilisation, measured 2026-10-14 against the 250 ps period [[CON-TIME-001]]
states — 39 % more than the one-cycle block's 327 µm², and 24 µm² more than the
probe [[D-0015]] was taken on (430 µm²), most of it the synchronous resets the
probe's stage and output registers did not have. The routed netlist holds
**510** flip-flops: place-and-route folds the stage rows' constant bits and cell
5's constant pair out of the 717 above, as the table allows. Synthesis, which
keeps the hierarchy and folds nothing, maps 8389 cells, 763 µm² pre-layout.
Area is flat across the clock sweep — 448 to 456 µm² at every target from
1000 ps to 225 ps.

The one-cycle block it replaced measured **327 µm²** post-route at 47 %
utilisation on 2026-10-05, against a 400 ps period — 9 % less than the
structure before it at 600 ps, despite 112 more flip-flops; synthesis mapped it
to 4589 cells, 419 µm² pre-layout.

**What the table was until 2026-10-05**, kept so that the figures quoted against
it stay readable ([[D-0014]]). Each cell held a separate `8x8 -> 16b` multiplier
and a carry-propagate adder of `W(k)` bits; the default tapered the widths
(18,18,18,17,17,16) for 104 accumulator flip-flops and 153 in all, against 241
for a uniform 32-bit chain; five adders summing to 88 bits; **358 µm²** post-route
at 52 % utilisation against 600 ps. The carry-save cell pays 112 more
flip-flops than that, and replaces every multiplier's final adder and every
accumulate adder with one carry-propagate adder in the whole block.

Earlier figures of that structure, superseded with it: **348 µm² at 50 %** from
2026-09-18, measured at the FF corner rather than TT ([[D-0012]]); **379 µm² at
55 %**, TT against an unmet 500 ps target; and the pre-layout comparison of the
two accumulator options, **355.6 µm² and 3843 cells tapered against 449.9 µm²
and 4877 uniform**, which is what closed [[Q-005]].

The multiply-add count is unchanged by every option in this tree except
coefficient symmetry, which is [[Q-002]].

The 963 is a measurement as well as arithmetic. Synthesis of the block
reported exactly 963 sequential cells on 2026-10-20, which is this clause
checked against a tool rather than against itself — as the 717, 265, 241 and
153 of the previous structures were in their day.

**What the table was until 2026-10-20** ([[D-0017]]): one cut in each tree, so
4 stage rows per cell — **432** stage bits at `W = 18`, 768 at `W = 32` — no
output adder registers, and three valid bits: **717** in all at `W = 18` and
**1235** at `W = 32`. Synthesis of that structure reported exactly 717
sequential cells on 2026-10-14, and the routed netlist held 510. The second
cut adds 2 rows of `W` per cell (216 bits at `W = 18`), the output adder's
stage register `W/2` sum bits, one carry and the pair's two high halves (28),
and two valid bits.

**What the table was until 2026-10-14** ([[D-0015]]): the same six trees uncut,
the same adder, and no stage, output or valid-pipeline registers beyond one
`y_valid` flip-flop — **265** at `W = 18` (216 + 48 + 1) and 433 at `W = 32`.
The stage registers are the 432 bits D-0015 spent for 250 ps, of which the
place-and-route probe it was taken on kept 240 live after folding constants;
the output register and two more valid bits are the other 20.

## Tap count {#PRM-TAPS-001}
<!-- ndf: kind=option level=should layer=L2 status=draft since=0.1 refines=FIR-TF-001 unit=taps default=6 explore=4,6,8,16 couples-with=PRM-WIDTH-001,PRM-ACCW-001 -->

```text ndf:normative
tap count N   : default=6   explore=4,8,16   unit=taps
```

`N = 6` is the configuration this tree specifies, and every clause that writes a
literal 6 — six cells, six shifts, a five-result coefficient window — is that
default in evidence. The structure generalises without change of kind: `N` cells,
`N` shifts to load a set, an `N-1` result mixed window ([[IO-COEF-002]]), latency
still six cycles, utilisation still 100 %.

Two things grow with `N` and one does not. The broadcast net's fan-out is `N`, so
the critical path grows ([[CON-TIME-001]]) — this is the term that eventually
forces a buffer tree or a pipelined broadcast, and it is why the transposed form
is not automatically right at large `N` ([[D-0001]]). The accumulator width grows
as `log2(N)` ([[PRM-ACCW-001]]), which is the coupling this option declares.
Latency does not grow at all: it is [[FIR-LAT-001]]'s six cycles at any `N`,
because the cuts are inside each cell and the partial sums still move one cell per
sample. Until 2026-10-14 this sentence called latency — then one cycle — the
transposed form's distinguishing property; [[D-0015]] gave up the one cycle, and
what is left of the distinction is that it does not grow.

## Sample and coefficient width {#PRM-WIDTH-001}
<!-- ndf: kind=option level=should layer=L2 status=draft since=0.1 refines=FIR-TF-001 unit=bits default=8 explore=4,8,12,16 couples-with=PRM-TAPS-001,PRM-ACCW-001 -->

```text ndf:normative
sample width Wx      : default=8   explore=4,12,16   unit=bits
coefficient width Wc : default=8   explore=4,12,16   unit=bits
```

`Wx` and `Wc` are separately settable and default alike at 8. They enter the
multiplier as its two operand widths — the product is `Wc + Wx` bits — and they
enter [[FIR-RANGE-001]]'s bound as the exponent, which is the coupling to
[[PRM-ACCW-001]]: the overflow proof is a statement about `N`, `Wx` and `Wc`
jointly, and no one of the three can move without re-deriving it.

The result port does not follow automatically. At the default it carries 21845
times the needed range ([[D-0004]]), but at `N = 16`, `Wc = Wx = 16` the exact
bound is `16 * 2^30 = 2^34`, which needs 36 bits and so needs the port widened
too. An explore point beyond `N * 2^(Wc+Wx-2) < 2^31` is a change to
[[IO-SIG-001]], not only to this clause.

## Accumulator width: tapered or uniform {#PRM-ACCW-001}
<!-- ndf: kind=option level=must layer=L2 status=stable since=0.1 refines=FIR-RANGE-001 unit=bits default=18 explore=32 couples-with=PRM-TAPS-001,PRM-WIDTH-001 -->

```text ndf:normative
accumulator width W : default=18   explore=32   unit=bits
```

One width `W` for every cell, and for both halves of every cell's carry-save pair
([[MAC-CELL-001]]). The default is the narrowest width that holds every partial
sum the chain can form — `W(0)` of the per-cell bound below, 18 at the defaults.
The table is still the bound on each `r[k]`; what it no longer is, since
2026-10-05, is a list of widths to build ([[D-0014]]).

Cell `k` accumulates only the `m = N - k` taps that have reached it, not all `N`
([[MAC-EQV-001]]), so its bound is `m` times the product bound rather than `N`
times. The exact per-stage requirement, and the widths it gives at the default
`N = 6, Wc = Wx = 8`:

```text ndf:normative
General.   r[k] holds m = N-k products.  In two's complement the binding
           extreme is the positive one, because (-2^(Wc-1)) * (-2^(Wx-1))
           attains exactly +2^(Wc+Wx-2) while the negative extreme reaches
           only -m * (2^(Wc+Wx-2) - 2^(Wc-1)).  Hence

               W(k) = ceil( log2( m * 2^(Wc+Wx-2) + 1 ) ) + 1

At N=6, Wc=Wx=8, so one product is bounded by 2^14 = 16384:

   cell k   m = 6-k   max r[k] = m*16384   min r[k] = -m*16256   W(k)
     5         1             16384              -16256            16
     4         2             32768              -32512            17
     3         3             49152              -48768            17
     2         4             65536              -65024            18
     1         5             81920              -81280            18
     0         6             98304              -97536            18

   The uniform width that holds every cell is max W(k) = W(0) = 18.

   The "+1" inside the log matters.  The familiar shorthand
   ceil(log2(m * 2^14)) + 1 gives 15, 16, 17, 17, 18, 18 and is one bit short
   at m = 1, 2 and 4 — exactly where m * 2^14 is itself a power of two and the
   positive extreme lands on it.  Sizing cell 5 at 15 bits overflows on the
   single input pair c[5] = x[n] = -128.
```

**Why the widths do not taper, since 2026-10-05.** A carry-save pair's halves
are not individually bounded — only their sum is — so a cell cannot sign-extend
a narrower neighbour's pair into its own width: each half's extension is right
only for the sum, not for the halves. Arithmetic modulo `2^W` across the chain
is exact precisely because one `W` covers every sum ([[FIR-EXACT-001]]). So the
default is uniform again, at 18 bits rather than the 32 it was until 2026-09-18,
and it costs flip-flops: two 18-bit registers per cell, 216 bits against the
tapered option's 104 ([[CON-RES-001]]). [[D-0014]] is the decision and records
what bought them back.

**The tapered default, 2026-09-18 to 2026-10-05.** [[Q-005]] asked for one
synthesis point with both of the then-options built, and the ratio was decisive:
the critical path fell from 1.285 ns to 0.838 ns pre-layout (1.53x), the
flip-flop count from 241 to 153, the mapped area from 449.9 µm² to 355.6 µm²
([[D-0009]]). Those figures describe a cell with a carry-propagate adder, which
the block no longer has; they stay true of that cell and are not a statement
about this one. The shorter carry chain tapering bought is what [[D-0014]]
removed from the path altogether.

**Closed by a sweep, 2026-12-15** ([[D-0034]]). Both points were built from
one commit and routed at 113 ps: `W = 18` at 861 µm², 3.887 pJ and 112.1 ps,
the reference [[CON-OBJ-001]] scores from, and `W = 32` at 898 µm², 4.102 pJ
and 142.9 ps, which breaks [[CON-TIME-001]] by 30 ps. The objective ranks only
what the caps admit, so `W = 32` is not scored and `W = 18` is the width; at
the objective's rates the explore point would have cost +82 % of area even
with the cap waived. Since then the clause is `level=must status=stable`:
`explore=32` stays as the point that was measured and rejected, and a change
of width at the defaults is a change to this clause with a decision behind it.
At other values of [[PRM-TAPS-001]] or [[PRM-WIDTH-001]], which are still
open, the width is `W(0)` of the formula above, the narrowest that holds every
sum; the sweep was made at their defaults and is not a measurement of any
other point.

Note that every width this clause has admitted satisfies [[FIR-RANGE-001]]
exactly: each holds every `r[k]`, so none changes a result. That is not only an
argument — it is measured. The tapered netlist was run against the oracle over
[[VER-GOLD-001]]'s full stimulus and matched on 6 499 015 of 6 499 015 results
with no mismatch, and the carry-save one is held to the same oracle by the same
tests.

## Power-grid IR drop {#CON-IR-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-TECH-001 -->

The routed layout's power grid MUST keep the worst-case voltage drop on every
supply net within these fractions of the nominal supply (VDD) of the corner it
is analysed at. The ground net's rise above 0 V is held to the same fraction of
VDD.

```text ndf:normative
static IR drop      5 %    of VDD, worst case per net, vectorless
dynamic IR drop    10 %    of VDD, worst case per net, from switching activity
```

The static row is checked on every routed layout against the power-grid
analysis that the place-and-route flow's final report runs (the `ir-em`
stage; `design.yaml`'s `ir-limit:` points it at this clause). The dynamic
row is stated and not yet measured: no analysis here is driven by switching activity, and the stage
reports PARTIAL for that reason. Both figures are the usual physical-design
budget, set for every design in this repository on 2026-12-09 (the harness
tree's D-0038).

[[Q-013]] records that this design's base layout is over the static row.

## What a figure is worth in another: the exchange rate {#CON-OBJ-001}
<!-- ndf: kind=objective level=should layer=L1 status=draft since=0.1 refines=CHR-GOAL-001
     depends-on=CON-TIME-001,CON-PWR-001,CON-TECH-001
     rates=area:1,energy:1,period:3 reference=area:861,energy:3.887,period:112.14 -->

The clauses above are caps, each on its own: [[CON-TIME-001]] bounds the
period, [[CON-RES-001]] the structure, and [[CON-PWR-001]] says how energy is
measured without bounding it. None of them says what one figure is worth in
another, so between two layouts that both meet every cap, one smaller and the
other faster, the tree had no answer. This clause is that answer. Among
implementations that meet every cap, the one with the lower score SHOULD be
preferred, where a percent of each figure is worth this many percent of area:

```text ndf:normative
figure    rate   what it is                                       reference
area      1      post-route design area                           861 µm²
energy    1      energy per accepted sample, annotated from a     3.887 pJ
                 simulated trace (CON-PWR-001): power x period
period    3      achieved clock period, 10^6 / post-route Fmax    112.14 ps

score  =  sum over the figures of  rate x 100 x ln(figure / reference)
          in percent of area; 0 at the reference, lower is better
```

A layout that breaks a cap is not scored, however well it would score: the
objective ranks what the caps admit and never trades against one. A run that
lacks one of the three figures is not scored either, rather than scored on
the two it has. The reference is the layout of [[D-0032]] (113 ps), the
design as it stands; it fixes where zero is and nothing else, because the
difference of two runs' scores does not depend on it.

The rates are the user's ([[D-0033]]). Period weighs three times what area
and energy do because the design exists to be fast ([[CHR-GOAL-001]]): each
kept step of the iteration log from I0 to I13 scores as a gain or as noise
at these rates. They were chosen per design, because a rate is a requirement
and needs a source, not a default.

The score's noise is the rates applied to each figure's own floor
(`noise.yaml`): post-route area moves 0.46 % and Fmax 4.4 % between runs
that differ only in their names, so a period change alone is below the
floor up to about 13 % of area. Energy has no floor measured yet, so no
difference between two routed runs is yet a claim (`scripts/noise.py
objective`).
