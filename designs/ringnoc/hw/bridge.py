"""RBRG-L1 — the first-level ring bridge between a horizontal and a vertical ring.

RBR-L1-001: the bridge occupies one node interface on each ring it joins, and for
each turn holds a transfer buffer of `Bb` entries between the eject queue of the
ring the flit leaves and the inject queue of the ring it joins. A flit moves one
stage per cycle when the next stage has room; the transfer-to-inject move comes
before the eject-to-transfer move, so a full buffer that hands one flit on takes
one in the same cycle. The inject queue's station computes the flit's leaving
stop on the new ring (station.py's `route`), from the destination in its header.

It holds no reserve, detects no deadlock and swaps nothing (RBR-L1-001, D-0006):
a die stays out of the Fig. 9 cycle by IO-OUT-001's limit on outstanding
requests, which the agents keep.

Written for `scripts/ndf2rtl.py`'s gate from `designs/ringnoc/ndf/`. Committed
source, not a build artifact: nothing in the flow regenerates this file, and
`scripts/flow.sh --design ringnoc impl-gate` is the stage that re-measures it.
"""

import pycircuit as ac

from station import FLIT_W, NiIn, NiOut

BB = 4              # PRM-BRG-001: transfer buffer Bb, per turn


@ac.struct
class TurnOut:
    take: ac.u1
    push: ac.u1
    flit: ac.bits[FLIT_W]


@ac.module
def Turn(src_valid: ac.u1, src_flit: ac.bits[FLIT_W], dst_ready: ac.u1) -> TurnOut:
    """One turn: the eject channel of one ring's station into the inject channel
    of the other's, through `Bb` entries."""
    buf: ac.table[BB, ac.bits[FLIT_W]]
    head: ac.u2 = 0
    count: ac.u3 = 0

    move_out = (count != 0) & dst_ready
    take = src_valid & ((count != BB) | move_out)

    @ac.rule
    def step() -> None:
        h = head
        c = count
        if move_out:
            h = h + 1
            c = c - 1
        if take:
            buf[head + count[0:2]] = src_flit
            c = c + 1
        head = h
        count = c

    return TurnOut(take=take, push=move_out, flit=buf[head])


@ac.module
def Bridge(hs: NiOut, vs: NiOut) -> tuple[NiIn, NiIn]:
    """Both turns: what drives the horizontal ring's station, then the vertical's."""
    h2v = Turn(hs.ej_valid, hs.ej_flit, vs.ready)
    v2h = Turn(vs.ej_valid, vs.ej_flit, hs.ready)
    return (NiIn(push=v2h.push, flit=v2h.flit, take=h2v.take),
            NiIn(push=h2v.push, flit=h2v.flit, take=v2h.take))
