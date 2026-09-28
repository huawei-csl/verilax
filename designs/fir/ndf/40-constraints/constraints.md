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

The clock period MUST cover the longest of these paths, all of which start at a
register output and end at a register input:

```text ndf:normative
sample path (dominant)  x_data -> broadcast net (fan-out 6)
                               -> 8x8 signed multiplier
                               -> W(k)-bit signed adder
                               -> accumulator setup

partial-sum path        r[k+1] -> W(k)-bit signed adder -> accumulator setup

coefficient path        c[k]   -> 8x8 signed multiplier -> adder -> accumulator setup
                               (never concurrent with the sample path, IO-COEF-003)

control path            x_valid -> one flip-flop -> y_valid          (negligible)
```

Two terms are worth naming. The broadcast net is the only non-local wire in the
block and its delay grows with the tap count, so it is the term that will bound
[[PRM-TAPS-001]] at large `N`. The adder width is the other, and it is 18 bits in
cell 0 under the default tapered option against 32 under the uniform one
([[PRM-ACCW-001]]) — tapering shortens the carry chain as well as saving
registers.

**Target period.** The clock period MUST be 600 ps — 1.667 GHz — at the
technology [[CON-TECH-001]] names. The number is a requirement on the block and
not a report of what one build achieved, so an implementation that closes only
slower is non-conforming however small the miss.

```text ndf:normative
clock period      600 ps          = 1.667 GHz, one accepted sample per cycle
input delay       120 ps          20 % of the period, on every non-clock input
output delay      120 ps          20 % of the period, on every output
```

It was 500 ps from 2026-09-18 until 2026-09-28 and is 600 ps by [[D-0013]]. The
600 ps is not a relaxation of a period this block was reaching: 500 ps was never
met at this clause's own corner, and no target below 600 ps is measured to close
at all. [[D-0013]] records the choice, what it costs, and the one route to a
faster period this tree has deliberately left shut.

**This clause is met by the current build, by 15 ps.** Place-and-route on
2026-09-28 at [[CON-TECH-001]]'s technology with [[PRM-ACCW-001]]'s tapered
accumulators, setup read at TT and hold at FF:

```text ndf:normative
setup   TT   +15 ps worst slack, TNS 0 ps, 0 violating endpoints        MET
hold    FF     0 violating endpoints                                     MET
Fmax    TT   1710.53 MHz   = 585 ps minimum period
area         358 um^2 at 52 % utilisation
DRC          0 over the abstract LEF the router routes against
```

**The margin is 15 ps, which is 2.5 %, and that is the same thin margin
[[Q-010]] has held open since 2026-09-18 at the previous period.** Moving the
target made the block conforming; it did not make the closure comfortable, and
this clause does not read as though it did. The nearest measured period with
real headroom is the 700 ps target, which closes at 664 ps with +36 ps. What the
2.5 % does not cover — no on-chip variation, no derate, one RC corner under both
timing corners — is [[Q-010]]'s, unchanged by the move.

At 500 ps the same netlist missed by 63 ps, 13 % of the period, with TNS
−1203 ps over 33 violating endpoints and 379 µm² at 55 % utilisation, measured
2026-09-23 and reproduced from committed tree `45812fb` on 2026-09-28
(report `status_fir_45812fb`, clean). Those figures are what [[D-0013]] acted
on; they are superseded as a statement about this clause and remain true as a
statement about 500 ps.

**Twice now this clause has read +15 ps, and only the second one is this
corner's.** Until 2026-09-23 it recorded setup slack +15 ps, TNS 0, no violation
on any axis and 348 µm² at 50 % utilisation against a **500 ps** target,
measured 2026-09-18, and read that as closure at [[CON-TECH-001]]'s corner. It
was not: the vendored place-and-route flow defaulted to the **FF** liberty of the
library [[CON-TECH-001]] names — the fast corner — so that +15 ps described a
corner this clause does not name, and no run had ever been taken at the corner it
does ([[D-0012]]). The +15 ps above is at TT, against 600 ps, on the same RTL,
the same floorplan and the same accumulator option. A reader comparing the two
numbers is comparing two different corners and two different periods; only the
coincidence of the digits is shared.

Setup is now read at TT and hold at FF, each at the corner that bounds it. The
hold result is a real MET and the first one this tree has been entitled to: it
was previously counted at whatever single corner the flow happened to load.
[[Q-010]] owns what remains — no on-chip variation, no derate, and one RC corner
under both timing corners.

