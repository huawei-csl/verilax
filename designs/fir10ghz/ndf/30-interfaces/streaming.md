# Streaming and Coefficient Interfaces

The complete signal surface of the block: the sample stream in, the result
stream out, and the serial coefficient load — including the one contract in this
tree that is genuinely awkward, what a coefficient change does to samples already
in the chain ([[IO-COEF-002]]).

## Signal list {#IO-SIG-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 -->

The block MUST present exactly these signals, and no others:

```text ndf:normative
clk      in    1   rising-edge clock; every signal below is synchronous to it
rst      in    1   synchronous reset, active high; held at least N cycles (IO-RST-001)

x_valid  in    1   a sample is presented in this cycle
x_data   in    8   signed two's-complement sample, valid when x_valid is high

y_valid  out   1   a result is presented in this cycle
y_data   out  32   signed two's-complement result, valid when y_valid is high

c_shift  in    1   shift one coefficient byte into the chain in this cycle
c_in     in    8   signed two's-complement coefficient byte, valid when c_shift is high
```

Eight signals, 51 bits, no handshake in either direction ([[IO-NOBP-001]]) and no
configuration path ([[CHR-SCOPE-001]]). `x_data` and `c_in` are read only in the
cycles their qualifier is high and MAY hold any value otherwise. Reset drives the
block to its one defined state ([[ARCH-RESET-001]], [[FIR-RESET-001]]), under the
protocol of [[IO-RST-001]]. Until 2026-10-23 one cycle of `rst` was sufficient
and the cycle after it was a normal cycle ([[D-0026]]).

## Reset protocol {#IO-RST-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 depends-on=ARCH-RESET-001,CON-TIME-001 -->

The environment MUST hold `rst` high for at least `N` consecutive cycles, and
MUST keep `x_valid` and `c_shift` low in the `N` cycles after the last of them.
In return the block MUST be in [[ARCH-RESET-001]]'s reset state when that window
ends, from any prior state, and MUST behave from the next cycle on exactly as if
every register that has a reset had been reset at one common edge (since
[[D-0028]] the accumulators have none and since [[D-0029]] the coefficients have
none, and [[FIR-RESET-001]] says what that leaves undefined). `y_valid` and `y_data` are
undefined in the `N - 1` cycles that follow the first cycle of a reset, and a
consumer MUST NOT read them there; after those, `y_valid` is low until a sample
accepted after the window is presented.

```text ndf:normative
reset hold        rst high for at least N consecutive cycles
quiet window      x_valid and c_shift low in the N cycles after rst falls
undefined         y_valid and y_data, in the N - 1 cycles after a reset's first
N                 2 cycles
timing            the rst port is an N-cycle path: setup N, hold N - 1
                  (CON-TIME-001)
```

Why it is a protocol and not a property of the block: since [[D-0026]] the
`rst` port is not timed as a single-cycle path. Reset is held for many cycles in
any system, so its tree is allowed `N` periods, and each register may see `rst`
rise, and fall, at any one of the `N` edges after the port does — its neighbour
at another. `N` cycles high put every register in reset together at the `N`th
edge at the latest. The quiet window covers the release: the reset state is a
fixed point of the block while `x_valid` and `c_shift` are low (no accumulator
loads without its enable, no coefficient without `c_shift`, every valid bit
takes the zero of the one before it), so a register released early holds what
reset put there until the last one is released too. And while a reset is still
reaching the registers, some hold their old state and some do not, which is why
the outputs are undefined in the cycles after it is asserted. The cycle in which
`rst` first rises still presents what was due in it ([[FIR-RESET-001]]): it
shows the state the edge before it left.

`x_data` and `c_in` MAY carry any value in the window, as in any cycle with
their qualifier low ([[IO-SIG-001]]). An environment that cannot keep the window
has to register its own release; one that holds `rst` for fewer than `N` cycles
may leave a register that never saw it.

## Sample input stream {#IO-SAMP-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 -->

A sample is accepted in every cycle in which `x_valid` is high, unconditionally
and with no acknowledgement ([[FIR-RATE-001]]). The producer MAY hold `x_valid`
high indefinitely and MAY lower it at any time, in any pattern, without
restriction.

