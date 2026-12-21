# Verification / Acceptance Criteria

A conformance checklist over the contracts. Each criterion says what a test
checks and against what; [`../../tests/README.md`](../../tests/README.md) says
which test of the reference instance's implementation ([[D-0007]]) discharges
it, and which are not yet run. The oracle comes first, because a network's tests are only as good as the
scoreboard that decides what "delivered correctly" means when order is not part
of it ([[FLT-ORD-001]]).

## The oracle {#VER-MODEL-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=RTE-DEL-001,FLT-ORD-001 model=designs/ringnoc/model/ringnoc_model.py -->

Every test MUST judge delivery with a scoreboard that, for each destination node
interface, holds the multiset of flits accepted for it and not yet delivered. A
delivered flit MUST be found in its destination's multiset, bit for bit in every
node-interface field ([[IO-FLIT-001]]), and removed; finding it nowhere, or at
another destination, fails the test. At the end of a test every multiset MUST be
empty.

The scoreboard MUST NOT compare order. A test that expects flits in acceptance
order would fail a correct network ([[FLT-ORD-001]]), and one that
re-sequences them by a tag the network does not carry checks a network this tree
does not specify.

## Delivery {#VER-DELIV-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=RTE-DEL-001,FLT-ONE-001,IO-NI-001,IO-PROT-001 -->

On [[ARCH-REF-001]], with agents that obey [[IO-NI-001]], a test MUST drive under
[[VER-MODEL-001]]'s scoreboard:

- every source to every destination it may address ([[ARCH-PLACE-001]]), one
  flit at a time, from an idle network;
- uniform random traffic at offered loads from 10 % to saturation, at least
  10⁶ flits per load;
- the hot spot — every requester to one responder, and one responder to every
  requester;
- payloads of all-zeros, all-ones, alternating bits and random bits, so a payload
  bit the network touches is seen.

Every flit MUST be delivered and the scoreboard MUST end empty.

## No stall on the ring {#VER-NOSTALL-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=XS-NOBUF-001 -->

Throughout every test of [[VER-DELIV-001]] and [[VER-DLK-001]], an assertion MUST
check at every register stage of every ring that the flit present in a cycle is
present one stage downstream in the next cycle or has been ejected at the station
in between, and that no flit appears on a ring other than by injection.

## Priority and round-robin {#VER-PRI-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=XS-NOBUF-001 -->

A directed test MUST show at one station, against [[XS-PRI-001]] and
[[XS-EJ-001]]: an injection never displaces a ring
flit; an injection never takes a slot I-tagged for another station; two node
interfaces wanting the same direction alternate on successful injections; a flit
for a full eject queue is deflected and arrives again one lap later; and two
flits for one eject queue in one cycle with one free entry eject clockwise first.

## Bounded injection and ejection {#VER-STARVE-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=TAG-LIVE-001 -->

Under adversarial traffic — every station upstream of a victim station injecting
at full rate in the victim's direction, and every destination's agent draining at
its slowest permitted rate (`Tdrain`) — a test MUST record the longest wait of an
inject-queue head and the longest time from injection to ejection, and both MUST
stay finite and below the bounds [[TAG-LIVE-001]] states, with the
I-tag ([[TAG-I-001]]) the only mechanism that can hold the first. Until [[Q-002]] and
[[Q-010]] close, those bounds are not written, and this criterion can show only
that the measured maxima stop growing as the run lengthens.

## Laps {#VER-LAP-001}
<!-- ndf: kind=verif level=should layer=L3 status=draft since=0.1 gate=simulation verifies=TAG-LAP-001 -->

Every test SHOULD record, against [[TAG-E-001]], each flit's extra laps ([[DEF-LAP-001]]) and report the
histogram. With agents that drain within one lap and `Er` at least the number of
flits that can be deflected at one queue, no flit SHOULD take more than one; with
the defaults ([[PRM-QD-001]]), the histogram is how often [[D-0004]]'s cost is paid.

## Routes {#VER-ROUTE-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=RTE-TURN-001,RTE-DEL-001 -->

For every source and destination pair of [[ARCH-REF-001]] that [[ARCH-PLACE-001]]
lets address one another, a test MUST check the
number of ring changes against [[RTE-TURN-001]], the crossing used against
[[RTE-XY-001]], and the direction taken on each full ring against
[[RTE-DIR-001]], ties included.

## Deadlock {#VER-DLK-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=DLK-FREE-001 -->

On the two-die instance ([[PRM-DIES-001]] at `D = 2`), a test MUST build the
state of the paper's Fig. 9 — every agent of each die sending only to the other
die until every slot of the bridged rings, every bridge eject queue and every
unreserved Tx entry is full — and MUST then show that the station enters
resolution mode, that flits are delivered while it lasts, that it leaves the mode
by [[DLK-EXIT-001]]'s rule, and that the scoreboard ends empty.

The same traffic on one die between horizontal and vertical rings, with no limit
on outstanding requests, MUST deadlock at an RBRG-L1 on the reference instance,
and the test MUST report the cycle it proves: it is the state [[DLK-L1-001]]
exists to keep a die out of ([[Q-004]], [[D-0006]]).

## Outstanding-request limit {#VER-OUT-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=IO-OUT-001,DLK-FREE-001 -->

On the reference instance, closed-loop request/response traffic — every requester
keeping exactly `Kout` requests outstanding ([[IO-OUT-001]]), every responder
answering each request, every agent draining within `Tdrain` ([[IO-NI-001]]) —
MUST run a random campaign of at least 8 runs of 10⁷ cycles, at `Tdrain = 0` and
at `Tdrain = 16`, with no deadlock, under [[VER-MODEL-001]]'s scoreboard. The
same campaign at 12 outstanding and `Tdrain = 0` is the control: it SHOULD
deadlock, as every such run of the model in [[D-0006]] did, which shows the
campaign can find the cycle it is looking for. A campaign is evidence,
not a proof; the proof is [[VER-FORMAL-001]]'s.

## Formal proof on a small instance {#VER-FORMAL-001}
<!-- ndf: kind=verif level=should layer=L3 status=draft since=0.1 gate=none verifies=XS-NOBUF-001,TAG-LIVE-001,DLK-FREE-001 -->

The no-stall property, the injection bound and deadlock freedom SHOULD be proven
by model checking on an instance small enough to close — one full ring of four
stations; two rings of four joined by one bridge — with the agents' drain bound
and [[IO-OUT-001]]'s limit, at that instance's `Kout`, as assumptions. The network has
little state and no arithmetic, which is what makes it a good target for a proof
where a datapath is not.
