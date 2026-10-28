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

## Fixed latency of sixteen cycles {#FIR-LAT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 -->

If sample `n` is accepted in cycle `t`, then `y_valid` MUST be high and `y_data`
MUST equal `y[n]` in cycle `t+L`, and `y_valid` MUST be low in every cycle that
is not `L` cycles after an accepted sample:

```text ndf:normative
latency L         16 cycles       y_valid in cycle t+L is x_valid in cycle t
```

Latency is exactly `L` for every sample, with no variation and no warm-up:
`y_valid` is `x_valid` delayed by `L` cycles, nothing more ([[ARCH-BLOCK-001]],
[[IO-RES-001]]). It is counted in clock cycles and not in accepted samples: a
sample's result appears `L` cycles after it was accepted whether or not any
sample follows it, because the registers that carry it free-run
([[FIR-ADV-001]], [[D-0015]]).

Sixteen cycles are the sample's way through the block ([[D-0031]]): the cycle
it is accepted, at whose end cell 5 registers it; four cycles of product, the
rows and then one 3:2 layer a cycle; two of accumulation, stage A and the pair;
five more for the chain's skew, one a cell from cell 5 to cell 0
([[ARCH-CHAIN-001]], [[MAC-REC-001]]); and the four cycles in which cell 0's
pair is resolved, its chunks added and then selected over three stages, into the
output register ([[ARCH-BLOCK-001]]).

**It was six cycles from 2026-10-21 to 2026-10-28** ([[D-0021]]), the same way
through a chain whose cells all ran in the same cycles, with two product stages,
one accumulate stage and a two-stage adder. Retiming the chain one cycle a cell
costs five cycles and is what lets the accumulate stage be cut; the other five
are one level of arithmetic a stage ([[D-0031]]).

**It was five cycles from 2026-10-20 to 2026-10-21** ([[D-0021]]). Once the
input delay is measured against a clock that carries the block's insertion
([[D-0020]]), the sample path from the port cannot carry the product stage
behind it, and the sample is registered at the boundary: one cycle.

**It was three cycles from 2026-10-14 to 2026-10-20** ([[D-0017]]). Toward a
100 ps period ([[D-0016]]) the tree is cut a second time and the output adder
split over two stages; each costs one cycle. The user's ceiling for this design
is twenty-five.

**It was one cycle until 2026-10-14** ([[D-0015]]). The transposed form registers
every partial sum as it is formed, so with the product and the add in one cycle
and the output adder combinational, the last term of `y[n]` was added in the
cycle sample `n` arrived and the result stood at the port one cycle later —
[[D-0001]]'s reason for the form. A 250 ps period needs a register inside the
tree and one after the output adder; each costs one cycle, and the user released
this clause to at most twenty for the purpose. A filter of the same six taps
built in direct form and pipelined to the same period measured six
([[D-0015]]).

