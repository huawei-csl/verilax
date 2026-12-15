"""Directed tests of the ringnoc model against the clauses it implements.

Each test names the acceptance criterion or clause it checks. They test the model,
not an implementation (there is none): a model that broke one of these rules would
make its deadlock evidence worthless.
"""

from __future__ import annotations

from collections import Counter, deque

import pytest

import ringnoc_traffic as T
from ringnoc_model import CCW, CW, Network, Params, ScoreboardError


def single(N=8, **kw):
    return Network(Params(single_ring=N, **kw), seed=1)


def place(net, ring, d, station, f):
    """Put `f` in the slot that is at `station` in direction `d` this cycle."""
    idx = ring.slot_index(d, station, net.t)
    ring.flits[d][idx] = f
    return idx


def flit_for(net, src, dst, kind="loc"):
    """An accepted flit, on the scoreboard, routed as the network would route it."""
    f = net.new_flit(net.agents[src], net.agents[dst], kind)
    f.accept = net.t
    f.first_inject = net.t
    net.stats.accepted += 1
    net.inflight[f.fid] = f
    net.board.setdefault(f.dst, Counter())[f.fields()] += 1
    st = net.agents[src].station
    f.ring = st.ring
    f.leave = net.first_leg(f, st)
    f.dir = st.ring.direction(st.s, f.leave)
    return f


# ---------------------------------------------------------------- VER-MODEL-001, VER-DELIV-001


def test_uniform_traffic_delivers_everything_and_the_board_ends_empty():
    net = Network(Params(), seed=7)
    T.uniform(net, rate=0.05, local=0.25)
    net.run(5000)
    net.check_conservation()
    for a in net.agents:          # stop offering, let everything drain
        a.gen = None
    net.run(2000)
    net.check_conservation()
    assert net.stats.delivered == net.stats.accepted > 4000
    assert not net.inflight
    assert all(not c for c in net.board.values())
    assert set(net.stats.by_kind) == {"req", "rsp", "loc"}


def test_scoreboard_refuses_a_flit_at_the_wrong_destination():
    net = single()
    f = flit_for(net, 1, 3)
    with pytest.raises(ScoreboardError):
        net._deliver(f, net.agents[4])


def test_scoreboard_refuses_an_altered_payload():
    net = single()
    f = flit_for(net, 1, 3)
    f.payload ^= 1
    with pytest.raises(ScoreboardError):
        net._deliver(f, net.agents[3])


# ---------------------------------------------------------------- VER-ROUTE-001


def test_routes_change_ring_as_rte_turn_and_rte_xy_say():
    net = Network(Params(), seed=1)
    for a in net.requesters:
        for b in net.responders:
            f = flit_for(net, a.aid, b.aid, "req")
            br = net.bridge_of[(b.station.ring.index, a.station.ring.index)]
            assert f.leave == br.vs.s          # to the crossing (h, v) on v first
    for a in net.responders:
        for b in net.requesters:
            f = flit_for(net, a.aid, b.aid, "rsp")
            br = net.bridge_of[(a.station.ring.index, b.station.ring.index)]
            assert f.leave == br.hs.s
        for b in net.responders:
            if b is not a and b.station.ring is a.station.ring:
                assert flit_for(net, a.aid, b.aid).leave == b.station.s   # no ring change
    a, b = net.responders[0], net.responders[-1]
    assert a.station.ring is not b.station.ring
    with pytest.raises(ValueError):            # D-0005: no route between horizontal rings
        flit_for(net, a.aid, b.aid)


def test_direction_is_the_shorter_and_a_tie_goes_clockwise():
    r = single(8).rings[0]
    assert r.direction(0, 3) == CW
    assert r.direction(0, 5) == CCW
    assert r.direction(0, 4) == CW               # tie (RTE-DIR-001)
    assert r.direction(6, 1) == CW
    assert single(8, full=False).rings[0].direction(0, 5) == CW


