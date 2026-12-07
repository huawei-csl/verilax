# Charter — ringnoc

Intent, boundary, source and goals. The design is the bufferless multi-ring
network of one published paper ([[CHR-SRC-001]]); this tree states what that
paper fixes, marks where it reads a figure, and records as a question what the
paper does not say.

## Network intent {#CHR-INTENT-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 origin=hpca22#3.4 origin-status=paraphrase -->

The design MUST be an on-chip network that carries independent, single-flit
transactions between agents ([[DEF-AGENT-001]]) over one or more rings of
**bufferless** cross stations ([[DEF-XS-001]]): a flit on a ring advances every
cycle and is never held in the ring path ([[XS-NOBUF-001]]). Where a flit cannot
leave the ring at its destination it goes round again rather than stopping
([[DEF-DEFL-001]]).

Rings compose. Two rings on one die are joined by a first-level ring bridge and
two rings on different dies by a second-level one ([[DEF-BRG-001]]), and the
composed network MUST deliver every transaction ([[RTE-DEL-001]]) with no
starvation, no livelock ([[TAG-LIVE-001]]) and no deadlock ([[DLK-FREE-001]]).

The paper's claim for the shape is that removing router buffers buys clock rate,
area and a simple local flow control, and that the costs it brings — deflection,
header overhead per flit, out-of-order arrival, livelock and cross-ring deadlock —
are bounded by three mechanisms: the I-tag and E-tag ([[TAG-I-001]],
[[TAG-E-001]]) and the SWAP resolution ([[DLK-SWAP-001]]). The tree specifies all
three.

## Network boundary {#CHR-SCOPE-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 origin=hpca22#4.1 origin-status=interpretation -->

The network is the rings, the cross stations on them, the node interfaces of
those stations and the ring bridges ([[ARCH-RING-001]], [[ARCH-XS-001]],
[[RBR-L1-001]], [[RBR-L2-001]]). Its surface is one node interface per attached
agent ([[IO-NI-001]]) and, for a multi-die network, one die-to-die link per
second-level bridge ([[IO-D2D-001]]).

It MUST NOT contain:

- the agents themselves — cores, caches, memory controllers, I/O devices;
- any coherence or transaction protocol state: the payload is opaque
  ([[IO-PROT-001]], [[FLT-STATE-001]]);
- the die-to-die physical layer, which the paper names only as an in-house
  parallel I/O block ([[D-0003]]);
- a buffer that holds a flit on the ring path ([[XS-NOBUF-001]]). Queues at the
  node interfaces and in the ring bridges are not on the ring path and are part
  of the network.

## The source, and what it does not decide {#CHR-SRC-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The design is derived from one paper — Wang, Feng, Xiang, Li, Xia, "Application
Defined On-chip Networks for Heterogeneous Chiplets: An Implementation
Perspective", HPCA 2022, doi:10.1109/HPCA53966.2022.00091 — cited throughout as
`hpca22` ([[D-0001]]). The paper is not copied into this repository; a clause
that takes a fact from it says where with `origin=hpca22#<target>` and how
closely with `origin-status=`.

The paper is an account of a co-design process and gives the mechanisms' rules
in prose, with no widths, depths, thresholds or cycle counts. Every such number
this tree needs is either a `kind=option` parameter whose default is this tree's
([[PRM-TOPO-001]] and its siblings) or an open question under `open/`, and a
clause MUST NOT present one as the paper's.

The paper's measurements — bandwidth, latency, benchmark scores — belong to a
product this repository cannot rebuild, and are recorded as reference, not as
contracts ([[CON-KPI-001]]).

## Goals {#CHR-GOAL-001}
<!-- ndf: kind=arch level=should layer=L0 status=draft since=0.1 origin=hpca22#2.2 origin-status=paraphrase -->

The design SHOULD achieve the paper's three indicators, in the order the paper's
two instances weigh them:

1. **Bandwidth.** Aggregate delivered flits per cycle that scale with the number
   of rings, with every agent of a class receiving a near-equal share
   ([[CON-KPI-001]], the paper's "equilibrium").
2. **Latency.** Few cycles from injection to ejection at zero load, and a
   latency that stays flat as background load rises until a late turning point.
3. **Area efficiency.** A cross station small enough that the network's area is
   its wires and its node-interface queues ([[XS-NOBUF-001]]), and a distance
   covered per clock cycle that is as long as the technology allows
   ([[CON-DPC-001]]).

## Non-goals {#CHR-NG-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

Out of scope for this tree, each for a stated reason:

- **The carried protocol.** The paper runs AMBA 5 CHI over the network and
  relies on two of its properties — independent transactions and out-of-order
  completion ([[FLT-STATE-001]], [[FLT-ORD-001]]). The network MUST NOT depend
  on any other property of it; how the protocol's channels map onto rings is
  [[Q-005]].
- **Packaging and the die-to-die PHY.** Abstracted to a link with a latency and
  backpressure ([[IO-D2D-001]], [[D-0003]]).
- **The paper's two products.** The server processor and the AI processor are
  instances of this network; the tree specifies the network and one reference
  instance ([[ARCH-REF-001]], [[D-0002]]), not either product.
