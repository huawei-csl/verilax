"""VER-COEF-002 — the coefficient-change window.

    "A test MUST stream samples continuously, interrupt them for a six-shift
     coefficient load at a random index `n0`, resume, and confirm that the five
     results `y[n0] … y[n0+4]` match the mixed-coefficient formula of
     IO-COEF-002 term for term — not merely that they lie between the two pure
     responses. It MUST confirm the window's edges as sharply as its interior:
     `y[n0-1]` MUST match the old filter exactly and `y[n0+5]` MUST match the
     new filter exactly."

    "The drain path MUST be checked as well ... and the same experiment with
     five **idle** cycles instead of five zero samples MUST leave the mixed
     window intact — that negative result is the one that proves the block is
     data-driven rather than time-driven."

`n0` is "the index of the first sample accepted after the sixth shift of the
load", and it counts accepted samples, not cycles (DEF-SAMPLE-001) — so the six
load cycles and any idle cycles around them consume no index at all.
"""

from __future__ import annotations

import pytest

from fir6_model import (
    LATENCY,
    N_TAPS,
    PROLOGUE,
    SplitMix64,
    fir6,
    fir6_mixed,
    fresh_cycles,
    idle_cycles,
    load_cycles,
    sample_cycles,
)

WINDOW = N_TAPS - 1     # IO-COEF-002: five results, "the number of taps behind tap 0"


def mixed_window_term_for_term(old, new, xs, n0, d):
    """`y[n0+d]`, written exactly as IO-COEF-002 writes it.

        y[n0+d] = SUM over i = 0..d   of c'[i] * x[n0+d-i]
                + SUM over i = d+1..5 of c[i]  * x[n0+d-i]

    Spelled out rather than routed through `fir6_mixed`, because the clause asks
    for the window to be checked term for term and this is the term list.
    """
    def x(index):
        return xs[index] if index >= 0 else 0        # x[m] = 0 for m < 0

    return (sum(new[i] * x(n0 + d - i) for i in range(0, d + 1))
            + sum(old[i] * x(n0 + d - i) for i in range(d + 1, N_TAPS)))


def switch_trace(old, new, pre, post, *, drain=0, idle=0):
    """Stream `pre`, load `new`, stream `post`. Returns `(cycles, n0, xs)`.

    `drain` accepted zero samples and `idle` idle cycles are inserted between
    the two, immediately before the load. Only the first kind consumes a sample
    index, which is the whole distinction DEF-DRAIN-001 turns on. The trace
    starts fresh, so its first `PROLOGUE` results are the opening drain's.
    """
    xs = list(pre) + [0] * drain
    n0 = len(xs)
    xs += list(post)

    cycles = (fresh_cycles(old)                       # FIR-RESET-001, D-0028
              + sample_cycles(pre)
              + sample_cycles([0] * drain)
              + idle_cycles(idle, x_data=-119)
              + load_cycles(new)
              + sample_cycles(post) + idle_cycles(LATENCY))
    return cycles, n0, xs


def coef_at(old, new, n0, count):
    """The coefficient set in place when each sample was accepted."""
    return [list(old) if n < n0 else list(new) for n in range(count)]


@pytest.mark.parametrize("pre_len", [1, 2, 5, 6, 7, 11, 20, 33])
def test_the_window_matches_the_formula_term_for_term(sim, pre_len):
    """Five mixed results, and no more.

    Also checks the *width* of the window: `y[n0+5]` onwards use the new set
    alone and `y[n0-1]` backwards the old set alone, so a chain whose partial
    sums travelled at the wrong rate would show a window of the wrong size even
    if each of its terms were individually plausible.
    """
    rng = SplitMix64(0x1D00_0000 + pre_len)
    old = [rng.next_i8() or 5 for _ in range(N_TAPS)]
    new = [rng.next_i8() or -3 for _ in range(N_TAPS)]
    pre = [rng.next_i8() or 7 for _ in range(pre_len)]
    post = [rng.next_i8() or 9 for _ in range(12)]

    cycles, n0, xs = switch_trace(old, new, pre, post)
    got = sim.run(cycles).results()[PROLOGUE:]
    assert len(got) == len(xs)

    pure_old = fir6(old, xs)
    pure_new = fir6(new, xs)

    # Before the window: the old set alone.
    for n in range(n0):
        assert got[n] == pure_old[n], f"y[{n}] should be the old filter"

    # The window itself, term for term.
    for d in range(WINDOW):
        want = mixed_window_term_for_term(old, new, xs, n0, d)
        assert got[n0 + d] == want, (
            f"y[n0+{d}] = {got[n0 + d]}, IO-COEF-002 says {want}")

    # After it: the new set alone, starting exactly at n0+5.
    for n in range(n0 + WINDOW, len(xs)):
        assert got[n] == pure_new[n], f"y[{n}] should be the new filter"

    # And the same sequence read as one mixed convolution, which is the general
    # statement the window is a special case of.
    assert got == fir6_mixed(coef_at(old, new, n0, len(xs)), xs)


def test_the_window_is_not_merely_between_the_two_pure_responses(sim):
    """"not merely that they lie between the two pure responses".

    The window results must differ from both pure filters — otherwise a block
    that switched coefficients atomically, or not at all, would pass a test that
    only bracketed them.
    """
    old = [40, 30, 20, 10, -10, -20]
    new = [-50, -40, -30, -20, -10, 5]
    pre = [30, -40, 50, -60, 70, -80, 90, -100]
    post = [110, -120, 60, -70, 80, -90, 100, -110]

    cycles, n0, xs = switch_trace(old, new, pre, post)
    got = sim.run(cycles).results()[PROLOGUE:]

    pure_old = fir6(old, xs)
    pure_new = fir6(new, xs)
    differs_from_both = [d for d in range(WINDOW)
                         if got[n0 + d] != pure_old[n0 + d]
                         and got[n0 + d] != pure_new[n0 + d]]
    assert len(differs_from_both) >= WINDOW - 1, (
        "the mixed window must be genuinely mixed, not either pure response")


