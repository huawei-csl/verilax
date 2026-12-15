# Behavior — deadlock freedom

A single bufferless ring cannot deadlock; two rings joined by bridges can. This
file states the contract, the paper's argument for one ring, the cross-ring
deadlock of its Fig. 9, and the SWAP resolution the paper builds into RBRG-L2.
The bridges inside one die do not resolve it: a die is kept out of the cycle by a
limit on outstanding requests ([[DLK-L1-001]], [[D-0006]]).

## No deadlock {#DLK-FREE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=hpca22#3.4.3 origin-status=paraphrase refines=CHR-INTENT-001 depends-on=IO-NI-001,IO-OUT-001 -->

Provided every agent drains its eject queue as [[IO-NI-001]] requires, and every
requester keeps within [[IO-OUT-001]]'s limit on outstanding requests, the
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
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin-status=interpretation refines=DLK-FREE-001 depends-on=IO-OUT-001,IO-NI-001,ARCH-PLACE-001 -->

A die's RBRG-L1s carry turns in both directions — requests vertical to
horizontal, responses horizontal to vertical — so the cycle of Fig. 9 can form
between one horizontal and one vertical ring with no die boundary involved, and
it does: under unlimited traffic the reference instance deadlocks at one RBRG-L1
([[VER-DLK-001]]). The paper places detection and SWAP only in RBRG-L2, and this
tree adds none at RBRG-L1 ([[D-0006]]). A die MUST instead be kept out of the
cycle by [[IO-OUT-001]]'s limit on outstanding requests, with every agent
draining as [[IO-NI-001]] requires.

**Why the limit suffices.** A flit on a ring never waits ([[XS-NOBUF-001]]), so
a cycle of waits on a die is a set of ring directions in which every slot holds a
flit bound for a bridge whose eject queue is full, whose turn's transfer buffer
and inject queue on the other ring are full, and whose inject-queue head wants a
direction in the set ([[DLK-DET-001]]'s condition, at a bridge with no reserve).
Such a set holds `a ≥ 1` vertical and `b ≥ 1` horizontal directions, and fills
every slot of each and the three queues (`S = Qi + Qe + Bb`) of at least `a + b`
bridge turns: at least `(Nv·H + S)·a + (Nh·H + S)·b` flits. Under
[[ARCH-PLACE-001]] every flit that turns is a request from, or an answer to, a
requester on one of the at most `min(a, Rv)` vertical rings involved, and each
such requester accounts for at most `Kout` of them; flits between two responders
of one horizontal ring never turn and are never in the set. The cycle needs more
flits than exist when `Rq·Kout·min(a, Rv) < (Nv·H + S)·a + (Nh·H + S)·b` for
every `a` and `b`, and the tightest case, `a = Rv` and `b = 1`, is
[[IO-OUT-001]]'s inequality.

This is a counting argument over the deadlock shape a die can form under the
rules above, not a proof that no other shape exists; [[VER-FORMAL-001]]'s
two-ring proof under the limit would make it one. The argument covers one die.
Between dies, [[DLK-DET-001]] and [[DLK-SWAP-001]] still hold at RBRG-L2.
