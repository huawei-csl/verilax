"""VER-RESET-001 — reset state and the first outputs.

    "A test MUST confirm that IO-RST-001's reset followed by a load of zero
     coefficients leaves the block the zero filter from any reachable prior
     state, every result from the `TAPS`th accepted sample after the load on
     exact ..."

    "It MUST then drain the chain, load a coefficient set and confirm that the
     very first results after the drain are already exact ..."

Since D-0028 the accumulators have no reset, and since D-0029 the coefficients
have none either: a reset clears the valid pipeline and leaves every partial sum
and every coefficient where it was, so every stimulus loads a set after a reset
— zeros where it wants the zero filter — before it compares a result. A partial sum
left in cell `k` reaches the output `k` samples later — `r[0][n] = c[0]*x[n] +
r[1][n-1]` — so the first `TAPS - 1` results after a reset are the only ones it
can touch (FIR-RESET-001), and a drain is what turns them into the zero-padded
start-up. Both halves are observable at `y_data` without a port IO-SIG-001 does
not have. The simulators power the registers up at random (`fir6_sim.POWER_ON`),
so a test that leaned on a zero the reset no longer writes fails here.

Since D-0026 (2026-10-23) the reset is IO-RST-001's protocol — `rst` for N
cycles, then N cycles with `x_valid` and `c_shift` low — because the `rst` port
is timed as an N-cycle path, and a register may leave reset up to N - 1 cycles
after its neighbour. The last section drives exactly that: a harness whose
every register bit sees `rst` rise and fall at its own delay.
"""

from __future__ import annotations

import pytest

from fir6_drive import drive_stream
from fir6_model import (
    LATENCY,
    N_TAPS,
    PROLOGUE,
    RESET_CYCLES,
    Cycle,
    SplitMix64,
    drain_cycles,
    fir6,
    fresh_cycles,
    idle_cycles,
    load_cycles,
    partial_load_cycles,
    reset_cycle,
    reset_cycles,
    sample_cycles,
    simulate_reference,
)


def reachable_prior_states():
    """Named cycle prefixes that leave the block in genuinely different states.

    "from any reachable prior state" cannot be exhaustive, so this covers the
    kinds of state the block can be in: mid-stream with partial sums in flight,
    mid-load with a rotated coefficient mixture, at the arithmetic extremes,
    idling with state held, and freshly reset already.
    """
    rng = SplitMix64(0x5747E_0000)
    coefs = [rng.next_i8() or 3 for _ in range(N_TAPS)]

    return {
        "untouched since power-on": [],
        "mid-stream, partial sums in flight":
            reset_cycles() + load_cycles(coefs)
            + sample_cycles([rng.next_i8() or 5 for _ in range(9)]),
        "mid-load, rotated coefficient mixture":
            reset_cycles() + load_cycles(coefs)
            + sample_cycles([rng.next_i8() or 7 for _ in range(4)])
            + partial_load_cycles([11, -22, 33]),
        "at the arithmetic extremes":
            reset_cycles() + load_cycles([-128] * N_TAPS)
            + sample_cycles([-128] * 12),
        "idling with state held":
            reset_cycles() + load_cycles(coefs)
            + sample_cycles([rng.next_i8() or 9 for _ in range(6)])
            + idle_cycles(17, x_data=-73),
        "already reset": reset_cycles() + reset_cycles(),
    }


@pytest.mark.parametrize("name,prefix", sorted(reachable_prior_states().items()))
def test_the_reset_protocol_and_a_zero_load_clear_everything(sim, name, prefix):
    """IO-RST-001's reset, a load of zeros, then accepted samples: from the
    sixth on, every result is zero.

    ARCH-RESET-001: no register depends on another's reset value, so there is
    no reset sequence and no reset counter — only IO-RST-001's N cycles and its
    quiet window. The load makes the coefficients zero (D-0029: the reset no
    longer does), so every term a sample accepted after it contributes is zero;
    what the first `TAPS - 1` results carry is whatever partial sums the prefix
    left (D-0028), and the `TAPS`th has none left to carry. Eight samples, so
    three results stand beyond the five a leftover can reach.
    """
    xs = [107, -113, 61, -29, 89, -127, 31, 23]
    cycles = (list(prefix) + reset_cycles() + load_cycles([0] * N_TAPS)
              + sample_cycles(xs) + idle_cycles(LATENCY))
    results = sim.run(cycles).results()

    # The prefix's own samples produce their own results first — those
    # accepted `L` or more cycles before the reset, the last of them in the
    # reset cycle itself, since outputs are what the block presents during a
    # cycle and reset acts at the end of it. The ones still in flight are
    # discarded (FIR-RESET-001, D-0015); the reference counts which.
    before = sum(simulate_reference(list(prefix) + reset_cycles())[0])
    got = results[before:]

    assert len(got) == len(xs), "one result per accepted sample, IO-RES-001"
    assert got[PROLOGUE:] == [0] * (len(xs) - PROLOGUE), (
        f"after {name}, the reset protocol did not leave the block the zero "
        f"filter once a leftover partial sum has nowhere left to go: {got}")


