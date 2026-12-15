"""Traffic for the ringnoc model: who sends to whom, at what rate, and how fast agents drain.

Every pattern respects ARCH-PLACE-001 and D-0005: a requester addresses only
responders, a responder addresses requesters and the responders of its own
horizontal ring, and no requester addresses a requester. A pattern sets each
agent's generator (`Agent.gen`, called once a cycle) and drain delay (`Agent.drain`,
IO-NI-001's `Tdrain`: the cycles the head of an eject queue waits before the agent
takes it).

Rates are offered flits per agent per cycle. At `rate >= 1` an agent always has a
flit ready (its source is refilled the cycle it empties), which is "full rate" in
VER-DLK-001 and VER-STARVE-001. Below 1, each cycle adds a flit to the agent's own
source FIFO with that probability; the FIFO is the agent's, outside the network,
and is capped at `SOURCE_CAP` so that a saturated run does not grow without bound.
"""

from __future__ import annotations

from ringnoc_model import Agent, Network

SOURCE_CAP = 4096


def _open_loop(rate, choose):
    """A generator that offers flits to `choose(net, agent)`'s destinations."""

    def gen(net: Network, a: Agent):
        if rate >= 1.0:
            if not a.source:
                dst, kind = choose(net, a)
                a.source.append(net.new_flit(a, dst, kind))
        elif len(a.source) < SOURCE_CAP and net.rng.random() < rate:
            dst, kind = choose(net, a)
            a.source.append(net.new_flit(a, dst, kind))

    return gen


def _same_ring_responders(net: Network, a: Agent):
    return [b for b in net.responders if b is not a and b.station.ring is a.station.ring]


def set_drain(net: Network, tdrain: int):
    for a in net.agents:
        a.drain = tdrain


# ---------------------------------------------------------------- mesh patterns


def fig9(net: Network, rate=1.0, tdrain=0):
    """VER-DLK-001's one-die traffic: every agent sends only across the turn —
    requesters to responders, responders to requesters — uniformly at random."""
    set_drain(net, tdrain)

    def choose(n, a):
        if a.cls == "requester":
            return n.rng.choice(n.responders), "req"
        return n.rng.choice(n.requesters), "rsp"

    for a in net.agents:
        a.gen = _open_loop(rate, choose)


def fig9_focus(net: Network, h=0, v=0, rate=1.0, tdrain=0):
    """The paper's Fig. 9 drawn at one crossing: the requesters of vertical ring `v`
    send only to the responders of horizontal ring `h` and those only back to them,
    so both turns of the one bridge (h, v) carry everything; every other agent is idle."""
    set_drain(net, tdrain)
    reqs = [a for a in net.requesters if a.station.ring.index == v]
    rsps = [a for a in net.responders if a.station.ring.index == h]

    def choose(n, a):
        if a.cls == "requester":
            return n.rng.choice(rsps), "req"
        return n.rng.choice(reqs), "rsp"

    for a in reqs + rsps:
        a.gen = _open_loop(rate, choose)


def uniform(net: Network, rate=0.1, tdrain=0, local=0.25):
    """VER-DELIV-001's uniform random traffic in the shape the tree allows: a requester
    to any responder; a responder to any requester, or with probability `local` to a
    responder of its own ring (D-0005)."""
    set_drain(net, tdrain)

    def choose(n, a):
        if a.cls == "requester":
            return n.rng.choice(n.responders), "req"
        if local and n.rng.random() < local:
            peers = _same_ring_responders(n, a)
            if peers:
                return n.rng.choice(peers), "loc"
        return n.rng.choice(n.requesters), "rsp"

    for a in net.agents:
        a.gen = _open_loop(rate, choose)


def closed_loop(net: Network, outstanding=4, rate=1.0, tdrain=0, local=0.0):
    """Q-004's first reading as traffic: a requester keeps at most `outstanding`
    requests in flight, each to a random responder; a responder answers every request
    it takes with one response to its requester (queued in the responder's own FIFO,
    so the responder drains whatever its inject side is doing, IO-NI-001); a
    requester always takes its responses. With `local`, a responder also sends
    same-ring traffic of its own (D-0005) at that rate."""
    set_drain(net, tdrain)

    def req_gen(n: Network, a: Agent):
        if a.outstanding < outstanding and not a.source and (rate >= 1.0 or n.rng.random() < rate):
            a.source.append(n.new_flit(a, n.rng.choice(n.responders), "req"))
            a.outstanding += 1

    def rsp_gen(n: Network, a: Agent):
        if local and n.rng.random() < local and len(a.source) < SOURCE_CAP:
            peers = _same_ring_responders(n, a)
            a.source.append(n.new_flit(a, n.rng.choice(peers), "loc"))

    for a in net.requesters:
        a.gen = req_gen
    for a in net.responders:
        a.gen = rsp_gen

    def on_deliver(n: Network, f, a: Agent):
        if f.kind == "req":
            a.source.append(n.new_flit(a, n.agents[f.src], "rsp"))
        elif f.kind == "rsp":
            a.outstanding -= 1

    net.on_deliver = on_deliver


def hot_responder(net: Network, target=None, rate=1.0, tdrain=0, slow=None):
    """VER-DELIV-001's hot spot: every requester to one responder, which drains at
    `slow` cycles per flit (VER-STARVE-001's slowest permitted rate). Only the
    vertical-to-horizontal turn is used, so no turn cycle can form."""
    set_drain(net, tdrain)
    tgt = target if target is not None else net.responders[0]
    if slow is not None:
        tgt.drain = slow

    def choose(n, a):
        return tgt, "req"

    for a in net.requesters:
        a.gen = _open_loop(rate, choose)
    return tgt


# ---------------------------------------------------------------- single-ring patterns


def ring_uniform(net: Network, rate=0.1, tdrain=0):
    set_drain(net, tdrain)

    def choose(n, a):
        while True:
            b = n.rng.choice(n.agents)
            if b is not a:
                return b, "loc"

    for a in net.agents:
        a.gen = _open_loop(rate, choose)


def ring_starve_injection(net: Network, victim=0, tdrain=0, slow=None):
    """VER-STARVE-001's first pattern on one ring: every station upstream of the victim
    (clockwise) whose shortest path can pass the victim injects at full rate to a
    destination beyond it; the victim injects clockwise at full rate too. Destinations
    drain at `slow` (the slowest permitted rate) if given."""
    set_drain(net, tdrain if slow is None else slow)
    r = net.rings[0]
    N = r.N
    v = net.agents[victim]
    vs = v.station.s
    half = N // 2

    def dests_for(a):
        u = a.station.s
        up = (vs - u) % N                 # clockwise hops from u to the victim
        out = []
        for k in range(1, N):
            dst = (vs + k) % N
            hops = up + k
            if dst != u and hops <= half and r.direction(u, dst) == 0:
                out.append(net.agents[dst])
        return out

    for a in net.agents:
        cands = dests_for(a) if a is not v else [net.agents[(vs + k) % N] for k in range(1, half + 1)]
        if not cands:
            continue
        a.gen = _open_loop(1.0, lambda n, a, c=cands: (n.rng.choice(c), "loc"))
    return v


def ring_hotspot(net: Network, target=0, tdrain=0, slow=None):
    """Q-010's case: every other station sends at full rate to one destination, which
    drains at `slow` cycles per flit."""
    set_drain(net, tdrain)
    tgt = net.agents[target]
    if slow is not None:
        tgt.drain = slow
    for a in net.agents:
        if a is not tgt:
            a.gen = _open_loop(1.0, lambda n, a: (tgt, "loc"))
    return tgt
