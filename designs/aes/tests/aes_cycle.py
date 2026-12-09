"""The cycle reference of designs/aes, and the stream properties a trace is held to.

Two independent things, kept in one module because each is read against the
other:

* **`CycleRef`** — what every port of the block is in every cycle, for a given
  sequence of inputs: ARCH-CTRL-001's `round` and `out_valid`, ARCH-ROUND-001's
  `state` (which IS `ct`, IO-OUT-001) and ARCH-KEY-001's `rkey`, with reset as
  ARCH-RESET-001 states it. It computes no cipher of its own: at acceptance it
  asks the golden model for the eleven round states of the request
  (VER-MODEL-002) and steps through them, one per edge. So it is subordinate to
  the oracle, never a second description of the function.
* **`check_stream()`** — VER-STREAM-001's and VER-RESET-001's properties,
  checked on a trace directly against the clauses' wording: latency, the
  `in_ready` equation, the rate, holding a result under back-pressure, order
  and uniqueness of results. It never consults `CycleRef`, so a trace that
  agrees with the reference AND passes these is right twice, for two reasons.

A trace is a list of `(Inputs, Outputs)`, one per clock cycle: the inputs
driven in the cycle and the outputs the block presents in it, before the edge
that ends it. The cycle with index 0 is the first cycle after the first reset
edge (stimulus programs start with a reset cycle that is not part of the trace,
because nothing is defined before the first edge: VER-STIM conventions of
`aes_stimulus.py`).

**A request offered in a reset cycle** is not accepted here: ARCH-RESET-001's
reset state is what the edge leaves, whatever `in_valid` and `in_ready` were.
IO-IN-001's acceptance condition does not mention `rst`, and the two clauses
do not settle the case between them; Q-004 holds it, and every stimulus
program keeps `in_valid` low in a reset cycle so no verdict rests on it.

Stdlib only; imports nothing from `designs/aes/hw/` (VER-MODEL-001).
"""
from __future__ import annotations

from dataclasses import dataclass

import aes_model

# AES-LAT-001: L = 11. ARCH-CTRL-001: `round` runs 1 .. 10 while busy.
LATENCY = 11
ROUNDS = aes_model.NR
MASK128 = (1 << 128) - 1


@dataclass(frozen=True)
class Inputs:
    """IO-SIG-001's inputs, as driven in one cycle (clk is the cycle itself)."""
    rst: int = 0
    in_valid: int = 0
    key: int = 0
    pt: int = 0
    out_ready: int = 1


@dataclass(frozen=True)
class Outputs:
    """IO-SIG-001's outputs, as presented in one cycle."""
    in_ready: int
    out_valid: int
    ct: int


class CycleRef:
    """ARCH-CTRL-001 + ARCH-ROUND-001 + ARCH-KEY-001, cycle by cycle.

    `rkey` is not a port and is not modelled: it is the round key the next
    round state already folds in, and the round states come from the oracle.
    """

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        """ARCH-RESET-001: idle, out_valid low, state and rkey zero."""
        self.round = 0
        self.out_valid = 0
        self.state = 0
        self._states: list[int] = []

    def outputs(self, out_ready: int) -> Outputs:
        """What the block presents this cycle. `in_ready` is combinational in
        `out_ready` (IO-IN-001, D-0004); nothing else is."""
        idle = self.round == 0
        in_ready = int(idle and (not self.out_valid or bool(out_ready)))
        return Outputs(in_ready=in_ready, out_valid=self.out_valid, ct=self.state)

    def step(self, inp: Inputs) -> tuple[Outputs, bool, bool]:
        """One cycle: the outputs presented in it, whether a request was
        accepted at its edge, and whether a result was taken at its edge."""
        out = self.outputs(inp.out_ready)
        if inp.rst:
            self.reset()
            return out, False, False
        accepted = bool(inp.in_valid and out.in_ready)
        taken = bool(self.out_valid and inp.out_ready)
        if taken:
            self.out_valid = 0
        if accepted:
            # ARCH-ROUND-001: state <= pt XOR key; ARCH-CTRL-001: round <= 1.
            self._states = aes_model.round_states(inp.key, inp.pt)
            self.state = self._states[0]
            self.round = 1
        elif self.round:
            j = self.round
            self.state = self._states[j]          # the state at the end of round j
            if j == ROUNDS:
                self.round = 0
                self.out_valid = 1                # ARCH-CTRL-001: edge with round = 10
            else:
                self.round = j + 1
        return out, accepted, taken


def simulate(program: list[Inputs]) -> list[tuple[Inputs, Outputs]]:
    """The reference's trace for a program, from the cycle after its first reset.

    A program's first cycle is its reset (`aes_stimulus.Program`); the trace
    starts at the cycle after it, the first one whose outputs are defined.
    """
    if not program or not program[0].rst:
        raise ValueError("a program starts with a reset cycle")
    ref = CycleRef()
    trace = []
    for inp in program[1:]:
        out, _, _ = ref.step(inp)
        trace.append((inp, out))
    return trace


