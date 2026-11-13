# The Chain and the Cell It Repeats

Structural decomposition: the block boundary, the six-cell transposed chain, the
cell it repeats, the recurrence the chain evaluates, and the proof that the
recurrence is the transfer function of [[FIR-TF-001]].

## Block decomposition {#ARCH-BLOCK-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 -->

The block MUST consist of exactly five things: a chain of six cells identical in
composition ([[DEF-CELL-001]], [[MAC-CELL-001]]), the path that presents the
current sample to cell 5, from which it travels down the chain one cell a cycle
([[ARCH-CHAIN-001]], [[D-0031]]), a valid pipeline that delays `x_valid` by
`L = 16` cycles to form `y_valid` — five one-bit registers ahead of the chain,
the cells' own enable registers, and five behind it — one signed adder of `W`
bits that resolves cell 0's carry-save pair in four pipelined stages, and a
`W`-bit output register that holds the adder's result and is `y_data`,
sign-extended ([[IO-RES-001]], [[FIR-LAT-001]]). There is no control logic beyond
that: no state machine, no counter, no arbiter, no queue.

```text ndf:normative
valid pipeline     v0 <- x_valid   v1 <- v0   v2 <- v1   v3 <- v2   v4 <- v3
                   v0 is the sample's valid bit, registered at the boundary
                   with the sample itself (D-0021); one bit per product stage
                   after it; v4 goes to cell 5, and each cell's enable register
                   to the next cell's (MAC-CELL-001, D-0031)
                   u0 <- e[0]   u1 <- u0   u2 <- u1   u3 <- u2
                   y_valid = u4 <- u3:  cell 0's pair load, then one bit per
                   adder stage
output adder       s[0] + k[0], W bits, a conditional-sum adder in four stages,
                   over six chunks, low first, near-equal with the odd bits at
                   the two ends: 3 bits each at W = 18, 6 / 5 / 5 / 5 / 5 / 6 at
                   W = 32 (D-0031):
                   stage 1, every cycle:  lo   <- chunk 0 of s[0] + k[0], its carry out c
                                          mi_0, mi_1 <- chunk i (i = 1..4), without / with
                                                        a carry in, each with its carry
                                                        out on top
                                          h0, h1     <- chunk 5, without / with a carry in,
                                                        modulo its width
                   then the selects, one 2:1 level a chunk: m1 = c ? m1_1 : m1_0, each
                   next chunk chosen by the carry out of the one before, h last;
                   stages 2, 3 and 4 take two, two and one of those five levels,
                   and between them the carry, the bits chosen so far and the
                   candidates not yet chosen are registered
                   (every register of the adder loads every cycle)
output register    W bits, loads stage 4's sum every cycle; its sign bit is held
                   in three more flip-flops, each driving at most five of
                   y_data's sign-extension bits (D-0031)
y_data             the output register, sign-extended to 32 bits
coefficient port   c_in registered at the boundary (8 bits, no reset) and
                   c_shift in six registered copies, one a cell, each the
                   enable of that cell's coefficient register (D-0032); part
                   of the path that presents the coefficients to the chain
```

**Since 2026-10-28** ([[D-0031]]) the sample is not broadcast, the valid
pipeline runs through the cells, and the adder has six chunks and four stages:
the chain is retimed one cycle a cell, so the sample and the enable travel down
it, and with one level of arithmetic a stage in the cells the adder's
four-chunk two-stage form missed (−4.18 ps at 125 ps), and three stages missed
too (−12.75 at 115). The output register's sign is held in three copies because
one sign bit behind one inverter could not drive fourteen ports inside the
output delay at 115 ps. Until then the valid pipeline was six bits, the cells
registering `v2` from a broadcast `v1`, and the adder is described below.

