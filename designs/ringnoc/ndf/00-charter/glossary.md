# Glossary — ringnoc

Definitions of the terms of art the rest of the tree uses. The spellings are
canonical; where the paper uses another word for the same thing, the paper's
word is given once here and not used again.

## Flit {#DEF-FLIT-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=hpca22#3.4.3 origin-status=paraphrase -->

A **flit** is the unit the network moves: one header and one payload, travelling
together in one slot ([[DEF-SLOT-001]]). In this network a flit is also a whole
transaction ([[FLT-ONE-001]]): there are no multi-flit packets, so "flit",
"packet" and "transaction" name one object at three layers, and this tree says
flit.

## Slot {#DEF-SLOT-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=hpca22#4.1.2 origin-status=paraphrase -->

A **slot** is one flit-wide position on a ring, advancing one hop per cycle
([[ARCH-HOP-001]]). A slot is empty or holds one flit, and independently it may
carry an I-tag naming the station it is reserved for ([[TAG-I-001]]). A ring of
`S` hop stages has exactly `S` slots per direction, always.

## Ring {#DEF-RING-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=hpca22#4.1.3 origin-status=paraphrase -->

A **ring** is a closed loop of cross stations joined by connection fabric. A
**half ring** has one loop, in one direction (the paper's Fig. 7(B), clockwise).
A **full ring** has two loops over the same stations, in opposite directions
(Fig. 7(C)). "Direction" below always means one of a full ring's two loops.

## Cross station {#DEF-XS-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=hpca22#4.1 origin-status=paraphrase -->

A **cross station** (the paper also says *ring stop*) is the point where a ring
meets its attached nodes: it passes ring traffic through, takes flits off the
ring for its nodes and puts their flits on ([[ARCH-XS-001]]). It is a router with
no buffer on the ring path ([[XS-NOBUF-001]]).

## Node interface {#DEF-NI-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=hpca22#4.1 origin-status=paraphrase -->

A **node interface** is one attachment point of a cross station: an inject queue
toward the ring and an eject queue from it ([[XS-INJ-001]], [[IO-NI-001]]). A
cross station has one or two.

## Agent {#DEF-AGENT-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 -->

An **agent** is whatever sits on a node interface and is not part of the network:
a core cluster, a cache slice, a memory controller, an I/O device — or, seen from
one ring, a ring bridge ([[DEF-BRG-001]]), which occupies a node interface of each
ring it joins. Agents are identified by a stop and a node-interface index
([[IO-FLIT-001]]).

## Ring bridge {#DEF-BRG-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=hpca22#4.1.3 origin-status=paraphrase -->

A **ring bridge** joins two rings by occupying a node interface on each and
moving flits between them through its own buffers. **RBRG-L1** joins two rings of
one die; **RBRG-L2** joins rings on two dies and adds die-link flow control and
deadlock resolution ([[RBR-L1-001]], [[RBR-L2-001]]). A flit's **ring change** is
its passage through one bridge.

## Deflection {#DEF-DEFL-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=hpca22#4.1.2 origin-status=paraphrase -->

A flit is **deflected** when it reaches its destination stop and does not eject
there, because the eject queue it needs has no free entry it may take
([[XS-EJ-001]]). It stays in its slot and continues round the ring.

## Lap {#DEF-LAP-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 -->

A **lap** is one full circuit of one direction of a ring: `S` hops for a ring of
`S` hop stages ([[DEF-SLOT-001]]). A flit's **extra laps** are the laps it travels
beyond its shortest path, all of them caused by deflection.

## SWAP and deadlock resolution mode {#DEF-SWAP-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=hpca22#4.4 origin-status=paraphrase -->

**SWAP** is the paper's name for its cross-ring deadlock resolution: at an
RBRG-L2's station, a flit arriving for the bridge is ejected and the bridge's
waiting flit injected into the same slot in the same cycle, the two trading
places ([[DLK-SWAP-001]]). **Deadlock resolution mode** (the paper's DRM) is the
state of one bridge and its station, per direction, in which the bridge's
reserved Tx entries are usable and SWAP runs; it is entered on detection
([[DLK-DET-001]]) and left by [[DLK-EXIT-001]]. The word is written in capitals
as the paper writes it.
