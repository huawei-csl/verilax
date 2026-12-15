# The Verification Model

[`acceptance.md`](acceptance.md) says what MUST be checked. This file says what
does the checking: the model the block is compared against, the model that
predicts the interface cycle by cycle, and the vocabulary the stimulus is
written in. Without it the acceptance clauses name "an integer golden model" and
leave the most consequential object in the verification flow unspecified — and
an oracle that quietly agreed with the implementation would make every `VER-*`
clause in this tree report green over nothing.

Three objects, and the distinction between them is load-bearing throughout:

| | What it is | What it is for |
| --- | --- | --- |
| **golden model** | [[FIR-TF-001]]'s convolution in unbounded integers ([[VER-MODEL-001]]) | the oracle — conformance is equality with it ([[CHR-SCOPE-002]]) |
| **cycle reference** | [[MAC-REC-001]]'s recurrence played per clock cycle ([[VER-MODEL-003]], [[VER-REF-001]]) | predicting `y_valid` and `y_data` on traces the golden model cannot express |
| **stimulus vocabulary** | [[IO-SIG-001]]'s input surface as one record per cycle ([[VER-STIM-001]]) | writing a test in the clauses' own terms rather than in signal wiggles |

The ladder is the ordinary one and it starts where conformance is defined.
[[CHR-SCOPE-002]] is the L0 intent — "conformance is measured against
arithmetic … checkable by a golden model of six lines" — the seven L1 clauses
here are the contracts that sentence implies, the two L2 clauses are the
mechanisms chosen to meet them, and [[VER-SELF-001]] is the L3 acceptance
criterion over the lot.

That puts contracts about the test bench in the same L1 denominator as contracts
about the block, which is deliberate. [[CHR-SCOPE-002]] makes the model part of
the definition of conformance rather than a convenience beside it, so a tree
that specified the filter and left the oracle to the test author's discretion
would have an unspecified term in its central equality.

## The golden model is the oracle {#VER-MODEL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 depends-on=FIR-TF-001,FIR-EXACT-001 model=designs/fir10ghz/tests/fir6_model.py -->

The oracle MUST be a direct transcription of [[FIR-TF-001]] and nothing else:

```text ndf:normative
golden(c, x) -> y        c  the six coefficients in tap order c[0] ... c[5]
                         x  the sequence of accepted sample values
                         y  one result per accepted sample, same order

  y[n] = SUM over k = 0..5 of c[k] * x[n-k]      n = 0 .. len(x)-1
                                                 x[m] = 0 for m < 0
```

Four properties MUST hold of it, and each is a way an oracle stops being one:

1. **Unbounded arithmetic.** It MUST evaluate in an integer type that cannot
   overflow, and MUST NOT round, truncate, shift, scale or saturate at any point
   ([[FIR-EXACT-001]]). An oracle computing in 32 bits would wrap exactly where a
   defective implementation wraps, and the two would then agree.
2. **Independence.** It MUST NOT read the implementation: no import that
   resolves under `designs/fir10ghz/hw/`, no width, count or constant taken from the
   generated Verilog, and no value derived from a simulation of either. A number
   the oracle takes from the thing under test is a number it cannot disagree
   about.
3. **No special case for the start-up.** The zero-padding convention
   `x[m] = 0 for m < 0` is the whole of the prologue rule, and the model MUST
   NOT discard, tag or specially compute `y[0] … y[5]` ([[FIR-RESET-001]]).
4. **Legible.** It MUST stay short enough to be checked against [[FIR-TF-001]]
   by reading it. [[CHR-SCOPE-002]] rests conformance on a model "of six lines",
   and an oracle elaborate enough to need tests of its own has become a second
   design, which would itself need an oracle.

Its alphabet MUST be wider than the block's: the model accepts any integer
coefficient and sample, not only the `-128 … +127` of [[PRM-WIDTH-001]], which
is what makes property 1 checkable at all ([[VER-SELF-001]]). Inside the block's
own alphabet no result can reach `2^31` ([[FIR-RANGE-001]]), so an oracle
restricted to that alphabet could not be distinguished from a wrapping one.

## The oracle generalises to a changing coefficient set {#VER-MODEL-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 depends-on=IO-COEF-002,VER-MODEL-001 -->