**The output register and the valid pipeline are the fifth thing and the
lengthened third since 2026-10-14** ([[D-0015]]). At 250 ps the output adder
cannot reach the port inside the period with the port's output delay on it, so
its result is registered and the port is driven from a register; the valid bit
travels beside the data so that `y_valid` rises with the result. Neither is
control: the output register loads unconditionally, and the valid pipeline is
a chain of one-bit delays — five since 2026-10-20 ([[D-0017]]).

**The output adder runs in two stages since 2026-10-20** ([[D-0017]]). At
100 ps its 18-bit carry chain alone was 156 ps of logic (I1 in
`designs/fir10ghz/ITERATIONS.md`), so the low half and its carry are
registered with the pair's high halves, and the high half is added the cycle
after. Since [[D-0019]] it is a conditional-sum adder cut between its two
levels: once the enable no longer bound the block, the second half's 9-bit
carry chain did (~182 ps), and with that half carry-selected the first half's
9-bit adds did (~180 ps), so the adder became three chunks of `W / 3`, each added in
the first stage in every carry case it can meet, and the second stage is the
carries choosing. Since [[D-0022]] (2026-10-21) the chunks are four: at 166 ps the
mid chunk's 7-bit add was the block's worst path (−13.06 ps) with 21 ps to
spare behind the cut, so the adds are a bit or two shorter and the second stage
one 2:1 mux deeper. It is still one adder of `W` bits in value — the stage-2 sum
is `s[0] + k[0]` modulo `2^W` — and still the only place a carry runs further
than one bit; the registers between its levels are pipeline stages, not
control.

**The output adder is the fourth thing since 2026-10-05** ([[D-0014]]). The cells
hold their partial sums in carry-save form, so no cell resolves a carry, and the
one carry-propagate adder left in the block sits after cell 0's registers, on the
way to the port. Until 2026-10-20 it was combinational and added no cycle of
its own; the cycle that followed it was the output register's ([[D-0015]]).
It now takes two ([[D-0017]]). It is arithmetic, not
control, which is why the sentence above still holds.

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

## Six-cell transposed chain, retimed one cycle a cell {#ARCH-CHAIN-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-BLOCK-001 -->

The six cells MUST be connected in transposed direct form ([[DEF-TRANSPOSED-001]]),
retimed so that each cell runs one cycle after its upstream neighbour
([[D-0031]]):

```text ndf:normative
  x_data, v4 ──> cell 5 ──> cell 4 ──> cell 3 ──> cell 2 ──> cell 1 ──> cell 0
                 the sample and the accumulator enable, one cell a cycle,
                 through each cell's own sample and enable registers

 ┌────┐  ┌────┐  ┌────┐  ┌────┐  ┌────┐  ┌────┐
 │cell│<-│cell│<-│cell│<-│cell│<-│cell│<-│cell│<- (0, 0)
 │  0 │  │  1 │  │  2 │  │  3 │  │  4 │  │  5 │
 └────┘  └────┘  └────┘  └────┘  └────┘  └────┘
   │       r[1]    r[2]    r[3]    r[4]    r[5]
   v
 s[0] + k[0]  ->  output adder  ->  output register  ->  y_data   (ARCH-BLOCK-001)

 cell k holds c[k] and r[k] as a carry-save pair (s[k], k[k]); partial sums
 travel from cell 5 towards cell 0, one cell per accepted sample, still as
 pairs; cell 5's upstream input is the constant pair (0, 0).  Cell k does
 everything one cycle after cell k+1: it registers sample n one cycle later,
 forms its product over the same four stages, and loads its pair one cycle
 later.  The hop from s[k+1], k[k+1] to s[k], k[k] crosses two registers --
 stage A, then the pair (MAC-CELL-001) -- and reads the upstream pair at the
 edge at which that pair loads the same sample, so it reads r[k+1][n-1]
 (MAC-REC-001).
```

