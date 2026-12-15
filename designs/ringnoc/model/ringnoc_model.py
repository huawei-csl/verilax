"""A cycle-level model of the ringnoc tree, written from the clauses as they stand.

One object per thing the tree names: rings of slots (ARCH-RING-001, ARCH-HOP-001),
cross stations with one node interface each (ARCH-XS-001, XS-INJ-001), RBRG-L1
bridges with a transfer buffer per turn (RBR-L1-001), agents that obey IO-NI-001's
drain bound, the I-tag (TAG-I-001) and the E-tag (TAG-E-001). There is no RBRG-L2,
no die link and no SWAP: the model is the one-die network, which is what Q-004 asks
about. Every rule below cites the clause it implements; where the tree leaves a
choice open, the choice made here is marked READING and listed in README.md.

A cycle, in order:

1. drain — each agent takes the head of its eject queue once the head has waited
   its drain delay (IO-NI-001); each bridge turn moves one flit transfer->inject
   and one flit eject->transfer (RBR-L1-001). A freed eject entry is held for the
   oldest unheld E-tag reservation (TAG-E-001).
2. offer — each agent moves one flit from its own source FIFO into its inject
   queue when there is room (IO-NI-001's inject handshake). A flit is *accepted*
   then, and enters the scoreboard (VER-MODEL-001).
3. stations — at every station, for each direction, the slot present ejects its
   flit if this is the flit's leaving station and the eject queue has an entry for
   it (XS-EJ-001, clockwise first), else deflects it (DEF-DEFL-001); then the
   station injects its inject-queue head if the slot is empty and not I-tagged for
   another station (XS-PRI-001, XS-SIM-001), or counts a failure toward its I-tag.
4. the rings advance one register stage (XS-NOBUF-001): implicit, a slot `i` of
   the clockwise direction is at position `(i + t) mod S` in cycle `t`.

No flit on a ring is ever held, dropped or duplicated: a slot's content changes
only by ejection at a station or injection into an empty slot, which is what
VER-NOSTALL-001 asserts and `Network.check_conservation` counts.
"""

from __future__ import annotations

import random
from collections import Counter, deque
from dataclasses import dataclass, field

CW, CCW = 0, 1
DIR_NAME = ("cw", "ccw")
NO_TAG = -1


# ---------------------------------------------------------------- parameters


@dataclass
class Params:
    """An instance: ARCH-REF-001's numbers are the defaults (PRM-* families)."""

    Rh: int = 2                 # PRM-TOPO-001 horizontal rings
    Rv: int = 4                 # PRM-TOPO-001 vertical rings
    Nh: int = 8                 # stations per horizontal ring
    Nv: int = 6                 # stations per vertical ring
    full: bool = True           # ring kind (PRM-TOPO-001)
    H: int = 1                  # register stages per hop (PRM-HOP-001)
    Qi: int = 4                 # inject queue depth (PRM-QD-001)
    Qe: int = 4                 # eject queue depth (PRM-QD-001)
    Er: int = 1                 # E-tag reservations per eject queue and direction
    Bb: int = 4                 # RBRG-L1 transfer buffer per turn (PRM-BRG-001)
    Ti: int = 1                 # I-tag threshold (PRM-THR-001)
    placement: str = "interleaved"   # READING: where the bridges sit on each ring
    single_ring: int = 0        # >0: one ring of this many stations, no bridge (PRM-TOPO-001 1x1)

    def describe(self) -> str:
        if self.single_ring:
            return (f"single {'full' if self.full else 'half'} ring N={self.single_ring} H={self.H} "
                    f"Qi={self.Qi} Qe={self.Qe} Er={self.Er} Ti={self.Ti}")
        return (f"mesh {self.Rh}x{self.Rv} Nh={self.Nh} Nv={self.Nv} "
                f"{'full' if self.full else 'half'} H={self.H} Qi={self.Qi} Qe={self.Qe} "
                f"Er={self.Er} Bb={self.Bb} Ti={self.Ti} placement={self.placement}")


# ---------------------------------------------------------------- the flit


