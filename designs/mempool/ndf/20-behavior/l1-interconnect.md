# Behavior — the L1 data interconnect

How 256 requesters reach 1024 banks. The paper evaluated three topologies
([[DEF-TOPH-001]]) and implements TopH ([[D-0003]]). This file states TopH's
contract, then its mechanism to the depth the paper gives, and marks where the
mechanism is this tree's reading of a figure.

## The latency contract {#ICN-LAT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#III-A origin-status=verbatim refines=CHR-000 -->

In the absence of contention, the round-trip latency ([[DEF-LAT-001]]) of a
core's L1 load MUST be:

```text ndf:normative
target bank in                      zero-load round-trip latency
the core's own tile                 1 cycle
another tile of the core's group    3 cycles
a tile of another group             5 cycles
```

No access MAY take more than five cycles without contention — the paper's
headline "accessible within at most five cycles". Which clock edge each end is
counted from, and where the pipeline registers that produce 3 and 5 sit, is
not stated. This tree counts `L` cycles from the clock edge that launches the
request from the core to the edge that writes its data into the register
file, so a local access's one cycle is the bank's own read ([[D-0014]],
closing [[Q-005]]).

## Shared view and full reachability {#ICN-REACH-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#III origin-status=paraphrase refines=CHR-000 -->

Every core MUST be able to read, write and perform an atomic operation on every
one of the 1024 banks, through the same address for the same word from every
core ([[ADDR-VIEW-001]]). There are no private or aliased L1 regions.

## No response ordering {#ICN-ORD-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#II-A origin-status=paraphrase refines=ICN-REACH-001 -->

The interconnect is non-uniform (NUMA) and MUST NOT be required to return
responses in request order: two loads from one core to banks at different
distances MAY complete in either order. The core absorbs this
([[CORE-OOO-001]]). Two requests from one core to the **same bank** MUST take
effect at the bank in issue order, which is what makes a core observe its own
stores in program order ([[SYNC-MM-001]]).

That second sentence is this tree's; the paper states only that cores observe
their own stores in order. Same-bank requests take one path, so a design with
no reordering inside a path satisfies it.

## No error responses {#ICN-ERR-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#II-A origin-status=verbatim refines=ICN-REACH-001 -->

The L1 interconnect MUST NOT return an error response for any request. An
address inside the SPM range always names a word ([[ADDR-VIEW-001]]); what a
core's access outside that range does is the AXI path's business
([[AXI-TILE-001]]).

## TopH {#ICN-TOP-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=tc23#III-A origin-status=paraphrase refines=ICN-LAT-001 -->

The interconnect MUST be built as TopH, three levels of fully connected
crossbar and no multi-stage network:

```text ndf:normative
level    crossbar                     requesters -> targets             zero-load
tile     1 per tile, fully connected  local cores, 4 incoming remote     1 cycle
                                      ports, DMA backend -> 16 banks
group    1 local (L) per group        16 tiles' L out-ports ->           3 cycles
         16×16, fully connected       16 tiles' L in-ports
cluster  3 remote per group (N,NE,E)  16 tiles' dir out-ports of group g 5 cycles
         16×16, fully connected       -> 16 tiles' dir in-ports of the
                                      group in that direction from g
```

Per group that is four 16×16 crossbars; per cluster sixteen, twelve of them
between groups. The tile row's requester list is [[ICN-TILE-001]]'s reading of
Fig. 1, not the paper's text. Each group-level crossbar connects tile `i`'s out-port to every
tile's in-port of the target group.

## The tile crossbar {#ICN-TILE-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=tc23#fig1 origin-status=interpretation refines=ICN-TOP-001 -->

The tile crossbar MUST connect, fully, these requesters to the tile's 16 banks:
the tile's `N` = 4 cores, its 4 incoming remote ports (L, N, NE, E), and one
port from the DMA backend that owns the tile ([[DMA-BE-001]]) — 9 × 16.

A core request whose bank is in the same tile MUST reach the bank through this
crossbar and complete in one cycle ([[ICN-LAT-001]]). Each bank MUST accept at
most one request per cycle; conflicting requesters are arbitrated
([[ICN-ARB-001]]).

The paper states the tile crossbar's dimensions only for Top1 ("5×16": four
cores and one incoming port). The 9 × 16 above extends that count to TopH's
four incoming ports and the DMA port drawn in Fig. 1; it is this tree's reading
([[D-0014]]). Responses return through a 21 × 9 crossbar: sixteen banks, four
incoming response ports and the AXI path, to four cores, four outgoing
response ports and the DMA.