Two properties MUST hold of this wiring, and they are what the rest of the tree
rests on. First, every connection is between adjacent cells — since [[D-0031]]
the sample's too — so the structure extends to more taps without a crossbar and
without a longer wire ([[PRM-TAPS-001]]). Second, every cell is one cycle behind
its upstream neighbour in everything it does: the sample, the enable and the
pair's load. A cell that ran in step with its neighbour would read the
neighbour's pair a cycle early, for the sample before the one it needs.

**The sample was a broadcast until 2026-10-28** ([[D-0031]]). It reached all
six cells in the cycle it was accepted, the one non-local net in the block and
the price of the transposed form, paid for 100 % multiplier utilisation and a
latency that did not grow with the tap count ([[D-0001]], [[CON-TIME-001]]);
since [[D-0015]] it ended at the cells' first stage registers, since [[D-0021]]
at their sample registers. With the partial sum's hop one cycle the 4:2 behind
it could not be cut, and at 137 ps that stage and its enable were the wall.
Retiming the chain one cycle a cell is what lets the hop take two: the
multiplier utilisation is unchanged, and the latency now grows by one cycle a
tap.

## Reset state {#ARCH-RESET-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=FIR-RESET-001 -->

A cycle with `rst` high MUST load zero into all six registers of the valid
pipeline ([[ARCH-BLOCK-001]]) and each cell's enable copy, synchronously,
taking effect at the same clock edge. Every other register — the six
coefficient registers, the six accumulator register pairs, the cells' sample
and stage registers, the output adder's stage registers and the output
register — MAY be left without reset, and since [[D-0028]] and [[D-0029]] is:
the stage, sample, adder and output registers are read only under a valid bit,
and the valid bits are cleared ([[D-0015]], [[D-0017]]); the accumulators reach
a result only through the first `TAPS - 1` results after a reset, which
[[FIR-RESET-001]] leaves undefined; and the coefficients reach every result
until a whole load replaces them, which [[FIR-RESET-001]] leaves undefined too.
Until 2026-10-26 the accumulator pairs were cleared with the coefficients, and
the coefficients were cleared until [[D-0029]] the same day. Clearing
the valid pipeline is what discards the samples in flight ([[FIR-RESET-001]]).
There is no reset sequence and no reset counter, because no register in the
block depends on any other register's reset value ([[D-0005]]). That is also
what lets the registers take `rst` in different cycles: since [[D-0026]] the
`rst` port is an `N`-cycle path, so a register MAY see `rst` rise, and fall, up
to `N - 1` cycles after another one does, and [[IO-RST-001]]'s protocol on the
environment — `rst` held `N` cycles, `x_valid` and `c_shift` low for `N` after
it — is what makes that safe: the reset state is a fixed point of the block
while those two are low, so a register released early holds its reset value
until the last one is released. Until 2026-10-23 one cycle of `rst` was
sufficient and every register took it at the same edge.

The reset state is therefore unique in every register that has one: no valid
bit set and so `y_valid` low. The coefficient registers and the accumulator
pairs hold whatever they held — a previous stream's coefficients and partial
sums, or power-on values — and so does every register without reset. It is a
legal state of the block but not yet a filter anyone chose: a whole load
([[IO-COEF-001]]) makes it one over a history it does not define, a drain
([[DEF-DRAIN-001]]) makes that history all zero, and that is why
[[FIR-RESET-001]] promises exact outputs from the `TAPS`th sample after a load,
or from the first after a load and a drain. Until [[D-0028]] the pairs were
cleared too, and until [[D-0029]] the coefficients: the reset state was the zero
filter over the zero history.

## The multiply-accumulate cell {#MAC-CELL-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-CHAIN-001 depends-on=FIR-ADV-001 -->

Every cell MUST contain exactly these elements, and the six cells MUST be
identical in composition — the same elements, wired the same way, differing
at most in the accumulator width `W` ([[ARCH-BLOCK-001]]):