A cycle with `x_valid` low is an idle cycle and MUST NOT advance the chain: no
sample index is consumed, the value on `x_data` is ignored entirely, and no
accumulator changes value except to take in the sample accepted in the cycle
before, which is the cycle every accepted sample's accumulation happens in
([[FIR-ADV-001]], [[DEF-SAMPLE-001]], [[D-0015]]). An idle cycle is invisible in
the output sequence — it delays the next result by one cycle and changes nothing
about its value, and it does not delay a result already in flight.

## Result output stream {#IO-RES-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 -->

`y_valid` MUST be high in exactly the cycles that come `L` cycles after an
accepted sample — `L = 6`, [[FIR-LAT-001]] — and `y_data` MUST then carry that
sample's result. It was the cycles immediately following one until 2026-10-14
([[D-0015]]), three cycles after one until 2026-10-20 ([[D-0017]]), and five
until 2026-10-21 ([[D-0021]]). The
correspondence is one-to-one and order-preserving, so a consumer that counts
`y_valid` cycles knows the sample index without any tag on the interface.

`y_data` is 32 bits and the value it carries occupies at most 18 ([[FIR-RANGE-001]]);
the upper bits are sign extension, not information ([[D-0004]]). `y_data` MAY hold
any value in a cycle with `y_valid` low, and a consumer reading it then reads
nothing meaningful.

## No back-pressure {#IO-NOBP-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 -->

The interface carries no `ready` signal in either direction. The consumer MUST
accept `y_data` in the cycle `y_valid` is high; a result that is not taken in
that cycle is lost. The output register that holds it loads in every cycle and
`y_valid` stands for one, and neither the register nor cell 0's accumulator
behind it waits for the consumer: the next accepted sample overwrites both
([[MAC-REC-001]], [[ARCH-BLOCK-001]]). That register is a pipeline stage, not a
buffer — it holds one result for one cycle, as the accumulator did before
[[D-0015]].

This is a contract on the consumer, and it is the whole cost of [[D-0002]]. A
consumer that cannot guarantee it needs a buffer of its own, sized to the burst
it lets the producer emit — which is a property of that system, not of this block.
Whether the block should ever gain flow control is [[Q-004]].

## Serial coefficient load {#IO-COEF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 -->

Coefficients MUST be loaded through a serial shift chain that reuses the
cell-to-cell adjacency the datapath already has ([[D-0003]]). One 8-bit path, one
control bit, no address and no parallel write port:

```text ndf:normative
A cycle with c_shift high performs, at the clock edge that ends the
next cycle (D-0032: c_shift and c_in are registered at the boundary,
as the sample is), with the c_in presented in the c_shift cycle:

    c[5] <- c_in        c[4] <- c[5]        c[3] <- c[4]
    c[2] <- c[3]        c[1] <- c[2]        c[0] <- c[1]

The old c[0] is discarded.  Six such cycles replace the whole set:

    shift 1  presents c[0]   ... which ends in cell 0 after all six shifts
    shift 2  presents c[1]
    shift 3  presents c[2]
    shift 4  presents c[3]
    shift 5  presents c[4]
    shift 6  presents c[5]   ... which stays in cell 5

That is, tap 0 first and tap 5 last: the tap that multiplies the newest
sample enters the chain first and travels furthest.
```

Since [[D-0032]] the shift lands one edge later than the cycle that asks for
it, which is the same edge later at which the sample reaches the chain
([[D-0021]]); under [[IO-COEF-003]] no result can tell the two timings apart,
so [[IO-COEF-002]]'s window and its `n0` are unchanged. Until then the shift
took effect at the edge ending the `c_shift` cycle itself.

Since [[D-0023]] each cell holds its coefficient as radix-4 Booth digits,
encoded once on the way in from `c_in` ([[MAC-CELL-001]]); `c[k]` above is the
value those digits represent, and every statement here is about that value.

A load MUST be exactly six shifts. A shorter burst leaves a rotated mixture of
old and new coefficients in the cells, which is a legal hardware state and a
meaningless filter; the six-shift rule is what makes a coefficient set atomic and
what lets [[IO-COEF-002]] name a single sample index at which it takes effect.

## Coefficient change while samples are in flight {#IO-COEF-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 -->

A coefficient load replaces the six coefficients but leaves the accumulators
untouched, and the accumulators hold partial sums formed with the old
coefficients ([[DEF-TRANSPOSED-001]]). A load applied to a chain that is not
drained therefore produces a window of five results in which old and new
coefficients mix. The block MUST produce exactly this window — the case is
defined, not forbidden:

```text ndf:normative
Let c be the old set, c' the new set, and let n0 be the index of the first
sample accepted after the sixth shift of the load.

  y[n]        n <= n0-1 :  all six taps use c
  y[n0 + d]   d = 0..4  :  taps 0..d use c',  taps d+1..5 use c
  y[n]        n >= n0+5 :  all six taps use c'

  y[n0+d] = SUM over i = 0..d   of c'[i] * x[n0+d-i]
          + SUM over i = d+1..5 of c[i]  * x[n0+d-i]

Why: cell i multiplies x[m-i] at sample index m-i, so the coefficient that
reaches y[m] through tap i is whichever value cell i held at index m-i.
That is c' exactly when m-i >= n0, i.e. when i <= m-n0.
```

Five results, `y[n0]` through `y[n0+4]`, and no more: `y[n0+5]` and everything
after it use the new set alone, and `y[n0-1]` and everything before it use the
old set alone. The window is five wide because five is the number of taps behind
tap 0, and it would be `N-1` wide for `N` taps ([[PRM-TAPS-001]]).

Software has two ways to live with this, and MUST choose one:

1. **Drain first.** Present five accepted samples with `x_data = 0` immediately
   before the load ([[DEF-DRAIN-001]]). Then every old-coefficient term in the
   window multiplies a zero sample, the window collapses to the new filter's own
   zero-padded start-up, and the switch is clean. The cost is five sample slots
   and five discarded results. Note that idling for five cycles does **not** do
   this ([[FIR-ADV-001]]).
2. **Accept the window.** Take `y[n0] … y[n0+4]` as defined-but-mixed and discard
   them, or use them, knowing the formula above gives their exact value.

**Samples in flight do not change the window** ([[D-0015]]). A sample's product
is formed, and its coefficient read, in the cycle after the sample is accepted
(since [[D-0021]] every cell registers the sample first; until then in the cycle
of acceptance) — and a shift in that cycle takes effect only at its end, after
the product has read the coefficient. The pipeline carries the product onward
and not the coefficient. So `n0` is still the
first sample accepted after the sixth shift, the window is still `y[n0] …
y[n0+4]`, and a load MAY begin in the cycle after the last sample before it
while that sample is still in flight: the shift reaches no sample already
accepted. A drain ([[DEF-DRAIN-001]]) is complete for this purpose as soon as its
fifth zero sample is accepted, for the same reason.

Whether the hardware should discharge this obligation itself — a shadow
coefficient bank, or a flush input that injects the five zero samples — is
[[Q-001]].

## Load and sample are mutually exclusive {#IO-COEF-003}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 -->

`c_shift` and `x_valid` MUST NOT be high in the same cycle, and `c_shift` MUST
NOT be high in any of the five cycles after a cycle in which `x_valid` was high:

```text ndf:normative
load gap          5 cycles        c_shift low in cycles t+1 .. t+5 after an
                                  accepted sample in cycle t (D-0031)
```

A cell's coefficient register is an operand of that cell's product rows, so a
cell whose coefficient shifts before it has multiplied an accepted sample has no
defined coefficient for that product ([[MAC-CELL-001]]). Since [[D-0031]] cell
`k` multiplies a sample in cycle `t + 6 - k`, cell 0 five cycles after cell 5,
so the shifts are held off for five cycles; a `c_shift` MAY be high after that
while the sample is still in the pipeline, because its products no longer read
the coefficient ([[IO-COEF-002]], [[D-0015]]). Until 2026-10-28 every cell
multiplied in the cycle after acceptance, and the rule was about the cycle of
acceptance only.

The rule is what keeps [[IO-COEF-002]] expressible. With the load and the stream
separated, a coefficient set changes between two sample indices and the window
starts at one nameable `n0`. If they overlapped, each cell would change
coefficient at a different sample index — cell 5 six samples before cell 0 — and
the mixed window would be ten results wide and dependent on the shift timing
rather than five and dependent only on `n0`.

The producer therefore lowers `x_valid` for the five cycles before a load and
the six cycles of it. That costs eleven sample slots and, by [[FIR-ADV-001]],
drains nothing; until [[D-0031]] it cost six. Relaxing this rule is
part of [[Q-001]].
