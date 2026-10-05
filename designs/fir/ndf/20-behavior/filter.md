# Filter Behavior

The observable contract: what the block computes, how exactly, how fast, and what
it holds at reset. Everything here is stated over accepted samples and clock
cycles alone — the chain that implements it is [`../10-architecture/chain.md`](../10-architecture/chain.md).

## Transfer function {#FIR-TF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 -->

For every accepted sample index `n >= 0`, the block MUST produce

```text ndf:normative
y[n] = SUM over k = 0..5 of c[k] * x[n-k]

  x[n]  signed 8-bit sample accepted at index n,  x[m] = 0 for m < 0
  c[k]  signed 8-bit coefficient of tap k, k = 0..5, the set last loaded
  y[n]  signed 32-bit result
```

evaluated in the integers, with `c[k]` the coefficient set in place when sample
`n` was accepted ([[IO-COEF-002]] states what happens when that set changes
between samples). The sample history is unbounded in principle and six deep in
practice: `y[n]` depends on `x[n]` through `x[n-5]` and on nothing older.

The output sequence is one-to-one with the input sequence and in the same order:
one `y` per accepted `x`, no reordering, no dropped or repeated result
([[FIR-LAT-001]]).

## Exact arithmetic {#FIR-EXACT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 -->

Every arithmetic operation in the block MUST be exact over the integers. The
block MUST apply no rounding, no truncation, no shifting, no scale factor and no
saturation, at any point between `x_data` and `y_data`:

- each product `c[k] * x[n-k]` contributes the exact value of the full 16-bit signed product of its 8-bit factors;
- each sum is the exact signed sum of its operands, never losing a bit of its value;
- `y_data` is the mathematical value of [[FIR-TF-001]], sign-extended to 32 bits.

Exactness is a property of values, not of how a value is carried. An
implementation MAY hold a value in redundant form — as a carry-save pair whose sum
is the value — and MAY compute modulo `2^W` wherever [[FIR-RANGE-001]] proves the
value fits `W` signed bits, because a bit dropped above that width carries nothing
of the value. That reading is explicit since 2026-10-05, when the cells moved to
carry-save accumulation ([[D-0014]]); until then the clause said "the full 16-bit
signed product" and "sign extension and never a discarded bit", which described
the one carry-propagate arithmetic the block then had.

The contract is an equality, so there is no error term to bound and no fixed-point
scale to agree on. `c` and `x` are integers, `y` is their exact convolution, and
any interpretation of them as fractions belongs to the consumer. This is why the
tree has no rounding rule to choose ([[Q-003]]), and it is only sustainable
because [[FIR-RANGE-001]] proves the exact value always fits.

## Overflow freedom {#FIR-RANGE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 -->

No value anywhere in the block can leave the range of its register, and the proof
is arithmetic rather than an assumption about input statistics — there is no
input the block rejects, and no clamping is REQUIRED anywhere:

```text ndf:normative
Signed 8-bit factors           -128 <= c[k] <= 127  and  -128 <= x[n] <= 127
                               so |c[k]| <= 128 and |x[n]| <= 128

One product                    |c[k] * x[n-k]| <= 128 * 128 = 16384 = 2^14
                               exact range [-16256, +16384]
                                 +16384 = (-128) * (-128)   attainable
                                 -16256 = (-128) * (+127)   attainable

Six products                   |y[n]| <= 6 * 16384 = 98304
                               exact range [-97536, +98304], both attainable
                               (all six c[k] = -128, all six x[n-k] = -128 or +127)

Fits in int32                  98304 <= 2^31 - 1 = 2147483647     headroom 21845x
Fits in int18                  98304 <= 2^17 - 1 = 131071
Does not fit in int17          98304  > 2^16 - 1 = 65535
```

Eighteen bits therefore suffice for the result and the interface carries 32
anyway; that gap is deliberate and recorded in [[D-0004]]. The per-cell bounds,
which are tighter than the six-product bound and size the accumulator width,
are derived in [[PRM-ACCW-001]].

