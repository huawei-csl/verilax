# Arithmetic routes past the period wall

**The question.** The [clock sweep](../clock-sweep/README.md) found that
`fir6_top` stops getting faster at about **551 ps**, whatever the constraint
asks for, and [`D-0013`](../../ndf/decisions/D-0013.md) moved
[`CON-TIME-001`](../../ndf/40-constraints/constraints.md) to 600 ps on that
evidence. The user's instruction of 2026-09-28 left the other half open: *"later,
we might want to apply architectural changes to reach higher frequency"* (TODO
#117). So:

1. **What is the wall made of?** Not in general terms — the routed critical path.
2. **Does any synthesis option move it?** They cost nothing to adopt, so they get
   measured first.
3. **Which RTL restructurings move it, how far, and at what area?** And, since
   [`FIR-LAT-001`](../../ndf/20-behavior/filter.md)'s one-cycle latency is the
   clause that closed the obvious route ([`D-0009`](../../ndf/decisions/D-0009.md)),
   only routes that keep it.

> **Adopted 2026-10-05.** The user took the carry-save route at 400 ps (TODO
> #118, [`D-0014`](../../ndf/decisions/D-0014.md)). `mac_cell.py` now builds
> the `cs` structure in this probe's row order, and the implementation closes
> 400 ps with **+16 ps at 327 µm²** against `cs@400`'s +18 ps at 323 µm². The
> text below describes the experiment as it was run, before that.

It is an experiment and not a change: the design's `mac_cell.py` is untouched,
nothing here re-targets anything, and both restructurings would move clauses
before they could be adopted (§4).

## Method

```sh
scripts/experiment.py run fir10ghz/arith-routes                              # 12 layouts, ~7 min at 5 x 8 cores
scripts/experiment.py run fir10ghz/arith-routes -- --points cs@400,fused@600  # a few
scripts/experiment.py run fir10ghz/arith-routes -- --reuse                   # keep finished layouts
```

Each point is `<name>@<target ps>`: an RTL, the ORFS variables it is built with,
and the period the design's own `constraint.sdc` is swapped to (the 20 % I/O
delays scale with it, as under `pnr.sh --clock-ns`). Same `config.mk`, same
corner — setup at TT, hold at FF — same utilisation.

| Name | RTL | ORFS variables |
| --- | --- | --- |
| `base` | `build/fir6_top.v` as the `rtl` stage emits it | defaults |
| `wrap` | same | `SYNTH_WRAPPED_OPERATORS=1` (Booth `$macc`, Han-Carlson `$alu`) |
| `swap` | same | `SWAP_ARITH_OPERATORS=1` (the same, and repair may swap architectures) |
| `noadd` | same | `ADDER_MAP_FILE=` (no `extract_fa` → `FAx1` mapping) |
| `fused` | [`gen.py fused`](gen.py) | defaults |
| `cs` | [`gen.py cs`](gen.py) | defaults |

`wrap` and `swap` need `OPENROAD_HIERARCHICAL=1` as well, which ORFS insists on;
the runner sets it.

**Every layout gets its own ORFS work tree** under
`build/experiments/arith-routes/<rtl>/pnr/`, so the design's own layout, its
`pnr.txt` and the clock sweep's variants are never opened.

**The two probes are simulated before they are placed.** [`tb.v`](tb.v) runs
each one against the emitted RTL cycle by cycle — 60 000 cycles, samples and
coefficients forced to −128 and +127 one time in eight each, coefficient shifts
and idle cycles interleaved, reset three times — and a single mismatch stops the
run. The bench has caught a real bug: the first `gen.py` wrote `{W{1'b0}} | ~x`,
which Verilog widens *before* inverting, and every cycle mismatched.

## RESULT