class Flit:
    """IO-FLIT-001's fields, the two the network adds on the ring (leave, etag), and
    instrumentation the network does not carry (times, deflection counts)."""

    __slots__ = ("fid", "src", "dst", "payload", "kind", "accept", "first_inject",
                 "deliver", "leave", "dir", "etag", "defl", "defl_bridge", "ring",
                 "head_since", "stage")

    def __init__(self, fid, src, dst, payload, kind):
        self.fid = fid
        self.src = src
        self.dst = dst
        self.payload = payload
        self.kind = kind            # "req" requester->responder, "rsp" responder->requester, "loc" same ring
        self.accept = -1
        self.first_inject = -1
        self.deliver = -1
        self.leave = -1             # leaving station on the current ring (IO-FLIT-001, RTE-XY-001)
        self.dir = CW               # fixed at injection on each ring (RTE-DIR-001)
        self.etag = False           # TAG-E-001's mark
        self.defl = 0               # deflections at the final destination
        self.defl_bridge = 0        # deflections at a bridge
        self.ring = None
        self.head_since = -1
        self.stage = ""

    def fields(self):
        return (self.src, self.dst, self.payload)

    def __repr__(self):
        return f"F{self.fid}({self.kind} {self.src}->{self.dst} leave={self.leave} {DIR_NAME[self.dir]}{' E' if self.etag else ''})"


# ---------------------------------------------------------------- queues


class EjectQueue:
    """XS-INJ-001's eject queue with TAG-E-001's reservations.

    `held` entries are free entries kept for a reserved flit; `free()` is what any
    other flit may take. Reservations are `[flit, dir, held]`, in record order.
    """

    __slots__ = ("cap", "er", "q", "resv", "held", "name")

    def __init__(self, cap, er, name):
        self.cap = cap
        self.er = er
        self.q = deque()
        self.resv = []
        self.held = 0
        self.name = name

    def free(self):
        return self.cap - len(self.q) - self.held

    def try_eject(self, f: Flit, d: int, t: int) -> bool:
        """XS-EJ-001 and TAG-E-001: True if `f` ejects, False if it is deflected."""
        if f.etag:
            for i, r in enumerate(self.resv):
                if r[0] is f:
                    if r[2]:
                        # the entry held for this flit (TAG-E-001)
                        self.held -= 1
                        del self.resv[i]
                        f.etag = False
                        self._push(f, t)
                        return True
                    if self.free() > 0:
                        # READING: a free unreserved entry may be taken by a marked flit
                        # whose own entry has not freed yet; its reservation is dropped.
                        del self.resv[i]
                        f.etag = False
                        self._push(f, t)
                        return True
                    return False        # still waiting for its entry: deflect, mark kept
            raise AssertionError(f"{f} is E-tagged with no reservation at {self.name}")
        if self.free() > 0:
            self._push(f, t)
            return True
        # deflected: mark it and reserve, unless Er reservations for d are held (TAG-E-001)
        n = 0
        for r in self.resv:
            if r[1] == d:
                n += 1
        if n < self.er:
            self.resv.append([f, d, False])
            f.etag = True
        return False

    def _push(self, f, t):
        if not self.q:
            f.head_since = t + 1
        self.q.append(f)

    def pop(self, t) -> Flit:
        f = self.q.popleft()
        if self.q:
            self.q[0].head_since = t + 1
        # the first entry to free is held for the oldest reservation not yet holding one
        while self.free() > 0:
            for r in self.resv:
                if not r[2]:
                    r[2] = True
                    self.held += 1
                    break
            else:
                break
        return f


class InjectQueue:
    __slots__ = ("cap", "q", "name")

    def __init__(self, cap, name):
        self.cap = cap
        self.q = deque()
        self.name = name

    def room(self):
        return len(self.q) < self.cap

    def push(self, f, t):
        if not self.q:
            f.head_since = t + 1
        self.q.append(f)

    def pop(self, t):
        f = self.q.popleft()
        if self.q:
            self.q[0].head_since = t + 1
        return f


# ---------------------------------------------------------------- stations and rings


class Station:
    """ARCH-XS-001 with one node interface (PRM-TOPO-001's default)."""

    __slots__ = ("ring", "s", "inj", "ej", "owner", "role", "my_tag", "fail", "pending",
                 "bridge", "agent")

    def __init__(self, ring, s, Qi, Qe, Er):
        self.ring = ring
        self.s = s
        name = f"{ring.name}.s{s}"
        self.inj = InjectQueue(Qi, name + ".inj")
        self.ej = EjectQueue(Qe, Er, name + ".ej")
        self.role = "empty"         # "agent", "bridge"
        self.agent = None
        self.bridge = None
        self.my_tag = [False, False]   # TAG-I-001: at most one I-tag per direction
        self.fail = [0, 0]             # consecutive failed cycles of the head, per direction
        self.pending = [False, False]  # threshold reached, tag goes on the next untagged slot


