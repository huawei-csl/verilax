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
compressor tree, and an accumulator register pair holding the cell's partial sum
in carry-save form ([[MAC-CELL-001]]). The block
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
cycle**: it has no sample index and MUST leave every accumulator and every
coefficient register unchanged ([[FIR-ADV-001]], [[IO-SAMP-001]]).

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
only state the filter carries between samples, and each one is a sum of complete
products — the form never carries a half-formed product.

## Drained chain {#DEF-DRAIN-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 -->

The chain is **drained** when the five propagating accumulators `r[1] … r[5]`
hold zero. Cell 0's accumulator is read out as `y` and feeds nothing downstream,
so its value affects no later output and is excluded from the definition.

Five consecutive accepted samples with `x_data = 0` drain the chain, and nothing
else does: idle cycles MUST leave the accumulators as they are ([[DEF-SAMPLE-001]]),
so a drain costs five accepted samples and cannot be had by waiting. A sixth zero
sample additionally makes `r[0]` — and hence the next `y` — zero. Draining is what
software does before a coefficient load when it wants a clean switch rather than
the mixed window ([[IO-COEF-002]]).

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
