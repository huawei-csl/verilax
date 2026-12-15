# Verification / Acceptance Criteria

A conformance checklist over the L1 contracts. Because [[CHR-SCOPE-002]] defines
conformance as an arithmetic equality, one criterion — [[VER-GOLD-001]] — carries
most of the weight, and the rest exist to pin down what a golden-model comparison
cannot see: timing, idle behaviour, reset, and the coefficient window.
[[VER-BULK-001]] is the exception on both counts, because it looks at the
criterion that carries the weight rather than past it: it fixes the trace each of
[[VER-GOLD-001]]'s 10⁶ streams is simulated as, and states how many cycles that
comes to.

What does the checking is specified beside this file, in
[`model.md`](model.md): the golden model itself ([[VER-MODEL-001]]), the
cycle-accurate reference that predicts the traces a golden model cannot express
([[VER-MODEL-003]]), and the vocabulary the stimulus is written in
([[VER-STIM-001]]). An unspecified oracle would let every criterion below report
green over nothing, and no test of the block can catch that ([[VER-SELF-001]]).

## Golden-model equivalence {#VER-GOLD-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=FIR-TF-001,FIR-EXACT-001 -->

A test MUST compare the block against the golden model of [[VER-MODEL-001]] —
[[FIR-TF-001]]'s six-term convolution in unbounded integer arithmetic, with
`x[m] = 0` for `m < 0` — and every result MUST match bit for bit, with no
tolerance and no discarded prologue beyond the drain [[FIR-RESET-001]] puts in
front of a stream since [[D-0028]], whose results are not the stream's.

The comparison MUST cover at least: 10⁶ uniformly random sample streams under
random coefficient sets; every stream length from 1 to 12 samples, which is where
the zero-padded start-up and the six-deep history are both visible; and the
corner coefficient sets (all zero, all `-128`, all `+127`, a single non-zero tap
at each of the six positions, and alternating `±128`). A single-tap set at
position `k` MUST reproduce the input delayed by `k` and scaled, which localises
a wiring error to one cell.

Matching a floating-point reference to within a tolerance does not establish
conformance here; the contract is an equality over the integers. The structural
claim behind it — that the chain's recurrence is that convolution — is
[[MAC-EQV-001]], and a test that exercises only steady-state samples checks the
corollary while leaving the base case unchecked.

## What one bulk stream simulates {#VER-BULK-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=FIR-RESET-001,IO-COEF-001,FIR-LAT-001,IO-RES-001 depends-on=VER-GOLD-001,VER-STIM-001,VER-PIN-001,ARCH-RESET-001 -->

[[VER-GOLD-001]] states a count of streams, and a count of streams is not a
count of cycles. Each of its streams MUST be simulated as a self-contained trace
in the vocabulary of [[VER-STIM-001]], and that trace MUST be exactly this
shape:

```text ndf:normative
per stream, len = the length VER-PRNG-001 draws, 1 ... 12

  reset         2N cycles,  rst high N, then N idle              IO-RST-001
  load(c)        6 cycles,  c_shift high, c[0] ... c[5] in order  IO-COEF-001
  drain          5 cycles,  x_valid high, x_data 0                DEF-DRAIN-001
  samples(x)   len cycles,  x_valid high                          FIR-RATE-001
  tail           L cycles,  idle — the last L results appear      FIR-LAT-001
               -------------------------------------------------
               2N + 11 + L + len cycles, exactly 5 + len carry y_valid,
               of which the len after the drain's are compared    IO-RES-001

With N = 2 (IO-RST-001) and L = 6 (FIR-LAT-001) that is 21 + len cycles.  At
VER-GOLD-001's floor — 10^6 streams, lengths uniform over 1 ... 12, mean 6.5:

  simulated cycles   ~ 10^6 * (21 + 6.5) =  ~27.5 million
  compared results   ~ 10^6 * 6.5        =   ~6.5 million
  of which fixed        10^6 * 21        =    21   million, 76 % of the cycles
```

