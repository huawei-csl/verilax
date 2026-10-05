# The Chain and the Cell It Repeats

Structural decomposition: the block boundary, the six-cell transposed chain, the
cell it repeats, the recurrence the chain evaluates, and the proof that the
recurrence is the transfer function of [[FIR-TF-001]].

## Block decomposition {#ARCH-BLOCK-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 -->

The block MUST consist of exactly four things: a chain of six cells identical in
composition ([[DEF-CELL-001]], [[MAC-CELL-001]]), the net that presents the
current sample to all six of them, a one-bit pipeline register that delays
`x_valid` by one cycle to form `y_valid`, and one signed adder of `W` bits that
resolves cell 0's carry-save pair into `y_data` ([[IO-RES-001]]). There is no
control logic beyond that: no state machine, no counter, no arbiter, no queue.

**The output adder is the fourth thing since 2026-10-05** ([[D-0014]]). The cells
hold their partial sums in carry-save form, so no cell resolves a carry, and the
one carry-propagate adder left in the block sits after cell 0's registers, on the
way to the port. It is combinational and adds no cycle, which is why
[[FIR-LAT-001]] is untouched; it is arithmetic, not control, which is why the
sentence above still holds.

*Identical in composition* and not identical in structure, narrowed on
2026-09-18 when [[PRM-ACCW-001]]'s default moved to tapered accumulators: every
cell held the same four elements wired the same way and differed in one integer,
the accumulator width `W(k)` ([[D-0009]]). Since 2026-10-05 every cell takes the
same width ([[D-0014]]), so the six are again identical in structure — one
`mac_cell` module instantiated six times — and the narrower wording stays because
[[PRM-ACCW-001]] still admits a width per configuration, not because the default
uses it.

The absence of a control path is what makes [[FIR-RATE-001]] unconditional. A
block with nothing to arbitrate has no condition under which it could stall, so
back-pressure would be a signal with one reachable value ([[IO-NOBP-001]],
[[D-0002]]).

## Six-cell transposed chain {#ARCH-CHAIN-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-BLOCK-001 -->

The six cells MUST be connected in transposed direct form ([[DEF-TRANSPOSED-001]]):

```text ndf:normative
        x_data (broadcast to all six cells, same cycle)
   ┌───────┬───────┬───────┬───────┬───────┬───────┐
   │       │       │       │       │       │       │
   v       v       v       v       v       v
 ┌────┐  ┌────┐  ┌────┐  ┌────┐  ┌────┐  ┌────┐
 │cell│<-│cell│<-│cell│<-│cell│<-│cell│<-│cell│<- (0, 0)
 │  0 │  │  1 │  │  2 │  │  3 │  │  4 │  │  5 │
 └────┘  └────┘  └────┘  └────┘  └────┘  └────┘
   │       r[1]    r[2]    r[3]    r[4]    r[5]
   v
 y_data = r[0] = s[0] + k[0]          (the output adder, ARCH-BLOCK-001)

 cell k holds c[k] and r[k] as a carry-save pair (s[k], k[k]);  partial sums
 travel one cell per accepted sample, from cell 5 towards cell 0, still as
 pairs;  cell 5's upstream input is the constant pair (0, 0).
```

Two properties MUST hold of this wiring, and they are what the rest of the tree
rests on. First, every connection except the sample net is between adjacent
cells, so the structure extends to more taps without a crossbar and without a
longer wire ([[PRM-TAPS-001]]). Second, the sample net is a broadcast of fan-out
six — the one non-local net in the block, and the term that grows with the tap
count. It is the price of the transposed form, paid for 100 % multiplier
utilisation and one-cycle latency ([[D-0001]], [[CON-TIME-001]]).

## Reset state {#ARCH-RESET-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=FIR-RESET-001 -->

A cycle with `rst` high MUST load zero into all six accumulator register pairs —
both halves of each — and all six coefficient registers, synchronously, taking
effect at the same clock edge.
One cycle of `rst` is sufficient; there is no reset sequence and no reset
counter, because no register in the block depends on any other register's reset
value ([[D-0005]]).

The reset state is therefore unique and complete: 6 accumulator pairs at zero,
so every `r[k] = 0 + 0 = 0`, 6 coefficients at zero, `y_valid` low. Every simulation and every formal run starts
from that one state, and it is a legal state of the filter — the exact zero
filter over an all-zero history, which is why [[FIR-RESET-001]] can promise exact
outputs from the first sample rather than after a fill.

## The multiply-accumulate cell {#MAC-CELL-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-CHAIN-001 depends-on=FIR-ADV-001 -->

Every cell MUST contain exactly these four elements, and the six cells MUST be
identical in composition — the same four elements, wired the same way, differing
at most in the accumulator width `W` ([[ARCH-BLOCK-001]]):

```text ndf:normative
coefficient register    8b signed      c[k]      enable = c_shift
                                                 D = c_in (cell 5) or c[k-1] (cells 4..0)
multiply-add tree       8x8 -> 16b signed partial products of c[k] * x_data, and the
                                       upstream pair (s[k+1], k[k+1]), reduced to two
                                       W-bit rows (s', k') by carry-save (3:2) compression;
                                       s' + k' = c[k]*x_data + s[k+1] + k[k+1]  mod 2^W;
                                       combinational, no carry-propagate adder
sum register            W bits         s[k]      enable = x_valid    D = s'
carry register          W bits         k[k]      enable = x_valid    D = k'
```