```text ndf:normative
sample register         8b signed      x[k]      loads every cycle;  D = x_data (cell 5)
                                                 or x[k+1] (cells 4..0)  (D-0021, D-0031)
coefficient register    8b signed      c[k]      enable = the cell's own registered copy
                                                 of c_shift (D-0032); held as its four
                                                 radix-4 Booth digits, (neg, one, two)
                                                 each, and the XOR of the negs of
                                                 digits {0,1}, {0,1,2}, {1,2}:
                                                 15 bits (D-0023, D-0027)
                                                 D = enc(c_in, registered) (cell 5) or
                                                 c[k-1] (cells 4..0)
product rows            8x8 -> 16b signed c[k] * x[k] as five W-bit rows: per digit d_j, the
                                       9-bit multiple |d_j| x (x, or x shifted up
                                       one), inverted when d_j < 0, its sign bit
                                       inverted, at weight 4^j; and one row of
                                       the four negation bits and the constant
                                       the sign trick folds;  combinational
row register            5 x W bits     the five rows                 loads every cycle
product stages          three, each one 3:2 layer and a register:
                        4 x W, 3 x W, 2 x W bits                     load every cycle
accumulate stage A      the two product rows and s[k+1], one 3:2 layer, registered
                        with k[k+1] beside them:  3 x W bits         loads every cycle
accumulate stage B      stage A's three rows, one 3:2 layer, to two W-bit rows
                        (s', k');  s' + k' = c[k]*x + s[k+1] + k[k+1]  mod 2^W,
                        s[k+1] and k[k+1] as stage A read them;
                        combinational, no carry-propagate adder
enable registers        4 x 1 bit      e[k]      load every cycle, reset low;
                                                 D = v4 (cell 5) or e[k+1] (cells 4..0)
sum register            W bits         s[k]      low and high halves, each enabled
carry register          W bits         k[k]      by its own copy of e[k];  D = s', k'

For a sample accepted in cycle t: cell k's sample register loads it at the
end of cycle t + 5 - k, its rows read c[k] in cycle t + 6 - k, and its pair
loads at the end of cycle t + 11 - k -- cell 5 first, cell 0 five cycles later
(D-0031).  e[k] is high in cycle t + 11 - k.  The four enable registers of every cell and its
sample register MUST remain separate flip-flops in the implementation; merging
any of them is a fan-out D-0019, D-0021 and D-0031 removed; so MUST the six
copies of c_shift (D-0032).
```

**The coefficient is held Booth-encoded since 2026-10-21** ([[D-0023]]). Each
coefficient is encoded once, where it enters the chain at `c_in`, into four
radix-4 digits `d_j = -2 b[2j+1] + b[2j] + b[2j-1]`, and shifts encoded from
cell to cell; zero encodes as zero, so a cleared register is still the
coefficient 0 ([[ARCH-RESET-001]]). What [[IO-COEF-001]] calls `c[k]` is the
value the digits represent, `SUM d_j 4^j`. The product's nine Baugh-Wooley
rows became five, and the first stage's partial-product gate and two layers a
select and one.

The cuts are in the same places in every cell, one after every 3:2 layer and
one after the product's rows ([[D-0031]]), and that is a requirement and not a
layout: a cut that differed between cells would delay one cell's product against
its neighbour's partial sum, and [[MAC-REC-001]] would no longer be what the
chain computes ([[D-0015]], [[D-0017]]). The upstream pair enters after the
product's cuts and crosses one layer to stage A (`s[k+1]`) or none (`k[k+1]`),
then one more to the pair: two registers between one cell's pair and the next,
which [[ARCH-CHAIN-001]]'s one-cycle skew is what makes correct. Until 2026-10-28
the two layers — a 4:2 — had no register between them, and the product was two
stages, cut after the product rows' first and third 3:2 layers ([[D-0017]],
[[D-0023]]); until 2026-10-20 there was one cut and that path crossed three
layers. Since [[D-0031]] the [[D-0027]] parity layer is not used: the first
3:2 layer has a stage of its own, and the coefficient register still holds the
parity bits.