def test_samples_before_any_load_are_undefined_but_presented(sim):
    """FIR-RESET-001 since D-0029: no load since the reset, no defined result.

    D-0005 cleared the coefficient registers so a stream that starts before the
    first coefficient load would produce zeros; D-0029 took that reset for the
    period, and the user's stimuli load zeros after every reset instead. Before
    a load every `y_data` is power-on or pre-reset state, so the reference
    marks every one undefined and nothing compares it — but every sample still
    presents exactly one result, `y_valid` exact (IO-RES-001).
    """
    xs = [-128, 127, 0, 64, -1, 99, -55, 12]
    cycles = reset_cycles() + sample_cycles(xs) + idle_cycles(LATENCY)
    want_valid, want_data = simulate_reference(cycles)
    trace = sim.run(cycles)

    assert trace.y_valid == want_valid
    assert len(trace.results()) == len(xs), "one result per accepted sample"
    assert [d for v, d in zip(want_valid, want_data) if v] == [None] * len(xs), (
        "the reference left a result defined that no load has defined")

    # A zero load, and the same samples: the zero filter, once the leftovers
    # the unloaded cells formed have walked out (the first TAPS - 1).
    loaded = reset_cycles() + load_cycles([0] * N_TAPS) + sample_cycles(xs) + idle_cycles(LATENCY)
    assert sim.run(loaded).results()[PROLOGUE:] == fir6([0] * N_TAPS, xs)[PROLOGUE:]


def test_the_first_six_results_are_already_exact(sim):
    """`y[0] = c[0]*x[0]`, `y[1] = c[0]*x[1] + c[1]*x[0]`, and so on through `y[5]`.

    FIR-RESET-001: after the drain there is no fill transient and nothing more
    to discard, because the drained accumulators are the mathematical initial
    condition — the `n = -1` base case of MAC-EQV-001 — and not a pipeline that
    has had time to fill. Each of the first six results is written out term by
    term here rather than deferred to the golden model, since the clause names
    them. `drive_stream` resets, loads and drains, and drops the drain's results.
    """
    coefs = [3, -5, 7, -11, 13, -17]
    xs = [10, -20, 30, -40, 50, -60, 70, -80]
    got = drive_stream(sim, coefs, xs)

    c = coefs
    assert got[0] == c[0] * xs[0]
    assert got[1] == c[0] * xs[1] + c[1] * xs[0]
    assert got[2] == c[0] * xs[2] + c[1] * xs[1] + c[2] * xs[0]
    assert got[3] == c[0] * xs[3] + c[1] * xs[2] + c[2] * xs[1] + c[3] * xs[0]
    assert got[4] == (c[0] * xs[4] + c[1] * xs[3] + c[2] * xs[2]
                      + c[3] * xs[1] + c[4] * xs[0])
    assert got[5] == (c[0] * xs[5] + c[1] * xs[4] + c[2] * xs[3]
                      + c[3] * xs[2] + c[4] * xs[1] + c[5] * xs[0])
    assert got == fir6(coefs, xs), "no leading result may be discarded"


def test_no_leading_result_may_be_discarded(sim):
    """The zero padding is visible in the first six results, and is correct.

    "The first six results are the correct convolution of a zero-padded stream,
    and they differ from the steady-state results only in that the padding is
    visible in them." Checked by comparing a short stream against the tail of a
    longer one that begins with six explicit zeros: prepending zeros to the
    input must reproduce the same results shifted by six.
    """
    rng = SplitMix64(0x0FAD_0000)
    for _ in range(50):
        coefs = [rng.next_i8() for _ in range(N_TAPS)]
        xs = [rng.next_i8() for _ in range(10)]

        direct = drive_stream(sim, coefs, xs)
        padded = drive_stream(sim, coefs, [0] * N_TAPS + list(xs))

        assert padded[:N_TAPS] == [0] * N_TAPS
        assert padded[N_TAPS:] == direct, (
            "explicit zero padding and the drained chain must be the same "
            "initial condition")