The value of the pair is the cell's partial sum, `r[k] = s[k] + k[k]` read as a
`W`-bit signed number. It is never formed inside a cell: only cell 0's is
resolved, by the block's output adder ([[ARCH-BLOCK-001]]). Arithmetic modulo
`2^W` is exact here because every `r[k]` fits `W` signed bits
([[FIR-RANGE-001]], [[PRM-ACCW-001]]) — a carry a compressor drops above bit
`W-1` carries no value of the sum, only of the halves ([[FIR-EXACT-001]]).

Until 2026-10-05 the cell was a separate `8x8 -> 16b` multiplier, a `W(k)`-bit
carry-propagate adder `s = sext(p) + r[k+1]` and one accumulator register. Two
carry chains in series were the period wall, and [[D-0014]] is why the multiply
and the add became one tree and the register a pair.

The two enables MUST be independent and MUST never be asserted in the same cycle
([[IO-COEF-003]]): the coefficient register is an operand of the multiply-add, so
a cell that shifts and multiplies in one cycle has no defined coefficient for
that product.

`W` is the accumulator width, one value for every cell — 18 bits by default and
32 in the other configuration ([[PRM-ACCW-001]]). It cannot differ between cells:
only the sum of a pair is bounded, so neither half could be sign-extended into a
wider neighbour. Cell 5's upstream operand is the constant pair `(0, 0)`, so two
of its tree's rows are constant and an implementation MAY fold them away
([[CON-RES-001]]).

Driving the accumulator enable from `x_valid` — rather than clocking freely and
gating the data — is what makes the block data-driven: cell state advances
exactly once per accepted sample and at no other time ([[FIR-ADV-001]],
[[DEF-SAMPLE-001]]).

## The recurrence {#MAC-REC-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=FIR-TF-001 -->

The chain MUST evaluate this recurrence, one step per accepted sample:

```text ndf:normative
r[6][n] = 0                                    for every n   (cell 5 has no upstream cell)
r[k][n] = c[k] * x[n] + r[k+1][n-1]            for k = 5 down to 0
r[k][-1] = 0                                   for every k   (the reset state)
y[n]    = r[0][n]
```

Read as hardware: in the cycle sample `n` is accepted, every cell multiplies its
own coefficient by the same `x[n]`, adds the value its upstream neighbour
registered in the previous accepted cycle, and registers the sum — as the
carry-save pair whose value is `r[k][n]` ([[MAC-CELL-001]]). The recurrence is
over the values; `y[n] = r[0][n]` is the one place a pair is resolved. All six cells
do this at once, so the chain performs six multiply-accumulates per accepted
sample and every multiplier is busy on every accepted sample.

The index `n-1` in the second line is the previous **accepted** sample, not the
previous clock cycle ([[DEF-SAMPLE-001]]). The equality between this recurrence
and the transfer function is proved in [[MAC-EQV-001]]; the bound on every
`r[k][n]` is derived in [[PRM-ACCW-001]].

## The recurrence computes the transfer function {#MAC-EQV-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=MAC-REC-001 -->

An implementation MUST satisfy the following, which is [[FIR-TF-001]] restated
over the state of [[MAC-REC-001]], and the proof is given because a reader has to
be able to check that the structure and the arithmetic are the same thing:

```text ndf:normative
Claim.  For every k in 0..6 and every sample index n >= -1,

            r[k][n] = SUM over i = 0..5-k of c[k+i] * x[n-i]

        where x[m] = 0 for m < 0, and an empty sum is 0.

Proof.  By induction on n.  Each row n depends only on row n-1, so no
        induction on k is needed inside a row; the k = 6 case is a base,
        not a step.

  Base, k = 6, any n.   The sum is empty, so the right side is 0.  The left
        side is 0 by MAC-REC-001 line 1.  Equal.

  Base, n = -1, any k.  Every index n-i = -1-i is negative, so every x[n-i]
        is 0 and the right side is 0.  The left side is 0 by reset,
        MAC-REC-001 line 3 and ARCH-RESET-001.  Equal.

  Step.  Fix n >= 0 and k <= 5.  Assume the claim holds for row n-1.  Then

        r[k][n] = c[k]*x[n] + r[k+1][n-1]                     (recurrence)

                = c[k]*x[n] + SUM over i = 0..4-k of c[k+1+i] * x[(n-1)-i]
                                                              (hypothesis at k+1, n-1)

                = c[k]*x[n] + SUM over j = 1..5-k of c[k+j] * x[n-j]
                                                              (substitute j = i+1)

                = SUM over j = 0..5-k of c[k+j] * x[n-j]
                                                              (absorb c[k]*x[n] as j = 0)

        which is the claim at (k, n).                                     []

Corollary.  Put k = 0.  For every n >= 0,

            y[n] = r[0][n] = SUM over j = 0..5 of c[j] * x[n-j]

        which is the transfer function of FIR-TF-001 exactly.  The corollary
        holds at n = 0, not merely for large n, because the n = -1 base is
        the reset state and not an assumption about a filled pipeline —
        which is FIR-RESET-001's no-fill-transient property.
```

The proof assumes the coefficients are constant over the window it unrolls. When
they are not, the same unrolling gives the mixed-coefficient window of
[[IO-COEF-002]] instead, term by term.