@pytest.mark.parametrize("pre_len", [1, 6, 13, 25])
def test_draining_first_gives_a_clean_switch(sim, pre_len):
    """Five accepted zero samples before the load collapse the window.

    IO-COEF-002 route 1: "Then every old-coefficient term in the window
    multiplies a zero sample, the window collapses to the new filter's own
    zero-padded start-up, and the switch is clean." The cost is five sample
    slots and five discarded results, and this checks it buys exactly that.
    """
    rng = SplitMix64(0xD9A19_0000 + pre_len)
    old = [rng.next_i8() or 5 for _ in range(N_TAPS)]
    new = [rng.next_i8() or -3 for _ in range(N_TAPS)]
    pre = [rng.next_i8() or 7 for _ in range(pre_len)]
    post = [rng.next_i8() or 9 for _ in range(12)]

    cycles, n0, xs = switch_trace(old, new, pre, post, drain=WINDOW)
    got = sim.run(cycles).results()[PROLOGUE:]

    # From n0 on, the response is the new filter over a stream that starts at
    # n0 — its own zero-padded start-up, with nothing of the old set left.
    fresh = fir6(new, post)
    assert got[n0:] == fresh, "the switch was not clean after a drain"


def test_five_idle_cycles_leave_the_mixed_window_intact(sim):
    """The negative result — "the block is data-driven rather than time-driven".

    The same experiment with five idle cycles instead of five zero samples. An
    idle cycle has no sample index and changes no accumulator (FIR-ADV-001), so
    the chain is exactly as full as it was and the window is exactly as mixed.
    """
    rng = SplitMix64(0x1D1E_0517)
    old = [rng.next_i8() or 5 for _ in range(N_TAPS)]
    new = [rng.next_i8() or -3 for _ in range(N_TAPS)]
    pre = [rng.next_i8() or 7 for _ in range(9)]
    post = [rng.next_i8() or 9 for _ in range(12)]

    plain_cycles, n0, xs = switch_trace(old, new, pre, post)
    idled_cycles, idle_n0, idle_xs = switch_trace(old, new, pre, post, idle=WINDOW)
    assert (n0, xs) == (idle_n0, idle_xs), (
        "idle cycles consume no sample index — DEF-SAMPLE-001")

    plain = sim.run(plain_cycles).results()[PROLOGUE:]
    idled = sim.run(idled_cycles).results()[PROLOGUE:]
    assert idled == plain, "five idle cycles changed the results"

    # And the window really is still mixed: the drained version of the same
    # experiment gives something different, which is what makes this a negative
    # result rather than a restatement of the test above.
    drained_cycles, drain_n0, _ = switch_trace(old, new, pre, post, drain=WINDOW)
    drained = sim.run(drained_cycles).results()[PROLOGUE:]
    assert idled[n0:n0 + WINDOW] != drained[drain_n0:drain_n0 + WINDOW], (
        "idling drained the chain — waiting must not empty it (FIR-ADV-001)")

    for d in range(WINDOW):
        assert idled[n0 + d] == mixed_window_term_for_term(old, new, xs, n0, d)


def test_the_window_is_exactly_five_wide(sim):
    """"Five results, `y[n0]` through `y[n0+4]`, and no more."

    Checked by construction, with the new set all zero: after the load, the only
    term that can be non-zero is `c[i] * x[n0+d-i]` for `i > d`, which is an old
    coefficient on a pre-load sample. Those exist for `d = 0..4` and for no
    larger `d`, so the count of non-zero results after `n0` *is* the window
    width, and it must be five.
    """
    old = [1] * N_TAPS
    new = [0] * N_TAPS
    pre = [104] * 12                        # any non-zero history
    post = [104] * 12                       # multiplied by zero coefficients

    cycles, n0, xs = switch_trace(old, new, pre, post)
    got = sim.run(cycles).results()[PROLOGUE:]

    want = fir6_mixed(coef_at(old, new, n0, len(xs)), xs)
    assert got == want
    non_zero_after_n0 = [n for n in range(n0, len(xs)) if got[n] != 0]
    assert non_zero_after_n0 == list(range(n0, n0 + WINDOW)), (
        "the window must be exactly five results wide")
    assert got[n0] == WINDOW * 104, "y[n0] still carries all five taps behind tap 0"
    assert got[n0 + WINDOW - 1] == 104, "y[n0+4] carries the last of them"


def test_the_window_edges_are_sharp(sim):
    """`y[n0-1]` is purely old and `y[n0+5]` is purely new — the clause's edges.

    Made unmissable by choosing sets whose responses cannot coincide: every
    result carries at least one term whose coefficient differs between the two.
    """
    old = [1, 0, 0, 0, 0, 0]
    new = [0, 0, 0, 0, 0, 1]
    pre = [3, -5, 7, -9, 11, -13, 15, -17, 19]
    post = [21, -23, 25, -27, 29, -31, 33, -35]

    cycles, n0, xs = switch_trace(old, new, pre, post)
    got = sim.run(cycles).results()[PROLOGUE:]

    assert got[n0 - 1] == fir6(old, xs)[n0 - 1], "y[n0-1] must be purely old"
    assert got[n0 + WINDOW] == fir6(new, xs)[n0 + WINDOW], "y[n0+5] must be purely new"
    assert got[n0 - 1] != fir6(new, xs)[n0 - 1]
    assert got[n0 + WINDOW] != fir6(old, xs)[n0 + WINDOW]