None of the four fixed segments MAY be dropped to shorten the trace, because each
of them is a clause. The leading `reset` and `drain` are what make the streams
independent and what put [[FIR-RESET-001]]'s zero-padded start-up in every one of
the 10⁶: since [[D-0028]] the reset leaves the previous stream's partial sums in
the accumulators, so every drain walks a real history out, and a run whose drain
failed to would compare `y[0]` against it. A bulk run that reset once and
concatenated its streams would compare each `y[0]` against the previous stream's
history and would have no start-up left to check. The drain's five results
carry `y_valid` and are checked for it; their `y_data` is what [[FIR-RESET-001]]
leaves undefined, and is not compared. The drain was added on 2026-10-26
([[D-0028]]), and the trace was `16 + len` before it. The `load` MUST be a whole set of six and MUST NOT be trimmed to the taps
a short stream can reach — a partial load is the rotated mixture of
[[IO-COEF-001]], which is a different filter. The `tail` is the only place the
last `min(L, len)` results are ever presented ([[FIR-LAT-001]]), so a trace
ending with its last accepted sample would leave them uncompared, and one of them
is the result that closes the six-deep history. It was one cycle, and the trace
`8 + len`, until 2026-10-14 ([[D-0015]]); the `reset` was one cycle, and the
trace `7 + L + len`, until 2026-10-23 ([[D-0026]]).

`y_valid` MUST be checked in the `11 + L + len` cycles that follow the `reset`,
and not only in the `len` that carry a compared result: low through the six
`load` cycles and the first `L` cycles of the drain and the samples, then high in
exactly the `5 + len` cycles that come `L` after a drain or sample cycle, and
low after them.
That is [[IO-RES-001]]'s one-to-one correspondence read out ~13.5 million times,
and a run that instead sampled `y_data` at indices it computed for itself would
agree with an implementation whose `y_valid` never rose at all.

The `reset` cycles themselves are the ones whose `y_valid` a bulk run MAY leave
uncompared. By [[FIR-LAT-001]] it presents the `x_valid` of `L` cycles before,
and for the first stream of a run there is no such cycle — the value is whatever
the simulator initialised the valid pipeline to. Resting any part of the
verdict on a simulator's X policy is what [[D-0008]] declines to do.

The shape is also what makes [[VER-PIN-001]]'s pin a pin. Its 400 driven streams
go through the ordinary per-cycle path of [[VER-STIM-001]]; were the bulk engine
to build a differently shaped trace, those 400 would pin the oracle over
stimulus the other 10⁶ never see. Why the bulk is simulated by a second
implementation at all — and why the cycles rather than the ~6.5 million results
are the figure that decides it — is [[D-0006]]; it measured ~14.5 million cycles,
and the trace has grown twice since.

## Overflow freedom {#VER-RANGE-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=FIR-RANGE-001 -->

A test MUST drive the extremal cases [[FIR-RANGE-001]] names and confirm the
exact values: all six coefficients `-128` with six samples of `-128` MUST give
`y = +98304`, and the same coefficients with six samples of `+127` MUST give
`y = -97536`. Both MUST be produced without saturation, wrap or clamp anywhere in
the block.

The proof is exhaustive by construction — the input alphabet of one product is
`256 × 256` pairs — so the per-cell bounds of [[PRM-ACCW-001]] SHOULD be
discharged by an assertion on every accumulator rather than by sampling: assert
`-m*16256 <= r[k] <= m*16384` with `m = 6-k`, and let a random stream of any
length attempt to violate it. Under the tapered option this assertion is what
catches the one-bit sizing error that clause warns about, on the single input
pair `c[5] = x[n] = -128`.

## Full rate and fixed latency {#VER-STREAM-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=FIR-RATE-001,FIR-LAT-001,IO-RES-001,IO-NOBP-001,CON-RATE-001,ARCH-BLOCK-001 -->

With `x_valid` held high for 10⁶ consecutive cycles, a test MUST confirm that
every cycle accepts a sample, that `y_valid` is high in every cycle from cycle
`L` onward (counting the first accepted cycle as 0), and that the count of
`y_valid` cycles equals the count of `x_valid` cycles exactly once the last `L`
results have drained. It MUST confirm that `y_data` in cycle `t+L` is the result
of the sample accepted in cycle `t`, for every `t`, which pins latency at exactly
[[FIR-LAT-001]]'s `L` cycles with no variation. It was `t+1` until 2026-10-14
([[D-0015]]).