The value of the pair is the cell's partial sum, `r[k] = s[k] + k[k]` read as a
`W`-bit signed number. It is never formed inside a cell: only cell 0's is
resolved, by the block's output adder ([[ARCH-BLOCK-001]]). Arithmetic modulo
`2^W` is exact here because every `r[k]` fits `W` signed bits
([[FIR-RANGE-001]], [[PRM-ACCW-001]]) — a carry a compressor drops above bit
`W-1` carries no value of the sum, only of the halves ([[FIR-EXACT-001]]).

Until 2026-10-05 the cell was a separate `8x8 -> 16b` multiplier, a `W(k)`-bit
carry-propagate adder `s = sext(p) + r[k+1]` and one accumulator register. Two
carry chains in series were the period wall, and [[D-0014]] is why the multiply
and the add became one tree and the register a pair. Until 2026-10-14 that tree
was uncut and the pair was enabled by `x_valid` itself — four elements —
[[D-0015]] is why it has a stage register in it, and [[D-0017]] why it has a
second, and [[D-0019]] why it registers its own enable: one `v2` driving all
six pairs' 199 enable muxes bound the block below 182 ps. [[D-0021]] is why it
registers the sample (2026-10-21): once the port's input delay no longer
credited the clock's insertion ([[D-0020]]), the broadcast and two 3:2 layers
behind the `x_data` port missed, and one register for all six cells moved the
miss onto the broadcast from that register; one per cell ends the broadcast at
six flip-flops.

A shift MUST NOT reach a cell between a sample's acceptance and that cell's
product rows ([[IO-COEF-003]]): the coefficient register is an operand of the
rows, so a cell whose coefficient changes before it multiplies an accepted
sample multiplies it by the wrong one. Cell `k` reads its coefficient in cycle `t + 6 - k` for a sample accepted
in cycle `t` — cell 0 five cycles after cell 5 — which is why
[[IO-COEF-003]] asks for five quiet cycles before a load ([[D-0031]]). The
accumulator enable `e[k]` MAY coincide with a shift — the product it adds was
formed, with the coefficient then in place, cycles before.

`W` is the accumulator width, one value for every cell — 18 bits by default and
32 in the other configuration ([[PRM-ACCW-001]]). It cannot differ between cells:
only the sum of a pair is bounded, so neither half could be sign-extended into a
wider neighbour. Cell 5's upstream operand is the constant pair `(0, 0)`, so two
of its tree's rows are constant and an implementation MAY fold them away
([[CON-RES-001]]).

Driving the accumulator enable from `x_valid`, delayed — rather than clocking
the pair freely and gating the data — is what makes the block data-driven: cell
state advances exactly once per accepted sample and at no other time
([[FIR-ADV-001]], [[DEF-SAMPLE-001]]). The sample, row, product-stage and
stage-A registers and the enable registers are not cell state: they load every
cycle, and what they carry is read only under `e[k]`.

## The recurrence {#MAC-REC-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=FIR-TF-001 -->

The chain MUST evaluate this recurrence, one step per accepted sample:

```text ndf:normative
r[6][n] = 0                                    for every n   (cell 5 has no upstream cell)
r[k][n] = c[k] * x[n] + r[k+1][n-1]            for k = 5 down to 0
r[k][-1] = 0                                   for k = 1..5  (a drained chain, DEF-DRAIN-001)
y[n]    = r[0][n]
```

