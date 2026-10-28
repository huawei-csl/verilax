"""The verification model of `../ndf/50-verification/model.md`, transcribed.

That file specifies three objects and this module is all three of them, in the
order the clauses put them:

    VER-MODEL-001   `fir6`               the oracle — FIR-TF-001's convolution
    VER-MODEL-002   `fir6_mixed`         the same, for a set that changes
    VER-STIM-001    `Cycle` and friends  IO-SIG-001's surface, one record/cycle
    VER-REF-001     `simulate_reference` MAC-REC-001's recurrence, per cycle
    VER-PRNG-001    `SplitMix64`         the stimulus generator, pinned

Nothing here is chosen; every rule below is a clause, and the clause is named at
the point it is used. What checks that this file is a faithful transcription is
`test_model.py`, which is VER-SELF-001 — and criterion 1 there is the one no
test of the hardware could ever catch: an oracle that read the implementation
would agree with it by construction, so this module imports nothing from
`designs/fir10ghz/hw/` and takes no constant from the generated Verilog.
"""

from __future__ import annotations

from typing import Iterable, NamedTuple, Sequence

N_TAPS = 6          # PRM-TAPS-001: tap count N, default = 6
SAMPLE_MIN = -128   # PRM-WIDTH-001: Wx = 8, so the sample alphabet is int8
SAMPLE_MAX = 127
COEF_MIN = -128     # PRM-WIDTH-001: Wc = 8
COEF_MAX = 127
LATENCY = 12        # FIR-LAT-001: latency L, 12 cycles since D-0031 (6 since D-0021, 5 since D-0017, 3 since D-0015, 1 before)
LOAD_GAP = 5        # IO-COEF-003: c_shift low for 5 cycles after the last accepted sample (D-0031; 0 before)
RESET_CYCLES = 2    # IO-RST-001: rst held N = 2 cycles, then N with x_valid and c_shift low (D-0026; 1, with no window, before)


# ── VER-MODEL-001 — the oracle ───────────────────────────────────────────

def fir6(coefs: Sequence[int], xs: Sequence[int], taps: int = N_TAPS) -> list[int]:
    """`y[n] = SUM over k = 0..5 of c[k] * x[n-k]`, with `x[m] = 0` for `m < 0`.

    VER-MODEL-001 states four properties, and this is what each costs here:

    *Unbounded* — Python integers, so nothing rounds, truncates, shifts, scales
    or saturates. An oracle in 32 bits would wrap where a defective block wraps
    and the two would agree, which is why the alphabet is not narrowed to
    PRM-WIDTH-001's `int8` either: the model accepts any integer, and
    `test_model.py` drives it past `2^31` to prove it.

    *Independent* — one comprehension over its two arguments. No width, no
    count and no constant reaches it from `designs/fir10ghz/hw/` or from the
    emitted Verilog.

    *No special case for the start-up* — the `n - k >= 0` guard IS the
    zero-padding convention. There is no prologue branch, so FIR-RESET-001's
    "no leading outputs are discarded" cannot be quietly assumed away.

    *Legible* — one line, against the six CHR-SCOPE-002 allows. This is the
    complete conformance definition for the block: an implementation conforms
    when its observed `y` equals this for every input stream.
    """
    return [sum(coefs[k] * xs[n - k] for k in range(taps) if n - k >= 0)
            for n in range(len(xs))]


# ── VER-MODEL-002 — the oracle, for a set that changes mid-stream ────────

def fir6_mixed(coef_at: Sequence[Sequence[int]], xs: Sequence[int],
               taps: int = N_TAPS) -> list[int]:
    """The convolution when the coefficient set changes between samples.

    `coef_at[n][k]` is the value cell `k` held at sample index `n`. That is
    IO-COEF-002's own sentence — "cell `i` multiplies `x[m-i]` at sample index
    `m-i`, so the coefficient that reaches `y[m]` through tap `i` is whichever
    value cell `i` held at index `m-i`" — as a function.

    VER-MODEL-002 requires this to *reduce* to `fir6` when the history is
    constant, which is what makes it a generalisation of the oracle rather than
    a second one. The reduction is checked, not assumed (VER-SELF-001).
    """
    return [sum(coef_at[n - k][k] * xs[n - k] for k in range(taps) if n - k >= 0)
            for n in range(len(xs))]


# ── VER-STIM-001 — IO-SIG-001's input surface, one record per cycle ──────

class Cycle(NamedTuple):
    """One clock cycle of the block's five input signals — IO-SIG-001.

    `x_data` and `c_in` are read only in the cycles their qualifier is high and
    MAY hold any value otherwise, which is what lets the idle patterns drive
    garbage on `x_data` during a gap.
    """
    rst: int = 0
    x_valid: int = 0
    x_data: int = 0
    c_shift: int = 0
    c_in: int = 0


