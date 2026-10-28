# Glossary — 6-Tap Fixed-Point Systolic FIR

Definitions of the terms of art the rest of the tree uses. These spellings are
canonical; a clause that means one of these things uses the word defined here.

## Tap {#DEF-TAP-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 -->

A **tap** is one term of the transfer function: the pairing of coefficient `c[k]`
with the sample delayed by `k`, contributing `c[k] * x[n-k]` to `y[n]`. The
filter has six taps, indexed `k = 0..5`; tap 0 multiplies the newest sample and
tap 5 the oldest. The **coefficient set** is the ordered sextuple
`c[0], c[1], … , c[5]`, and it is always loaded and replaced whole
([[IO-COEF-001]], [[D-0003]]).

A tap is a term of the arithmetic. The hardware that evaluates it is a cell
([[DEF-CELL-001]]), and the two are numbered alike: cell `k` holds `c[k]`.

## Cell {#DEF-CELL-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 -->

A **cell** is one stage of the chain: a coefficient register, one multiply-add
compressor tree cut twice by stage registers, and an accumulator register pair
holding the cell's partial sum in carry-save form ([[MAC-CELL-001]]). "Stage"
here means a cell of the chain; the part of a cell's tree before its stage
registers is its product stage and the part after them its accumulate stage. The block
has six cells, indexed `k = 0..5` to match the taps. Cell `k` reads the partial
sum of cell `k+1`; cell 5 has no upstream neighbour and cell 0 produces the
result.

Cell numbering runs opposite to the direction data travels: partial sums flow
from cell 5 towards cell 0, so **downstream** means towards cell 0 and towards
the output.

## Accepted sample {#DEF-SAMPLE-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 -->

A sample is **accepted** in a cycle in which `x_valid` is high; the sample index
`n` counts accepted samples from 0, and `x[n]` denotes the value of `x_data` in
the cycle sample `n` was accepted. A cycle with `x_valid` low is an **idle
cycle**: it has no sample index, it MUST leave every coefficient register
unchanged unless `c_shift` is high, and it MUST leave every accumulator unchanged
unless the cycle before it accepted a sample — the accumulation of a sample
happens in the cycle after its acceptance, idle or not ([[FIR-ADV-001]],
[[IO-SAMP-001]], [[D-0015]]).

The sample index is therefore a count of accepted samples, not of clock cycles,
and every clause that writes `x[n]`, `y[n]` or `r[k][n]` indexes it this way.
Wall-clock time enters the specification in exactly one place, [[FIR-LAT-001]].

## Transposed direct form {#DEF-TRANSPOSED-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 -->

The **transposed direct form** is the structure in which the sample is presented
to every cell at once and the accumulation travels, rather than the structure in
which the sample travels down a delay line and the accumulation is formed at one
place. It is the transpose of the direct form in the signal-flow-graph sense:
reverse every edge, exchange source and sink, and a delay line on the input
becomes a delay line on the accumulator ([[ARCH-CHAIN-001]], [[D-0001]]).

A **partial sum** is the value that travels: `r[k][n]` is the contents of cell
`k`'s accumulator after sample `n` has been accepted, and it holds the sum of the
`6-k` taps that have reached it so far ([[MAC-REC-001]]). Partial sums are the
only state the filter carries from one accepted sample to the next, and each one
is a sum of complete products — no partial sum ever holds a half-formed product.
A cell's stage register does hold one, half reduced, for the one cycle between
a sample's acceptance and its accumulation ([[MAC-CELL-001]], [[D-0015]]); it is
the sample in flight, not state, and it is overwritten in the next cycle.

**Retimed one cycle a cell** since 2026-10-28 ([[D-0031]]): the chain here is
the transposed form with one more register on every edge from cell `k+1` to cell
`k` — the sample's and the partial sum's — so the sample is presented to cell
`k` one cycle after cell `k+1` rather than to every cell at once, and a partial
sum's hop takes two registers. That is a cut-set retiming, and it leaves the
form's recurrence over accepted samples exactly as it is ([[MAC-REC-001]]):
the products are of one sample in every cell, and the accumulation still
travels. It changes the cycle each cell does it in, and so the latency
([[FIR-LAT-001]]).

## Drained chain {#DEF-DRAIN-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 -->

The chain is **drained** when the five propagating accumulators `r[1] … r[5]`
hold zero — which they do from the cycle after the last of the draining samples
is accepted, the cycle its accumulation happens in ([[D-0015]]). Cell 0's accumulator is read out as `y` and feeds nothing downstream,
so its value affects no later output and is excluded from the definition.

Five consecutive accepted samples with `x_data = 0` drain the chain, once a
whole load has defined the coefficients since the last reset ([[D-0029]]: an
unloaded coefficient is no number to multiply by zero), and nothing else does: idle cycles MUST leave the accumulators as they are ([[DEF-SAMPLE-001]]),
and since [[D-0028]] a reset leaves them as they are too ([[ARCH-RESET-001]]), so a
drain costs five accepted samples and cannot be had by waiting or by resetting. A
sixth zero sample additionally makes `r[0]` — and hence the next `y` — zero.
Draining is what software does before a coefficient load when it wants a clean
switch rather than the mixed window ([[IO-COEF-002]]), and after a reset and its
load when it wants the zero-padded start-up ([[FIR-RESET-001]]).

## Threshold flavour {#DEF-VT-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 -->

A **threshold flavour** is one of the standard-cell libraries a technology ships
that differ in transistor threshold voltage and in nothing else a design sees.
ASAP7 ships three, named by the suffix on every cell: **RVT** (regular, the
platform default, `..._ASAP7_75t_R`), **LVT** (low, `_L`) and **SLVT**
(super-low, `_SL`). A lower threshold switches faster and leaks more.

The flavours are interchangeable in function and only in function. Checked
against the platform's own liberty rather than assumed: the three declare the
same cells with the same pins, the same directions and the same boolean
functions, and differ in their timing and power tables. So a netlist may be
re-mapped from one to another without changing what it computes, and may not be
re-mapped without changing what it closes at — which is why [[CON-TECH-001]]
names one and every timing and area figure in this tree is read against it.

This tree used RVT until 2026-09-18 and specifies SLVT now ([[D-0009]]).
