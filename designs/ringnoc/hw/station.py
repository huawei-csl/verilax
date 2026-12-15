"""The cross station and its node interface — ARCH-XS-001, one per ring stop.

One station sits on one full ring and serves one node interface
(PRM-TOPO-001's default). Each cycle, for each direction, it ejects the slot
arriving from upstream, or passes it on, or injects into it, and hands it to the
register stage that leads to the next station (ARCH-HOP-001, `H = 1`: the
station's outputs `cw` and `ccw` ARE the hop registers). Nothing on the ring
path stalls (XS-NOBUF-001): the slot registers load every cycle.

The node interface (IO-NI-001) is the same for an agent and for a side of an
RBRG-L1: `push`/`flit` with `ready` is the inject channel, `ej_valid`/`ej_flit`
with `take` the eject channel. `ready` and `ej_valid` come from registers.

A cycle, in the order the clauses give it — the same order as the cycle-level
model (designs/ringnoc/model/), whose traces the RTL is held to cycle for cycle
(designs/ringnoc/tests/test_rtl_lockstep.py):

1. `take` pops the eject head (IO-NI-001's drain, or RBR-L1-001's eject-to-
   transfer move). The entry it frees is held for the oldest reservation that
   holds none (TAG-E-001).
2. Ejection, clockwise first (XS-EJ-001's tie rule): a flit whose leaving
   station is this one ejects if an entry may take it — a free one, or the one
   held for it when it is E-tagged — and is otherwise deflected; a deflected
   unmarked flit is E-tagged with a reservation when its direction has none
   (`Er = 1`, D-0004), and goes round unmarked otherwise.
3. A push enters the inject queue when it had room at the cycle's start, with
   its leaving station and direction computed from its destination (RTE-XY-001,
   RTE-DIR-001). An empty queue's new head may inject in the same cycle.
4. Injection, per direction: the head goes into a slot that, after step 2, is
   empty and carries no I-tag of another station (XS-PRI-001, XS-SIM-001);
   otherwise the failure counts toward the head's I-tag (TAG-I-001).

Every number is a [[PRM-*]] default; `ringnoc_params.py` cites each, and the
readings the tree leaves open are D-0007's.

Written for `scripts/ndf2rtl.py`'s gate from `designs/ringnoc/ndf/`. Committed
source, not a build artifact: nothing in the flow regenerates this file, and
`scripts/flow.sh --design ringnoc impl-gate` is the stage that re-measures it.
"""

import pycircuit as ac

# PRM-FLIT-001: W = 512, and IO-FLIT-001's two addresses, ring and station, three
# bits each (six rings, at most eight stations; one die, so no die field, and one
# node interface per station, so no index): dst[523:518], src[517:512].
FLIT_W = 524
QI = 4              # PRM-QD-001: inject queue depth Qi
QE = 4              # PRM-QD-001: eject queue depth Qe (Er = 1: one reservation per direction)
TI = 1              # PRM-THR-001: I-tag threshold Ti


@ac.struct
class SlotCtl:
    """What travels with a slot besides the flit (IO-FLIT-001's ring-only fields,
    TAG-I-001's tag)."""

    full: ac.u1         # the slot holds a flit
    leave: ac.u3        # its leaving station on this ring (RTE-XY-001)
    etag: ac.u1         # TAG-E-001's mark
    itag: ac.u1         # TAG-I-001: the slot is reserved ...
    owner: ac.u3        # ... for this station


@ac.struct
class Slot:
    ctl: SlotCtl
    flit: ac.bits[FLIT_W]


@ac.struct
class NiIn:
    """IO-NI-001, agent to network: the inject channel and the eject channel's ready."""

    push: ac.u1
    flit: ac.bits[FLIT_W]
    take: ac.u1


@ac.struct
class NiOut:
    """IO-NI-001, network to agent."""

    ready: ac.u1
    ej_valid: ac.u1
    ej_flit: ac.bits[FLIT_W]


@ac.struct
class StationCfg:
    """Where a station is: driven by constants at each instance (rings.py)."""

    s: ac.u3            # its index on the ring
    n: ac.u4            # the ring's station count N
    ring: ac.u3         # the ring's id: horizontal 0-1, vertical 2-5
    vert: ac.u1         # a vertical ring


