# Behavior — ring bridges

The two components that join rings: RBRG-L1 between two rings of one die, and
RBRG-L2 between two dies. Both buffer the flits that change ring and compute
their routing on the next ring; RBRG-L2 adds die-link flow control and the
deadlock resolution of [`deadlock.md`](deadlock.md).

## RBRG-L1 {#RBR-L1-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=hpca22#4.1.3 origin-status=paraphrase refines=ARCH-MESH-001 -->

An RBRG-L1 MUST occupy one node interface on each of the two rings it joins, and
for each of the two turns (horizontal to vertical, vertical to horizontal) MUST
hold a transfer buffer of depth `Bb` ([[PRM-BRG-001]]) between the eject queue of
the ring the flit leaves and the inject queue of the ring it joins. A flit moves
from eject queue to transfer buffer to inject queue when each next stage has a
free entry, and waits where it is otherwise. Before the flit enters the inject
queue, the bridge MUST compute its leaving stop on the new ring
([[RTE-XY-001]]).

An RBRG-L1 MUST NOT hold a reserve, detect deadlock or swap: it has no resolution
mode, and a die stays out of the cross-ring cycle by [[DLK-L1-001]]'s limit on
outstanding requests instead ([[D-0006]]).

A bridge's queues are node-interface queues, so a flit waiting in one is not on
a ring and [[XS-NOBUF-001]] is not involved. The paper also names "potential
asynchronous processing" as a duty of the bridge, which would mean rings in
different clock domains ([[Q-008]]); this tree puts every ring of a die in one
clock domain.

## RBRG-L2 {#RBR-L2-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=hpca22#4.1.3 origin-status=paraphrase refines=ARCH-DIE-001 -->

An RBRG-L2 MUST occupy one node interface on one ring of each of the two dies it
joins. For each direction across the boundary it MUST hold a Tx buffer of depth
`Bt` feeding the die-to-die link and receive from the link into the inject queue
of the far side ([[RBR-TX-001]], [[IO-D2D-001]]), computing the flit's routing on
the far die as RBRG-L1 does.

It MUST apply backpressure: a flit leaves the near eject queue for a Tx buffer
only when a Tx entry is free, and leaves a Tx buffer for the link only when the
link's flow control ([[IO-D2D-001]]) admits it. It MUST also detect and resolve
deadlock at its station ([[DLK-DET-001]], [[DLK-SWAP-001]]); the paper names that
as what makes RBRG-L2 "more complex than RBRG-L1".

## Tx buffers and the reserve {#RBR-TX-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=hpca22#4.4 origin-status=paraphrase refines=RBR-L2-001 -->

Of each direction's `Bt` Tx entries, `Br ≥ 1` MUST be reserved ([[PRM-BRG-001]]).
Outside deadlock resolution mode only the other `Bt − Br` entries are used, and
the bridge counts as having no free Tx entry when those are full. In deadlock
resolution mode the reserved entries become usable as [[DLK-SWAP-001]] states.
The paper names the reserved Tx buffers and their activation; their number is
this tree's ([[Q-006]]).
