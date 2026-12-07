# Behavior — deadlock freedom

A single bufferless ring cannot deadlock; two rings joined by bridges can. This
file states the contract, the paper's argument for one ring, the cross-ring
deadlock of its Fig. 9, and the SWAP resolution the paper builds into RBRG-L2.
Whether the bridges inside one die need the same resolution is the largest open
question in the tree ([[Q-004]]).

## No deadlock {#DLK-FREE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=hpca22#3.4.3 origin-status=paraphrase refines=CHR-INTENT-001 depends-on=IO-NI-001 -->

Provided every agent drains its eject queue as [[IO-NI-001]] requires, the
network MUST have no reachable state from which some accepted flit is never
delivered. The bound on delivery time is [[TAG-LIVE-001]]'s; this clause is the
weaker property that rules out a cycle of waits which no bound could cover.

## One ring needs no resolution {#DLK-RING-001}
<!-- ndf: kind=info layer=L2 status=draft since=0.1 origin=hpca22#3.4.3 origin-status=paraphrase refines=DLK-FREE-001 -->

The paper states that deflection routing on a bufferless ring is deadlock-free,
and the argument is short. A flit on the ring never waits for anything
([[XS-NOBUF-001]]); it ejects as soon as its eject queue has an entry for it; and
an eject queue frees by its agent draining it, which waits on nothing in the
ring. No wait points back into the ring, so no cycle of waits forms. Starvation
of an injecting station is not deadlock, and the I-tag bounds it
([[TAG-I-001]]).

The argument fails once a ring's agent is a bridge, because a bridge drains its
eject queue only into another ring's inject queue, and that waits on the other
ring's slots.

## Detection {#DLK-DET-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=hpca22#4.4 origin-status=paraphrase refines=DLK-FREE-001 -->

The deadlock the paper draws (Fig. 9) is two rings joined through a bridge, each
ring full of flits that want to cross to the other: every slot occupied, every
eject queue at the bridge full, the bridge's Tx entries full, so no flit can
leave either ring and no flit can be injected onto either.

The station attached to an RBRG-L2 MUST enter deadlock resolution mode in a
direction when the head of the bridge's inject queue has failed to inject in
that direction for `Td` consecutive cycles ([[PRM-THR-001]]). The paper's
condition is that "the ring slots, the Eject Queue, and the available Tx buffers
in the RBRG-L2 are all occupied by cross-ring flits"; the station observes it
through its failing injection and nothing else, so a long injection failure
without deadlock also enters the mode, at no cost to correctness.

## SWAP {#DLK-SWAP-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=hpca22#4.4 origin-status=verbatim refines=DLK-FREE-001 depends-on=XS-SIM-001,RBR-TX-001 -->

In deadlock resolution mode the bridge's reserved Tx entries ([[RBR-TX-001]])
become usable, and the station and bridge MUST, in this order:

1. move the head flit of the bridge's eject queue into a reserved Tx entry,
   freeing one eject-queue entry;
2. in the cycle a flit bound for the bridge next arrives at the station, eject
   it into the freed entry and, in the same cycle and the same slot, inject the
   head of the bridge's inject queue ([[XS-SIM-001]]).

The injected flit and the ejected flit have traded places — the paper's "the
header flit of Inject Queue and the traversing flit is swapped" — and flits flow
again. Steps 1 and 2 MUST repeat while the mode lasts.

The paper adopts SWAP in place of an escape virtual channel because an escape
channel reserves slots in normal operation, which costs latency in the server
processor, while SWAP costs nothing outside the mode.

## Exit {#DLK-EXIT-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=hpca22#4.4 origin-status=paraphrase refines=DLK-SWAP-001 -->

The bridge and its station MUST leave deadlock resolution mode in a direction
when the number of occupied Tx entries in that direction falls below `Tx_exit`
([[PRM-THR-001]]), and the reserved entries MUST then take no new flit until the
mode is next entered. Flits already in a reserved entry drain to the link in
order with the others.

## Bridges inside one die {#DLK-L1-001}
<!-- ndf: kind=arch level=tbd layer=L2 status=draft since=0.1 refines=DLK-FREE-001 -->

⟨TBD⟩ What makes a die's multi-ring mesh deadlock-free. Its RBRG-L1s carry turns
in both directions — requests vertical to horizontal, responses horizontal to
vertical — so the cycle of Fig. 9 can form between one horizontal and one
vertical ring with no die boundary involved. The paper places detection and
SWAP only in RBRG-L2 and says nothing about RBRG-L1. Held by [[Q-004]].