Read as hardware ([[MAC-CELL-001]], [[ARCH-CHAIN-001]]): for sample `n`,
accepted in cycle `t_n`, cell `k` registers `x[n]`, forms the partial products
of its own coefficient and `x[n]`, reduces them one 3:2 layer a cycle to two
rows, adds those and the upstream `s[k+1]` in stage A, which it registers with
`k[k+1]` beside them at the end of cycle `t_n + 10 - k`, and adds those three
into its pair at the end of cycle `t_n + 11 - k` — the carry-save pair whose
value is `r[k][n]`. Stage A reads the upstream pair at the edge at which cell
`k+1` loads `r[k+1][n]`, the end of cycle `t_n + 11 - (k+1)`, so it reads what
that pair held before the edge: `r[k+1][n-1]`, loaded at the end of cycle
`t_(n-1) + 10 - k`, which is earlier because `t_(n-1) < t_n`, and nothing
since, because the pair loads only for an accepted sample. Every cell is one
cycle behind the one upstream of it and the same number of cycles behind its
own sample, so the delays are invisible to the recurrence and appear only in
[[FIR-LAT-001]] ([[D-0015]], [[D-0017]], [[D-0031]]). Until 2026-10-28 every cell
did this in the same cycles, and the upstream pair was read and added in one
cycle, a 4:2 deep. The recurrence is
over the values; `y[n] = r[0][n]` is the one place a pair is resolved. All six cells
do this for every accepted sample, so the chain performs six multiply-accumulates per accepted
sample and every multiplier is busy on every accepted sample.

The index `n-1` in the second line is the previous **accepted** sample, not the
previous clock cycle ([[DEF-SAMPLE-001]]). The third line is the drain's, not
the reset's, since [[D-0028]]: `n = 0` is the first sample after a drain, and a
reset alone leaves `r[1] … r[5]` at whatever they held ([[ARCH-RESET-001]]).
`r[0][-1]` is not stated because no `r[k][n]` reads it. The equality between this recurrence
and the transfer function is proved in [[MAC-EQV-001]]; the bound on every
`r[k][n]` is derived in [[PRM-ACCW-001]].

## The recurrence computes the transfer function {#MAC-EQV-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=MAC-REC-001 -->

An implementation MUST satisfy the following, which is [[FIR-TF-001]] restated
over the state of [[MAC-REC-001]], and the proof is given because a reader has to
be able to check that the structure and the arithmetic are the same thing:

```text ndf:normative
Claim.  For every k in 0..6 and every sample index n >= 0, and for every
        k in 1..6 at n = -1,

            r[k][n] = SUM over i = 0..5-k of c[k+i] * x[n-i]

        where x[m] = 0 for m < 0, and an empty sum is 0.

Proof.  By induction on n.  Each row n depends only on row n-1, so no
        induction on k is needed inside a row; the k = 6 case is a base,
        not a step.

  Base, k = 6, any n.   The sum is empty, so the right side is 0.  The left
        side is 0 by MAC-REC-001 line 1.  Equal.

  Base, n = -1, k in 1..5.  Every index n-i = -1-i is negative, so every
        x[n-i] is 0 and the right side is 0.  The left side is 0 by the
        drain, MAC-REC-001 line 3 and DEF-DRAIN-001.  Equal.  (k = 0 is not
        needed: the step at row n reads only r[k+1][n-1], k+1 >= 1.)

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
        the drained chain and not an assumption about a filled pipeline —
        which is FIR-RESET-001's zero-padded start-up after a drain.

Without a drain.  Number the samples from a reset instead and let r[k][-1]
        hold anything.  The step still holds, so r[k][n] is the claim's sum
        plus r[k+n+1][-1] for k+n+1 <= 5, and exactly the claim for
        k + n >= 5.  At k = 0: y[n] is exact for n >= 5 — every result from
        the TAPS-th sample on — whatever the reset left (FIR-RESET-001).
```

The proof is over [[MAC-REC-001]]'s equation and not over its timing, so the
stage register of [[D-0015]] does not touch it: re-read on 2026-10-14 against
the cut, the equation is unchanged and every step stands. What the cut had to be
checked for is that the hardware still evaluates the equation, which is
[[MAC-REC-001]]'s argument above and the reason the cut is uniform.

The proof assumes the coefficients are constant over the window it unrolls. When
they are not, the same unrolling gives the mixed-coefficient window of
[[IO-COEF-002]] instead, term by term.
