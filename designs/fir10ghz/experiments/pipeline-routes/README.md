# Pipelining routes to 250 ps — measured before one is chosen

**The question.** The user asked for `fir6_top` at **4 GHz** — a 250 ps period
at [`CON-TECH-001`](../../ndf/40-constraints/constraints.md)'s technology — and
released the clause every faster route had stepped around:
[`FIR-LAT-001`](../../ndf/20-behavior/filter.md)'s one-cycle latency may move,
up to twenty cycles (TODO #124). The carry-save structure of
[`D-0014`](../../ndf/decisions/D-0014.md) walls at about 350 ps
([clock sweep](../clock-sweep/README.md): 300 ps asked, 350 ps achieved), and
[`arith-routes`](../arith-routes/README.md) showed that no synthesis option moves
a structure's wall. So 250 ps is design work, and this is the measurement that
comes before it, as #117's was before #118:

1. **Which route closes 250 ps, with how much margin, at how many cycles and
   what area?** Twenty cycles is a ceiling, not a target; the route to take is
   the one that closes with margin at the *fewest* cycles.
2. **What binds at 250 ps on each route** — the path, named — so that the next
   cut is chosen on a measurement rather than a guess.
3. **Does the direct form beat the transposed one once latency is free?** It
   trades the broadcast net for a six-input tree and gives up
   [`D-0001`](../../ndf/decisions/D-0001.md)'s reason for the transposed form,
   so it is measured against it rather than assumed either way.

It is an experiment and not a change: `mac_cell.py` and `fir6_top.py` are
untouched, nothing here re-targets anything, and every route would move clauses
before it could be adopted (#124b).

## Method

```sh
scripts/experiment.py run fir10ghz/pipeline-routes                       # 12 routes x 5 targets
scripts/experiment.py run fir10ghz/pipeline-routes -- --targets 250      # every route, one target
scripts/experiment.py run fir10ghz/pipeline-routes -- --points s2o@250   # one layout
scripts/experiment.py run fir10ghz/pipeline-routes -- --reuse            # keep finished layouts
```

Each point is `<route>@<target ps>`: a probe RTL [`gen.py`](gen.py) writes, and
the period the design's own `constraint.sdc` is swapped to, the 20 % I/O delays
scaling with it as under `pnr.sh --clock-ns`. Same `config.mk`, same corner —
setup at TT, hold at FF — same utilisation. **Every layout gets its own ORFS
work tree** under `build/experiments/pipeline-routes/<route>/pnr/`, so the
design's own layout and the sweeps' variants are never opened.

**The routes are option sets over one generator**, so that every combination
the TODO names is one word. Cycles of latency in brackets; `L` is the whole
probe's latency, the one-cycle design being `cs`.

| Route | What moves | L |
| --- | --- | ---: |
| `cs` | nothing — the design as D-0014 left it, for the wall | 1 |
| `p` | the output adder `s[0] + k[0]` as an 18-bit Sklansky prefix adder [+0] | 1 |
| `o` | `y_data`/`y_valid` registered on departure [+1] | 2 |
| `io` | and `x_data`/`x_valid`/`c_in`/`c_shift` registered on arrival [+1] | 3 |
| `s2` | the cell's tree in two stages: the product rows and two 3:2 layers before a register, the upstream pair and three layers after [+1] | 2 |
| `s2p` | `s2` with the prefix adder | 2 |
| `s2o` | `s2` with the output register | 3 |
| `s2io` | `s2` with registers on every port | 4 |
| `s3o` | the tree in three stages — two layers, two layers, then the pair and two layers — with the output register [+2, +1] | 4 |
| `s3io` | `s3o` with registers on every port | 5 |
| `d` | **direct form**: a tap delay line, six products into one tree in four stages (2 layers per tap, then 3, 2, 2 over the 24 rows), a ripple-adder stage, the output register | 6 |
| `dp` | `d` with the prefix adder folded into the last tree stage | 5 |

The stage cut in every cell is the same cut, which is [`D-0009`](../../ndf/decisions/D-0009.md)
(a)'s condition: uniform, it delays the output and does not disturb
[`MAC-REC-001`](../../ndf/10-architecture/chain.md)'s recurrence, so the whole
chain costs one cycle per cut and not one per cell. The pipeline free-runs
with a valid bit beside the data; the chain's state still moves exactly once
per accepted sample, on the delayed valid; `y_valid` is `x_valid` delayed `L`.

**Every probe is simulated before it is placed.** [`tb.v`](tb.v) runs it
against the emitted RTL cycle by cycle — 60 000 cycles, samples and
coefficients forced to −128 and +127 one time in eight each, coefficient shifts
and idle cycles interleaved, reset three times — through a delay line `L−1`
deep on the reference's output that a reset flushes, so results in flight on
both sides are dropped together. A single mismatch stops the run.

**The direct form is a different behaviour under a coefficient change, and the
bench says so.** The transposed chain keeps old-coefficient products in the
partial sums already in flight, so the five results after a shift mix old and
new coefficients; the direct form applies the new coefficients to the whole
history at once. The bench masks exactly those five results for the direct
probes and runs them a second time with shifts 1/128 of cycles, so most results
count; the arithmetic is held to on every other result. Adopting the direct
form would therefore move [`IO-COEF-002`](../../ndf/30-interfaces/streaming.md)/`IO-COEF-003`
as well as `DEF-TRANSPOSED-001` and `D-0001`.

**Per point, the table records** the achieved period (`target − setup slack`,
the clock sweep's arithmetic, so a miss is still on the table at the period it
can be clocked), slack, area, instance count, flip-flops counted on the routed
netlist, latency, hold slack, the router's DRC count, and the worst setup
path's two ends read off `6_finish.rpt`. No power: `power.sh` drives the
design's own harness at the design's own latency against a layout under
`build/pnr`, which no probe satisfies; the energy column waits for the
implementation's run (#124e).

## RESULT

**Measured 2026-10-13** at `e5ac37e` (TODO #124a, worktree `todo-124`), ASAP7 TT
with hold at FF, twelve routes at five targets over the `build/fir6_top.v` a
cold `flow.sh --to rtl` emitted from the carry-save cell of D-0014. Every probe
matched the emitted RTL on every result the bench produced — 37 318 results
for the one-cycle probes, down to 37 308 at five cycles, and 14 956 plus 35 217
(shifts rare) for the direct form. Every one of the **60 layouts routed with 0
DRC violations and no hold violation**. Area is ORFS's instance area; flops are
its sequential-cell count, which prunes cell 5's constant bits (248 on the
design's own structure, where D-0014 counts 265).

**Five routes close 250 ps. `s2o` is the one to take.**

| Route | L | Target | Achieved | Slack | Area | Flops | Binds at this target |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `cs` | 1 | 250 | 333 ps | −83 ps ✗ | 367 µm² | 248 | cell 0's pair → output adder → `y_data` port |
| `p` | 1 | 250 | 382 ps | −132 ps ✗ | 359 µm² | 248 | the same, through the prefix adder |
| `o` | 2 | 250 | 323 ps | −73 ps ✗ | 370 µm² | 267 | `c[k]` → AND → five 3:2 layers → `s[k]` |
| `io` | 3 | 250 | 337 ps | −87 ps ✗ | 369 µm² | 285 | the registered `x_data` → broadcast → five layers → `s[k]` |
| `s2` | 2 | 250 | 321 ps | −71 ps ✗ | 429 µm² | 489 | cell 0's pair → output adder → `y_data` port |
| `s2p` | 2 | 250 | 388 ps | −138 ps ✗ | 424 µm² | 489 | the same, through the prefix adder |
| **`s2o`** | **3** | **250** | **223 ps** | **+27 ps** | **430 µm²** | **508** | `s[0]` → output adder → the output register |
| `s2io` | 4 | 250 | 223 ps | +27 ps | 441 µm² | 526 | the same |
| `s3o` | 4 | 250 | 235 ps | +15 ps | 489 µm² | 677 | the valid bit `v2` → 199 state-register enables |
| `s3io` | 5 | 250 | 224 ps | +26 ps | 498 µm² | 695 | `s[0]` → output adder → the output register |
| `d` | 6 | 250 | 229 ps | +21 ps | 408 µm² | 579 | the last two rows → ripple adder → the output register |
| `dp` | 5 | 250 | 318 ps | −68 ps ✗ | 397 µm² | 545 | the last tree stage with the prefix adder folded in |

**And at the targets around it** — the best period a route reaches across
the five targets is its wall. `✓`/`✗` is whether the target closed; the number
is the achieved period.

| Route | L | 300 | 275 | 250 | 225 | 200 | Wall | Area at 250 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cs` | 1 | 346 ✗ | 341 ✗ | 333 ✗ | 329 ✗ | 326 ✗ | ~326 ps | 367 µm² |
| `p` | 1 | 395 ✗ | 388 ✗ | 382 ✗ | 378 ✗ | 375 ✗ | ~375 ps | 359 µm² |
| `o` | 2 | 321 ✗ | 322 ✗ | 323 ✗ | 323 ✗ | 322 ✗ | ~322 ps | 370 µm² |
| `io` | 3 | 340 ✗ | 340 ✗ | 337 ✗ | 341 ✗ | 337 ✗ | ~337 ps | 369 µm² |
| `s2` | 2 | 336 ✗ | 327 ✗ | 321 ✗ | 322 ✗ | 311 ✗ | ~311 ps | 429 µm² |
| `s2p` | 2 | 395 ✗ | 394 ✗ | 388 ✗ | 381 ✗ | 381 ✗ | ~381 ps | 424 µm² |
| **`s2o`** | **3** | 258 ✓ | 259 ✓ | **223 ✓** | 217 ✓ | 204 ✗ | **~204 ps** | **430 µm²** |
| `s2io` | 4 | 252 ✓ | 254 ✓ | 223 ✓ | 218 ✓ | 202 ✗ | ~202 ps | 441 µm² |
| `s3o` | 4 | 246 ✓ | 244 ✓ | 235 ✓ | 213 ✓ | 213 ✗ | ~213 ps | 489 µm² |
| `s3io` | 5 | 241 ✓ | 244 ✓ | 224 ✓ | 203 ✓ | 193 ✓ | <193 ps | 498 µm² |
| `d` | 6 | 226 ✓ | 227 ✓ | 229 ✓ | 208 ✓ | 200 ✗ | ~200 ps | 408 µm² |
| `dp` | 5 | 323 ✗ | 321 ✗ | 318 ✗ | 325 ✗ | 322 ✗ | ~318 ps | 397 µm² |

For reference, the design as it stands closes its own 400 ps with +16 ps at
327 µm² (D-0014); `cs@250` is that structure asked for 250 ps.

### 1. What binds at 250 ps, route by route

**The output path cannot close at 250 ps whatever the adder is, so the output
register is not optional.** With propagated clocks, cell 0's registers are
clocked about 70–75 ps after the port's ideal edge and the port's required
time is 200 ps (20 % output delay), so the adder, its launch and the output
buffer have about 125 ps between them: the measured output path takes 320 ps
(`cs`, `s2`). That is the wall of every route without `oreg`, and it is why the
one-cycle structure stops at ~326 ps whatever the target asks. The same
insertion delay works the other way on the inputs — the sample path from the
port *gains* it — which is why the registered-input routes (`io`, `s2io`) are
no faster than their unregistered twins and `io`'s sample path, now launched
from a register, is longer (337 ps) than `o`'s (322 ps). **Registers on the
inputs buy nothing at this period** and cost a cycle.

**The one-stage tree from a register is 322 ps, so it must be cut.** `o`
removes the output path and lands on the coefficient path, `c[k]` → AND →
five 3:2 layers → `s[k]`, at 322 ps at every target — the tree's own depth.
One cut suffices: `s2o` registers the four rows left after the product rows'
second layer, and the last stage — those four rows, the upstream pair, three
layers — closes 250 ps with margin to spare.

**The prefix adder is worse than `+`, by 60–70 ps, everywhere it appears.**
`p`, `s2p` and `dp` are each slower than their `+` twin. ORFS's `extract_fa`
turns the generate/propagate pairs of a hand-written Sklansky adder into
`HAxp5` half-adder cells, the weakest cell in the library, and the mapped
result is a 210 ps chain where yosys's own `$alu` mapping of `+` makes 140–
180 ps. The structural intent does not survive synthesis; writing the adder
out by hand is not a lever here.

**A third stage buys nothing.** `s3o` closes 250 ps with *less* margin than
`s2o` (+15 against +27) at 14 % more area and 169 more flip-flops, because
the paths it shortens were not the ones binding: at 250 ps `s3o` lands on the
valid bit's fan-out to the 199 state-register enables, and at 200 ps on the
same net, 9 ps worse than `s2o`. `s3io` is the only route that closes 200 ps
(+7 ps), at five cycles and 498 µm² — the twenty-cycle budget's shape: two
more cycles for 20 % more frequency.

**The direct form closes 250 ps and does not beat the transposed one.** `d`
closes with +21 ps at 408 µm² — 5 % less area than `s2o`, the fewest cells of
any closing route — but at six cycles, with less margin, and with its wall at
200 ps where `s2o`'s is 204: the broadcast net was never the limit, and the
six-input tree over 24 rows needs four stages where the chain needs one cut.
It is also a different behaviour under a coefficient change (above), which no
transposed route is. Folding the prefix adder into its last stage (`dp`) misses
every target.

### 2. Where `s2o`'s margin sits

Every endpoint's slack on the routed layout, grouped by what it ends in
(`report_checks -format end` on `6_final.odb`):

| Path class | at 250 ps | at 225 ps | at 200 ps |
| --- | ---: | ---: | ---: |
| `s[0]`/`k[0]` → 18-bit adder → output register (18 endpoints) | **+27 ps** | +8 ps | +6 ps |
| the four registered rows + the upstream pair → three layers → `s[k]`/`k[k]` (199) | +41 ps | +16 ps | **−4 ps** |
| `x_data` port → broadcast → AND → two layers → the stage registers (240) | +61 ps | +33 ps | +14 ps |
| the valid chain (3) | +102 ps | +74 ps | +69 ps |
| `c[k]` → AND → two layers → the stage registers (48) | +116 ps | +110 ps | +90 ps |

At 250 ps the output adder binds, with the recurrence stage 14 ps behind it
and the sample stage 34 ps behind that. At 200 ps all three meet within 18 ps
of each other: the pipeline is balanced, and its wall is the structure's, not
one stage's. The output adder's 177 ps of logic includes a 58 ps `HAxp5`
driving fan-out 6 that repair did not size — the first thing an implementation
could still recover, if 11 % is judged thin (Q-010).

### 3. The recommendation

**`s2o`: one cut in the cell's tree, after the product rows' second 3:2 layer,
and `y_data`/`y_valid` registered on departure. Latency `L = 3`.** It closes
250 ps with **+27 ps (11 %) at 430 µm² and 508 flip-flops** — against the
design's own +16 ps (4 %) at 400 ps today — holds down to 225 ps (+8 ps), and
misses 200 ps by 4 ps. Of the five routes that close, it has the fewest cycles;
`s2io` matches its margin for one more cycle and 3 % more area, `s3o` and
`s3io` cost one and two more cycles for no margin at 250 ps, and `d` saves 5 %
area for three more cycles and 6 ps less margin. By the rule #124a set — most
margin at the fewest cycles and least area, fewer cycles between two that
close — `s2o` is the route, and it is the cheapest in cycles that any route
can be: the output register and one tree cut are each individually necessary
(§1), and together they are sufficient.

What it costs, for #124b's record: +2 cycles of latency on
[`FIR-LAT-001`](../../ndf/20-behavior/filter.md) (three in place of one);
**+243 flip-flops** (the 24 registered rows, pruned to their live bits, plus
19 on the output), which is where the 31 % area over the 400 ps design goes
(430 against 327 µm²; the tree itself is unchanged); the pipeline's valid bit
beside the data; and the clause moves #124b lists.

**What the tree says about the ceiling.** The user's twenty cycles are not
needed and not useful: at 250 ps the third cycle is the last one that buys
anything, and `s3io` shows that two more cycles buy about 20 % more frequency
(200 ps), beyond which the recurrence stage, the output adder and the sample
stage all bind together and the next gain is a shorter adder or a faster
flop, not another register.

## What the numbers are worth

One layout per point, ORFS's own numbers, unchecked — no LVS, no independent
DRC beyond the router's, no gate-level simulation of the routed netlist, no
power. The probes are equivalent to the emitted RTL by simulation over one
random stimulus, not by proof, and the direct form's equivalence holds only
outside the five results after a coefficient shift, by construction. The
achieved period is not monotone in the target (`s2o` reaches 258 ps when asked
for 300 and 259 when asked for 275), so a route's wall is the best of its five
points and is good to about 10 ps. That is enough to rank the routes and size
the prize; the numbers a clause would state belong to the implementation's
own run.
