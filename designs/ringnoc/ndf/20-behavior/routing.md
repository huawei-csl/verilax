# Behavior — routing

Where a flit goes: to the agent its header names, along the shorter direction of
each ring, changing ring at most once between a requester and a responder.

## Delivery {#RTE-DEL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 -->

Every flit accepted at a node interface MUST be delivered exactly once, to the
eject queue of the node interface its header names as destination
([[IO-FLIT-001]]), with its payload bit for bit as it was accepted. The network
MUST NOT drop, duplicate, misdeliver or alter a flit, and MUST NOT originate one.

## Ring direction {#RTE-DIR-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=hpca22#4.1 origin-status=paraphrase refines=RTE-DEL-001 -->

On a full ring, a flit MUST be injected into the direction with the fewer hops
from its injecting station to the station where it leaves that ring — its
destination, or the bridge where it changes ring ([[RTE-XY-001]]). When the two
are equal, it MUST take the clockwise direction. On a half ring there is one
direction.

The paper calls this "a straightforward approach to achieve the shortest routing
path according to the source and destination address"; the tie rule is this
tree's. The choice is fixed per flit at injection and never revised: a deflected
flit stays in its direction and comes round again ([[XS-EJ-001]]).

## At most one ring change {#RTE-TURN-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=hpca22#4.3 origin-status=paraphrase refines=RTE-DEL-001 depends-on=ARCH-PLACE-001 -->

On one die arranged as [[ARCH-PLACE-001]] places its agents, a flit MUST change
ring:

- never, when its source and destination are on one ring;
- exactly once, when one end is a requester and the other a responder.

A flit between two responders on different horizontal rings needs two changes,
and whether the network carries such flits at all is [[Q-009]]. Between dies, a
flit additionally passes one RBRG-L2 per die boundary it crosses
([[ARCH-DIE-001]]).

## Route computation on the mesh {#RTE-XY-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=hpca22#4.3 origin-status=paraphrase refines=RTE-TURN-001 -->

A flit from a requester on vertical ring `v` to a responder on horizontal ring
`h` MUST travel on `v` to the RBRG-L1 at crossing `(h, v)`, change to `h` there,
and travel on `h` to its destination. A flit from a responder on `h` to a
requester on `v` MUST take the same crossing in the other direction: on `h` to
`(h, v)`, then on `v`.

The paper calls these X-Y and Y-X routing "according to their source and
destination information". The bridge MUST compute the flit's next-ring stop from
the destination in its header ([[RBR-L1-001]]); the injecting station computes
only the first ring's leaving stop. Both computations are a fixed function of
the header and the instance's topology, so a flit's whole route is determined
when it is accepted ([[FLT-STATE-001]]).
