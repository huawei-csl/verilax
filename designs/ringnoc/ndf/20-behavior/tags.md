# Behavior — starvation and livelock: the I-tag and the E-tag

Giving the ring absolute priority ([[XS-PRI-001]]) and letting a full eject queue
turn flits away ([[XS-EJ-001]]) each open a failure: a station downstream of busy
traffic may never find an empty slot, and a flit may circle for ever past a queue
that is always full when it arrives. The paper closes each with a reservation
tag. This file states the two contracts and the two mechanisms, and marks where
the paper's account stops ([[Q-002]], [[D-0004]], [[Q-010]]).

## No starvation, no livelock {#TAG-LIVE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=hpca22#4.1.2 origin-status=paraphrase refines=CHR-INTENT-001 depends-on=IO-NI-001 -->

Provided every agent takes each flit out of its eject queue within a bounded
number of cycles ([[IO-NI-001]]):

- the head flit of every inject queue MUST be injected within a bounded number of
  cycles of reaching the head, under every traffic pattern; and
- every flit MUST eject at its destination within a bounded number of cycles of
  being injected.

The bounds MUST be functions of the instance's parameters alone
([[PRM-TOPO-001]], [[PRM-QD-001]], [[PRM-THR-001]]) and of the agents' drain
bound, never of the traffic. Stating them in closed form is owed with the
mechanisms' missing rules ([[Q-002]], [[Q-010]]); a test checks a measured
maximum against them ([[VER-STARVE-001]]).

## At most one extra lap {#TAG-LAP-001}
<!-- ndf: kind=req level=should layer=L1 status=draft since=0.1 origin=hpca22#3.4.3 origin-status=verbatim refines=TAG-LIVE-001 -->

A flit SHOULD be deflected for no more than one lap ([[DEF-LAP-001]]): the paper
states that the ejection-tag mechanism makes sure "the flits can not deflect more
than one lap".

This is `should`, not `must`, because the mechanism as the paper describes it
does not guarantee it. A flit that returns to its destination after one lap
ejects only if an entry has freed for it in that lap, which depends on its
agent's drain rate; and several flits deflected at one queue need one
reservation each, which the paper's one E-tag per deflection does not say how to
store. This tree pays for neither: one lap is what a flit SHOULD take, and how
often it takes more is measured ([[D-0004]], [[VER-LAP-001]]).

## I-tag {#TAG-I-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=hpca22#4.1.2 origin-status=paraphrase refines=TAG-LIVE-001 -->

When a station's inject-queue head has failed to obtain a slot in a direction for
`Ti` consecutive cycles ([[PRM-THR-001]]), the station MUST attach an I-tag naming
itself to the next slot of that direction to pass it that carries no I-tag. From
then on:

- no other station MAY inject into that slot, even when it is empty;
- when the slot returns to the tagging station, the station injects its head
  flit into it if the slot is empty, and then removes the I-tag; if the slot is
  still full, the I-tag stays and the slot goes round again.

A station MUST hold at most one I-tag per direction at a time, and a slot at most
one I-tag. The paper gives the slot reservation and its removal on a successful
injection; the threshold, the one-tag limits and what happens to a tagged slot
that comes back full are this tree's ([[Q-002]]).

## E-tag {#TAG-E-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=hpca22#4.1.2 origin-status=paraphrase refines=TAG-LIVE-001 -->

When a flit is deflected at its destination ([[XS-EJ-001]]), the flit MUST be
marked E-tagged and its eject queue MUST record a reservation for it, unless the
queue already holds `Er` reservations for that direction ([[PRM-QD-001]]), in which
case the flit is deflected unmarked and retries as a new arrival on its next lap.

The first entry of the queue to free after a reservation is recorded MUST be held
for the reserved flit and taken by no other. When the E-tagged flit next arrives
it ejects into that entry, and both the reservation and the mark are cleared.
Reservations are served in the order they were recorded.

The paper gives the reservation of a freed entry and its clearing on ejection;
the reservation limit `Er`, the order, and the unmarked fallback are this tree's,
and they are where [[TAG-LAP-001]]'s bound is lost, by choice ([[D-0004]]). Whether
the unmarked fallback can keep a flit circling for ever is [[Q-010]].