class Ring:
    __slots__ = ("rid", "name", "kind", "index", "N", "H", "S", "dirs", "flits", "tags",
                 "stations")

    def __init__(self, rid, name, kind, index, N, H, full, p: Params):
        self.rid = rid
        self.name = name
        self.kind = kind            # "h", "v", "single"
        self.index = index
        self.N = N
        self.H = H
        self.S = N * H              # ARCH-HOP-001: S = N*H slots per direction
        self.dirs = (CW, CCW) if full else (CW,)
        self.flits = [[None] * self.S, [None] * self.S]
        self.tags = [[NO_TAG] * self.S, [NO_TAG] * self.S]
        self.stations = [Station(self, s, p.Qi, p.Qe, p.Er) for s in range(N)]

    def slot_index(self, d, s, t):
        """Index of the slot at station `s` in cycle `t` (rotation is implicit)."""
        p = s * self.H
        if d == CW:
            return (p - t) % self.S
        return (p + t) % self.S

    def direction(self, frm, to):
        """RTE-DIR-001: the fewer hops; a tie goes clockwise; a half ring has one."""
        if len(self.dirs) == 1:
            return CW
        cw = (to - frm) % self.N
        ccw = (frm - to) % self.N
        return CW if cw <= ccw else CCW


# ---------------------------------------------------------------- agents and bridges


class Agent:
    """An agent on one node interface, obeying IO-NI-001's drain bound."""

    __slots__ = ("aid", "cls", "station", "source", "outstanding", "gen", "drain",
                 "drain_rng")

    def __init__(self, aid, cls, station):
        self.aid = aid
        self.cls = cls              # "requester", "responder", "node"
        self.station = station
        self.source = deque()       # the agent's own FIFO, not the network's
        self.outstanding = 0
        self.gen = None
        self.drain = 0              # Tdrain for this agent; the head is taken after this many cycles


class Turn:
    """One turn of an RBRG-L1: eject queue on ring A -> transfer buffer -> inject queue on ring B."""

    __slots__ = ("name", "src", "dst", "buf", "cap", "moves")

    def __init__(self, name, src: Station, dst: Station, cap):
        self.name = name
        self.src = src
        self.dst = dst
        self.buf = deque()
        self.cap = cap
        self.moves = 0


class Bridge:
    __slots__ = ("h", "v", "hs", "vs", "h2v", "v2h")

    def __init__(self, h, v, hs: Station, vs: Station, Bb):
        self.h = h
        self.v = v
        self.hs = hs
        self.vs = vs
        self.h2v = Turn(f"B({h},{v}).h2v", hs, vs, Bb)
        self.v2h = Turn(f"B({h},{v}).v2h", vs, hs, Bb)


# ---------------------------------------------------------------- the network


@dataclass
class Stats:
    delivered: int = 0
    accepted: int = 0
    by_kind: Counter = field(default_factory=Counter)
    lap_hist: Counter = field(default_factory=Counter)        # extra laps per delivered flit (VER-LAP-001)
    lap_hist_dest: Counter = field(default_factory=Counter)   # at the final destination only
    lap_hist_bridge: Counter = field(default_factory=Counter)  # at the bridge only
    max_head_wait_agent: int = 0      # VER-STARVE-001: longest wait of an agent's inject head
    max_head_wait_bridge: int = 0     # the same for a bridge's inject queue
    max_latency: int = 0              # VER-STARVE-001: injection to ejection
    max_latency_accept: int = 0       # acceptance to delivery
    sum_latency: int = 0
    head_wait_hist: Counter = field(default_factory=Counter)
    last_bridge_progress: int = 0
    deflections: int = 0
    injections: int = 0
    max_laps: int = 0                 # the most extra laps any delivered flit took


class ScoreboardError(AssertionError):
    pass