def test_reset_takes_effect_at_the_same_edge(sim):
    """Reset is synchronous — IO-SIG-001, ARCH-RESET-001.

    The sample presented in the first reset cycle itself is not accepted: reset
    clears the valid pipeline at that edge, so it wins. The cycle after the
    protocol's quiet window is already a normal cycle, with no reset sequence to
    wait out — the drain that follows is FIR-RESET-001's, for the accumulators
    the reset leaves as they were (D-0028), and it is ordinary samples.
    """
    coefs = [9, -8, 7, -6, 5, -4]
    xs = [40, -50, 60]
    cycles = (fresh_cycles(coefs) + sample_cycles([99, 98])
              # Let both results out before the reset (FIR-LAT-001); the
              # discarding of samples still in flight is the next test's.
              + idle_cycles(LATENCY - 1)
              # A reset presented together with a sample: the sample is refused
              # and the state clears, so what follows is a fresh filter.
              + [Cycle(rst=1, x_valid=1, x_data=77)] + reset_cycles()[1:]
              + load_cycles(coefs) + drain_cycles()
              + sample_cycles(xs) + idle_cycles(LATENCY))
    got = sim.run(cycles).results()[PROLOGUE:]

    assert got[:2] == fir6(coefs, [99, 98])
    assert len(got) == 2 + PROLOGUE + len(xs), "the sample presented with rst was refused"
    assert got[2 + PROLOGUE:] == fir6(coefs, xs), (
        "the cycle after the protocol's reset is already a normal cycle")


def test_reset_discards_the_samples_in_flight(sim):
    """FIR-RESET-001: a sample accepted in the `L - 1` cycles before a reset
    never presents a result; one accepted `L` or more cycles before it has.

    D-0015's reading of reset with a pipeline in it. Reset clears the valid
    pipeline with the state, so nothing in flight reaches the port — and the
    result that was due in the reset cycle itself is still presented, because
    reset acts at the end of the cycle.
    """
    coefs = [1, 0, 0, 0, 0, 0]
    for gap in range(LATENCY + 1):
        cycles = (fresh_cycles(coefs) + sample_cycles([5])
                  + idle_cycles(gap) + reset_cycles() + idle_cycles(LATENCY + 1))
        trace = sim.run(cycles)
        want, _ = simulate_reference(cycles)
        assert trace.y_valid == want
        # the reset lands `gap + 1` cycles after the sample was accepted
        assert trace.results()[PROLOGUE:] == ([5] if gap + 1 >= LATENCY else []), (
            f"a sample accepted {gap + 1} cycle(s) before a reset")


# ── IO-RST-001: every register leaves reset in its own cycle ─────────────
#
# D-0026 times the `rst` port as an N-cycle path, so the reset tree may take up
# to N periods: each flip-flop sees `rst` rise at one of N edges and fall at one
# of N edges, and its neighbour at others. `sim/rst-skew/pyc_rst_skew.v` is a
# reset that does exactly that, per bit, from `+rst_seed`, and
# `fir6_sim.skewed_verilog` puts it in front of every register — the emitted
# Verilog unchanged around it. A test of the RTL leg only: a gate netlist has no
# `dff_*` register primitive to rewrite, and its zero-delay simulation has no
# tree to skew.

SKEW_SEEDS = range(24)


@pytest.fixture(scope="module")
def skewed():
    import fir6_sim
    return fir6_sim.skewed_sim(RESET_CYCLES)


def undefined_cycles(cycles) -> set[int]:
    """IO-RST-001: the N - 1 cycles after the first cycle of every reset.

    While a reset spreads through the tree some registers are cleared and some
    are not, so `y_valid` and `y_data` there carry no defined value. The first
    cycle of a reset still presents what was due in it (FIR-RESET-001).
    """
    out, prev = set(), 0
    # A trace that opens in reset has no state before it for its first cycle to
    # present: power-on leaves every register random (`POWER_ON`), so the first
    # cycle of that reset is as undefined as the N - 1 after it. Which register
    # bit happens to power on high is the simulator's draw, not the design's.
    if cycles and cycles[0].rst:
        out.add(0)
    for t, c in enumerate(cycles):
        if c.rst and not prev:
            out.update(range(t + 1, t + RESET_CYCLES))
        prev = c.rst
    return out


