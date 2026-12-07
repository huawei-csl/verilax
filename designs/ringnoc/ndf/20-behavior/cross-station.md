# Behavior — the cross station

What one station does each cycle: nothing that holds a ring flit, priority to the
ring, round-robin between its nodes, ejection when there is room and deflection
when there is not. Starvation and livelock — the price of that priority — are
[`tags.md`](tags.md).

## Bufferless ring path {#XS-NOBUF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=hpca22#3.4.2 origin-status=paraphrase refines=CHR-INTENT-001 -->

A flit on a ring MUST advance one register stage every cycle until it ejects
([[ARCH-HOP-001]]). No cross station and no fabric stage MAY stall, hold, drop or
duplicate a flit on the ring path, under any traffic and in any state, the
deadlock resolution mode included ([[DLK-SWAP-001]]).

This is the clause the network is named for. It is what removes virtual
channels, buffer allocation and credit exchange between stations: flow control
is entirely local, because the only decision a station makes about a passing
flit is whether to take it off ([[XS-EJ-001]]).

## Inject and eject queues {#XS-INJ-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=hpca22#4.1 origin-status=paraphrase refines=ARCH-XS-001 -->

Each node interface MUST have one inject queue and one eject queue, each of depth
`Qi` and `Qe` ([[PRM-QD-001]]). A flit in an inject queue MAY be injected into
either direction of a full ring; which one is [[RTE-DIR-001]]'s choice, made from
its source and destination, not from the station's load. An eject queue MUST
accept a flit from either direction.

## Priority on the ring {#XS-PRI-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=hpca22#4.1.1 origin-status=paraphrase refines=XS-NOBUF-001 -->

For each direction and each cycle, a station MUST inject only into a slot that,
after any ejection this cycle at this station ([[XS-SIM-001]]), is empty and is
not reserved by an I-tag for another station ([[TAG-I-001]]). A flit already on
the ring always keeps its slot.

When both node interfaces have a head flit that wants the same direction's slot,
the station MUST choose between them round-robin, the pointer advancing only on
a successful injection. The paper states round-robin; that the pointer moves on
success only is this tree's reading, the one under which neither node can be
passed over twice in a row.

## Ejection and deflection {#XS-EJ-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=hpca22#4.1.2 origin-status=paraphrase refines=XS-NOBUF-001 -->

A flit arriving at its destination station MUST eject into its node interface's
eject queue if that queue has an entry the flit may take: a free entry not
reserved for another flit, or the entry reserved for this one by an E-tag
([[TAG-E-001]]). Otherwise it MUST be deflected ([[DEF-DEFL-001]]): it keeps its
slot and passes downstream, its header unchanged except as [[TAG-E-001]] marks it.

A flit at a station that is not its destination MUST pass through. A station
never ejects a flit for any other reason.

When both directions of a full ring bring a flit for the same eject queue in one
cycle, the station MUST eject both if two entries are available to them, and
otherwise eject the one arriving clockwise and deflect the other. The tie rule is
this tree's; the paper does not state one.

## Simultaneous injection and ejection {#XS-SIM-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=hpca22#4.4 origin-status=paraphrase refines=ARCH-XS-001 -->

In one cycle, on one direction, a station MUST be able to eject the flit arriving
in a slot and inject a new flit into that same slot. The paper names this
capability as what the SWAP resolution rests on ([[DLK-SWAP-001]]); without it
the freed slot would leave the station empty and the deadlock would not break.