The negative half MUST also be shown: no stall condition exists. A test that
searches for any input sequence, coefficient set or internal state in which a
presented sample is refused MUST find none — there is no `ready`, so the failure
mode to look for is a dropped or duplicated result rather than a de-asserted
handshake ([[D-0002]]).

**The latency MUST also be measured, and not only predicted.** The check above
holds [[FIR-LAT-001]] by predicting where `y_valid` lands for a whole trace,
which is the stronger check and produces no number: a block whose latency
changed fails the prediction without stating what the latency became. So a test
MUST additionally drive one accepted sample into an otherwise idle block and
count the cycles until the result appears, report that count, and assert it
against [[FIR-LAT-001]]'s `L`, read out of that clause.

The two are not redundant and the second is not a weaker copy of the first. This
one exists because the figure was expected to move: [[D-0009]] rejected pipelining
the multiplier because it would cost [[FIR-LAT-001]] its one cycle and left that
route open, and on the day [[D-0015]] took it the flow reported the new latency
rather than only a red assertion. The measurement runs against every artifact
[[VER-DUT-001]] names, so a latency that changed under mapping or placement —
which would be a defect in a tool, not in this tree — is visible as a
disagreement between the three legs.

## Idle cycles do not advance the chain {#VER-IDLE-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=FIR-ADV-001,IO-SAMP-001 -->

A test MUST run one random sample stream twice — once back-to-back, once with
`x_valid` gaps of random length inserted at random positions and random garbage
driven on `x_data` during the gaps — and confirm the two `y` sequences are
identical value for value. This is the whole of the data-driven property: the
output depends on the sequence of accepted samples and on nothing about the
cycles between them.

The test MUST include a gap longer than six samples' worth of cycles placed in
the middle of the stream, which is the case that distinguishes a chain that idles
from one that leaks: a chain that advanced on idle cycles would have flushed
itself with the stale `x_data` and would produce different results after the gap
([[DEF-DRAIN-001]]).

It MUST also include gaps shorter than [[FIR-LAT-001]]'s `L`, of one cycle
especially, and the comparison MUST include the timing of each result and not
only its value: every result of the gapped run MUST appear `L` cycles after its
own sample's acceptance, whether the cycles after that sample were idle or not.
That is the case that distinguishes a pipeline that free-runs from one that
advanced only on `x_valid` and would hold a result in flight until the next
sample pushed it out ([[FIR-ADV-001]], [[D-0015]]).

## Reset state and the first outputs {#VER-RESET-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=FIR-RESET-001,IO-SIG-001,IO-RST-001 -->

A test MUST confirm that [[IO-RST-001]]'s reset followed by a whole load of
zero coefficients leaves the block the zero filter from any reachable prior
state ([[ARCH-RESET-001]]), every result from the `TAPS`th accepted sample after
the load on exact: `y = 0` from the sixth sample, whatever partial sums the
prior state left in the accumulators ([[FIR-RESET-001]], [[D-0028]],
[[D-0029]]). It MUST confirm that samples accepted after a reset and before any
coefficient load each present exactly one result with `y_valid` exact, and that
the reference leaves every one of their `y_data` undefined. Because neither the
accumulators nor the coefficients have a reset, every simulation of the emitted
Verilog MUST power the registers up with arbitrary contents rather than zero,
so that no test can rest on a zero no clause promises; and every stimulus that
compares a result MUST load a coefficient set after each reset before it,
zeros where it wants the zero filter.

Because the reset tree is an `N`-cycle path ([[D-0026]]), a test MUST also drive
the emitted Verilog with every register bit entering and leaving reset in its
own cycle — each a delay of `0 … N - 1` cycles on the rise and on the fall of
`rst`, drawn independently, over at least 16 draws — under the protocol, and
confirm that `y_valid` and `y_data` match [[VER-REF-001]] in every cycle outside
[[IO-RST-001]]'s undefined ones. A delay that never takes effect would pass that
test on any block, so the same test MUST show at least one draw on which a
stream presented without the quiet window disagrees with the reference.