def disagreements(trace, cycles) -> list[int]:
    """Cycles outside IO-RST-001's window where the block and the reference differ."""
    want_valid, want_data = simulate_reference(cycles)
    skip = undefined_cycles(cycles)
    # A `None` result is one FIR-RESET-001 leaves undefined (D-0028): its
    # `y_valid` is still compared, its `y_data` is not.
    return [t for t in range(len(cycles)) if t not in skip and (
        trace.y_valid[t] != want_valid[t]
        or (want_valid[t] and want_data[t] is not None
            and trace.y_data[t] != want_data[t]))]


def protocol_trace(seed: int) -> list:
    """Random traffic broken by protocol resets, landing in every kind of state."""
    rng = SplitMix64(0x5E5E_7000 + seed)
    cycles = reset_cycles()
    for _ in range(40):
        roll = rng.next_u64() % 100
        if roll < 50:
            cycles += sample_cycles([rng.next_i8() for _ in range(1 + rng.next_u64() % 9)])
        elif roll < 70:
            cycles += idle_cycles(1 + rng.next_u64() % 4, x_data=rng.next_i8())
        elif roll < 82:
            cycles += load_cycles([rng.next_i8() for _ in range(N_TAPS)])
        elif roll < 88:
            cycles += partial_load_cycles([rng.next_i8() for _ in range(1 + rng.next_u64() % 5)])
        else:
            # a reset held for N or more cycles, wherever the traffic is
            cycles += [reset_cycle()] * (rng.next_u64() % 3) + reset_cycles()
    return cycles + idle_cycles(LATENCY)


@pytest.mark.needs_rtl
@pytest.mark.parametrize("seed", SKEW_SEEDS)
def test_staggered_reset_under_the_protocol_matches_the_reference(skewed, seed):
    """Every register bit enters and leaves reset at its own edge, and the
    outputs are the reference's, cycle for cycle, outside IO-RST-001's window.

    The reset state is a fixed point of the block under idle inputs — every
    accumulator holds without its enable, every coefficient without `c_shift`,
    every valid bit takes a zero from the one before it — so a register
    released early in the quiet window stays where reset put it while a late
    one leaves reset. This is that argument, run: 24 layouts of the tree, each a
    different draw of every bit's two delays, under ~40 resets each.
    """
    cycles = protocol_trace(seed)
    trace = skewed.with_plusargs(f"+rst_seed={seed}").run(cycles)
    bad = disagreements(trace, cycles)
    assert not bad, f"seed {seed}: the block leaves the reference in cycles {bad[:10]}"


@pytest.mark.needs_rtl
def test_the_window_is_what_makes_it_safe(skewed):
    """A stream presented in the first cycle after `rst` falls is lost or
    corrupted on some layout of the tree, and on the plain harness on none.

    Without this the test above could pass on a harness whose skew never took
    effect. IO-RST-001 is broken here on purpose: `rst` held N cycles, then
    samples at once, with no quiet window. Since D-0029 the registers the skew
    can reach are the valid pipeline and the enable copies alone, and a load
    after the reset is six cycles with `x_valid` low — a quiet window by
    another name — so the samples follow `rst` directly, and what can differ is
    `y_valid`: the coefficients the stream met are the ones loaded before the
    reset, which no reset touches and the reference leaves undefined.
    """
    coefs = [3, -5, 7, -11, 13, -17]
    xs = [10, -20, 30, -40, 50, -60, 70, -80, 90]
    hurried = (fresh_cycles(coefs) + [reset_cycle()] * RESET_CYCLES
               + sample_cycles(xs) + idle_cycles(LATENCY))
    # The plain harness, called directly: requesting the `sim` fixture would
    # mark this `needs_sim` and run it in the gate legs, where no `dff_*` is
    # left for the skewed reset to rewrite.
    import fir6_sim
    assert not disagreements(fir6_sim.sim().run(hurried), hurried)
    differs = [s for s in SKEW_SEEDS
               if disagreements(skewed.with_plusargs(f"+rst_seed={s}").run(hurried), hurried)]
    assert differs, "no layout of the reset tree changed anything: the skew is not in effect"