@ac.struct
class StationOut:
    cw: Slot            # the clockwise hop register, read by station s+1
    ccw: Slot           # the counter-clockwise one, read by station s-1
    ni: NiOut


@ac.struct
class Route:
    leave: ac.u3
    ccw: ac.u1


def route(dst: ac.u6, cfg: StationCfg) -> Route:
    """A pushed flit's leaving station on this ring and its direction.

    RTE-XY-001: on its destination's ring, the destination station; otherwise the
    RBRG-L1 to the destination's ring, which D-0007 places on a horizontal ring
    at station 2v for vertical ring v, and on a vertical ring at station 3h for
    horizontal ring h. RTE-DIR-001: the direction with fewer hops, a tie
    clockwise.
    """
    dst_ring = dst[3:6]
    leave: ac.u3 = dst[0:3]
    if dst_ring != cfg.ring:
        if cfg.vert:
            leave = 0 if dst_ring == 0 else 3
        else:
            leave = (dst_ring - 2) << 1
    l4: ac.u4 = leave
    s4: ac.u4 = cfg.s
    d4: ac.u4 = l4 + cfg.n - s4
    cwh: ac.u4 = d4 - cfg.n if d4 >= cfg.n else d4
    ccwh: ac.u4 = cfg.n - cwh if cwh != 0 else 0
    go: ac.u1 = ccwh < cwh
    return Route(leave=leave, ccw=go)


