"""Traces of the cycle-level model, in the form `sim/ringnoc_sim.cpp` replays.

The model (`designs/ringnoc/model/`) is the oracle the item names: written from
the clauses alone, before any RTL, and importing nothing from it. A trace records,
for every cycle of a model run, what each agent offered its inject channel and
whether the network took it, and what each agent took from its eject channel.
The harness offers the same flits in the same cycles and drains by the same
IO-NI-001 rule, and the network must accept and deliver exactly what the model
did — every agent, every cycle, every bit.

Nothing here changes the model: it wraps each agent's generator (called in the
model's offer phase, right before the offer is decided) and the delivery method.
"""
from __future__ import annotations

import sys
from pathlib import Path

MODEL = Path(__file__).resolve().parents[1] / "model"
if str(MODEL) not in sys.path:
    sys.path.insert(0, str(MODEL))

import ringnoc_model as rm  # noqa: E402
import ringnoc_traffic as rt  # noqa: E402


def addr(net: rm.Network, aid: int) -> int:
    """IO-FLIT-001's address as the network carries it: ring << 3 | station."""
    st = net.agents[aid].station
    return (st.ring.rid << 3) | st.s


def record(net: rm.Network, cycles: int, tdrain: int, wide: bool = False) -> str:
    """Run `net` for `cycles` and return the replay text. `wide` writes every
    payload as the network's 512 bits rather than as a 64-bit seed."""
    lines = [f"R {cycles} {tdrain}"]

    def fields(f):
        width = 128 if wide else 16
        return f"{addr(net, f.dst)} {addr(net, f.src)} {f.payload:0{width}x}"

    for a in net.agents:
        inner = a.gen

        def gen(n, ag, inner=inner):
            if inner is not None:
                inner(n, ag)
            if ag.source:
                acc = 1 if ag.station.inj.room() else 0
                lines.append(f"O {n.t} {ag.aid} {fields(ag.source[0])} {acc}")

        a.gen = gen
    deliver = net._deliver

    def _deliver(f, a):
        lines.append(f"D {net.t} {a.aid} {fields(f)}")
        deliver(f, a)

    net._deliver = _deliver
    net.run(cycles)
    lines.append("E")
    return "\n".join(lines) + "\n"


def network(pattern: str, seed: int, **kw) -> rm.Network:
    """ARCH-REF-001 at the defaults, with one of the model's traffic patterns."""
    net = rm.Network(rm.Params(), seed=seed)
    getattr(rt, pattern)(net, **kw)
    return net


def trace(pattern: str, cycles: int, seed: int = 1, tdrain: int = 0, **kw) -> str:
    net = network(pattern, seed, tdrain=tdrain, **kw)
    return record(net, cycles, tdrain)


PAYLOADS_512 = (0, (1 << 512) - 1, int("a" * 128, 16), int("5" * 128, 16))
"""VER-DELIV-001's payloads: all-zeros, all-ones and the two alternating patterns."""


def pairs(net: rm.Network) -> list[tuple[int, int]]:
    """Every (source, destination) ARCH-PLACE-001 and D-0005 let address one
    another: a requester to every responder, a responder to every requester and
    to every other responder of its own ring."""
    out = []
    for a in net.agents:
        for b in net.agents:
            if a is b:
                continue
            if a.cls == "requester" and b.cls == "responder":
                out.append((a.aid, b.aid))
            elif a.cls == "responder" and (b.cls == "requester"
                                           or b.station.ring is a.station.ring):
                out.append((a.aid, b.aid))
    return out


def one_at_a_time(net: rm.Network, payloads=None) -> int:
    """VER-DELIV-001's first bullet: every pair, one flit at a time, each sent
    once the one before it is delivered. With `payloads`, each pair is sent once
    per payload. Returns the number of flits."""
    seq = []
    for s, d in pairs(net):
        for p in (payloads or (None,)):
            seq.append((s, d, p))
    state = {"next": 0, "busy": False}

    def gen(n, a):
        if state["busy"] or state["next"] >= len(seq):
            return
        s, d, p = seq[state["next"]]
        if a.aid != s:
            return
        f = n.new_flit(a, n.agents[d], "pair")
        if p is not None:
            f.payload = p
        a.source.append(f)
        state["busy"] = True
        state["next"] += 1

    def on_deliver(n, f, a):
        state["busy"] = False

    for a in net.agents:
        a.gen = gen
    net.on_deliver = on_deliver
    return len(seq)


def trace_pairs(payloads=None, seed: int = 1) -> tuple[str, int]:
    """A trace of `one_at_a_time`, long enough for every flit to arrive."""
    net = rm.Network(rm.Params(), seed=seed)
    n = one_at_a_time(net, payloads)
    return record(net, 64 * n, 0, wide=payloads is not None), n
