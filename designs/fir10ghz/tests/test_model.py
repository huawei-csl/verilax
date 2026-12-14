"""VER-SELF-001 — the verification model, checked against its own clauses.

    "A test MUST establish the seven contracts above, and MUST do so without
     the device under test wherever the property is one of the model alone."

Seven criteria, one section below for each, in the clause's order. Six of them
need no simulator: they are properties of `fir6_model.py` and are checked
against `../ndf/50-verification/model.md` directly.

Criterion 1 is why the clause exists. Every other `VER-*` test in this directory
compares the block against the model, so a model that had read the
implementation would make all of them pass — and no test of the block could
tell. It is the only check here that is structural rather than behavioural,
because "this file does not import that one" is not a thing a run can observe.
"""

from __future__ import annotations

import ast
import importlib.util
import os
from pathlib import Path

import pytest

import fir6_model
import fir6_sim
from fir6_model import (
    LATENCY,
    LOAD_GAP,
    N_TAPS,
    PROLOGUE,
    Cycle,
    SplitMix64,
    drain_cycles,
    fir6,
    fir6_mixed,
    fresh_cycles,
    idle_cycles,
    impulse_cycles,
    load_cycles,
    partial_load_cycles,
    reset_cycle,
    reset_cycles,
    rotate_coefficients,
    sample_cycles,
    simulate_reference,
)

HERE = Path(__file__).resolve().parent
DESIGN = HERE.parent
HW = DESIGN / "hw"


# ── 1. Independence — VER-MODEL-001 ──────────────────────────────────────