**Measured 2026-09-28** on TODO #117's branch, at a commit no history on `main` keeps
(its design tree is `main`'s `29464ab`; the experiment landed as `9604aed`), ASAP7 TT with hold at FF, over the `build/fir6_top.v`
a cold `flow.sh --to rtl` emitted there — byte-identical to the RTL the clock
sweep measured. Both probes matched the emitted RTL on all **37 318** results the
bench produced. Every layout routed with **0 detailed-route DRC violations** and
no hold violation.

| Point | Achieved | Slack | Area | Instances |
| --- | ---: | ---: | ---: | ---: |
| `base@450` | 562 ps | −112 ps ✗ | 388 µm² | 3570 |
| `wrap@450` | 561 ps | −111 ps ✗ | 445 µm² | 4349 |
| `swap@450` | 568 ps | −118 ps ✗ | 501 µm² | 4861 |
| `noadd@450` | 513 ps | −63 ps ✗ | 617 µm² | 5607 |
| `fused@600` | 544 ps | +56 ps | **296 µm²** | 2767 |
| `fused@450` | 473 ps | −23 ps ✗ | 336 µm² | 3140 |
| `fused@400` | 473 ps | −73 ps ✗ | 349 µm² | 3238 |
| `cs@600` | 442 ps | +158 ps | 319 µm² | 2905 |
| `cs@450` | 405 ps | +45 ps | 320 µm² | 2916 |
| `cs@400` | **382 ps** | **+18 ps** | 323 µm² | 2943 |
| `cs@350` | 357 ps | −7 ps ✗ | 336 µm² | 3082 |
| `cs@320` | 351 ps | −31 ps ✗ | 348 µm² | 3168 |

For reference, the design as it stands: **585 ps at the 600 ps target,
358 µm²** ([`CON-TIME-001`](../../ndf/40-constraints/constraints.md)), and
562 ps at the 450 ps target in the clock sweep — which `base@450` reproduces to
the picosecond and the µm².

### 1. The wall is two ripple adders in series

The 600 ps base layout's worst path (`build/pnr/reports/…/base/6_finish.rpt`),
from `x_data[2]` to cell 1's accumulator bit 16, reads:

```text
120 ps   input external delay (20 % of the period, CON-TIME-001)
 33 ps   input buffer + the fan-out-6 broadcast
 17 ps   the partial-product AND
215 ps   the multiplier's FA array — four FAx1 and an HA deep
113 ps   the multiplier's own final adder — an AO21/OA21 ripple carry chain
138 ps   the accumulate adder — a second HA/OR/OA21 ripple chain
```

Two carry-propagate adders stand one behind the other, together 251 ps — 40 %
of the period. That is the structure `D-0013` called the wall, stated at the
level where it can be changed: the emitted RTL writes `p = c*x` and then
`sext(p) + r_up`, and ORFS maps the two operators separately. `extract_fa` then
turns each adder into `FAx1`/`HA` cells with a ripple carry, which is why the
chains are ripple and not the Kogge-Stone that `synth`'s `-extra-map` asks for.

**The input budget is not the wall.** The worst register-to-register path — the
coefficient path — has +35 ps where the input path has +15 ps, so the 20 %
input delay costs about 20 ps of the 585.

**Nor is the 16×16 multiply the emitted RTL spells.** pyCircuit writes the 8×8
signed product as a 16×16 unsigned multiply of sign-extended operands
(`pyc_sext_9 * pyc_sext_10`), which looks like twice the partial products. It is
not: a probe with the same file rewritten as `$signed(8b) * $signed(8b)`
synthesised to the **identical** netlist, cell for cell, and routed to the same
slack. Yosys narrows it already.

### 2. No synthesis option moves it

Booth multipliers with prefix adders (`wrap`) and operator swapping during
repair (`swap`) land at 561 and 568 ps — the base's 562 ± 6 ps — and cost 15 %
and 29 % more area. Dropping the full-adder mapping (`noadd`) is the only option
that moves the period, by 49 ps to 513 ps, and it costs **59 % more area**.
Retiming (`SYNTH_RETIME_MODULES`) is not measured, because it cannot help this
path: it starts at a port and ends at the first register, so there is nothing
upstream of the register to move, and moving the register downstream adds a
cycle of latency. TODO #117 called retiming the cheapest thing to try first; the
path's shape rules it out without a run.

### 3. Two RTL restructurings move it, and both make the block *smaller*

**Fused multiply-accumulate — one carry-propagate adder per cell.** The eight
Baugh-Wooley partial-product rows, their constant correction and `r_up` go into
one tree of 3:2 compressors, and a single adder resolves it. Registers, widths
and tapering are unchanged. **Wall 473 ps**, 78 ps (14 %) below the ~551 ps one; at the 600 ps
target it closes with **+56 ps at 296 µm², 17 % less area than today** — so it
buys the margin [`Q-010`](../../ndf/open/Q-010.md) says 600 ps lacks, for free.

**Carry-save accumulators — one carry-propagate adder in the block.** Each cell
registers its tree's last two rows as a (sum, carry) pair instead of adding
them, and the next cell compresses both into its own tree. The one adder left is
`s0 + k0 → y_data`, after cell 0's registers, and the worst path moves there: at
400 ps it runs from `k0[3]` through that adder to the `y_data[25]` port. **Wall
~351–357 ps**, about 200 ps (36 %) below the ~551 ps one. **It closes 400 ps with +18 ps at 323 µm²** —
2.5 GS/s, and still 10 % less area than the 600 ps design today — and it closes
450 ps with +45 ps (10 %) at 320 µm².

Both come in smaller because the hand-written compressor trees map onto `FAx1`
cells more economically than ORFS's mapping of a multiplier followed by an
adder; the carry-save design pays for 112 extra flip-flops (216 accumulator bits
against the tapered 104) and is still smaller.

### 4. What each would move, before it could be adopted

Neither touches [`FIR-LAT-001`](../../ndf/20-behavior/filter.md): `y_valid` and
`y_data` still arrive the cycle after the sample. Both touch other clauses:

| Clause | Fused | Carry-save |
| --- | --- | --- |
| [`MAC-CELL-001`](../../ndf/10-architecture/chain.md) — four elements, `p = c*x` then `s = sext(p) + r` | the multiplier and adder become one multiply-add; `p` no longer exists as a signal | and the accumulator register becomes a pair |
| [`ARCH-BLOCK-001`](../../ndf/10-architecture/chain.md) — exactly three things | — | a fourth: the adder that forms `y_data` |
| [`PRM-ACCW-001`](../../ndf/40-constraints/constraints.md) — tapered default | — | uniform 18 bits; a carry-save pair cannot be sign-extended half by half |
| [`CON-TIME-001`](../../ndf/40-constraints/constraints.md) — the path list | the sample path loses a term | rewritten: the output adder becomes a path, the sample path ends in a compressor |
| [`CON-RES-001`](../../ndf/40-constraints/constraints.md) — area | restated | restated |

Both also need the multiplier written out bit by bit in `mac_cell.py`, as
`gen.py` writes it: `pyc.mul` is same-width and truncating, so pyCircuit has no
spelling for "8×8 signed into a shared tree". TODO #118 (carry-save) and #119
(fused) hold the two implementations; which one, and at what target period, is
the user's call.

**A clause inaccuracy the path exposed.** `CON-TIME-001` says every path it
lists starts at a register output. The dominant one starts at the `x_data`
port with a 120 ps external delay. Correcting it belongs with whichever of #118
or #119 rewrites that path list.

## What the numbers are worth

One layout per point, ORFS's own numbers, unchecked — no LVS, no independent
DRC beyond the router's, no gate-level simulation of the routed netlist, no
power. The probes are equivalent to the emitted RTL by simulation over one
random stimulus, not by proof. That is enough to rank the routes and size the
prize; the numbers a clause would state belong to the implementation's own run.