def reset_cycle() -> Cycle:
    """One cycle with `rst` high — the unit `reset_cycles` is built from.

    Until D-0026 (2026-10-23) this was VER-STIM-001's whole `reset` pattern: one
    cycle was sufficient (ARCH-RESET-001). Since then the `rst` port is timed as
    an N-cycle path and one cycle is a protocol violation on its own; a test
    that means to drive one says so by calling this rather than `reset_cycles`.
    """
    return Cycle(rst=1)


def reset_cycles() -> list[Cycle]:
    """`reset` — IO-RST-001's protocol: N cycles of `rst`, then N idle.

    `rst` high for `RESET_CYCLES` cycles, then `RESET_CYCLES` cycles with
    `x_valid` and `c_shift` low. D-0026 times the reset tree as an N-cycle path,
    so a register may see `rst` rise or fall up to N - 1 cycles after its
    neighbour: N cycles high put every register in reset at one common edge, and
    the N quiet cycles after it let the last of them leave reset before anything
    is presented. The idle cycles are part of the pattern, not of its caller, so
    no test can follow a reset with a sample too early by accident.
    """
    return [Cycle(rst=1)] * RESET_CYCLES + [Cycle()] * RESET_CYCLES


def load_cycles(coefs: Sequence[int]) -> list[Cycle]:
    """`load(c)` — exactly six shifts presenting `c[0] … c[5]`, IO-COEF-001.

    "shift 1 presents `c[0]` … which ends in cell 0 after all six shifts", so
    tap 0 enters first and travels furthest.

    The length check is normative, not defensive: VER-STIM-001 requires the
    vocabulary to reject a wrong-length load rather than let the caller build a
    short one by accident. A short burst means something else — the rotated
    mixture — and `partial_load_cycles` is where it is spelled, because
    IO-COEF-001's atomicity is what lets IO-COEF-002 name a single `n0`.
    """
    if len(coefs) != N_TAPS:
        raise ValueError(
            f"a coefficient load is exactly {N_TAPS} shifts, not {len(coefs)} "
            "(IO-COEF-001); a shorter burst is partial_load_cycles")
    return quiet_before_load() + [Cycle(c_shift=1, c_in=c) for c in coefs]


def quiet_before_load() -> list[Cycle]:
    """IO-COEF-003's gap: `LOAD_GAP` cycles with `x_valid` and `c_shift` low.

    Since D-0031 cell k multiplies a sample `5 - k` cycles after cell 5 does,
    so the last sample accepted before a load still reads cell 0's coefficient
    five cycles later; a shift in those cycles would reach it. The gap is part
    of the `load` pattern, as the quiet cycles are part of `reset`'s, so no test
    can follow a sample with a shift too early by accident.
    """
    return [Cycle()] * LOAD_GAP


def partial_load_cycles(coefs: Sequence[int]) -> list[Cycle]:
    """`partial(v)` — fewer than six shifts, leaving the rotated mixture.

    A legal hardware state and a meaningless filter (IO-COEF-001). Six or more
    would be a whole load, so this refuses that too: the two patterns mean
    different things and VER-STIM-001 keeps them apart.
    """
    if len(coefs) >= N_TAPS:
        raise ValueError(
            f"a partial load is fewer than {N_TAPS} shifts, not {len(coefs)} "
            "(IO-COEF-001); a whole set is load_cycles")
    return quiet_before_load() + [Cycle(c_shift=1, c_in=c) for c in coefs]


def sample_cycles(xs: Iterable[int]) -> list[Cycle]:
    """`samples(x)` — one accepted sample per cycle, back to back (FIR-RATE-001)."""
    return [Cycle(x_valid=1, x_data=x) for x in xs]


def idle_cycles(count: int, x_data: int = 0) -> list[Cycle]:
    """`idle(m, g)` — `count` cycles with `x_valid` low, FIR-ADV-001.

    No sample index, no state change, and the value on `x_data` ignored
    entirely (DEF-SAMPLE-001). An idle cycle is invisible in the output
    sequence: it delays the next result by one cycle and changes nothing about
    its value.
    """
    return [Cycle(x_valid=0, x_data=x_data) for _ in range(count)]


def impulse_cycles(taps: int = N_TAPS) -> list[Cycle]:
    """`impulse` — a single `+1` then `taps-1` zeros, VER-COEF-001.

    The response is the coefficient set in cell order, `y = c[0] … c[5]`, which
    reads the ordering of IO-COEF-001 back out through the only port there is.
    """
    return sample_cycles([1] + [0] * (taps - 1))