def test_every_flit_crosses_at_most_one_bridge():
    net = Network(Params(), seed=3)
    T.uniform(net, rate=0.05, local=0.25)
    passed = Counter()

    class Spy(deque):
        def append(self, f):
            passed[f.fid] += 1
            super().append(f)

    for b in net.bridges:
        for turn in (b.h2v, b.v2h):
            turn.buf = Spy()
    seen = []
    net.on_deliver = lambda n, f, a: seen.append(f)
    net.run(3000)
    assert seen
    for f in seen:
        assert passed[f.fid] == (0 if f.kind == "loc" else 1)


# ---------------------------------------------------------------- VER-PRI-001, XS-PRI-001, XS-EJ-001


def test_injection_never_displaces_a_ring_flit():
    net = single(8)
    r = net.rings[0]
    passing = flit_for(net, 6, 3)               # 6 -> 3 goes ccw through 5, 4
    passing.dir = CCW
    passing.leave = 3
    place(net, r, CCW, 5, passing)
    head = flit_for(net, 5, 2)                  # wants ccw too
    net._enter_inject(head, r.stations[5], 2)
    net.run(1)
    assert r.flits[CCW][r.slot_index(CCW, 4, net.t)] is passing
    assert r.stations[5].inj.q[0] is head       # still waiting
    assert r.stations[5].fail[CCW] == 1


def test_injection_never_takes_a_slot_tagged_for_another_station():
    net = single(8)
    r = net.rings[0]
    idx = r.slot_index(CW, 2, net.t)
    r.tags[CW][idx] = 0                          # reserved for station 0
    head = flit_for(net, 2, 4)
    net._enter_inject(head, r.stations[2], 4)
    net.run(1)
    assert r.stations[2].inj.q and r.stations[2].inj.q[0] is head
    assert r.flits[CW][idx] is None


def test_the_tagging_station_gets_its_slot_back():
    net = single(8)
    r = net.rings[0]
    st = r.stations[3]
    # starve station 3: every clockwise slot holds a flit for station 7, which does not drain
    for s in range(8):
        f = flit_for(net, (s - 1) % 8, 7)
        f.dir, f.leave = CW, 7
        place(net, r, CW, s, f)
    net.agents[7].drain = 10 ** 9               # station 7 never drains: they all circle
    head = flit_for(net, 3, 5)
    net._enter_inject(head, st, 5)
    net.run(3)
    assert st.my_tag[CW]                         # I-tag placed after Ti=1 failed cycle
    tagged = [i for i in range(r.S) if r.tags[CW][i] == 3]
    assert len(tagged) == 1                      # at most one per station and direction
    # free the tagged slot: eject its flit by letting station 7 take everything
    net.agents[7].drain = 0
    for _ in range(4 * r.S):
        net.run(1)
        if not st.inj.q:
            break
    assert not st.inj.q, "station 3 never injected"
    # READING: if the head went into another slot first, the tag is released when its
    # slot next comes back empty; either way it is gone within two laps
    net.run(2 * r.S)
    assert not st.my_tag[CW] and all(t != 3 for t in r.tags[CW])


def test_a_flit_for_a_full_eject_queue_comes_round_one_lap_later():
    net = single(8, Qe=1)
    r = net.rings[0]
    net.agents[4].drain = 10 ** 9
    blocker = flit_for(net, 1, 4)
    r.stations[4].ej.q.append(blocker)           # the queue is full
    f = flit_for(net, 2, 4)
    f.dir, f.leave = CW, 4
    place(net, r, CW, 4, f)
    net.run(1)
    assert f.defl == 1 and f.etag                # deflected, marked (TAG-E-001)
    arrivals = []
    for _ in range(r.S):
        if r.flits[CW][r.slot_index(CW, 4, net.t)] is f:
            arrivals.append(net.t)
        net.run(1)
    assert arrivals == [1 + r.S - 1]             # back at station 4 one lap later
    assert f.defl == 2


