# Constraints and Design-Space Parameters

Rate, timing and resource constraints, then the three `kind=option` parameters
that define the design space. No frequency or area figure is stated as fact:
there is no implementation and no target technology, so those numbers are
⟨TBD⟩ markers and [[Q-005]] owns closing them.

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
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-RATE-001 -->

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
[[PRM-TAPS-001]] at large `N`. The adder width is the other, and it is 32 bits in
cell 0 under the uniform option against 18 under the tapered one
([[PRM-ACCW-001]]) — tapering shortens the carry chain as well as saving
registers.

Target frequency ⟨TBD: no target technology has been chosen⟩ and the resulting
timing closure ⟨TBD: needs one synthesis point, see [[Q-005]]⟩. Pipelining the
multiplier would break [[FIR-LAT-001]]'s one-cycle latency and is therefore not
a route this tree leaves open.

## Resource count {#CON-RES-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=ARCH-CHAIN-001 -->

The block MUST instantiate exactly the following, and an implementation that
needs more has departed from [[ARCH-CHAIN-001]]:

```text ndf:normative
                                    uniform W=32      tapered W(k)
  8x8 -> 16b signed multipliers            6                 6
  signed adders                            5                 5     (cell 5's is degenerate)
  adder width, summed over cells      5 x 32 = 160    18+18+18+17+17 = 88 bits
  accumulator flip-flops              6 x 32 = 192    16+17+17+18+18+18 = 104 bits
  coefficient flip-flops               6 x 8 =  48     6 x 8 =  48 bits
  y_valid flip-flop                              1               1 bit
  total flip-flops                             241             153

  Cell 5's adder has the constant 0 as one operand (MAC-REC-001 line 1); an
  implementation MAY reduce it to sign extension of the product.
```

Area ⟨TBD: no technology, no library, no synthesis run — see [[Q-005]]⟩. What can
be stated without one is the ratio: the tapered option removes 88 of 241
flip-flops, 37 % of the block's storage and 46 % of its accumulator storage, and
shortens the widest adder from 32 bits to 18. The multiplier count is unchanged
by every option in this tree except coefficient symmetry, which is [[Q-002]].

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

## Accumulator width: uniform or tapered {#PRM-ACCW-001}
<!-- ndf: kind=option level=tbd layer=L2 status=draft since=0.1 refines=FIR-RANGE-001 unit=bits default=32 explore=32,tapered couples-with=PRM-TAPS-001,PRM-WIDTH-001 -->

```text ndf:normative
accumulator width W(k) : default=32   explore=tapered   unit=bits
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
six distinct cell shapes. Whether that is worth 88 flip-flops and a shorter carry
chain in cell 0 cannot be settled without an area figure, so this option stays at
`level=tbd` and [[Q-005]] holds it. Note that either choice satisfies
[[FIR-RANGE-001]] exactly: tapering removes unused bits, never bits that carry
value, so it changes no result.