**Two DRC counts, and this clause claims only the first.** The router reports
no design-rule violation over the abstract LEF it routes against. An independent
KLayout run of the platform's own deck over the drawn shapes reports 29 — 20 in
this design's routing and 9 inside vendored ASAP7 cells — and every rule family
in that 29 is one the platform's own reference design violates under the same
deck, which makes it the deck disagreeing with the library rather than a fault
in this floorplan. The count was 51 before this clause existed, at the uniform
option and RVT. Neither number is a clean layout and this clause does not say
otherwise; [[Q-010]] holds what would make it one.

Two routes to the period were rejected and one clause records why
([[D-0009]]). Pipelining the multiplier would break [[FIR-LAT-001]]'s one-cycle
latency and is therefore not a route this tree leaves open. The uniform
accumulator option does not reach the period — measured −239 ps post-route at
RVT, the threshold flavour this design used before [[CON-TECH-001]] named one —
which is what moved [[PRM-ACCW-001]]'s default.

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
28.3 µW, 1.2 % of this block's total at its own traffic — where this clause said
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
measured 2026-09-21, at CON-TECH-001's technology and CON-TIME-001's 500 ps,
annotated from a simulated trace of VER-STIM-001's own vocabulary:

  internal     1.64 mW    68 %
  switching     751 uW    31 %
  leakage      28.3 uW     1.2 %
  total        2.42 mW

  by group     sequential 524 uW, combinational 1.40 mW, clock 495 uW
  driven       40 streams, 635 cycles, 315 accepted samples
  seeded       9556 of 9556 pins, 100 % of the netlist