It MUST then load a coefficient set and drain the chain, and confirm that the
very first results after the drain are already exact: `y[0] = c[0]*x[0]`,
`y[1] = c[0]*x[1] + c[1]*x[0]`, and so on through `y[5]`, each matching the
zero-padded golden model with nothing discarded after the drain. A test that
begins comparing at sample 6 of the stream would pass on a drain that left the
accumulators arbitrary, and would therefore verify nothing about
[[FIR-RESET-001]]'s start-up.

## Coefficient shift chain {#VER-COEF-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=IO-COEF-001,IO-COEF-003 -->

A test MUST confirm that six `c_shift` cycles presenting `c[0] … c[5]` in that
order place `c[k]` in cell `k`, observed through the filter's response to an
impulse rather than through internal state: after the load, a single sample of
`+1` followed by five of `0` MUST yield `y = c[0], c[1], c[2], c[3], c[4], c[5]`
in successive results. That sequence is the impulse response, and it is a direct
readback of the coefficient ordering of [[IO-COEF-001]].

A test MUST also confirm the partial-load behaviour that clause defines: after
three shifts of a new set, the cells hold a rotated mixture, and the impulse
response MUST show exactly that mixture. Asserting `c_shift` together with
`x_valid` is a protocol violation ([[IO-COEF-003]]) and MUST be flagged by an
interface assertion rather than given a defined result.

## The coefficient-change window {#VER-COEF-002}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=IO-COEF-002 -->

A test MUST stream samples continuously, interrupt them for a six-shift
coefficient load at a random index `n0`, resume, and confirm that the five
results `y[n0] … y[n0+4]` match the mixed-coefficient formula of [[IO-COEF-002]]
term for term, through the mixed oracle of [[VER-MODEL-002]] — not merely that
they lie between the two pure responses, which both of them do and so does an
implementation that mixes at the wrong index. It MUST
confirm the window's edges as sharply as its interior: `y[n0-1]` MUST match the
old filter exactly and `y[n0+5]` MUST match the new filter exactly.

The drain path MUST be checked as well. Presenting five accepted samples of
`x_data = 0` before the load MUST make all five window results equal the new
filter's zero-padded start-up, and the same experiment with five **idle** cycles
instead of five zero samples MUST leave the mixed window intact — that negative
result is the one that proves the block is data-driven rather than time-driven
([[FIR-ADV-001]], [[DEF-DRAIN-001]]).

## Coverage note {#VER-COV-001}
<!-- ndf: kind=info level=may layer=L3 status=draft since=0.1 -->

Deliberate gaps at `spec-v0.1`. The six glossary clauses
([[DEF-TAP-001]], [[DEF-CELL-001]], [[DEF-SAMPLE-001]], [[DEF-TRANSPOSED-001]],
[[DEF-DRAIN-001]], [[DEF-VT-001]]) are `layer=L1 level=must` in house style and
carry no acceptance criterion, because a definition fixes a spelling rather than
a behaviour; closing them is not intended. [[DEF-VT-001]] joined them on
2026-09-18 with [[CON-TECH-001]], which introduced a term of art this tree had
not needed before.

Three constraints are reported and none of them is closeable here.
[[CON-TIME-001]] and [[CON-RES-001]] carried ⟨TBD⟩ markers instead of numbers
until 2026-09-18, because no technology had been chosen; one now is, the
question that owned both closed on the measurement, and each states a figure.
They stay in the reported gap for a better reason than before: a period and an
area are claims about a *build*, and nothing in this directory drives a build and
reads its slack back. [[CON-TECH-001]] joins them and is the one gap here that is
newly opened rather than inherited — it is `level=must`, and no criterion
verifies that a build used the library, corner and threshold it names. Closing
any of the three means an acceptance criterion over `scripts/flow.sh`'s own
output, which this tree does not have;
[`../open/Q-010.md`](../open/Q-010.md) holds that, together with what the
2026-09-18 closure does not cover.

The three `kind=option` parameters ([[PRM-TAPS-001]], [[PRM-WIDTH-001]],
[[PRM-ACCW-001]]) are open by intent: they describe the design space rather than
a chosen point. The last of the three left `level=tbd` on 2026-09-18, so this
tree now carries no `tbd` clause at all.

Questions are not counted here. A `Q-*` file records something undecided and a
gap in this note is a clause nobody verifies; the linter derives the gap list
from the IDs this clause names, so naming a question in it would report an open
question as an unverified contract.
