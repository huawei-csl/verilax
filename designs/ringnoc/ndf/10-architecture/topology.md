# Architecture — topology

What the network is made of and how its parts compose: rings of cross stations,
the multi-ring mesh of one die, dies joined by bridges, and the reference
instance this tree specifies first.

## Ring {#ARCH-RING-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 origin=hpca22#4.1.3 origin-status=paraphrase refines=CHR-INTENT-001 -->

Every ring MUST be a half ring or a full ring ([[DEF-RING-001]]) of `N ≥ 2` cross
stations, the stations numbered `0 … N-1` in the clockwise direction. Each
direction is an unbroken cycle of slots: a slot leaving station `N-1` clockwise
arrives at station `0`, and the same counter-clockwise from `0` to `N-1`.

The paper uses a full ring where latency matters (the server die) and a half
ring where it does not (the I/O die) — a full ring gives more node capacity on
the same die edge and shorter paths, at twice the fabric ([[PRM-TOPO-001]]).

## Hops and slots {#ARCH-HOP-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=hpca22#fig6 origin-status=interpretation refines=ARCH-RING-001 -->

Between two adjacent stations a direction MUST have `H ≥ 1` register stages, so a
direction of an `N`-station ring has `S = N·H` slots and a flit moves one stage
per cycle ([[PRM-HOP-001]]). The station's own pass-through is combinational:
the register is in the fabric, at the paper's "bufferable" points (Fig. 6),
whose count per hop the paper does not give ([[Q-007]]).

`H` is the term through which the distance a flit covers in one cycle
([[CON-DPC-001]]) enters the design: a longer hop at the same `H` is a longer wire
per cycle.

## Cross station {#ARCH-XS-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 origin=hpca22#4.1 origin-status=paraphrase refines=CHR-INTENT-001 -->

Each cross station MUST sit on one ring and serve one or two node interfaces
([[DEF-NI-001]]), on both directions of a full ring. It MUST, every cycle and for
each direction: pass through the slot arriving from upstream, or eject its flit
to a node interface, or inject a flit into it — as [[XS-PRI-001]] and
[[XS-EJ-001]] decide — and hand the slot downstream.

## Multi-ring mesh {#ARCH-MESH-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 origin=hpca22#4.3 origin-status=paraphrase refines=CHR-INTENT-001 -->

A die with more than one ring MUST arrange them as `Rh` horizontal and `Rv`
vertical rings with one RBRG-L1 at every crossing of a horizontal and a vertical
ring (the paper's Fig. 7(D) and 8(B)) — `Rh·Rv` bridges in all — and no other
connection between rings of the die ([[RBR-L1-001]]).

Agents attach at any stop, not only at crossings. This is the property the paper
argues for against a router mesh: each ring carries as many stops as its length
allows, so the agent count is not bounded by the number of crossings.

## Agent placement {#ARCH-PLACE-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=hpca22#4.3 origin-status=paraphrase refines=ARCH-MESH-001 -->

In a multi-ring mesh the agents MUST be split into two classes, requesters and
responders, with every requester on a vertical ring and every responder on a
horizontal ring — the paper's AI cores on the vertical rings and its L2, LLC and
memory controllers on the horizontal ones. Every vertical ring crosses every
horizontal ring, so any requester reaches any responder, and any responder any
requester, through exactly one ring change ([[RTE-TURN-001]]).

The paper's justification is its traffic: a requester never addresses another
requester, and an L2 never addresses another L2. Its responders do address one
another — the LLC forwards to an L2, and an L2 fills from memory through the LLC
(Fig. 8(B), paths 2 and 4). Between two responders on one horizontal ring that is
no ring change; between two on different horizontal rings it would be two,
through a vertical ring, which the paper's "no more than one ring change" does
not cover. So an instance MUST place every two responders that address one
another on one horizontal ring, and responders on different horizontal rings
MUST NOT address one another ([[D-0005]]).

## Dies {#ARCH-DIE-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 origin=hpca22#4.1.3 origin-status=paraphrase refines=CHR-INTENT-001 -->

A network of `D > 1` dies MUST join them only through RBRG-L2 bridges, each of
which occupies a node interface on one ring of each of the two dies it joins and
carries traffic between them over one die-to-die link ([[RBR-L2-001]],
[[IO-D2D-001]]). The dies need not be alike: the paper's examples pair a compute
die with an I/O die of a different ring type (Fig. 2, Fig. 8(A)).

## The reference instance {#ARCH-REF-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin-status=interpretation refines=ARCH-MESH-001 -->

Where a clause, a test or a model needs one concrete network, it MUST be this one
([[D-0002]]), every number being a [[PRM-TOPO-001]]-family default:

```text ndf:normative
dies                       1                      (PRM-DIES-001)
rings                      Rh = 2 horizontal, Rv = 4 vertical, all full rings
stations per ring          horizontal 8, vertical 6        (PRM-TOPO-001)
bridges                    8 RBRG-L1, one per crossing; no RBRG-L2
agents                     16 requesters on the vertical rings (4 per ring),
                           8 responders on the horizontal rings (4 per ring),
                           each addressing only those of its own ring
register stages per hop    H = 1                           (PRM-HOP-001)
```

A crossing takes one station of each ring it joins, so a horizontal ring of 8
stations spends 4 on bridges and keeps 4 for responders, and a vertical ring of
6 spends 2 and keeps 4 for requesters. The two-die network that exercises
RBRG-L2 and SWAP is this instance twice, joined by `PRM-DIES-001`'s bridges
([[VER-DLK-001]]).