```

The difference the clause is about is not small and is not conservative. The
same netlist under the same tool reports **5.29 mW** from the default toggle
rate against **2.42 mW** annotated — the default is 119 % high here, and on
another design it would be low. Neither number bounds the other, so a figure
that does not say which it is cannot be compared with anything.

Three things this measurement does not settle. It is one stimulus: uniformly
random samples over the whole `int8` alphabet ([[VER-PRNG-001]]), which is the
traffic the oracle checks and not a workload anybody promised, and a filter's
switching depends on its input statistics. And the leakage figure is SLVT's
alone — [[D-0009]] took that flavour for speed and named leakage as its cost, and
1.2 % of total is what the cost comes to at this activity, but the RVT
comparison was never built so the delta between the flavours is still unmeasured
([[Q-011]]). And the trace is zero-delay, so the seeded activity counts the
transitions the logic requires and not the glitches a real layout adds
([[D-0011]]).

## Resource count {#CON-RES-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=ARCH-CHAIN-001 depends-on=CON-TECH-001 -->

The block MUST instantiate exactly the following, and an implementation that
needs more has departed from [[ARCH-CHAIN-001]]:

```text ndf:normative
                                    tapered W(k)        uniform W=32
                                    (the default)       (PRM-ACCW-001's
                                                         other option)
  8x8 -> 16b signed multipliers            6                 6
  signed adders                            5                 5     (cell 5's is degenerate)
  adder width, summed over cells   18+18+18+17+17 = 88   5 x 32 = 160 bits
  accumulator flip-flops         16+17+17+18+18+18 = 104  6 x 32 = 192 bits
  coefficient flip-flops               6 x 8 =  48     6 x 8 =  48 bits
  y_valid flip-flop                              1               1 bit
  total flip-flops                             153             241

  Cell 5's adder has the constant 0 as one operand (MAC-REC-001 line 1); an
  implementation MAY reduce it to sign extension of the product.
```

The left column is the requirement, because [[PRM-ACCW-001]] defaults to
tapered. The right column is kept rather than deleted: it is the configuration
this tree carried until 2026-09-18, every measurement before that date is against
it, and [[PRM-ACCW-001]] still admits it as an explore point.

Area, at [[CON-TECH-001]]'s technology and no other: **358 µm²** post-route at
52 % utilisation, measured 2026-09-28 against the 600 ps period
[[CON-TIME-001]] now states.

Two earlier figures, both superseded and both worth keeping straight. It was
**348 µm² at 50 %** from 2026-09-18 — the figure that closed [[Q-005]] — measured
at the FF corner rather than the TT one this clause names, because
place-and-route defaulted to it ([[D-0012]]). It was then **379 µm² at 55 %**,
the same netlist at TT against a 500 ps target it could not meet. The 358 µm²
above is that netlist at TT against a period it does meet: the resizer stops
buying speed it cannot deliver, and 21 µm² of it goes away. The flip-flop and
multiplier counts are structural and did not move through any of this — what
moved is drive strength and buffering, which is [[D-0013]]'s subject and not
[[ARCH-CHAIN-001]]'s.

The clean comparison between the two columns is the pre-layout one, because it
holds the clock target and the threshold flavour fixed and varies only the
accumulator widths: **355.6 µm² and 3843 cells against 449.9 µm² and 4877**, and
the mapped area is the same at all three flavours. The post-route 386 µm² this
design last reported for the uniform column is *not* that comparison — it was
built at RVT, at a 2 ns target and at 47 % utilisation, so three things differ
from the 348 and only one of them is the accumulator width.

The ratio is what generalises and the absolute numbers are what do not: tapering
removes 88 of 241 flip-flops, 37 % of the block's storage and 46 % of its
accumulator storage, and shortens the widest adder from 32 bits to 18. The
multiplier count is unchanged by every option in this tree except coefficient
symmetry, which is [[Q-002]].

The 153 is a measurement as well as arithmetic. Synthesis of the uniform column
reported exactly 241 sequential cells and of the tapered column exactly 153,
which is this clause checked against a tool rather than against itself.

## Tap count {#PRM-TAPS-001}
<!-- ndf: kind=option level=should layer=L2 status=draft since=0.1 refines=FIR-TF-001 unit=taps default=6 explore=4,6,8,16 couples-with=PRM-WIDTH-001,PRM-ACCW-001 -->

```text ndf:normative
tap count N   : default=6   explore=4,8,16   unit=taps
```

`N = 6` is the configuration this tree specifies, and every clause that writes a
literal 6 — six cells, six shifts, a five-result coefficient window — is that
default in evidence. The structure generalises without change of kind: `N` cells,
`N` shifts to load a set, an `N-1` result mixed window ([[IO-COEF-002]]), latency
still one cycle, utilisation still 100 %.

Two things grow with `N` and one does not. The broadcast net's fan-out is `N`, so
the critical path grows ([[CON-TIME-001]]) — this is the term that eventually
forces a buffer tree or a pipelined broadcast, and it is why the transposed form
is not automatically right at large `N` ([[D-0001]]). The accumulator width grows
as `log2(N)` ([[PRM-ACCW-001]]), which is the coupling this option declares.
Latency does not grow at all, which is the transposed form's distinguishing
property.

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
<!-- ndf: kind=option level=should layer=L2 status=draft since=0.1 refines=FIR-RANGE-001 unit=bits default=tapered explore=32,tapered couples-with=PRM-TAPS-001,PRM-WIDTH-001 -->

```text ndf:normative
accumulator width W(k) : default=tapered   explore=32   unit=bits
```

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
                                                          total  104 bits

   against a uniform 32-bit chain:  6 x 32 = 192 bits.  Saving 88 flip-flops,
   46 % of the accumulator storage and 37 % of the block's total (CON-RES-001).

   The "+1" inside the log matters.  The familiar shorthand
   ceil(log2(m * 2^14)) + 1 gives 15, 16, 17, 17, 18, 18 and is one bit short
   at m = 1, 2 and 4 — exactly where m * 2^14 is itself a power of two and the
   positive extreme lands on it.  Sizing cell 5 at 15 bits overflows on the
   single input pair c[5] = x[n] = -128.
```

The cost of tapering is that the six cells stop being identical, so a
parameterised generator carries a per-stage width function and the layout carries
five distinct cell shapes — `(18,18)`, `(18,17)`, `(17,17)`, `(17,16)` and
`(16,16)` as `(W(k), W(k+1))` pairs. That cost is paid against
[[ARCH-BLOCK-001]] and [[MAC-CELL-001]], which both had to be narrowed from
*identical in structure* to *identical in composition* when this default moved.

**Why it is the default, since 2026-09-18.** [[Q-005]] asked for one synthesis
point with both options built and said the ratio was what mattered. Both were
built at [[CON-TECH-001]]'s technology and the ratio is decisive on all three
axes at once: the critical path falls from 1.285 ns to 0.838 ns pre-layout
(1.53x), the flip-flop count from 241 to 153, the mapped area from 449.9 µm² to
355.6 µm². The uniform option misses [[CON-TIME-001]]'s 500 ps by 239 ps
post-route and the tapered option meets it, so this is no longer a trade the tree
can leave open. [[D-0009]] is the decision record.

Note that either choice satisfies [[FIR-RANGE-001]] exactly: tapering removes
unused bits, never bits that carry value, so it changes no result. That is not
only an argument — it is measured. The tapered netlist was run against the oracle
over [[VER-GOLD-001]]'s full stimulus and matched on 6 499 015 of 6 499 015
results with no mismatch.
