"""Python reference models — the *specification* the generated RTL is checked against.

Why Python is the reference and not the C++ backend
---------------------------------------------------
The defect was first written up treating the C++ backend as the golden model, on the
grounds that it has defined semantics while multi-driver Verilog does not. Tracing the
actual lowering (2026-08-14) showed that is only half true: for the multiple-guarded-write
pattern **both** backends disagree with the DSL's own meaning. C++ is deterministically
wrong (last write unconditionally wins, so every earlier guard is dead); Verilog is
undefined. So neither can referee the other, and the reference has to be the semantics
the Python DSL promises.

The contract for `signal.assign(value, when=cond)`
--------------------------------------------------
Applying N guarded writes to one signal in one cycle means: walk them in program order,
each one overriding the running value when its guard is true; if no guard is true the
signal holds. That is a priority chain in which **later writes win**:

    next = c[N-1] ? v[N-1] : ( … ? … : ( c[0] ? v[0] : current ) )

`multiwrite_expected()` below is that sentence as code. It is deliberately written from
the DSL contract, not derived from either emitter, so it stays a valid oracle even if
both backends are wrong in the same direction.
"""

from __future__ import annotations

from dataclasses import dataclass, field


def mask(width: int) -> int:
    return (1 << width) - 1


@dataclass
class MultiwriteRef:
    """Reference model of hdl/verif/pyc4/repro_multiwrite.py.

    One register, `n_ports` guarded writes per cycle, keep-current default.
    Drive it exactly like the DUTs: set inputs, read `slot` (the *current* value, which
    is what the `mw_slot` output exposes), then `step()`.
    """

    n_ports: int = 3
    width: int = 8
    reset_value: int = 0xA5
    slot: int = field(init=False)

    def __post_init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.slot = self.reset_value & mask(self.width)

    def next_value(self, we: list[int], data: list[int]) -> int:
        """The combinational next-state: a later-wins priority chain over the guards."""
        nxt = self.slot
        for i in range(self.n_ports):
            if we[i] & 1:
                nxt = data[i] & mask(self.width)
        return nxt

    def step(self, we: list[int], data: list[int]) -> None:
        """Advance one clock edge with these inputs applied."""
        self.slot = self.next_value(we, data)

    # -- what an observer sees on the module's outputs, before the edge --
    def outputs(self) -> dict[str, int]:
        return {"mw_slot": self.slot}


def multiwrite_expected(
    stimulus: list[dict[str, int]],
    *,
    n_ports: int = 3,
    width: int = 8,
    reset_value: int = 0xA5,
) -> list[dict[str, int]]:
    """Run `stimulus` through the reference and return the per-cycle observed outputs.

    Sampling convention, matched exactly by both generated testbenches: for each cycle,
    apply the inputs, sample the outputs combinationally, *then* take the clock edge. So
    row *k* shows the state produced by the first *k* edges, and a write issued in row
    *k* first becomes visible in row *k+1*.
    """
    ref = MultiwriteRef(n_ports=n_ports, width=width, reset_value=reset_value)
    rows: list[dict[str, int]] = []
    for vec in stimulus:
        we = [vec.get(f"mw_we{i}", 0) for i in range(n_ports)]
        data = [vec.get(f"mw_data{i}", 0) for i in range(n_ports)]
        rows.append(ref.outputs())
        ref.step(we, data)
    return rows


#: Registry so verify_rtl.py can find the oracle for a given design module.
REFERENCES = {"repro_multiwrite": multiwrite_expected}
