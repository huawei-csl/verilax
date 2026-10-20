# Deeper pipelines toward 100 ps — measured before one is kept

**The question.** fir10ghz's target is a **100 ps** period at ASAP7 TT, latency
up to twenty-five cycles ([D-0016](../../ndf/decisions/D-0016.md), TODO #130).
The design as forked (`s2o`, `L = 3`) asked for 100 ps reaches 204.70 ps
(I1 in [`ITERATIONS.md`](../../ITERATIONS.md), TODO #130c), and two
register-to-register paths bind within 2 ps of each other: the output adder
and the accumulate stage. So the first architectural step (TODO #130d1) has to
move both, and the question is:

1. **Which cuts move the register-to-register wall furthest per cycle of
   latency and per µm²** — the rule #130d gives for choosing between steps?
2. **What binds next on each**, by path class, so the step after this one is
   chosen on a measurement.

The port paths are not asked about: at 100 ps none can close as
[`CON-TIME-001`](../../ndf/40-constraints/constraints.md) states its I/O delays,
and that is [Q-012](../../ndf/open/Q-012.md), the user's question. Every probe
here has the output register, and its `y_data`/`y_valid` class is reported but
does not rank a route.

## Method

```sh
scripts/experiment.py run fir10ghz/deep-routes                          # every route at 100 ps
scripts/experiment.py run fir10ghz/deep-routes -- --routes s3o_a2,l4_a3 # some routes
scripts/experiment.py run fir10ghz/deep-routes -- --points s3o_a3@175   # one layout
scripts/experiment.py run fir10ghz/deep-routes -- --reuse               # keep finished layouts
```

[`pipeline-routes`](../pipeline-routes/README.md)' method, with its generator
extended. Each route is a hand-written `fir6_top` that [`gen.py`](gen.py)
writes from four choices — the product tree's cuts (`sched`), whether the
product is resolved to one row by a pipelined adder of its own before the
accumulate stage (`pcpa`), how many stages the output adder is split over
(`ostg`), and whether every register carries the synchronous reset pyCircuit's
`pyc_reg` gives it (`rst=all`) or only the state and valid bits do
(`rst=state`, not expressible in pyCircuit today; there to price the reset).
Every probe is the transposed chain of D-0001 with its recurrence intact: the
cuts are the same in every cell, so each costs one cycle for the whole chain.

[`tb.v`](tb.v) simulates every probe against the emitted RTL before it is
placed — 60 000 cycles, corner samples and coefficients, shifts, idles, three
resets — at the probe's own latency against the reference's (`REFLAT=3`, the
bench pipeline-routes used assumed 1). Every layout runs in its own ORFS work
tree with the design's `config.mk` and its SDC at the target period. After
each, [`ends.tcl`](ends.tcl) reads every endpoint's setup slack off
`6_final.odb` and [`ends.py`](ends.py) classes them by the stage they end —
`<route>/<point>.classes.tsv` — with the worst path into each class printed in
full in the point's `ends.log`.

## RESULT

**Measured 2026-10-20** at `5e99167` (worktree `todo-130d1`, TODO #130d1),
ASAP7 TT with hold at FF, against the `build/fir6_top.v` a cold `flow.sh --to
rtl` emitted at that commit (`L = 3`). Every probe matched it on every result
the bench produced (37 314 results at `L = 3` down to 37 294 at `L = 12`).
**Every layout routed with 0 DRC and hold met.** Area is ORFS's instance area;
flops are its routed sequential-cell count.

| Route | sched | pcpa | ostg | L | Target | Achieved | Area | Flops | Binds (reg → reg) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `s2o` | 2 | 0 | 1 | 3 | 100 | 209 ps | 537 µm² | 509 | the pair −108.6, output register −107.8 |
| `s2o_a3` | 2 | 0 | 3 | 5 | 100 | 207 ps | 543 µm² | 567 | the pair −107.0 |
| **`s3o_a2`** | **2,2** | **0** | **2** | **5** | **100** | **175 ps** | **610 µm²** | **708** | first product stage −74.7, output register −73.2, adder stage 1 −71.6, pair −65.8 |
| `s3o_a3` | 2,2 | 0 | 3 | 6 | 100 | 173 ps | 620 µm² | 737 | first product stage −72.5, adder stage 2 −63.7, pair −62.9 |
| `s3o_a3` | 2,2 | 0 | 3 | 6 | 175 | 191 ps | 554 µm² | 737 | the pair (the enable net) −15.5 |
| `s3o_a4` | 2,2 | 0 | 4 | 7 | 100 | 172 ps | 633 µm² | 764 | the pair −72.0 |
| `l4_a3` | 1,1,1,1 | 0 | 3 | 8 | 100 | 168 ps | 852 µm² | 1257 | adder stage 2 −67.9, pair −62.3 |
| `l4_a6` | 1,1,1,1 | 0 | 6 | 11 | 100 | 167 ps | 879 µm² | 1344 | the pair −63.5 |
| `l4c2_a3` | 1,1,1,1 | 2 | 3 | 10 | 100 | 191 ps | 986 µm² | 1512 | the product's adder, stage 2 −90.7 |
| `l4c2_a3n` | 1,1,1,1 | 2 | 3 | 10 | 100 | 178 ps | 899 µm² | 1507 | the product's adder, stage 2 −78.4 (no data-register reset) |

### 1. What the classes say

**The output adder alone moves nothing.** `s2o_a3` splits it in three and
reaches 207 ps against `s2o`'s 209: the accumulate stage — the stage register
and the upstream pair through three FA layers and the enable/reset `OA211` —
binds 1.6 ps behind where the adder did (I1's finding, now measured).

**A second tree cut with a two-stage adder is the step.** `s3o_a2` cuts the
tree again after four layers, so the accumulate stage is a 4:2 (two layers),
and splits the adder at bit 9: 175 ps, at `L = 5`. Its four reg → reg classes
sit within 9 ps of each other: the first product stage (a coefficient bit
fanning out through an inverter and a buffer to a `NAND2` and two `FAx1`
layers, 125 ps of logic), the adder's two 9-bit halves (each a carry chain of
two `FAx1` and `OA21`/`AND`/`OR` levels, ~120 ps) and the pair (two `FAx1`
layers and the `OA211`, 112 ps). The enable net is no longer on the critical
list (+7 ps). That balance is why a finer adder buys almost nothing: three
stages are 2 ps better (`s3o_a3`), four 3 ps (`s3o_a4`).

**One layer per product stage buys 7 ps for three to six more cycles.**
`l4_a3` / `l4_a6` reduce the product one 3:2 layer per stage (four cuts) and
reach 168 / 167 ps at 852 / 879 µm². What binds is the pair, and not its
arithmetic: the valid bit `v` fanning out to all 199 pair enables through three
buffer levels (~70 ps) ahead of the `NAND2`/`OA211`. **That enable net is the
wall under every structure here at about 163–165 ps**, and the next step has
to distribute or remove it rather than add layers.

**Resolving the product to one row so the loop is one 3:2 layer is worse.**
`l4c2_a3` adds a two-stage 9-bit adder per cell, which then binds at 191 ps,
and costs 986 µm² and 1512 flops. Its reset-less twin `l4c2_a3n` reaches
178 ps: **the synchronous reset pyCircuit gives every register costs about
12 ps on an adder stage** (an `AND2` in front of the D pin, 12–13 ps on every
path above), and 87 µm².

**A relaxed target is repaired less.** `s3o_a3` asked for 175 ps achieves
191 ps where asked for 100 ps it achieves 173: at 175 ps the router leaves the
enable net's fan-out less buffered. A route's wall is the best figure its
points reach, good to ~15 ps, as pipeline-routes found.

### 2. The recommendation, by #130d's rule

| Route | L | Achieved | Moved vs `s2o` | ps per cycle | Area |
| --- | ---: | ---: | ---: | ---: | ---: |
| `s3o_a2` | 5 | 175 | −34 ps | **17** | +73 µm² |
| `s3o_a3` | 6 | 173 | −36 ps | 12 | +83 µm² |
| `s3o_a4` | 7 | 172 | −37 ps | 9 | +96 µm² |
| `l4_a3` | 8 | 168 | −41 ps | 8 | +315 µm² |
| `l4_a6` | 11 | 167 | −42 ps | 5 | +342 µm² |

**`s3o_a2`**: the tree cut twice, every stage two 3:2 layers, the output adder
in two stages, `L = 5`. It moves the wall most per cycle and per µm², and the
next three routes buy 2–8 ps more for one to six more cycles each. Kept as
[D-0017](../../ndf/decisions/D-0017.md) (TODO #130d1).

## RESULT — the enable net at 181.8 ps (TODO #130d2), 2026-10-20

**Measured 2026-10-20** at `843e366` and `ffb60e5` (worktree `todo-130d2`),
against the `build/fir6_top.v` a cold `flow.sh --to rtl` emitted at `4fadc7e`
(`L = 5`, I2) — `gen.py`'s reference latency is now 5. The target had moved to
181.8 ps ([D-0018](../../ndf/decisions/D-0018.md)); `run.sh` takes whole
picoseconds, so the points bracket it. New routes: `s3o_a2e6` / `s3o_a2e12`
(I2's structure with six or twelve registered copies of the enable, each in its
own `(* keep *)` always block so synthesis cannot merge them), `s3o_a3e6`
(copies + a three-stage adder), `s4o_a2e12` / `s4o_a2` (`sched = 1,1,2`). Every
probe matched the emitted RTL, every layout 0 DRC and hold met.

| Route | L | Target | Achieved | Area | Flops | Binds |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `s3o_a2` | 5 | 180 | 182 ps | 546 µm² | 708 | first product stage −1.8 |
| `s3o_a2` | 5 | 181 | 182 ps | 544 µm² | 708 | the pair −0.9 (`v2`) |
| `s3o_a2` | 5 | 182 | 177 ps | 545 µm² | 708 | closes, +5.2 |
| `s3o_a2` | 5 | 185 | 178 ps | 539 µm² | 708 | closes, +7.1 |
| `s3o_a2e6` | 5 | 175 | 176 ps | 555 µm² | 713 | −1.1 |
| `s3o_a2e6` | 5 | 180 | 190 ps | 550 µm² | 713 | the `rst` port −10.2 (reg → reg −0.4) |
| **`s3o_a2e6`** | **5** | **181** | **177 ps** | **545 µm²** | **713** | closes, +4.5: output register, product stage 1, adder stage 1, `y_data` within 3 ps |
| `s3o_a2e6` | 5 | 182 | 175 ps | 544 µm² | 713 | closes, +6.9 |
| `s3o_a2e6` | 5 | 185 | 178 ps | 539 µm² | 713 | closes, +6.5 |
| `s3o_a2e12` | 5 | 180 | 179 ps | 548 µm² | 719 | closes, +0.7 |
| `s3o_a2e12` | 5 | 181 | 177 ps | 550 µm² | 719 | closes, +3.6 |
| `s3o_a3e6` | 6 | 175 | 173 ps | 558 µm² | 742 | closes, +1.5 |
| `s3o_a3e6` | 6 | 181 | 176 ps | 557 µm² | 742 | closes, +5.3 |
| `s4o_a2e12` | 6 | 181 | 188 ps | 665 µm² | 1033 | output register −6.6 |
| `s4o_a2` | 6 | 181 | 188 ps | 659 µm² | 1022 | output register −6.7 |

**The enable net binds I2 at the target, and one copy per cell removes it at no
latency** (−0.9 → +4.5 ps at 181 ps; the pair class from −0.9 to +7.2). Twelve
copies buy nothing over six. A third adder stage buys 1 ps for a cycle; a
one-layer first product stage buys nothing for a cycle and 115 µm², the output
adder binding it. What is left is balanced within 3 ps, so the step taken
(D-0019) is the copies, and — found by routing the implementation, see
`../../ITERATIONS.md` I3p–I3r — an output adder whose carry chains are a third
of `W`. A `(* keep *)` attribute is not available from pyCircuit; the design
gets the same effect from a kept module (`acc_en_reg`, `SYNTH_KEEP_MODULES`).

## What the numbers are worth

One layout per point, ORFS's numbers, the probes equivalent to the emitted RTL
by one random simulation and not by proof. No power. The achieved period is
`target − slack` on a layout repaired against the target, so it is a period the
layout can be clocked at, and it is not monotone in the target (§1).