## The tile's remote interconnect {#ICN-REM-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=tc23#fig1 origin-status=interpretation refines=ICN-TOP-001 depends-on=ICN-DIR-001 -->

A core request whose bank is in another tile MUST leave the tile through the
**remote interconnect**, which routes it by target group to one of the tile's
four outgoing remote ports:

```text ndf:normative
target group = requester's group          -> L  port -> the group's local crossbar
target group = north(requester's group)   -> N  port -> the group's N crossbar
target group = northeast(...)             -> NE port -> the group's NE crossbar
target group = east(...)                  -> E  port -> the group's E crossbar
```

The response MUST return along the reverse of the request's path. A request
arriving at a tile's incoming port of direction `d` enters that tile's crossbar
through the incoming port `d` ([[ICN-TILE-001]]).

The four cores share the four outgoing ports: under TopH the ports are per
direction, where under Top4 they were one per core. This is how Fig. 1 draws
the tile; the text says only "four outgoing and incoming remote request ports
per tile".

## Directions between groups {#ICN-DIR-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=tc23#fig1 origin-status=interpretation refines=ICN-TOP-001 -->

With groups numbered 0 and 1 in the lower row and 2 and 3 in the upper row, the
direction of a group relative to group `g` MUST be:

```text ndf:normative
north(g)     = g xor 2
east(g)      = g xor 1
northeast(g) = g xor 3
```

so that every group has all three, and each ordered pair of distinct groups is
served by exactly one directed crossbar. Fig. 1 labels group 0's neighbors this
way and shows the names repeat for every group; the wrap-around for groups 1, 2
and 3 is this tree's reading.

## Pipelining of remote ports {#ICN-PIPE-001}
<!-- ndf: kind=req level=may layer=L2 status=draft since=0.1 origin=tc23#II origin-status=verbatim refines=ICN-TOP-001 -->

Incoming and outgoing remote request ports MAY be pipelined to shorten the
critical path at the cost of latency. Any pipelining an implementation adds
MUST still meet [[ICN-LAT-001]]; the paper's 3 and 5 cycles already include
whatever registers its implementation used, and where they sit is not stated.
This tree places one on the request path out of the tile and one on the
response path into it, and two more at the group boundary — the requesting
group's outgoing requests, the target group's outgoing responses — each a
two-entry skid buffer, with a two-entry hold queue behind every bank, so no
ready signal crosses a tile or group boundary combinationally ([[D-0014]]).

## Arbitration {#ICN-ARB-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin-status=interpretation refines=ICN-TOP-001 -->

Every crossbar output — each bank at the tile crossbar, each in-port at a group
crossbar — arbitrates among requesters wanting it in the same cycle. The paper
does not state the policy. It MUST be starvation-free, because a starved core
would never pass a barrier ([[SYNC-BAR-001]]). In this tree every crossbar
output MUST arbitrate round-robin, and each bank in two classes: the external
ports (remote and DMA) win by default, round-robin among themselves, and a
core that loses gives the cores the bank's next cycle outright, round-robin
among them ([[D-0014]], closing [[Q-005]]). That keeps an external port's
ready independent of this tile's cores.

## Throughput under load {#ICN-THR-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#III-C-1 origin-status=paraphrase refines=CHR-GOAL-001 -->

Under uniformly random traffic ([[VER-TG-001]]), the interconnect MUST sustain
an accepted throughput of about **0.4 req/core/cycle** before saturating, and
MUST keep the average round-trip latency at or below **6 cycles** up to an
injected load of **0.35 req/core/cycle**. [[VER-NET-001]] states the
comparison in full.

## Top1 and Top4, for the topology study {#ICN-ALT-001}
<!-- ndf: kind=info layer=L2 status=draft since=0.1 origin=tc23#III-A origin-status=paraphrase refines=PRM-TOPO-001 -->

The two rejected topologies, as the paper describes them, so that
[[VER-NET-001]] can model them. Neither is part of the design.

```text ndf:normative
Top1   1 outgoing + 1 incoming remote port per tile; the 64 tiles joined by one
       64×64 radix-4 butterfly of log4(64) = 3 layers with one pipeline stage
       midway; remote latency 5 cycles; tile crossbar 5×16 (4 cores + 1 port)
Top4   4 remote request ports per tile, one per core; four independent 64×64
       radix-4 butterflies; core-to-memory latency 5 cycles; not routable
```

Fig. 4's zero-load average latencies read ≈ 4–5 cycles for all three.
This tree models Top1 and Top4 as configurations of the tile it builds, with
the cores' remote requests keyed to one port or to one port per core, joined
by butterflies of 4×4 round-robin switches with the midway register after the
first layer, and responses returned through a mirror network ([[D-0032]]).