## Full rate, unconditionally {#FIR-RATE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 -->

The block MUST accept a sample in every cycle in which one is presented, without
limit and without exception. There is no cycle, no input value, no coefficient
set and no internal state in which a presented sample is refused or deferred: the
initiation interval is 1 for every sample and every sequence of samples
([[CON-RATE-001]]).

Because a stall cannot arise, the block exposes no flow control ([[IO-NOBP-001]]).
A `ready` output would carry the constant 1 for the lifetime of the design, and
an interface signal with one reachable value is an untested path, not a feature
([[D-0002]]).

## One-cycle latency {#FIR-LAT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 -->

If sample `n` is accepted in cycle `t`, then `y_valid` MUST be high and `y_data`
MUST equal `y[n]` in cycle `t+1`, and `y_valid` MUST be low in every cycle that
does not follow an accepted sample. Latency is exactly one cycle for every
sample, with no variation and no warm-up: `y_valid` is `x_valid` delayed by one
cycle, nothing more ([[ARCH-BLOCK-001]], [[IO-RES-001]]).

One cycle is the whole latency because the transposed form registers every
partial sum as it is formed, so the last term of `y[n]` is added in the same
cycle sample `n` arrives ([[MAC-REC-001]]). A filter of the same six taps built
in direct form registers the sample six times before the sum is complete
([[D-0001]]).

**Latency is a reported figure and not only a requirement.** [[VER-STREAM-001]]
requires it be measured out of the block — one accepted sample into an idle
chain, counting cycles to the result — and the flow states the count beside
area, timing and power rather than reading this clause back. The distinction
costs nothing while the two agree and is the whole point when they stop: this is
the number a pipeline stage moves first, [[D-0009]] left that route open, and a
latency that has changed should appear as a figure rather than as a failed
assertion. Measured 1 on the emitted Verilog, the mapped netlist and the routed
netlist alike.

## Data-driven advance {#FIR-ADV-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 -->

The state of the block MUST advance exactly once per accepted sample and MUST
remain unchanged in every other cycle. An idle cycle — `x_valid` low — MUST leave
every accumulator and every coefficient register holding the value it held before
it ([[DEF-SAMPLE-001]], [[MAC-CELL-001]]).

The observable consequence is that the output sequence depends only on the
sequence of accepted sample values, never on the cycles between them. A stream
delivered back-to-back and the same stream delivered with arbitrary gaps MUST
produce identical `y` sequences ([[VER-IDLE-001]]).

The converse consequence is the one that catches software out: because idling
does not advance the chain, waiting does not empty it. Partial sums survive an
idle interval of any length, so a drain costs accepted samples and cannot be had
by pausing ([[DEF-DRAIN-001]], [[IO-COEF-002]]).

## Reset state and the absence of a fill transient {#FIR-RESET-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 -->

After reset the block MUST behave as the exact zero filter over an all-zero
history: all six coefficients zero, all six accumulators zero, `y_valid` low
([[ARCH-RESET-001]], [[D-0005]]). Samples accepted before any coefficient load
therefore produce exact zeros, which is a defined result rather than an
undefined one.

Once a coefficient set is loaded, the first result is already exact. There is no
fill transient and no prologue to discard: for a stream started from reset,
`y[0] = c[0]*x[0]`, `y[1] = c[0]*x[1] + c[1]*x[0]`, and so on, each being
[[FIR-TF-001]] with the zero-padding convention `x[m] = 0 for m < 0` — not an
approximation of it. This holds because the cleared accumulators are exactly the
mathematical initial condition, which is the `n = -1` base case of [[MAC-EQV-001]],
and not because the pipeline has had time to fill.

A consumer therefore MUST discard no leading outputs. The first six results are
the correct convolution of a zero-padded stream, and they differ from the
steady-state results only in that the padding is visible in them.