# ── the properties ────────────────────────────────────────────────────────

@dataclass
class StreamReport:
    """What `check_stream` saw, and every way the trace broke a clause."""
    cycles: int = 0
    accepted: list[tuple[int, int, int]] = None        # (cycle, key, pt)
    taken: list[tuple[int, int]] = None                # (cycle, ct)
    results_checked: int = 0
    longest_wait: int = 0
    violations: list[str] = None

    def __post_init__(self) -> None:
        self.accepted = self.accepted or []
        self.taken = self.taken or []
        self.violations = self.violations or []

    def fail(self, cycle: int, what: str) -> None:
        if len(self.violations) < 50:
            self.violations.append(f"cycle {cycle}: {what}")


def check_stream(trace: list[tuple[Inputs, Outputs]], golden=aes_model.encrypt) -> StreamReport:
    """VER-STREAM-001 items 1-5 and VER-RESET-001's port behaviour, on a trace.

    Reads the clauses, not the reference:

    * a request is accepted at a cycle with `in_valid` and `in_ready` high and
      `rst` low (IO-IN-001; reset cycles are Q-004's and accept nothing here);
    * `in_ready` is low in the ten cycles after an acceptance and equals
      `NOT out_valid OR out_ready` in every other cycle (VER-STREAM-001 item 2);
    * `out_valid` first rises exactly L cycles after an acceptance, stays high
      with `ct` unchanged until the first cycle with `out_ready` high, and is
      low in the cycle after (IO-OUT-001, IO-BP-001, items 1 and 5);
    * nothing is accepted while a result waits (IO-BP-001);
    * the results taken are `golden(key, pt)` of the accepted requests, each
      once, in order (CHR-SCOPE-002, item 4);
    * after a reset edge: `out_valid` low and `in_ready` high in the next cycle,
      and no result of a request accepted before the reset ever appears
      (ARCH-RESET-001, VER-RESET-001).
    """
    rep = StreamReport(cycles=len(trace))
    pending: list[tuple[int, int, int]] = []      # accepted, result not yet taken
    busy_until = -1                               # last busy cycle of the block in progress
    due = None                                    # cycle its result must first appear
    presented = None                              # (first cycle, ct) of the result on the port
    after_reset = True                            # trace[0] follows a reset edge
    for t, (inp, out) in enumerate(trace):
        if after_reset:
            if out.out_valid:
                rep.fail(t, "out_valid high in the cycle after a reset edge")
            if not out.in_ready:
                rep.fail(t, "in_ready low in the cycle after a reset edge")
            after_reset = False
        busy = t <= busy_until
        # item 2: the in_ready equation
        want_ready = 0 if busy else int((not out.out_valid) or bool(inp.out_ready))
        if out.in_ready != want_ready:
            rep.fail(t, f"in_ready {out.in_ready}, the clause says {want_ready}"
                        f" ({'busy' if busy else 'idle'}, out_valid {out.out_valid},"
                        f" out_ready {inp.out_ready})")
        # items 1 and 5: when out_valid may and must be high
        if out.out_valid:
            if presented is None:
                if due != t:
                    rep.fail(t, f"out_valid rose, due at {due}")
                if not pending:
                    rep.fail(t, "out_valid with no request outstanding")
                presented = (t, out.ct)
            elif out.ct != presented[1]:
                rep.fail(t, f"ct changed while its result waited (since cycle {presented[0]})")
        elif due is not None and t >= due:
            rep.fail(t, f"out_valid low, the result was due at {due} and not yet taken")
        if busy and out.out_valid:
            rep.fail(t, "out_valid high while the block is busy")
        if inp.rst:
            pending.clear()
            busy_until, due, presented, after_reset = -1, None, None, True
            continue
        # the result is taken
        if out.out_valid and inp.out_ready and presented is not None:
            rep.longest_wait = max(rep.longest_wait, t - presented[0])
            rep.taken.append((t, out.ct))
            if pending:
                _, key, pt = pending.pop(0)
                rep.results_checked += 1
                want = golden(key, pt)
                if out.ct != want:
                    rep.fail(t, f"ct {out.ct:032x}, golden {want:032x}")
            presented, due = None, None
        # a request is accepted
        if inp.in_valid and out.in_ready:
            if out.out_valid and not inp.out_ready:
                rep.fail(t, "a request accepted while a result waited")
            rep.accepted.append((t, inp.key, inp.pt))
            pending.append((t, inp.key, inp.pt))
            busy_until = t + LATENCY - 1
            due = t + LATENCY
    return rep