[[IO-COEF-002]] defines a five-result window in which old and new coefficients
mix, and a conforming test MUST predict those five results term for term rather
than bound them. The oracle MUST therefore extend to a coefficient set that
changes between accepted samples:

```text ndf:normative
golden_mixed(C, x) -> y     C[n][k]  the value cell k held at sample index n

  y[n] = SUM over k = 0..5 of C[n-k][k] * x[n-k]      x[m] = 0 for m < 0

This is IO-COEF-002's sentence as a function: "cell i multiplies x[m-i] at
sample index m-i, so the coefficient that reaches y[m] through tap i is
whichever value cell i held at index m-i."
```

It MUST reduce to [[VER-MODEL-001]]: `golden_mixed` with every row equal to `c`
MUST give `golden(c, x)` for every `x`, and that reduction MUST be checked over
random inputs rather than assumed ([[VER-SELF-001]]). The reduction is what
makes this a generalisation of the oracle instead of a second, unpinned one.

A test MUST NOT accept a window result because it lies between the old filter's
response and the new filter's. Both bracket the correct value, and so does an
implementation that mixes the coefficients at the wrong index — which is the
defect [[VER-COEF-002]] exists to catch.

## The cycle reference is subordinate to the oracle {#VER-MODEL-003}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 depends-on=VER-MODEL-001,FIR-LAT-001,FIR-ADV-001 -->

The oracle is indexed by accepted sample ([[DEF-SAMPLE-001]]) and so cannot
express a trace that resets mid-stream, loads coefficients mid-stream, or idles.
A second model MUST exist for those, predicting `y_valid` and `y_data` for every
clock cycle of an arbitrary trace ([[VER-REF-001]] is the mechanism), and it MUST
be subordinate to the oracle in three stated ways:

1. It MUST contain no rule that is not a clause of this tree.
2. Its agreement with [[VER-MODEL-001]] MUST be established — over random
   coefficient sets and every stream length from 1 upward — before any test uses
   it. Otherwise a test comparing the block against the reference compares two
   transcriptions of one misreading, and [[MAC-EQV-001]]'s proof goes unchecked
   at exactly the `n = 0` base case where it is least obvious.
3. Where a property can be checked against [[VER-MODEL-001]] directly, a test
   MUST use the oracle. The reference is for what the oracle cannot see —
   `y_valid` per cycle ([[VER-STREAM-001]]), idle gaps ([[VER-IDLE-001]]),
   mid-stream reset ([[VER-RESET-001]]) and mid-stream load ([[VER-COEF-002]]).

It MUST evaluate in the same unbounded arithmetic as [[VER-MODEL-001]], for the
reason given there. Why a second model is admitted at all, rather than each
clause predicting its own traces by hand, is [[D-0007]].

## Stimulus is written in the interface's own terms {#VER-STIM-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 depends-on=IO-SIG-001,IO-COEF-001,IO-COEF-003,DEF-DRAIN-001 -->

Stimulus MUST be a sequence of records, one per clock cycle, carrying exactly
the five input signals of [[IO-SIG-001]] — `rst`, `x_valid`, `x_data`,
`c_shift`, `c_in` — and a test MUST NOT drive the block any other way. The named
patterns MUST be defined once, with these meanings and no others:

```text ndf:normative
reset          N cycles, rst high, then N cycles with x_valid
               and c_shift low; N = 2                           IO-RST-001
load(c)        five cycles with x_valid and c_shift low, then
               exactly six cycles, c_shift high, presenting
               c[0], c[1], c[2], c[3], c[4], c[5] in that order IO-COEF-001, -003
partial(v)     the same five cycles, then fewer than six such
               cycles — the rotated mixture                     IO-COEF-001, -003
samples(x)     one cycle per element, x_valid high, x_data = x  FIR-RATE-001
idle(m, g)     m cycles, x_valid low, x_data = g and ignored    FIR-ADV-001
impulse        samples([1, 0, 0, 0, 0, 0])                      VER-COEF-001
drain          samples([0, 0, 0, 0, 0]) — five ACCEPTED zeros   DEF-DRAIN-001
```