@ac.module
def Station(cw_in: Slot, ccw_in: Slot, ni: NiIn, cfg: StationCfg) -> StationOut:
    # XS-INJ-001's queues: circular buffers, the flits not reset
    inj_flit: ac.table[QI, ac.bits[FLIT_W]]
    inj_leave: ac.table[QI, ac.u3]
    inj_ccw: ac.table[QI, ac.u1]
    inj_head: ac.u2 = 0
    inj_count: ac.u3 = 0
    ej_flit: ac.table[QE, ac.bits[FLIT_W]]
    ej_head: ac.u2 = 0
    ej_count: ac.u3 = 0
    # TAG-E-001: one reservation per direction (Er = 1), whether its entry is
    # held, and which of two was recorded first
    resv_cw: ac.u1 = 0
    resv_ccw: ac.u1 = 0
    held_cw: ac.u1 = 0
    held_ccw: ac.u1 = 0
    older_ccw: ac.u1 = 0
    # TAG-I-001: the I-tag this station holds, the threshold reached, and the
    # head's failed cycles (saturating at Ti), per direction
    tag_cw: ac.u1 = 0
    tag_ccw: ac.u1 = 0
    pend_cw: ac.u1 = 0
    pend_ccw: ac.u1 = 0
    fail_cw: ac.u4 = 0
    fail_ccw: ac.u4 = 0
    # ARCH-HOP-001: the hop registers this station drives
    cw_ctl: SlotCtl = SlotCtl()
    cw_flit: ac.bits[FLIT_W]
    ccw_ctl: SlotCtl = SlotCtl()
    ccw_flit: ac.bits[FLIT_W]

    rt = route(ni.flit[518:524], cfg)

    @ac.rule
    def step() -> None:
        # 1. the eject head is taken (IO-NI-001, RBR-L1-001)
        count: ac.u3 = ej_count
        head = ej_head
        hcw = held_cw
        hccw = held_ccw
        rcw = resv_cw
        rccw = resv_ccw
        old = older_ccw
        if ni.take & (count != 0):
            head = head + 1
            count = count - 1
            # the freed entry goes to the oldest unheld reservation (TAG-E-001)
            if old & rccw & ~hccw:
                hccw = 1
            elif rcw & ~hcw:
                hcw = 1
            elif rccw & ~hccw:
                hccw = 1
        h_a: ac.u3 = hcw
        h_b: ac.u3 = hccw
        nheld = h_a + h_b
        # 2. ejection, clockwise first (XS-EJ-001, TAG-E-001)
        x = cw_in.ctl
        if x.full & (x.leave == cfg.s):
            room = (count + nheld) < QE
            take_it: ac.u1 = 0
            if x.etag:
                if hcw:
                    take_it = 1
                    hcw = 0
                    nheld = nheld - 1
                    rcw = 0
                elif room:
                    take_it = 1
                    rcw = 0
            elif room:
                take_it = 1
            elif ~rcw:
                rcw = 1
                old = rccw
                x.etag = 1
            if take_it:
                ej_flit[head + count[0:2]] = cw_in.flit
                count = count + 1
                x.full = 0
                x.etag = 0
        y = ccw_in.ctl
        if y.full & (y.leave == cfg.s):
            room2 = (count + nheld) < QE
            take2: ac.u1 = 0
            if y.etag:
                if hccw:
                    take2 = 1
                    hccw = 0
                    rccw = 0
                elif room2:
                    take2 = 1
                    rccw = 0
            elif room2:
                take2 = 1
            elif ~rccw:
                rccw = 1
                old = ~rcw
                y.etag = 1
            if take2:
                ej_flit[head + count[0:2]] = ccw_in.flit
                count = count + 1
                y.full = 0
                y.etag = 0
        ej_head = head
        ej_count = count
        resv_cw = rcw
        resv_ccw = rccw
        held_cw = hcw
        held_ccw = hccw
        older_ccw = old

        # 3. the push into the inject queue, room counted at the cycle's start
        ihead = inj_head
        icount: ac.u3 = inj_count
        if ni.push & (icount != QI):
            slot_i = ihead + icount[0:2]
            inj_flit[slot_i] = ni.flit
            inj_leave[slot_i] = rt.leave
            inj_ccw[slot_i] = rt.ccw
            icount = icount + 1
        has: ac.u1 = icount != 0
        hflit = inj_flit[ihead]
        hleave = inj_leave[ihead]
        hccw_dir = inj_ccw[ihead]

        # 4. injection and the I-tag, clockwise (XS-PRI-001, XS-SIM-001, TAG-I-001)
        xf = cw_in.flit
        fcw = fail_cw
        tcw = tag_cw
        pcw = pend_cw
        want = has & ~hccw_dir
        inj_now: ac.u1 = 0
        if x.itag & (x.owner == cfg.s):
            if ~x.full:
                x.itag = 0
                tcw = 0
                if want:
                    inj_now = 1
            elif want:
                fcw = fcw + 1 if fcw < TI else fcw
        elif want:
            if ~x.full & ~x.itag:
                inj_now = 1
            else:
                if pcw & ~x.itag & ~tcw:
                    x.itag = 1
                    x.owner = cfg.s
                    tcw = 1
                    pcw = 0
                fcw = fcw + 1 if fcw < TI else fcw
                if (fcw >= TI) & ~tcw:
                    pcw = 1
        if inj_now:
            x.full = 1
            x.leave = hleave
            x.etag = 0
            xf = hflit
            fcw = 0
            pcw = 0
            has = 0
            ihead = ihead + 1
            icount = icount - 1
        cw_ctl = x
        cw_flit = xf
        fail_cw = fcw
        tag_cw = tcw
        pend_cw = pcw

        # 5. the same, counter-clockwise
        yf = ccw_in.flit
        fccw = fail_ccw
        tccw = tag_ccw
        pccw = pend_ccw
        want2 = has & hccw_dir
        inj2: ac.u1 = 0
        if y.itag & (y.owner == cfg.s):
            if ~y.full:
                y.itag = 0
                tccw = 0
                if want2:
                    inj2 = 1
            elif want2:
                fccw = fccw + 1 if fccw < TI else fccw
        elif want2:
            if ~y.full & ~y.itag:
                inj2 = 1
            else:
                if pccw & ~y.itag & ~tccw:
                    y.itag = 1
                    y.owner = cfg.s
                    tccw = 1
                    pccw = 0
                fccw = fccw + 1 if fccw < TI else fccw
                if (fccw >= TI) & ~tccw:
                    pccw = 1
        if inj2:
            y.full = 1
            y.leave = hleave
            y.etag = 0
            yf = hflit
            fccw = 0
            pccw = 0
            ihead = ihead + 1
            icount = icount - 1
        ccw_ctl = y
        ccw_flit = yf
        fail_ccw = fccw
        tag_ccw = tccw
        pend_ccw = pccw
        inj_head = ihead
        inj_count = icount

    return StationOut(
        cw=Slot(ctl=cw_ctl, flit=cw_flit),
        ccw=Slot(ctl=ccw_ctl, flit=ccw_flit),
        ni=NiOut(ready=inj_count != QI, ej_valid=ej_count != 0, ej_flit=ej_flit[ej_head]),
    )