def drain_cycles(taps: int = N_TAPS) -> list[Cycle]:
    """`drain` — five ACCEPTED zero samples, DEF-DRAIN-001.

    Five, not six: the chain is drained when `r[1] … r[5]` hold zero, and cell
    0's accumulator feeds nothing downstream.

    Accepted samples, not idle cycles, and VER-STIM-001 calls this out as the
    single most likely way for a test in this tree to check nothing at all —
    idling does not advance the chain, so a drain costs five sample slots and
    cannot be had by waiting (FIR-ADV-001).
    """
    return sample_cycles([0] * (taps - 1))


# FIR-RESET-001 since D-0028: the results a reset leaves undefined, one per
# propagating accumulator — the `TAPS - 1` a drain presents.
PROLOGUE = N_TAPS - 1


def fresh_cycles(coefs: Sequence[int] | None = None) -> list[Cycle]:
    """`reset`, `load(coefs)`, `drain` — a block with a zero history.

    Since D-0028 the accumulators have no reset, so a reset alone leaves the
    chain holding whatever it held, and only a drain (DEF-DRAIN-001) gives the
    zero-padded start-up FIR-RESET-001 describes. Since D-0029 the coefficients
    have none either, so a reset leaves them undefined too and every stimulus
    loads a set before it compares anything: `coefs`, or all zeros when none is
    given — the zero filter D-0005's reset used to give. The drain's `PROLOGUE`
    results come first and are not the stream's; a test that compares from
    `y[0]` drops them. The drain follows the load, so its zero samples meet
    defined coefficients and add `c * 0`.
    """
    if coefs is None:
        coefs = [0] * N_TAPS
    return reset_cycles() + load_cycles(coefs) + drain_cycles()


def rotate_coefficients(current: Sequence[int], shifted_in: Sequence[int]) -> list[int]:
    """The cell contents after shifting `shifted_in` into `current`.

    IO-COEF-001's shift applied once per element: `c[5] <- c_in`, every other
    coefficient moves one cell towards cell 0, the old `c[0]` discarded. Six
    elements replace the set; fewer leave the rotated mixture.
    """
    cells = list(current)
    for value in shifted_in:
        cells = cells[1:] + [value]      # c[k] <- c[k+1];  c[5] <- c_in
    return cells


# ── VER-REF-001 — MAC-REC-001's recurrence, played per clock cycle ───────