`reset` carries [[IO-RST-001]]'s quiet window in the pattern itself, so no
test can follow a reset with a sample too early by accident; it was one cycle of
`rst` until 2026-10-23 ([[D-0026]]). A test that means to drive a shorter reset,
or none of the window, MUST build it explicitly from single cycles. `load` and
`partial` carry [[IO-COEF-003]]'s five quiet cycles the same way, since
[[D-0031]]; until then they were the shifts alone.

Two of these carry a rule the vocabulary MUST enforce rather than leave to its
caller. `load` MUST reject an argument that is not exactly six coefficients: a
shorter burst is a different thing with a different meaning, and
[[IO-COEF-001]]'s atomicity is what lets [[IO-COEF-002]] name a single `n0`. And
`drain` MUST be five accepted samples of zero and MUST NOT be spelled as five
idle cycles, which is the single most likely way for a test in this tree to
check nothing at all ([[FIR-ADV-001]], [[DEF-DRAIN-001]]).

No pattern MAY assert `c_shift` and `x_valid` in the same cycle, or `c_shift`
in the five cycles after `x_valid` ([[IO-COEF-003]]); a test that deliberately builds that violation to confirm it
is flagged MUST construct it explicitly rather than through these patterns.

Writing the protocol once, here, is what keeps each acceptance test about its
clause rather than about where `y_valid` lands.

## Random stimulus is reproducible, and stated counts are floors {#VER-STIM-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 depends-on=VER-GOLD-001,VER-STREAM-001 -->

Random stimulus MUST be reproducible from the test source alone: one named
generator ([[VER-PRNG-001]] is the chosen one), seeded with a value fixed in the
source, drawing in a stated order. A failing comparison MUST report the
coefficient set, the sample sequence and the index of the first differing
result, so that the failure replays without the seed and without the generator.

The counts the acceptance clauses state — 10^6 random streams over lengths 1 to
12 ([[VER-GOLD-001]]) and 10^6 consecutive accepted cycles ([[VER-STREAM-001]])
— are floors. A test MAY be configured to run more; a test configured to run
fewer MUST fail rather than report a reduced pass. A gate that can be asked to
check less than its clause states is a gate that reports green over a hole, and
that failure is silent in a way a red test never is.

## A second transcription is inadmissible until it is pinned {#VER-PIN-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 depends-on=VER-MODEL-001,VER-STIM-002 -->

The bulk of [[VER-GOLD-001]] is large enough that the oracle and the generator
MAY be re-implemented in a second language for throughput ([[D-0006]]). Where
they are, that implementation's verdict MUST NOT be believed until both halves
are pinned against the reference implementation, in the same run and before the
bulk result is read:

```text ndf:normative
generator   at least 2000 streams regenerated by the reference implementation
            of VER-PRNG-001 and compared value for value — every coefficient,
            every sample, every length

oracle      at least 400 of those streams driven through the ordinary
            per-cycle path of VER-STIM-001, their results compared against
            VER-MODEL-001 result for result
```

Both comparisons MUST fail the run when they disagree and MUST NOT be skipped
while the second implementation is in use. Without them the bulk verdict is that
implementation checking itself over stimulus it also chose, which establishes
that it is self-consistent and nothing about the block.

The second implementation is a transcription and MUST stay one. It MUST NOT
acquire behaviour the reference does not have, and a divergence found by the pin
is a defect in the transcription rather than a licence to compare the two
loosely.

## The oracle is pointed at the emitted hardware, at every stage of it {#VER-DUT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 depends-on=VER-MODEL-001,VER-STIM-001 -->

The oracle MUST be compared against generated hardware, and MUST NOT be compared
against a second description of the same source. Comparing a generator's input
against a transcription of that input establishes that the two agree, and
establishes nothing whatever about the hardware.

Three artifacts describe the block by the time it is a layout, and the same
oracle driven by the same stimulus MUST be run against each of them:

```text ndf:normative
rtl     the emitted Verilog, as the synthesiser elaborates it
synth   the technology-mapped netlist, with its cell models
pnr     the placed-and-routed netlist, with its cell models

Same oracle (VER-MODEL-001), same stimulus vocabulary (VER-STIM-001), same
counts (VER-STIM-002).  A leg that checks less than another is not a leg.
```