**Latency is a reported figure and not only a requirement.** [[VER-STREAM-001]]
requires it be measured out of the block — one accepted sample into an idle
chain, counting cycles to the result — and the flow states the count beside
area, timing and power rather than reading this clause back. The distinction
costs nothing while the two agree and is the whole point when they stop: this is
the number a pipeline stage moves first, and when [[D-0015]] took that route the
change appeared as a figure rather than as a failed assertion. Measured 1 on the
emitted Verilog, the mapped netlist and the routed netlist alike until
2026-10-14; 3 on all three from then until 2026-10-20 (TODO #124e, #130a);
5 on all three from 2026-10-20 (I2, I3); 6 from 2026-10-21 (I4, [[D-0021]]);
16 since 2026-10-28 (I14, [[D-0031]]).

## Data-driven advance {#FIR-ADV-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 -->

The state of the chain — the six coefficient registers and the six accumulator
pairs — MUST advance exactly once per accepted sample and MUST remain unchanged
in every other cycle. Cell `k`'s accumulator pair loads once per accepted
sample, at the end of the cycle `11 - k` cycles after the one it was accepted in
([[MAC-CELL-001]], [[D-0031]]), and in no other cycle; so an idle cycle —
`x_valid` low — MUST leave cell `k`'s accumulator holding its value unless the
cycle `11 - k` before it accepted a sample, and MUST leave every coefficient
register holding its value unless it shifts one in ([[DEF-SAMPLE-001]]). Until
2026-10-28 every pair loaded two cycles after acceptance ([[D-0017]]).

The registers that carry a sample in flight are not the chain's state and are
not held by an idle cycle: the stage registers, the valid bits and the output
register load in every cycle, so a sample already accepted completes and
presents its result `L` cycles after acceptance whatever the input does
meanwhile ([[FIR-LAT-001]], [[D-0015]]). What they hold in a cycle that carries
no sample is read by nothing, because every register that consumes it is
enabled by a valid bit that is low.

The observable consequence is that the output sequence depends only on the
sequence of accepted sample values, never on the cycles between them. A stream
delivered back-to-back and the same stream delivered with arbitrary gaps MUST
produce identical `y` sequences ([[VER-IDLE-001]]).

The converse consequence is the one that catches software out: because idling
does not advance the chain, waiting does not empty it. Partial sums survive an
idle interval of any length, so a drain costs accepted samples and cannot be had
by pausing ([[DEF-DRAIN-001]], [[IO-COEF-002]]).

Until 2026-10-14 the accumulators loaded in the cycle of acceptance itself, and
the clause said an idle cycle left every accumulator unchanged without the
exception; [[D-0015]] put one cycle between the product and the add.

## Reset state, and the drain that starts a stream {#FIR-RESET-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 -->

After reset the block MUST have no sample in flight, and so `y_valid` low for
the `L` cycles that follow ([[ARCH-RESET-001]]). The coefficients are not reset
([[D-0029]]): until a whole load ([[IO-COEF-001]]) they hold the previous
stream's set or power-on values, and every result due for a sample accepted
after a reset and before the first whole load after it MAY carry any value; its
`y_valid` MUST still be presented. A stream that wants the zero filter loads
zeros. Until [[D-0029]] the reset cleared the coefficients, and the block was the
zero filter from reset ([[D-0005]]). A sample accepted in one of the `L - 1` cycles
before a reset cycle is in flight when the reset lands, and its result MUST NOT
be presented: reset discards it with the state it would have entered
([[D-0015]]). A sample accepted `L` or more cycles earlier has already been
presented.

The accumulators are not reset either ([[D-0028]]): they keep the partial sums
of the stream before the reset, or power-on values, and a sample accepted before
the load adds an undefined product to them. A partial sum left in cell `k`
reaches `y` `k` samples later, so it can reach only the first `TAPS - 1`
results after the load, and those are undefined too: a result due for one of
the first `TAPS - 1` samples accepted after the first whole load that follows a
reset MAY carry any value, and its `y_valid` MUST still be presented. Every
later result MUST be exact — [[FIR-TF-001]] over the samples accepted since the
load, whatever the accumulators held ([[MAC-EQV-001]], *Without a drain*). With
no sample between the reset and the load, that is from the `TAPS`th sample after
the reset, as [[D-0028]] stated it.

```text ndf:normative
undefined after a reset    y_data of every result before the first whole load,
                           and of the first TAPS - 1 = 5 results after it
exact                      every result from the TAPS-th = 6th accepted sample
                           after that load on
y_valid                    defined for every result
```

A stream that needs its first result exact loads its coefficients and then
drains the chain ([[DEF-DRAIN-001]]): `TAPS - 1` accepted zero samples after the
load, whose results the consumer MUST discard. After a drain there is no fill transient:
`y[0] = c[0]*x[0]`, `y[1] = c[0]*x[1] + c[1]*x[0]`, and so on, each being
[[FIR-TF-001]] with the zero-padding convention `x[m] = 0 for m < 0` — not an
approximation of it. This holds because the drained accumulators are exactly the
mathematical initial condition, which is the `n = -1` base case of
[[MAC-EQV-001]], and not because the pipeline has had time to fill. The drain
MUST follow the first whole load after a reset: its samples are zero, so a
loaded coefficient adds nothing, but an unloaded one is no defined number to
multiply by zero ([[D-0029]]). Later loads MAY come before or after a drain.
Until [[D-0028]] the reset cleared the accumulators and the first result after a
reset was already exact.

"After reset" is after [[IO-RST-001]]'s protocol since [[D-0026]]: `rst` held
for `N` cycles and `x_valid` and `c_shift` low for `N` after it. While a reset
is reaching the registers — the `N - 1` cycles after its first — `y_valid` and
`y_data` are undefined, so a result due there MAY be lost or presented with any
value; a result due in a reset's first cycle is presented, and none after the
first `N`. Until 2026-10-23 a one-cycle reset took effect at one edge and the
outputs were defined in every cycle.