def test_the_oracle_imports_nothing_from_the_implementation():
    """"No import that resolves under `designs/fir10ghz/hw/`" — VER-MODEL-001.

    `conftest.py` puts that directory on `sys.path` so `test_params.py` can read
    the generator's parameter table, which means an import of `widths` or
    `fir_params` from the model would succeed silently. This resolves every
    module `fir6_model.py` imports and fails on any whose file lives there.
    """
    tree = ast.parse((HERE / "fir6_model.py").read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            imported.add(node.module.split(".")[0])

    for name in sorted(imported):
        spec = importlib.util.find_spec(name)
        origin = getattr(spec, "origin", None)
        if origin in (None, "built-in", "frozen"):
            continue
        assert HW not in Path(origin).resolve().parents, (
            f"the oracle imports {name!r}, which resolves to {origin} under "
            "designs/fir10ghz/hw/ — VER-MODEL-001 makes it independent of the "
            "implementation, and a number it takes from the block is a number "
            "it cannot disagree about")


def test_the_oracle_takes_no_constant_from_the_generated_verilog():
    """"no width, count or constant taken from the generated Verilog" — VER-MODEL-001.

    The model has no file access at all, which is the strongest form of this:
    it neither opens the build tree nor names it.
    """
    source = (HERE / "fir6_model.py").read_text()
    for forbidden in ("build/", "fir6_top", "open(", "Path("):
        assert forbidden not in source, (
            f"the oracle names {forbidden!r}; VER-MODEL-001 forbids it reading "
            "the implementation or anything derived from it")


# ── 2. Unboundedness — VER-MODEL-001 ─────────────────────────────────────

@pytest.mark.parametrize("magnitude", [10**6, 10**12, 2**40])
def test_the_oracle_computes_in_unbounded_integers(magnitude):
    """Past `2^31`, and past 64 bits, with no wrap — VER-MODEL-001 property 1.

    "An oracle computing in 32 bits would wrap exactly where a defective
    implementation wraps, and the two would then agree." Inside the block's own
    alphabet no result reaches `2^31` at all ([[FIR-RANGE-001]]), so this is
    only checkable because VER-MODEL-001 requires the model's alphabet to be
    wider than the block's.
    """
    coefs = [magnitude] * N_TAPS
    xs = [magnitude] * (N_TAPS + 4)
    got = fir6(coefs, xs)

    want = [sum(coefs[k] * xs[n - k] for k in range(N_TAPS) if n - k >= 0)
            for n in range(len(xs))]
    assert got == want
    assert max(got) == N_TAPS * magnitude ** 2 > 2**31, "the case must exceed int32"
    assert any(v >= 2**31 for v in got), "a case inside int32 would prove nothing"


def test_the_cycle_reference_computes_in_unbounded_integers():
    """VER-MODEL-003: "the same unbounded arithmetic as VER-MODEL-001"."""
    magnitude = 10**12
    coefs = [magnitude] * N_TAPS
    xs = [magnitude] * 8
    cycles = (fresh_cycles(coefs)
              + sample_cycles(xs) + idle_cycles(LATENCY))
    y_valid, y_data = simulate_reference(cycles)
    assert [d for v, d in zip(y_valid, y_data) if v][PROLOGUE:] == fir6(coefs, xs)


# ── 3. Reduction — VER-MODEL-002 ─────────────────────────────────────────

def test_the_mixed_oracle_reduces_to_the_oracle():
    """A constant coefficient history gives `fir6` exactly — VER-MODEL-002.

    "The reduction is what makes this a generalisation of the oracle instead of
    a second, unpinned one." Without it `fir6_mixed` would be a second model
    checking VER-COEF-002 with nothing checking it.
    """
    rng = SplitMix64(0x9ED0_CE00)
    for _ in range(300):
        coefs, xs = rng.next_stream(1, 20)
        constant_history = [list(coefs) for _ in range(len(xs))]
        assert fir6_mixed(constant_history, xs) == fir6(coefs, xs), (
            f"coefs={coefs} xs={xs}")


def test_the_mixed_oracle_places_the_change_at_the_stated_index():
    """The window of IO-COEF-002, term for term, from the model alone.

    `y[n0+d]` uses the new set for taps `0..d` and the old for `d+1..5`, and
    outside `n0 … n0+4` the two pure filters apply. This is the formula the
    clause states, evaluated independently of `fir6_mixed`, against it.
    """
    rng = SplitMix64(0x1AD0_0000)
    old = [rng.next_i8() for _ in range(N_TAPS)]
    new = [rng.next_i8() for _ in range(N_TAPS)]
    xs = [rng.next_i8() for _ in range(24)]
    n0 = 9

    history = [list(old) if n < n0 else list(new) for n in range(len(xs))]
    got = fir6_mixed(history, xs)

    def want(n):
        if n <= n0 - 1:
            return sum(old[k] * xs[n - k] for k in range(N_TAPS) if n - k >= 0)
        if n >= n0 + N_TAPS - 1:
            return sum(new[k] * xs[n - k] for k in range(N_TAPS) if n - k >= 0)
        d = n - n0
        return (sum(new[i] * xs[n - i] for i in range(0, d + 1) if n - i >= 0)
                + sum(old[i] * xs[n - i] for i in range(d + 1, N_TAPS) if n - i >= 0))

    assert got == [want(n) for n in range(len(xs))]


# ── 4. Subordination — VER-MODEL-003, VER-REF-001 ────────────────────────

@pytest.mark.parametrize("length", range(1, 17))
def test_the_cycle_reference_agrees_with_the_oracle(length):
    """MAC-EQV-001 checked, not assumed — VER-MODEL-003 rule 2.

    Every stream length from 1 upward, so the `n = 0` base case is covered in
    its own right: a comparison that started at sample 6 would check the
    corollary and leave the base — the drained chain — untouched, which is
    exactly what FIR-RESET-001's zero-padded start-up rests on (D-0028).

    Until this passes, every test that predicts a trace with
    `simulate_reference` is comparing two transcriptions of one reading.
    """
    rng = SplitMix64(0x5B00_0000 + length)
    for _ in range(64):
        coefs = [rng.next_i8() for _ in range(N_TAPS)]
        xs = [rng.next_i8() for _ in range(length)]
        cycles = (fresh_cycles(coefs)
                  + sample_cycles(xs) + idle_cycles(LATENCY))
        y_valid, y_data = simulate_reference(cycles)
        got = [d for v, d in zip(y_valid, y_data) if v]
        assert got[PROLOGUE:] == fir6(coefs, xs), f"coefs={coefs} xs={xs}"


@pytest.mark.parametrize("length", range(1, 17))
def test_the_cycle_reference_leaves_the_first_results_after_reset_undefined(length):
    """FIR-RESET-001 since D-0028: `TAPS - 1` undefined results, then exact ones.

    With no drain, the reference must leave exactly the results the reset's
    leftover accumulators reach undefined — `r[k]` is defined `TAPS - k`
    samples after a reset, and `y` is `r[0]` — and every later result the
    zero-padded convolution's: a leftover partial sum has no term left in
    `y[n]` for `n >= TAPS - 1`, whatever it was.
    """
    rng = SplitMix64(0x0D28_0000 + length)
    coefs = [rng.next_i8() for _ in range(N_TAPS)]
    xs = [rng.next_i8() for _ in range(length)]
    cycles = (reset_cycles() + load_cycles(coefs)
              + sample_cycles(xs) + idle_cycles(LATENCY))
    y_valid, y_data = simulate_reference(cycles)
    got = [d for v, d in zip(y_valid, y_data) if v]
    want = fir6(coefs, xs)
    assert got[:PROLOGUE] == [None] * min(length, PROLOGUE)
    assert got[PROLOGUE:] == want[PROLOGUE:]


def test_the_cycle_reference_leaves_every_result_undefined_until_a_whole_load():
    """FIR-RESET-001 since D-0029: the coefficients have no reset either.

    After a reset and before a load, every result is undefined however many
    samples pass — an undefined `c[k]` reaches `r[k]` on every sample. A partial
    load leaves the cells it did not reach undefined, so it defines nothing at
    `y`; a whole load does, and the leftovers the unloaded cells formed walk
    out in the `TAPS - 1` results after it, as a reset's do (D-0028).
    """
    xs = [9, -4, 7, 1, -8, 3, 5, -6, 2, 11]
    unloaded = reset_cycles() + sample_cycles(xs) + idle_cycles(LATENCY)
    y_valid, y_data = simulate_reference(unloaded)
    assert [d for v, d in zip(y_valid, y_data) if v] == [None] * len(xs)

    partial = (reset_cycles() + partial_load_cycles([1, 2, 3, 4, 5])
               + sample_cycles(xs) + idle_cycles(LATENCY))
    y_valid, y_data = simulate_reference(partial)
    assert [d for v, d in zip(y_valid, y_data) if v] == [None] * len(xs)

    coefs = [3, -1, 4, -1, 5, -9]
    whole = (unloaded + load_cycles(coefs) + sample_cycles(xs) + idle_cycles(LATENCY))
    y_valid, y_data = simulate_reference(whole)
    got = [d for v, d in zip(y_valid, y_data) if v][len(xs):]
    assert got[:PROLOGUE] == [None] * PROLOGUE
    assert got[PROLOGUE:] == fir6(coefs, xs)[PROLOGUE:]


def test_the_cycle_reference_emits_before_it_updates():
    """VER-REF-001: `y_data` is the accumulator as the sample left it, `L` late.

    "a reference that emitted after shifting would be one cycle early". One
    accepted sample after a load: the result appears exactly `L` cycles after
    the sample and in no other cycle. At `latency=1` the same model is the one
    VER-REF-001 stated until D-0015 — the result in the cycle after — and that
    reading is checked too, so the line generalises the old rule rather than
    replacing it with a different one.
    """
    coefs = [3, 0, 0, 0, 0, 0]
    for latency in (LATENCY, 1):
        cycles = (fresh_cycles(coefs)
                  + sample_cycles([7]) + idle_cycles(latency + 1))
        y_valid, y_data = simulate_reference(cycles, latency=latency)

        at = len(fresh_cycles(coefs))          # the cycle the sample is accepted
        drain = len(reset_cycles()) + len(load_cycles(coefs))   # the cycle the drain starts in
        assert y_valid[:drain + latency] == [0] * (drain + latency)
        assert y_valid[drain + latency:at + latency] == [1] * PROLOGUE
        assert y_valid[at + latency] == 1 and y_data[at + latency] == 21
        assert y_valid[at + latency + 1] == 0, (
            f"y_valid is x_valid delayed by {latency}, FIR-LAT-001")


def test_the_cycle_reference_discards_samples_in_flight_at_reset():
    """VER-REF-001's reset row clears the line: FIR-RESET-001, D-0015.

    A sample accepted in one of the `L - 1` cycles before a reset never
    presents a result; one accepted `L` cycles before it already has, in the
    reset cycle itself.
    """
    coefs = [1, 0, 0, 0, 0, 0]
    for gap in range(LATENCY + 1):
        cycles = (reset_cycles() + load_cycles(coefs) + sample_cycles([5])
                  + idle_cycles(gap) + reset_cycles() + idle_cycles(LATENCY + 1))
        y_valid, _ = simulate_reference(cycles)
        presented = sum(y_valid)
        # the reset lands `gap + 1` cycles after the sample's acceptance
        assert presented == (1 if gap + 1 >= LATENCY else 0), (
            f"a sample accepted {gap + 1} cycle(s) before a reset")


def test_the_cycle_reference_holds_state_across_idle_cycles():
    """FIR-ADV-001 in the model: idling advances nothing.

    The rule the reference could most easily get wrong, and the one
    VER-IDLE-001 leans on it for.
    """
    rng = SplitMix64(0x1D1E_0000)
    coefs = [rng.next_i8() for _ in range(N_TAPS)]
    xs = [rng.next_i8() for _ in range(12)]

    back_to_back = fresh_cycles(coefs) + sample_cycles(xs) + idle_cycles(LATENCY)
    gapped = fresh_cycles(coefs)
    for n, x in enumerate(xs):
        gapped += sample_cycles([x]) + idle_cycles(1 + (n * 7) % 9, x_data=rng.next_i8())
    gapped += idle_cycles(LATENCY)

    def results(cycles):
        v, d = simulate_reference(cycles)
        return [value for valid, value in zip(v, d) if valid][PROLOGUE:]

    assert results(back_to_back) == results(gapped) == fir6(coefs, xs)


# ── 5. Vocabulary — VER-STIM-001 ─────────────────────────────────────────

def test_load_is_exactly_six_shifts_in_tap_order():
    """`load(c)` — IO-COEF-001, and the length rule VER-STIM-001 makes normative.

    Since D-0031 the six shifts follow IO-COEF-003's `LOAD_GAP` quiet cycles,
    which are part of the pattern.
    """
    coefs = [11, -22, 33, -44, 55, -66]
    cycles = load_cycles(coefs)
    assert len(cycles) == LOAD_GAP + N_TAPS
    assert all(c == Cycle() for c in cycles[:LOAD_GAP]), "the gap is quiet"
    cycles = cycles[LOAD_GAP:]
    assert [c.c_in for c in cycles] == coefs, "tap 0 first, tap 5 last"
    assert all(c.c_shift == 1 and c.x_valid == 0 and c.rst == 0 for c in cycles)


@pytest.mark.parametrize("count", [0, 1, 5, 7, 12])
def test_a_wrong_length_load_is_refused(count):
    """"`load` MUST reject an argument that is not exactly six" — VER-STIM-001.

    Silently accepting five would make the coefficient set non-atomic, and
    IO-COEF-002 could no longer name a single `n0` at which it takes effect.
    """
    with pytest.raises(ValueError):
        load_cycles([0] * count)


@pytest.mark.parametrize("count", [0, 1, 3, 5])
def test_a_partial_load_is_shorter_than_a_set(count):
    """`partial(v)` — the rotated mixture, and it refuses to be a whole load."""
    cycles = partial_load_cycles([1] * count)
    assert len(cycles) == LOAD_GAP + count
    assert all(c == Cycle() for c in cycles[:LOAD_GAP]), "the gap is quiet (D-0031)"
    cycles = cycles[LOAD_GAP:]
    assert all(c.c_shift == 1 and c.x_valid == 0 for c in cycles)
    with pytest.raises(ValueError):
        partial_load_cycles([0] * N_TAPS)


def test_idle_never_accepts_a_sample():
    """`idle(m, g)` — `x_valid` low, `x_data` ignored (FIR-ADV-001)."""
    cycles = idle_cycles(7, x_data=99)
    assert len(cycles) == 7
    assert all(c.x_valid == 0 and c.c_shift == 0 and c.rst == 0 for c in cycles)
    assert all(c.x_data == 99 for c in cycles), "garbage is allowed and ignored"


def test_drain_is_five_accepted_zeros_and_not_five_idle_cycles():
    """DEF-DRAIN-001, and the mistake VER-STIM-001 names by hand.

    "the single most likely way for a test in this tree to check nothing at
    all" — a drain spelled as idle cycles leaves the chain exactly as it was,
    so every drain-then-load test would pass against a block that never drained.
    """
    cycles = drain_cycles()
    assert len(cycles) == N_TAPS - 1, "five, not six: r[0] feeds nothing downstream"
    assert all(c.x_valid == 1 for c in cycles), "ACCEPTED samples, not idle cycles"
    assert all(c.x_data == 0 for c in cycles)
    assert cycles != idle_cycles(N_TAPS - 1)


def test_impulse_reads_the_coefficient_order_back():
    """`impulse` — VER-COEF-001's readback, checked in the model."""
    cycles = impulse_cycles()
    assert [c.x_data for c in cycles] == [1, 0, 0, 0, 0, 0]
    assert all(c.x_valid == 1 for c in cycles)

    coefs = [5, -3, 2, 0, 7, -1]
    assert fir6(coefs, [c.x_data for c in cycles]) == coefs, (
        "the impulse response IS the coefficient set in cell order")


def _reset_protocol_n() -> int:
    """IO-RST-001's N, read out of the clause's normative block at run time."""
    import re
    text = (DESIGN / "ndf" / "30-interfaces" / "streaming.md").read_text(encoding="utf-8")
    body = text.split("{#IO-RST-001}", 1)[1].split("\n## ", 1)[0]
    found = re.search(r"^N\s+(\d+) cycles", body, re.M)
    assert found, "IO-RST-001 no longer states N as `N   <n> cycles`"
    return int(found.group(1))


def test_reset_is_the_protocol_of_io_rst_001():
    """`reset` is N cycles of `rst`, then N with `x_valid` and `c_shift` low.

    IO-RST-001, D-0026: since 2026-10-23 the `rst` port is an N-cycle path and
    one cycle of it is no longer sufficient. The pattern carries the idle window
    itself, and its N is the clause's, read from the clause rather than trusted
    from the model's own constant.
    """
    n = _reset_protocol_n()
    assert fir6_model.RESET_CYCLES == n
    cycles = reset_cycles()
    assert [c.rst for c in cycles] == [1] * n + [0] * n
    assert all(c.x_valid == 0 and c.c_shift == 0 for c in cycles)
    assert reset_cycle() == cycles[0], "the unit the pattern is built from"


def test_rotate_matches_the_shift_of_io_coef_001():
    """`c[k] <- c[k+1]`, `c[5] <- c_in`, old `c[0]` discarded."""
    current = [1, 2, 3, 4, 5, 6]
    assert rotate_coefficients(current, [9]) == [2, 3, 4, 5, 6, 9]
    new = [10, 20, 30, 40, 50, 60]
    assert rotate_coefficients(current, new) == new, "six shifts replace the set"


def test_no_pattern_asserts_c_shift_with_x_valid():
    """IO-COEF-003 held by construction, over every pattern in the vocabulary.

    A cell's coefficient register is an operand of its multiplier, so a cycle
    that shifts and multiplies has no defined coefficient for that product. A
    test that means to check the violation is flagged builds it explicitly
    (VER-STIM-001), never through these.
    """
    every_pattern = (
        reset_cycles()
        + load_cycles([1, 2, 3, 4, 5, 6])
        + partial_load_cycles([7, 8])
        + sample_cycles([-1, 0, 1])
        + idle_cycles(3, x_data=42)
        + impulse_cycles()
        + drain_cycles()
    )
    assert every_pattern, "the vocabulary is not empty"
    for cycle in every_pattern:
        assert not (cycle.c_shift and cycle.x_valid), f"{cycle} violates IO-COEF-003"


def test_a_cycle_carries_exactly_the_five_input_signals():
    """VER-STIM-001: the record is IO-SIG-001's input surface and nothing more.

    `clk` is not a field — the record is per cycle — and the two outputs are
    not either, because stimulus does not drive them.
    """
    assert Cycle._fields == ("rst", "x_valid", "x_data", "c_shift", "c_in")
    assert Cycle() == Cycle(0, 0, 0, 0, 0), "every field defaults to quiescent"


# ── 6. Reproducibility — VER-STIM-002, VER-PRNG-001 ──────────────────────

def test_the_generator_is_splitmix64():
    """The published seed-0 vector, so the transcription is checked from outside.

    VER-PRNG-001 pins three constants and three shift distances. A vector
    generated by this same code would only prove it is self-consistent; these
    four values are `splitmix64`'s own, and a transposed constant fails on the
    first of them.
    """
    rng = SplitMix64(0)
    assert [rng.next_u64() for _ in range(4)] == [
        16294208416658607535,       # 0xE220A8397B1DCDAF
        7960286522194355700,        # 0x6E789E6AA1B965F4
        487617019471545679,         # 0x06C45D188009454F
        17909611376780542444,       # 0xF88BB8A8724C81EC
    ]


def test_the_generator_draws_in_the_stated_order():
    """VER-PRNG-001: length, then six coefficients in tap order, then samples.

    "two implementations that compute the same `out` sequence and consume it
    differently produce different streams from one seed" — so the order is
    checked against a hand-played sequence of raw draws, not against itself.
    """
    seed, lo, hi = 0x0DDE_0000, 1, 12
    coefs, xs = SplitMix64(seed).next_stream(lo, hi)

    raw = SplitMix64(seed)
    length = lo + raw.next_u64() % (hi - lo + 1)
    assert len(xs) == length
    assert coefs == [raw.next_i8() for _ in range(N_TAPS)]
    assert xs == [raw.next_i8() for _ in range(length)]


def test_the_generator_is_reproducible_from_its_seed():
    """"reproducible from the test source alone" — VER-STIM-002."""
    a = SplitMix64(0xC0FFEE)
    b = SplitMix64(0xC0FFEE)
    assert [a.next_stream(1, 12) for _ in range(50)] == \
           [b.next_stream(1, 12) for _ in range(50)]


def test_int8_draws_cover_the_whole_alphabet():
    """FIR-RANGE-001's alphabet, both extremes attained and nothing outside."""
    rng = SplitMix64(0xA1FA_0000)
    seen = {rng.next_i8() for _ in range(20_000)}
    assert min(seen) == -128 and max(seen) == 127
    assert len(seen) == 256, "uniform over all 256 values"


def test_a_stated_count_is_a_floor_not_a_suggestion(monkeypatch):
    """VER-STIM-002: more MAY be asked for, less MUST fail.

    "A gate that can be asked to check less than its clause states is a gate
    that reports green over a hole, and that failure is silent in a way a red
    test never is."
    """
    assert fir6_sim.env_scale("FIR_TEST_FLOOR", 1000) == 1000

    monkeypatch.setenv("FIR_TEST_FLOOR", "5000")
    assert fir6_sim.env_scale("FIR_TEST_FLOOR", 1000) == 5000

    monkeypatch.setenv("FIR_TEST_FLOOR", "999")
    with pytest.raises(ValueError):
        fir6_sim.env_scale("FIR_TEST_FLOOR", 1000)


# ── 7. Pinning and the artifact — VER-PIN-001, VER-DUT-001 ───────────────

def test_the_pin_runs_at_the_sizes_the_clause_states():
    """VER-PIN-001's two floors, read off the test that performs the pin.

    The pin itself lives in `test_golden.py`, next to the bulk verdict it
    qualifies — VER-PIN-001 requires it in the same run and before that verdict
    is read. What is checked here is that its sizes have not drifted below the
    clause: at least 2000 streams for the generator, at least 400 for the oracle.
    """
    import test_golden

    assert test_golden.PIN_GENERATOR_STREAMS >= 2_000, "VER-PIN-001: generator"
    assert test_golden.PIN_ORACLE_STREAMS >= 400, "VER-PIN-001: oracle"
    assert test_golden.PIN_ORACLE_STREAMS <= test_golden.PIN_GENERATOR_STREAMS, (
        "the oracle pin drives a subset of the streams the generator pin checked")


def test_what_is_simulated_is_one_of_the_three_artifacts():
    """VER-DUT-001: the artifact the flow writes, not a re-description of it.

    The clause names three and `hdl/scripts/conform.sh` runs one leg per
    artifact, so whichever leg this process is, what it points Verilator at must
    be one of them — the emitted Verilog, the mapped netlist or the routed one.
    An override to anything else would be a run whose subject no clause names.
    """
    build = fir6_sim.BUILD
    legal = {
        (build / "fir6_top.v").resolve(),
        (build / "synth" / "fir6_top.mapped.v").resolve(),
    } | set((build / "pnr" / "results" / "asap7" / "fir6_top").glob("*/6_final.v"))

    # `designs/fir10ghz/build`, and no other design's. The check is on the design
    # directory rather than on the build directory's own name, because every
    # design's is now called `build` — what distinguishes them is which design
    # they sit inside, which is exactly the thing this asserts. A run the flow
    # moved (`--build`, or `--hdl spire` into designs/fir10ghz/build/spire/)
    # names its root in FLOW_BUILD_ROOT, and then that root is the one.
    moved = os.environ.get("FLOW_BUILD_ROOT")
    if moved:
        assert fir6_sim.BUILD == (fir6_sim.REPO / moved).resolve(), (
            f"the flow named {moved} as this run's root, and {fir6_sim.BUILD} is simulated")
    else:
        assert (fir6_sim.BUILD.name, fir6_sim.BUILD.parent.name) == ("build", "fir10ghz"), (
            f"designs/fir10ghz writes under its own build root, not {fir6_sim.BUILD}")
    if not os.environ.get("FIR6_VERILOG"):
        assert fir6_sim.VERILOG == (build / "fir6_top.v").resolve(), (
            "with no override the subject is the emitted Verilog")
        return
    assert fir6_sim.VERILOG in {p.resolve() for p in legal}, (
        f"{fir6_sim.VERILOG} is not one of the three artifacts VER-DUT-001 names")


def test_the_three_legs_exist_in_the_flow():
    """VER-DUT-001 names three legs; the flow has to carry all three.

    Structural, because "all three legs ran" is not observable from inside one
    of them. What is observable is that the driver defines an artifact and a
    selector for each leg and that the flow schedules a stage for each — and
    that is exactly what would have to be deleted for the clause to stop being
    met, so it is what this asserts.

    Asked of `harness.yaml` and not of `scripts/flow.sh`: the stage list moved
    there (TODO #91), and a stage is now its declaration rather than a bash
    function. That makes the check stricter, because the declaration also names
    the leg the stage runs.
    """
    repo = DESIGN.parents[1]
    conform = (repo / "hdl" / "scripts" / "conform.sh").read_text()
    harness = (repo / "harness.yaml").read_text()

    for leg, artifact in (("rtl", "${BUILD}/${DESIGN_TOP}.v"),
                          ("synth", "${BUILD}/synth/${DESIGN_TOP}.mapped.v"),
                          ("pnr", "6_final.v")):
        assert f"\n  conform-{leg}:\n" in harness, f"no conform-{leg} stage"
        assert f"--against {leg}" in harness, (
            f"conform-{leg} is declared and does not run the {leg} leg")
        assert artifact in conform, f"the {leg} leg names no artifact"

    # None of the gate legs may check less than the RTL leg. The counts are
    # VER-STIM-002's floors and conform.sh sets no FIR_* override at all, which
    # is the only way to lower one.
    assert "FIR_GOLDEN_STREAMS" not in conform and "FIR_STREAM_CYCLES" not in conform, (
        "conform.sh sets a count override — VER-STIM-002 makes the clause's "
        "count a floor, and a leg told to run fewer is a leg checking less "
        "than its siblings")


def test_needs_sim_is_derived_from_the_fixture_not_written_by_hand():
    """The marker that routes a test into all three legs — VER-DUT-001.

    A conformance test that forgot `needs_sim` would be deselected from every
    gate leg and still report green in `unit`. conftest derives it from the
    `sim` fixture being requested so it cannot be forgotten; this asserts the
    derivation is still there, and that the structural marker is declared where
    the clause says it belongs.
    """
    conftest = (HERE / "conftest.py").read_text()
    assert "def pytest_collection_modifyitems" in conftest
    assert '"sim" in getattr(item, "fixturenames"' in conftest, (
        "needs_sim must be derived from the fixture, not applied by hand")

    params = (HERE / "test_params.py").read_text()
    assert "pytestmark = pytest.mark.needs_rtl" in params, (
        "the structural clauses read the emitted Verilog and belong to the RTL "
        "leg alone (VER-DUT-001)")
    for path in sorted(HERE.glob("test_*.py")):
        if "fir6_netlist" in path.read_text() and path.name != "test_model.py":
            assert "needs_rtl" in path.read_text(), (
                f"{path.name} reads the emitted Verilog and carries no marker")


def test_an_unavailable_simulator_is_a_failure_not_a_skip():
    """VER-DUT-001: "If the simulator ... is unavailable, the run MUST fail."

    Checked structurally over the whole suite, because the failure mode is a
    test that never ran and reported green. `HarnessError` is the mechanism —
    an exception, not a skip marker — and no test file in this directory may
    reach for pytest's skips.
    """
    assert issubclass(fir6_sim.HarnessError, RuntimeError), (
        "a missing simulator raises an ordinary error; it does not skip")
    assert "Skipped" not in [c.__name__ for c in fir6_sim.HarnessError.__mro__]

    def dotted(node):
        """`pytest.mark.skipif` from the attribute chain, or None."""
        parts = []
        while isinstance(node, ast.Attribute):
            parts.append(node.attr)
            node = node.value
        if not isinstance(node, ast.Name):
            return None
        parts.append(node.id)
        return ".".join(reversed(parts))

    banned = {"pytest.skip", "pytest.importorskip",
              "pytest.mark.skip", "pytest.mark.skipif"}

    def uses(node):
        """Every banned name this node reaches for, as a call or a decorator."""
        found = []
        if isinstance(node, ast.Call):
            found.append(dotted(node.func))                 # pytest.skip(...)
        for decorator in getattr(node, "decorator_list", []):
            target = decorator.func if isinstance(decorator, ast.Call) else decorator
            found.append(dotted(target))                    # @pytest.mark.skipif
        return [name for name in found if name in banned]

    for path in sorted(HERE.glob("*.py")):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            assert "pytest.importorskip" not in uses(node), (
                f"{path.name} makes the simulator optional at import")
            # Only the tests that drive the block are bound by VER-DUT-001. A
            # skip elsewhere may be right: test_ndf_surface.py skips its
            # flip-flop row when `synth` has not run, which is a missing
            # artifact eight stages later, not a missing simulator.
            if not (isinstance(node, ast.FunctionDef) and
                    any(a.arg == "sim" for a in node.args.args)):
                continue
            for inner in ast.walk(node):
                offenders = uses(inner)
                assert not offenders, (
                    f"{path.name}::{node.name} takes the simulator and then "
                    f"uses {offenders[0]} — VER-DUT-001 makes an unavailable "
                    "simulator a failure, and a skipped conformance test "
                    "reports green over a hole")