The first is the only one that can answer a structural claim, and the other two
are the only ones that can answer anything at all about the design after mapping
and after placement. An implementation that ran the first alone would be
verifying a description that every later tool is free to change: logic synthesis
and place-and-route each rewrite the design completely, and [[MAC-EQV-001]]'s
proof is about the arithmetic rather than about any tool's fidelity to it.

Two consequences are stated so a leg cannot quietly become weaker than its
siblings. Structural claims about the emitted Verilog — the port list of
[[IO-SIG-001]], the cell count of [[ARCH-BLOCK-001]], the flip-flop count of
[[CON-RES-001]] — MUST be checked in the `rtl` leg and MUST NOT be counted as
checked in the other two: a netlist of technology cells has no `pyc_reg` to
count and cannot answer them either way. And a gate leg's stimulus MUST begin
with a reset: a technology flip-flop comes out of a simulator undefined, and it
is [[VER-STIM-001]]'s `reset` — [[IO-RST-001]]'s protocol, sufficient by
[[ARCH-RESET-001]] — that puts the netlist in a defined state before the first
result is compared. A
leg whose first accepted sample preceded a reset would be comparing the oracle
against whatever the simulator's X policy happened to be ([[D-0008]]).

If the simulator a leg needs is unavailable, the run MUST fail. A conformance
test that skips reports green over a hole; a conformance test that errors
reports a missing tool, and only the second is true. This applies to each of the
three legs on its own: two green legs and one skipped leg is not a pass.

## The reference recurrence, per cycle {#VER-REF-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=VER-MODEL-003 depends-on=MAC-REC-001,ARCH-RESET-001,IO-COEF-001,IO-RES-001 -->

The cycle reference of [[VER-MODEL-003]] MUST implement exactly these five
rules, one per clause, and no others:

```text ndf:normative
State: c[0..5] and r[0..5], both integer, both unbounded, and a line of
L entries (valid, value), L = FIR-LAT-001's latency, all (0, 0) at the start
but c and r, which start undefined.
For each cycle of the trace, in this order:

  emit       y_valid <- the oldest entry's valid               FIR-LAT-001
             y_data  <- the oldest entry's value               IO-RES-001

  if rst     c[0..5] <- undefined ;  r[0..5] <- undefined ;
             every entry's valid <- 0                          ARCH-RESET-001
             (c[k] and r[k] are undefined at the start too, and an
              x_valid update of r[k] is undefined while r[k+1] or
              c[k] is, x_data = 0 included)
  otherwise
    if x_valid r[k] <- c[k]*x_data + r[k+1] for k = 5..0,
               with r[6] = 0                                   MAC-REC-001
    if c_shift c[k] <- c[k+1] for k = 0..4 ;  c[5] <- c_in     IO-COEF-001

  shift      drop the oldest entry; append (x_valid and not rst, r[0])
                                                               FIR-LAT-001

  and in a cycle with x_valid low, no r[k] and no c[k] changes FIR-ADV-001
  except by c_shift
```

The reference updates `r` in the cycle a sample is accepted and delays what it
emits by the whole latency; the block accumulates one cycle later and delays the
rest ([[MAC-CELL-001]]). The two present the same interface, because nothing
reads `r` except through the line, and the coefficient a product uses is the
one in place at acceptance in both ([[IO-COEF-002]]). Since [[D-0032]] the block
also takes a shift one edge later than the reference, as it takes the sample one
edge later; [[IO-COEF-003]] keeps every shift clear of every product, so the
coefficient a product reads is still the reference's. Emit precedes the update
and the shift follows it because `y_data` in cycle `t+L` is the accumulator as
sample `n` left it in cycle `t` ([[FIR-LAT-001]]); a reference that emitted after
shifting would be one cycle early. At `L = 1` the line is one entry deep and the
five rules are the ones this clause stated until 2026-10-14, when [[D-0015]] made
`L` three: emit the previous cycle's `x_valid` and the current `r[0]`. Clearing
every entry's valid at reset is [[FIR-RESET-001]]'s discarding of the samples in
flight.