class Network:
    def __init__(self, p: Params, seed: int = 1, trace: int = 0):
        self.p = p
        self.t = 0
        self.rng = random.Random(seed)
        self.rings: list[Ring] = []
        self.bridges: list[Bridge] = []
        self.agents: list[Agent] = []
        self.stats = Stats()
        self.fid = 0
        self.inflight: dict[int, Flit] = {}      # accepted, not yet delivered (insertion = accept order)
        self.board: dict[int, Counter] = {}      # VER-MODEL-001: a multiset per destination
        self.on_deliver = None                   # traffic hook (closed loop)
        self.trace = deque(maxlen=trace) if trace else None
        self.bridge_of = {}                      # (h, v) -> Bridge
        if p.single_ring:
            self._build_single()
        else:
            self._build_mesh()
        self.requesters = [a for a in self.agents if a.cls == "requester"]
        self.responders = [a for a in self.agents if a.cls == "responder"]

    # ------------------------------------------------------------ topology

    def _build_single(self):
        p = self.p
        r = Ring(0, "R", "single", 0, p.single_ring, p.H, p.full, p)
        self.rings.append(r)
        for st in r.stations:
            a = Agent(len(self.agents), "node", st)
            st.role, st.agent = "agent", a
            self.agents.append(a)

    def _bridge_positions(self, N, nb):
        """READING: which stations of a ring of N hold its nb bridges. The tree fixes
        only the counts (ARCH-REF-001)."""
        if self.p.placement == "interleaved":
            # spread evenly: bridge k at floor(k*N/nb)
            return [(k * N) // nb for k in range(nb)]
        if self.p.placement == "clustered":
            return list(range(nb))
        raise ValueError(self.p.placement)

    def _build_mesh(self):
        p = self.p
        H = [Ring(len(self.rings) + i, f"H{i}", "h", i, p.Nh, p.H, p.full, p) for i in range(p.Rh)]
        self.rings.extend(H)
        V = [Ring(len(self.rings) + j, f"V{j}", "v", j, p.Nv, p.H, p.full, p) for j in range(p.Rv)]
        self.rings.extend(V)
        hpos = self._bridge_positions(p.Nh, p.Rv)     # on each horizontal ring, bridge to v at hpos[v]
        vpos = self._bridge_positions(p.Nv, p.Rh)     # on each vertical ring, bridge to h at vpos[h]
        for h in range(p.Rh):
            for v in range(p.Rv):
                hs = H[h].stations[hpos[v]]
                vs = V[v].stations[vpos[h]]
                b = Bridge(h, v, hs, vs, p.Bb)
                hs.role, hs.bridge = "bridge", b
                vs.role, vs.bridge = "bridge", b
                self.bridges.append(b)
                self.bridge_of[(h, v)] = b
        # ARCH-PLACE-001: requesters on vertical rings, responders on horizontal ones
        for r in V:
            for st in r.stations:
                if st.role == "empty":
                    a = Agent(len(self.agents), "requester", st)
                    st.role, st.agent = "agent", a
                    self.agents.append(a)
        for r in H:
            for st in r.stations:
                if st.role == "empty":
                    a = Agent(len(self.agents), "responder", st)
                    st.role, st.agent = "agent", a
                    self.agents.append(a)

    # ------------------------------------------------------------ routing

    def first_leg(self, f: Flit, src_st: Station):
        """RTE-XY-001: the leaving station on the first ring."""
        dst_st = self.agents[f.dst].station
        r = src_st.ring
        if dst_st.ring is r:
            return dst_st.s
        if r.kind == "v" and dst_st.ring.kind == "h":
            return self.bridge_of[(dst_st.ring.index, r.index)].vs.s
        if r.kind == "h" and dst_st.ring.kind == "v":
            return self.bridge_of[(r.index, dst_st.ring.index)].hs.s
        # D-0005 / ARCH-PLACE-001 forbid it; RTE-TURN-001 has no case for it
        raise ValueError(f"no route {f.src}->{f.dst} with at most one ring change")

    def _enter_inject(self, f: Flit, st: Station, leave: int):
        r = st.ring
        f.ring = r
        f.leave = leave
        f.dir = r.direction(st.s, leave)
        f.stage = st.inj.name
        st.inj.push(f, self.t)

    # ------------------------------------------------------------ traffic interface

    def new_flit(self, src: Agent, dst: Agent, kind: str) -> Flit:
        f = Flit(self.fid, src.aid, dst.aid, self.rng.getrandbits(64), kind)
        self.fid += 1
        return f

    def _accept(self, f: Flit, a: Agent):
        f.accept = self.t
        self.stats.accepted += 1
        self.inflight[f.fid] = f
        self.board.setdefault(f.dst, Counter())[f.fields()] += 1
        self._enter_inject(f, a.station, self.first_leg(f, a.station))

    def _deliver(self, f: Flit, a: Agent):
        """VER-MODEL-001: found in its destination's multiset, bit for bit, and removed."""
        if f.dst != a.aid:
            raise ScoreboardError(f"{f} delivered to agent {a.aid}")
        b = self.board.get(a.aid)
        key = f.fields()
        if not b or b[key] <= 0:
            raise ScoreboardError(f"{f} delivered and not in agent {a.aid}'s multiset")
        b[key] -= 1
        if b[key] == 0:
            del b[key]
        del self.inflight[f.fid]
        f.deliver = self.t
        s = self.stats
        s.delivered += 1
        s.by_kind[f.kind] += 1
        laps = f.defl + f.defl_bridge
        s.lap_hist[laps] += 1
        if laps > s.max_laps:
            s.max_laps = laps
        s.lap_hist_dest[f.defl] += 1
        if f.kind != "loc" and not self.p.single_ring:
            s.lap_hist_bridge[f.defl_bridge] += 1
        lat = f.deliver - f.first_inject
        if lat > s.max_latency:
            s.max_latency = lat
        lat_a = f.deliver - f.accept
        s.sum_latency += lat_a
        if lat_a > s.max_latency_accept:
            s.max_latency_accept = lat_a
        if self.on_deliver:
            self.on_deliver(self, f, a)

    # ------------------------------------------------------------ the cycle

    def step(self):
        t = self.t
        tr = self.trace
        # 1. drain: agents (IO-NI-001)
        for a in self.agents:
            ej = a.station.ej
            if ej.q:
                h = ej.q[0]
                if t - h.head_since >= a.drain:
                    f = ej.pop(t)
                    self._deliver(f, a)
        # 1. drain: bridges, one flit per stage per turn per cycle (RBR-L1-001)
        for b in self.bridges:
            for turn in (b.h2v, b.v2h):
                if turn.buf and turn.dst.inj.room():
                    f = turn.buf.popleft()
                    dst_agent = self.agents[f.dst]
                    self._enter_inject(f, turn.dst, dst_agent.station.s)
                    turn.moves += 1
                    self.stats.last_bridge_progress = t
                    if tr is not None:
                        tr.append((t, "xfer->inj", turn.name, f.fid))
                ej = turn.src.ej
                if ej.q and len(turn.buf) < turn.cap:
                    f = ej.pop(t)
                    f.stage = turn.name + ".buf"
                    turn.buf.append(f)
                    self.stats.last_bridge_progress = t
                    if tr is not None:
                        tr.append((t, "ej->xfer", turn.name, f.fid))
        # 2. offer: one flit per agent per cycle into its inject queue
        for a in self.agents:
            if a.gen is not None:
                a.gen(self, a)
            if a.source and a.station.inj.room():
                self._accept(a.source.popleft(), a)
        # 3. stations
        for r in self.rings:
            self._ring_step(r, t)
        self.t = t + 1

    def _ring_step(self, r: Ring, t: int):
        S = r.S
        H = r.H
        dirs = r.dirs
        flits = r.flits
        tags = r.tags
        st_stats = self.stats
        tr = self.trace
        for st in r.stations:
            s = st.s
            p0 = s * H
            # ---- ejection, clockwise first (XS-EJ-001's tie rule)
            for d in dirs:
                idx = (p0 - t) % S if d == CW else (p0 + t) % S
                f = flits[d][idx]
                if f is not None and f.leave == s:
                    if st.ej.try_eject(f, d, t):
                        flits[d][idx] = None
                        f.stage = st.ej.name
                        if tr is not None:
                            tr.append((t, "eject", st.ej.name, f.fid))
                    else:
                        if st.role == "bridge":
                            f.defl_bridge += 1
                        else:
                            f.defl += 1
                        st_stats.deflections += 1
                        if tr is not None:
                            tr.append((t, "deflect", st.ej.name, f.fid))
            # ---- injection (XS-PRI-001, XS-SIM-001) and the I-tag (TAG-I-001)
            inj = st.inj.q
            head = inj[0] if inj else None
            hd = head.dir if head is not None else -1
            for d in dirs:
                idx = (p0 - t) % S if d == CW else (p0 + t) % S
                tag = tags[d][idx]
                f = flits[d][idx]
                if tag == s:
                    # my reserved slot is back
                    if f is None:
                        tags[d][idx] = NO_TAG
                        st.my_tag[d] = False
                        if hd == d:
                            self._inject(st, r, d, idx, t)
                            head, hd = None, -1
                        # READING: a returning empty tagged slot with no head wanting
                        # it is released (the tag has nothing left to reserve for).
                    elif hd == d:
                        st.fail[d] += 1
                    continue
                if hd != d:
                    continue
                if f is None and tag == NO_TAG:
                    self._inject(st, r, d, idx, t)
                    head, hd = None, -1
                    continue
                # failed this cycle
                if st.pending[d] and tag == NO_TAG and not st.my_tag[d]:
                    # TAG-I-001: the next slot to pass that carries no I-tag
                    tags[d][idx] = s
                    st.my_tag[d] = True
                    st.pending[d] = False
                    if tr is not None:
                        tr.append((t, "itag", f"{r.name}.s{s}", DIR_NAME[d]))
                st.fail[d] += 1
                if st.fail[d] >= self.p.Ti and not st.my_tag[d]:
                    st.pending[d] = True

    def _inject(self, st: Station, r: Ring, d: int, idx: int, t: int):
        f = st.inj.pop(t)
        wait = t - f.head_since
        s = self.stats
        if st.role == "bridge":
            if wait > s.max_head_wait_bridge:
                s.max_head_wait_bridge = wait
        else:
            if wait > s.max_head_wait_agent:
                s.max_head_wait_agent = wait
            s.head_wait_hist[wait] += 1
        r.flits[d][idx] = f
        f.stage = f"{r.name}.{DIR_NAME[d]}"
        if f.first_inject < 0:
            f.first_inject = t
        st.fail[d] = 0
        st.pending[d] = False
        s.injections += 1
        if self.trace is not None:
            self.trace.append((t, "inject", st.inj.name, f.fid))

    def run(self, cycles: int):
        for _ in range(cycles):
            self.step()

    # ------------------------------------------------------------ checks

    def check_conservation(self):
        """Every accepted flit is in exactly one place, and the scoreboard agrees."""
        seen = Counter()
        for r in self.rings:
            for d in r.dirs:
                for f in r.flits[d]:
                    if f is not None:
                        seen[f.fid] += 1
            for st in r.stations:
                for f in st.inj.q:
                    seen[f.fid] += 1
                for f in st.ej.q:
                    seen[f.fid] += 1
        for b in self.bridges:
            for turn in (b.h2v, b.v2h):
                for f in turn.buf:
                    seen[f.fid] += 1
        dup = [k for k, v in seen.items() if v != 1]
        assert not dup, f"flits in more than one place: {dup[:5]}"
        assert set(seen) == set(self.inflight), (
            f"in flight {len(self.inflight)} != found {len(seen)}")
        on_board = sum(sum(c.values()) for c in self.board.values())
        assert on_board == len(self.inflight)
        assert self.stats.accepted == self.stats.delivered + len(self.inflight)

    def oldest_inflight_age(self):
        for f in self.inflight.values():
            return self.t - f.accept
        return 0

    def _blocked_turn(self, r: Ring, f: Flit):
        st = r.stations[f.leave]
        b = st.bridge
        return b.h2v if st is b.hs else b.v2h

    def permanent_deadlock(self):
        """A proof, from the state alone, that some flits can never move again.

        The resources are ring directions: RTE-DIR-001 fixes a flit's direction, so an
        inject-queue head waits for one direction only and blocks the FIFO behind it.
        Take the greatest set D of (ring, direction) such that every slot of every
        direction in D holds a flit whose leaving station is a bridge, and for each
        such flit, with `turn` the bridge turn it waits to enter:

        - its eject queue is full of flits and holds no entry for an E-tagged flit, so
          it can never eject (XS-EJ-001, TAG-E-001);
        - the turn's transfer buffer is full, and so is the turn's inject queue on
          the other ring (RBR-L1-001);
        - that inject queue's head wants a direction in D.

        Then nothing in D can change: no eject queue named pops (its transfer buffer is
        full), no transfer moves (its inject queue is full), no inject queue named
        injects (its head's direction is full), no agent injects into a direction in
        D (every slot full), and no flit in D ejects. Returns a dict with the set, the
        wait-for edges and one cycle through them, or None.
        """
        cand = set()
        for r in self.rings:
            for d in r.dirs:
                if all(f is not None and r.stations[f.leave].role == "bridge"
                       for f in r.flits[d]):
                    cand.add((r.rid, d))
        changed = True
        while changed and cand:
            changed = False
            for key in sorted(cand):
                r = self.rings[key[0]]
                good = True
                for f in r.flits[key[1]]:
                    st = r.stations[f.leave]
                    turn = self._blocked_turn(r, f)
                    inj = turn.dst.inj
                    if (len(st.ej.q) < st.ej.cap or st.ej.held or len(turn.buf) < turn.cap
                            or inj.room() or (turn.dst.ring.rid, inj.q[0].dir) not in cand):
                        good = False
                        break
                if not good:
                    cand.discard(key)
                    changed = True
        if not cand:
            return None
        name = lambda k: f"{self.rings[k[0]].name}.{DIR_NAME[k[1]]}"
        edges = {}
        for key in sorted(cand):
            r = self.rings[key[0]]
            for f in r.flits[key[1]]:
                turn = self._blocked_turn(r, f)
                nxt = (turn.dst.ring.rid, turn.dst.inj.q[0].dir)
                edges.setdefault(key, {}).setdefault((turn.name, nxt), 0)
                edges[key][(turn.name, nxt)] += 1
        # one cycle: follow edges from the first node until a node repeats
        path, seen, k = [], {}, sorted(cand)[0]
        while k not in seen:
            seen[k] = len(path)
            (tname, nxt), _ = sorted(edges[k].items())[0]
            path.append((k, tname))
            k = nxt
        cyc = path[seen[k]:]
        cycle = " -> ".join(f"{name(n)} [all slots wait on {tn}]" for n, tn in cyc) + f" -> {name(k)}"
        return {
            "directions": [name(k) for k in sorted(cand)],
            "slots": sum(self.rings[k[0]].S for k in cand),
            "edges": {name(k): {f"{tn} -> {name(n)}": c for (tn, n), c in sorted(v.items())}
                      for k, v in sorted(edges.items())},
            "cycle": cycle,
        }

    def snapshot(self) -> str:
        """The state, in text: every slot, every queue the deadlock argument reads."""
        out = [f"cycle {self.t}; in flight {len(self.inflight)}; delivered {self.stats.delivered}; "
               f"last bridge progress at cycle {self.stats.last_bridge_progress}"]
        for r in self.rings:
            out.append(f"ring {r.name} ({r.N} stations, {r.S} slots per direction)")
            for d in r.dirs:
                cells = []
                for pos in range(r.S):
                    idx = (pos - self.t) % r.S if d == CW else (pos + self.t) % r.S
                    f = r.flits[d][idx]
                    tg = r.tags[d][idx]
                    if f is None:
                        c = "."
                    else:
                        st = r.stations[f.leave]
                        c = (f"B{st.bridge.h}{st.bridge.v}" if st.role == "bridge" else f"a{f.dst}")
                        if f.etag:
                            c += "*"
                    if tg != NO_TAG:
                        c += f"[I{tg}]"
                    cells.append(f"p{pos}:{c}")
                out.append(f"  {DIR_NAME[d]:>3}: " + " ".join(cells))
            for st in r.stations:
                who = (f"bridge B{st.bridge.h}{st.bridge.v}" if st.role == "bridge"
                       else f"agent {st.agent.aid} ({st.agent.cls})")
                out.append(f"  s{st.s} {who}: inject {len(st.inj.q)}/{st.inj.cap}, eject "
                           f"{len(st.ej.q)}/{st.ej.cap} held {st.ej.held} resv {len(st.ej.resv)}, "
                           f"I-tag held cw={st.my_tag[0]} ccw={st.my_tag[1]}")
        for b in self.bridges:
            out.append(f"bridge B{b.h}{b.v} (H{b.h}.s{b.hs.s} <-> V{b.v}.s{b.vs.s}): "
                       f"h2v transfer {len(b.h2v.buf)}/{b.h2v.cap} moved {b.h2v.moves}; "
                       f"v2h transfer {len(b.v2h.buf)}/{b.v2h.cap} moved {b.v2h.moves}")
        return "\n".join(out)