def simulate_reference(cycles, taps: int = N_TAPS,
                       latency: int = LATENCY) -> tuple[list[int], list[int]]:
    """`y_valid` and `y_data` per cycle, for an arbitrary trace.

    Where `fir6` is the arithmetic contract, this is the protocol one: what the
    signals of IO-SIG-001 do to the state, cycle by cycle, so a test can predict
    a trace the oracle cannot express — a mid-stream load, an idle gap, a reset.

    VER-REF-001 gives five rules and this is all five, in its order, over a
    line of `L` (valid, value) entries, `L` = FIR-LAT-001's latency:

        emit       (y_valid, y_data) <- the oldest entry      FIR-LAT-001, IO-RES-001
        if rst     c[0..5] <- undefined ;  r[0..5] <- undefined ;
                   every entry's valid <- 0                   ARCH-RESET-001
        otherwise
          if x_valid r[k] <- c[k]*x + r[k+1],  r[6] = 0       MAC-REC-001
          if c_shift c[k] <- c[k+1] ;  c[5] <- c_in           IO-COEF-001
        shift      drop the oldest; append (x_valid and not rst, r[0])

    The reference accumulates in the cycle of acceptance and delays the whole
    latency on its output; the block accumulates a cycle later (MAC-CELL-001).
    Nothing reads `r` except through the line, so the interfaces agree. Emit
    comes first because `y_data` in cycle `t+L` is the accumulator as sample
    `n` left it in cycle `t`. At `latency=1` this is the model as it stood
    until D-0015 (2026-10-14), and `test_model.py` keeps that reading checked.

    This model is subordinate to `fir6` and is not a second oracle
    (VER-MODEL-003, D-0007): its agreement with `fir6` on every clean stream is
    established in `test_model.py` before any test relies on it, which is
    MAC-EQV-001 checked rather than assumed — most of all at `n = 0`, the base
    case a steady-state comparison never reaches.

    Returns `(y_valid, y_data)` indexed by cycle. `y_data` in a cycle with
    `y_valid` low carries whatever the line holds; IO-RES-001 leaves it
    undefined, so no test compares it and this model fixes no value for it.

    Since D-0028 the accumulators have no reset: power-on and every reset leave
    `r[0..5]` undefined, written `None`, and an undefined `r[k+1]` makes the
    `r[k]` it feeds undefined too. `r[5]` adds the constant zero, so each
    accepted sample defines one more cell, and the `TAPS - 1` results after a
    reset are the undefined ones (FIR-RESET-001) — a drain defines them all
    (DEF-DRAIN-001). A `y_data` of `None` under `y_valid` is a result the block
    presents and no test may compare (`agrees`).

    Since D-0029 the coefficients have no reset either: `c[0..5]` start
    undefined and a reset leaves them so, a shift moves an undefined one along
    like any other, and an undefined `c[k]` makes the `r[k]` it multiplies
    into undefined whatever the sample — zero included, since the block
    multiplies an encoded coefficient (D-0023) and no clause fixes the product
    of an encoding no load wrote. Until a whole load, every result is undefined.
    """
    coefs = [None] * taps
    acc = [None] * taps
    line = [(0, 0)] * latency                            # oldest first
    out_valid, out_data = [], []

    for cycle in cycles:
        valid, value = line[0]                           # FIR-LAT-001
        out_valid.append(valid)
        out_data.append(value)                           # IO-RES-001

        if cycle.rst:                                    # ARCH-RESET-001
            coefs = [None] * taps                        # D-0029: no reset
            acc = [None] * taps                          # D-0028: no reset
            # FIR-RESET-001: reset discards every sample in flight. "y_valid
            # low" is ARCH-RESET-001's, the register Q-009 point 2 records;
            # since D-0015 it is the whole valid pipeline.
            line = [(0, v) for _, v in line]
            accepted = 0
        else:
            if cycle.x_valid:                            # MAC-REC-001
                x = cycle.x_data
                # One comprehension over the OLD row: VER-REF-001's `for k =
                # 5..0` is a simultaneous assignment, not an in-place walk
                # (Q-009 point 1 — walked in place it would compute a filter
                # with no delay line).
                up = acc[1:] + [0]                       # r[6] = 0
                acc = [None if up[k] is None or coefs[k] is None
                       else coefs[k] * x + up[k] for k in range(taps)]
            if cycle.c_shift:                            # IO-COEF-001
                coefs = coefs[1:] + [cycle.c_in]
            accepted = cycle.x_valid
        line = line[1:] + [(accepted, acc[0])]           # FIR-LAT-001

    return out_valid, out_data


def agrees(got, want) -> bool:
    """`got == want`, where a `None` in `want` is a result left undefined.

    `simulate_reference` writes `None` for a result computed from accumulators
    no accepted sample has defined since a reset (FIR-RESET-001, D-0028). The
    block presents something there and nothing may hold it to a value; every
    other position compares exactly.
    """
    return len(got) == len(want) and all(
        w is None or g == w for g, w in zip(got, want))


# ── VER-PRNG-001 — the stimulus generator ────────────────────────────────

_MASK64 = (1 << 64) - 1


class SplitMix64:
    """`splitmix64`, transcribed from VER-PRNG-001 constant for constant.

    The clause pins the algorithm because VER-PIN-001 needs it: a second
    implementation can only be *pinned* against this one if both are required
    to produce the same stream from the same seed, and "a uniform generator"
    cannot state that. Whether a mechanism belongs in a normative clause at all
    is Q-008 — which is open, and this transcription is what the answer would
    move.

    `sim/fir6_sim.cpp` carries the same four lines. Neither copy is trusted
    until `test_model.py` regenerates the other's streams value for value.
    """

    __slots__ = ("_s",)

    def __init__(self, seed: int) -> None:
        self._s = seed & _MASK64

    def next_u64(self) -> int:
        self._s = (self._s + 0x9E3779B97F4A7C15) & _MASK64
        z = self._s
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK64
        return z ^ (z >> 31)

    def next_i8(self) -> int:
        """`b = out AND 0xFF` read as int8 — uniform over `-128 … +127`."""
        byte = self.next_u64() & 0xFF
        return byte - 256 if byte > 127 else byte

    def next_stream(self, min_len: int, max_len: int) -> tuple[list[int], list[int]]:
        """One `(coefs, xs)` pair, in VER-PRNG-001's draw order.

        Length, then six coefficients in tap order, then the samples. The order
        is as normative as the arithmetic: two implementations that compute the
        same `out` sequence and consume it differently produce different streams
        from one seed, and VER-PIN-001's comparison would fail for a reason that
        is not a defect in either.
        """
        length = min_len + self.next_u64() % (max_len - min_len + 1)
        coefs = [self.next_i8() for _ in range(N_TAPS)]
        xs = [self.next_i8() for _ in range(length)]
        return coefs, xs