`y_data` in a cycle with `y_valid` low carries whatever the line holds. A test
MUST NOT compare it, because [[IO-RES-001]] leaves it undefined and a reference
that fixed a value for it would be checking a contract the tree does not make.
For the same reason a test MUST NOT compare a `y_data` the reference computes
from an undefined `c` or `r` — every result after a reset until a whole load,
and the first `TAPS - 1` after that load, unless a drain has defined them
([[FIR-RESET-001]], [[D-0028]], [[D-0029]]) — and MUST compare its `y_valid`.
Until 2026-10-26 the reset rule cleared `r`, and `c` to zero.

## The stimulus generator {#VER-PRNG-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=VER-STIM-002 depends-on=FIR-RANGE-001 -->

The generator of [[VER-STIM-002]] MUST be `splitmix64`, specified here exactly
enough to be re-implemented from this clause — which is what [[VER-PIN-001]]
needs and what [[Q-008]] questions:

```text ndf:normative
64-bit state s, seeded once per stimulus sequence.  One draw:

  s   <- (s + 0x9E3779B97F4A7C15)  mod 2^64
  z   <- s
  z   <- ((z XOR (z >> 30)) * 0xBF58476D1CE4E5B9)  mod 2^64
  z   <- ((z XOR (z >> 27)) * 0x94D049BB133111EB)  mod 2^64
  out <- z XOR (z >> 31)

An int8 draw is  b = out AND 0xFF  read as  b - 256 if b > 127 else b,
uniform over the whole alphabet -128 ... +127 of FIR-RANGE-001.

One random stream draws in exactly this order:
  length         = min_len + (out mod (max_len - min_len + 1))
  c[0..5]        = six int8 draws, tap order
  x[0..length-1] = length int8 draws
```

The draw order is as normative as the arithmetic. Two implementations that
compute the same `out` sequence but consume it in a different order produce
different streams from the same seed, and [[VER-PIN-001]]'s comparison would
then fail for a reason that is not a defect in either.

## The model checks itself {#VER-SELF-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=VER-MODEL-001,VER-MODEL-002,VER-MODEL-003,VER-STIM-001,VER-STIM-002,VER-PIN-001,VER-DUT-001 -->

A test MUST establish the seven contracts above, and MUST do so without the
device under test wherever the property is one of the model alone:

1. **Independence** ([[VER-MODEL-001]]). Nothing the model imports resolves
   under `designs/fir10ghz/hw/`, and no constant in it is read from the generated
   Verilog. This is checked structurally, on the module itself.
2. **Unboundedness** ([[VER-MODEL-001]]). Given coefficients and samples outside
   the block's alphabet, chosen so the exact result exceeds `2^31`, the model
   MUST return that exact result and not a wrapped one.
3. **Reduction** ([[VER-MODEL-002]]). Over random sets and random streams, the
   mixed oracle with a constant coefficient history MUST equal the oracle.
4. **Subordination** ([[VER-MODEL-003]], [[VER-REF-001]]). Over random sets and
   every stream length from 1 upward, the cycle reference's `y_valid`-gated
   results MUST equal the oracle's, including at `n = 0`.
5. **Vocabulary** ([[VER-STIM-001]]). Each pattern MUST be asserted against its
   clause: `load` is six `c_shift` cycles presenting `c[0] … c[5]` in order and
   refuses any other length; `idle` never asserts `x_valid`; `drain` is five
   accepted zero samples and not five idle cycles; no pattern asserts `c_shift`
   with `x_valid`.
6. **Reproducibility** ([[VER-STIM-002]], [[VER-PRNG-001]]). The generator MUST
   reproduce a vector recorded in the test from its seed alone, and a run
   configured below a clause's stated count MUST raise rather than run.
7. **Pinning and subject** ([[VER-PIN-001]], [[VER-DUT-001]]). The
   second-language transcription MUST be compared at the sizes [[VER-PIN-001]]
   states before the bulk verdict is read; the artifact under simulation MUST be
   one the flow generated rather than a description of its source; and all three
   legs [[VER-DUT-001]] names MUST have run, each against its own artifact, with
   no leg skipped and none checking less than the others.

Criterion 1 is why this clause exists. Every other `VER-*` clause in this tree
compares the block against the model, so a model derived from the block would
make all of them pass; no test of the block can catch that, and only a test of
the model can.
