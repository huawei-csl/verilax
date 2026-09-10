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
rst      in    1   synchronous reset, active high; one cycle is sufficient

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
block to its one defined state ([[ARCH-RESET-001]], [[FIR-RESET-001]]).

## Sample input stream {#IO-SAMP-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 -->

A sample is accepted in every cycle in which `x_valid` is high, unconditionally
and with no acknowledgement ([[FIR-RATE-001]]). The producer MAY hold `x_valid`
high indefinitely and MAY lower it at any time, in any pattern, without
restriction.

A cycle with `x_valid` low is an idle cycle and MUST NOT advance the chain: no
accumulator changes value, no sample index is consumed, and the value on
`x_data` is ignored entirely ([[FIR-ADV-001]], [[DEF-SAMPLE-001]]). An idle cycle
is invisible in the output sequence — it delays the next result by one cycle and
changes nothing about its value.

## Result output stream {#IO-RES-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 -->

`y_valid` MUST be high in exactly the cycles immediately following an accepted
sample, and `y_data` MUST then carry that sample's result ([[FIR-LAT-001]]). The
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
that cycle is lost, because the block has no output register beyond cell 0's
accumulator and that accumulator is overwritten by the next accepted sample
([[MAC-REC-001]]).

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
A cycle with c_shift high performs, at the same clock edge:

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

Whether the hardware should discharge this obligation itself — a shadow
coefficient bank, or a flush input that injects the five zero samples — is
[[Q-001]].

## Load and sample are mutually exclusive {#IO-COEF-003}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 -->

`c_shift` and `x_valid` MUST NOT be high in the same cycle. A cell's coefficient
register is an operand of that cell's multiplier, so a cell that shifts and
multiplies at the same edge has no defined coefficient for that product
([[MAC-CELL-001]]).

The rule is what keeps [[IO-COEF-002]] expressible. With the load and the stream
separated, a coefficient set changes between two sample indices and the window
starts at one nameable `n0`. If they overlapped, each cell would change
coefficient at a different sample index — cell 5 six samples before cell 0 — and
the mixed window would be ten results wide and dependent on the shift timing
rather than five and dependent only on `n0`.

The producer therefore lowers `x_valid` for the six cycles of a load. That costs
six sample slots and, by [[FIR-ADV-001]], drains nothing. Relaxing this rule is
part of [[Q-001]].