def test_two_flits_one_entry_clockwise_ejects_first():
    net = single(8, Qe=2)
    r = net.rings[0]
    net.agents[4].drain = 10 ** 9
    r.stations[4].ej.q.append(flit_for(net, 0, 4))   # one entry left
    a = flit_for(net, 2, 4)
    a.dir, a.leave = CW, 4
    b = flit_for(net, 6, 4)
    b.dir, b.leave = CCW, 4
    place(net, r, CW, 4, a)
    place(net, r, CCW, 4, b)
    net.run(1)
    assert a in r.stations[4].ej.q and b not in r.stations[4].ej.q
    assert b.defl == 1


def test_a_freed_entry_is_held_for_the_e_tagged_flit():
    net = single(8, Qe=1)
    r = net.rings[0]
    st = r.stations[4]
    net.agents[4].drain = 10 ** 9
    st.ej.q.append(flit_for(net, 1, 4))
    marked = flit_for(net, 2, 4)
    marked.dir, marked.leave = CW, 4
    place(net, r, CW, 4, marked)
    net.run(1)
    assert marked.etag and len(st.ej.resv) == 1
    st.ej.q[0].head_since = net.t
    net.agents[4].drain = 0
    net.run(1)                                    # the agent takes the blocker; entry held
    assert st.ej.held == 1 and st.ej.free() == 0
    other = flit_for(net, 3, 4)                   # arrives first, must not take it
    other.dir, other.leave = CW, 4
    place(net, r, CW, 4, other)
    net.agents[4].drain = 10 ** 9
    net.run(1)
    assert other.defl == 1 and not other.etag     # Er=1 reservation already held: unmarked
    for _ in range(r.S):
        net.run(1)
        if marked in st.ej.q:
            break
    assert marked in st.ej.q and not marked.etag and st.ej.held == 0


# ---------------------------------------------------------------- VER-NOSTALL-001


def test_every_ring_flit_advances_or_ejects_every_cycle():
    net = Network(Params(), seed=11)
    T.uniform(net, rate=0.2, local=0.25)
    for _ in range(400):
        before = {}
        for r in net.rings:
            for d in r.dirs:
                for s in range(r.N):
                    f = r.flits[d][r.slot_index(d, s, net.t)]
                    if f is not None:
                        before[f.fid] = (r, d, s, f)
        net.step()
        for r, d, s, f in before.values():
            nxt = (s + 1) % r.N if d == CW else (s - 1) % r.N
            here = r.flits[d][r.slot_index(d, nxt, net.t)]
            ejected = f.stage.endswith(".ej") or f.deliver >= 0 or ".buf" in f.stage
            assert here is f or ejected, f"{f} stalled at {r.name}.s{s}"
    net.check_conservation()


# ---------------------------------------------------------------- VER-DLK-001 on one die (Q-004)


def test_fig9_at_one_crossing_deadlocks_and_the_proof_names_the_turn_cycle():
    net = Network(Params(), seed=1)
    T.fig9_focus(net, h=0, v=0)
    proof = None
    while net.t < 1000 and not proof:
        net.run(8)
        proof = net.permanent_deadlock()
    assert proof, "the Fig. 9 traffic on one die did not deadlock in 1000 cycles"
    assert "B(0,0).v2h" in proof["cycle"] and "B(0,0).h2v" in proof["cycle"]
    stuck, done = set(net.inflight), net.stats.delivered
    net.run(5000)                                 # the proof says nothing can move: check it
    assert net.stats.delivered == done            # every other agent is idle in this pattern
    assert stuck <= set(net.inflight)
    assert net.permanent_deadlock() == proof


def test_closed_loop_with_few_outstanding_requests_does_not_deadlock():
    net = Network(Params(), seed=1)
    T.closed_loop(net, outstanding=2)
    net.run(20000)
    assert net.permanent_deadlock() is None
    assert net.oldest_inflight_age() < 1000
    net.check_conservation()
