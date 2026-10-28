# Charter — 6-Tap Fixed-Point Systolic FIR, the 10 GHz fork

Intent, boundary, authority and goals. There is no source design document and no
external architecture authority: this tree is the design ([`../README.md`](../README.md),
Authority). It was forked from `fir`'s tree on 2026-10-20 with the goal of a
100 ps period at up to 25 cycles of latency ([[D-0016]]), retargeted by the user
on 2026-10-20 to **181.8 ps (5.5 GHz)**, the ceiling unchanged ([[D-0018]]), and on
2026-10-21 to **166.7 ps (6 GHz)** with the I/O delays measured against the
clock's insertion ([[D-0020]], [[D-0025]]), and on 2026-10-23 to **153.8 ps
(6.5 GHz)** with the reset as a protocol on the environment ([[D-0026]],
[[D-0027]]), the accumulators without reset since 2026-10-26 ([[D-0028]]), and
on 2026-10-26 to **140 ps (7.14 GHz)** with the coefficients without reset too
([[D-0029]]), and on 2026-10-27 to **137 ps (7.30 GHz)**, the fastest period that
implementation closed at ([[D-0030]]), and on 2026-10-28 to **113 ps (8.85 GHz)**
with the chain retimed one cycle a cell and one level of arithmetic a stage,
latency sixteen ([[D-0031]]); the clauses below
state what the design meets today, and move toward that goal only as measured
steps reach it.

## Filter intent {#CHR-INTENT-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The block MUST compute the 6-tap finite impulse response

```text ndf:normative
y[n] = c[0]*x[n] + c[1]*x[n-1] + c[2]*x[n-2]
     + c[3]*x[n-3] + c[4]*x[n-4] + c[5]*x[n-5]

     = SUM over k = 0..5 of c[k] * x[n-k],      with x[m] = 0 for m < 0
```

over signed 8-bit samples `x` and signed 8-bit coefficients `c`, in exact
integer arithmetic, accepting one sample per clock cycle indefinitely
([[FIR-TF-001]], [[FIR-EXACT-001]], [[FIR-RATE-001]]).

Exactness is what this tree is measured against, and it occupies the place an
instruction set occupies in a processor tree ([[CHR-SCOPE-002]]): the contract is
an equality, not an error bound. A filter of this shape is conventionally
specified with a rounding rule and a noise bound; this one has neither, because
[[FIR-RANGE-001]] proves the exact result is representable.

## Block boundary {#CHR-SCOPE-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The block is one synchronous unit in one clock domain with one reset. Its whole
surface is a sample input stream, a result output stream, and a coefficient load
path ([[IO-SIG-001]]).

It MUST contain none of the following:

- memory of any kind — no sample buffer, no coefficient store, no addressable state;
- a bus interface, an address decoder, or a configuration register file;
- a scale factor, a rounding stage, or a saturating stage ([[FIR-EXACT-001]], [[Q-003]]);
- flow control in either direction ([[IO-NOBP-001]], [[D-0002]]);
- any state that persists across reset and reaches a result after the first
  `TAPS - 1` following the first coefficient load after it ([[FIR-RESET-001]];
  the accumulators persist since [[D-0028]] and reach only those, and the
  coefficients since [[D-0029]], until that load replaces them).

The coefficient values themselves are outside the block: the block computes with
whatever set was last loaded and ascribes no meaning to it — no unity, no gain
normalisation, no symmetry assumption ([[Q-002]]).

## No instruction set, no external authority {#CHR-SCOPE-002}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The block has no programmer-visible architecture: no instructions, no
architectural registers, no exceptions, no memory model. Nothing outside this
tree is normative for it, and a clause here MUST cite no external specification
as its authority.

What conformance is measured against is arithmetic. An implementation conforms
when, for every input stream, the observed `y` sequence equals the integer
sequence [[CHR-INTENT-001]] defines, cycle for cycle under [[FIR-LAT-001]]. That
is a complete conformance definition, and it is checkable by a golden model of
six lines ([[VER-GOLD-001]]).

Where the design needs a fact this tree does not state, the fact is recorded as a
question under `open/`, never assumed.

## Goals {#CHR-GOAL-001}
<!-- ndf: kind=arch level=should layer=L0 status=draft since=0.1 -->

The design SHOULD achieve:

1. Full rate with no exception: one sample accepted every cycle, forever, with no
   stall condition anywhere in the block ([[FIR-RATE-001]], [[CON-RATE-001]]).
2. A small fixed latency: the result of a sample available a fixed number of
   cycles after that sample is accepted, the fewest the target period allows —
   three at 250 ps, sixteen at 113 ps ([[FIR-LAT-001]], [[D-0031]]). It was one
   cycle, "the cycle after", until 2026-10-14, when the user traded it for the
   period ([[D-0015]]); since [[D-0031]] it also grows by one cycle a tap.
3. Full arithmetic unit utilisation: every multiplier does useful work on every
   accepted sample, with no bubble and no interleaving requirement ([[D-0001]]).
4. A local datapath: cell-to-cell connections only, so the structure extends to
   more taps without a crossbar ([[ARCH-CHAIN-001]]). Until [[D-0031]] the sample
   net was a broadcast, the single exception.
5. A defined result for every sample, except those before the first coefficient
   load after a reset and the first `TAPS - 1` after it, and across a coefficient
   change ([[FIR-RESET-001]], [[IO-COEF-002]]); the exception was bought for the
   period on 2026-10-26 ([[D-0028]], [[D-0029]]), and a load and a drain remove it.
