# Constraints and Design-Space Parameters

The physical metric the paper optimises for, the timing this tree has not yet
set, the paper's measurements kept as reference, and the `kind=option`
parameters that define an instance. The paper gives no width, depth, threshold
or cycle count, so every `default=` below is this tree's; each says what it was
chosen for, and [[Q-006]] holds the set.

## Distance per cycle {#CON-DPC-001}
<!-- ndf: kind=constraint level=should layer=L1 status=draft since=0.1 origin=hpca22#3.3 origin-status=paraphrase refines=CHR-GOAL-001 -->

An implementation SHOULD be judged on the distance a flit covers per clock cycle
at its target frequency, not on hops per cycle alone. The paper's argument is
that a network spread over a large floorplan spends its area on repeaters and
cross stations, so the fewer stations a flit must pass per millimetre, and the
simpler each one, the cheaper the network — and that this, more than router
latency, is the metric for a network crossing dies.

## The paper's wire fabrics {#CON-WIRE-001}
<!-- ndf: kind=info layer=L1 status=draft since=0.1 origin=hpca22#table4 origin-status=verbatim refines=CON-DPC-001 -->

The paper compares two fabric implementations at its 3 GHz target, in relative
units except for the distances:

```text
fabric        metal    width  pitch  bus width  reach per cycle  stride  over it
high-density  Mx-My    x1     x1     x1          600 um           0 um    nothing
high-speed    My       x3     x3.5   x2.5       1800 um         200 um    SRAM
```

It chose the high-speed fabric: three times the reach per cycle, so a third of
the cross stations over a given distance, and gaps in the wiring where SRAM can
be placed. The numbers belong to the paper's unnamed technology and are not
contracts here.

## Clock target {#CON-TIME-001}
<!-- ndf: kind=constraint level=tbd layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 -->

⟨TBD⟩ The technology and clock period an implementation of this tree is built
against. The paper's target is 3 GHz on a technology it does not name. Held by
[[Q-007]], together with the register stages per hop that the period implies
([[PRM-HOP-001]]).

## Power-grid IR drop {#CON-IR-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 origin-status=interpretation refines=CON-TIME-001 -->

The routed layout's power grid MUST keep the worst-case voltage drop on every
supply net within these fractions of the nominal supply (VDD) of the corner it
is analysed at. The ground net's rise above 0 V is held to the same fraction of
VDD.

```text ndf:normative
static IR drop      5 %    of VDD, worst case per net, vectorless
dynamic IR drop    10 %    of VDD, worst case per net, from switching activity
```

The paper states no power-grid budget; these are the repository's usual
physical-design figures, set for every design on 2026-12-09 (the harness tree's
D-0038), and they are this tree's. The static row is checked on every routed
layout by the `ir-em` stage (`design.yaml`'s `ir-limit:` names this clause); the
dynamic row is stated and not yet measured.

## The paper's measurements {#CON-KPI-001}
<!-- ndf: kind=info layer=L1 status=draft since=0.1 origin=hpca22#5 origin-status=verbatim refines=CHR-GOAL-001 -->

What the paper measured on its two products, kept so a model of this network can
be read against the paper's shape of result, never as a number to reproduce:

```text
AI processor, one AI die + one I/O die, cycle-accurate simulator (Table 7)
  read:write   total   read   write   DMA        TB/s
  1:1          16.0    7.3    7.1     1.6
  2:1          13.9    8.2    4.1     1.6
  4:1          12.4    8.8    2.1     1.5
  3:2          15.4    8.4    5.5     1.5
  1:0          11.2    9.5    0       1.7
  0:1          10.0    0      8.4     1.6
  equilibrium: for most of the run, every probe gets more than 80 % of maximum (Fig. 14)

server processor, two compute dies + two I/O dies, emulated RTL (Table 5)
  access latency to data in state M / E / S     unit not stated by the paper
  intra-die     44 / 44 / 48
  inter-die     65 / 65 / 69
```

The paper's requirement for its AI processor was more than 15 TB/s; its server
latency figures are reported against other processors and are not separable
from the caches and memory behind the network.

## Topology {#PRM-TOPO-001}
<!-- ndf: kind=option level=should layer=L2 status=draft since=0.1 refines=ARCH-MESH-001 unit=rings default=2x4 explore=1x1,2x2,2x4,4x8 couples-with=PRM-QD-001 -->

```text ndf:normative
horizontal rings Rh        : default=2   explore=1,2,4      unit=rings
vertical rings Rv          : default=4   explore=1,2,4,8    unit=rings
stations per horizontal    : default=8   explore=4..32      unit=stations
stations per vertical      : default=6   explore=4..32      unit=stations
ring kind                  : default=full explore=half,full
node interfaces per station: default=1   explore=1,2
```

`Rh = Rv = 1` with a single ring and no bridge is the paper's server die, a full
ring (Fig. 8(A)), and a half ring with the same parameters is its I/O die. The
default is [[ARCH-REF-001]], small enough to simulate exhaustively at the node
interfaces and large enough to have bridges in both turn directions on every
ring. A station holds at most two node interfaces ([[ARCH-XS-001]]).

## Dies {#PRM-DIES-001}
<!-- ndf: kind=option level=should layer=L2 status=draft since=0.1 refines=ARCH-DIE-001 unit=dies default=1 explore=1,2 -->

```text ndf:normative
dies D                     : default=1   explore=1,2        unit=dies
RBRG-L2 per die pair       : default=2   explore=1,2,4      unit=bridges
```

At `D = 2` the two dies are two copies of the single-die instance, each
contributing its RBRG-L2 node interfaces on its horizontal rings, one per ring by
default. One die is the default because it needs no die link and no SWAP, and
exercises everything else ([[D-0002]]).

## Register stages per hop {#PRM-HOP-001}
<!-- ndf: kind=option level=should layer=L2 status=draft since=0.1 refines=ARCH-HOP-001 unit=stages default=1 explore=1,2,3 -->

```text ndf:normative
register stages per hop H  : default=1   explore=1,2,3      unit=stages
```

One stage per hop is the shortest ring and the lowest latency; more stages buy
reach per cycle at the cost of latency and of slots that must be tagged and
counted ([[CON-DPC-001]], [[Q-007]]).

## Payload width {#PRM-FLIT-001}
<!-- ndf: kind=option level=should layer=L2 status=draft since=0.1 refines=FLT-ONE-001 unit=bits default=512 explore=64,128,256,512,1024 -->

```text ndf:normative
payload width W            : default=512 explore=64,128,256,1024   unit=bits
```

512 bits is one 64-byte cache line, which is what the paper's argument for a
single flit per transaction assumes; whether its flits carry a whole line in one
cycle, and how wide its header is, it does not say ([[Q-001]]).

## Queue depths {#PRM-QD-001}
<!-- ndf: kind=option level=should layer=L2 status=draft since=0.1 refines=XS-INJ-001 unit=entries default=4 explore=1,2,4,8 couples-with=PRM-THR-001 -->

```text ndf:normative
inject queue depth Qi      : default=4   explore=1,2,4,8    unit=entries
eject queue depth Qe       : default=4   explore=1,2,4,8    unit=entries
E-tag reservations Er      : default=1   explore=1,2,4      unit=per eject queue and direction
```

`Er ≤ Qe` always. `Er = 1` is the cheapest reading of the paper's E-tag, and it is
the one under which a second deflected flit goes unmarked ([[TAG-E-001]],
[[D-0004]]).

## Bridge buffers and the die link {#PRM-BRG-001}
<!-- ndf: kind=option level=should layer=L2 status=draft since=0.1 refines=RBR-L1-001 unit=entries default=4 explore=1,2,4,8 couples-with=PRM-THR-001 -->

```text ndf:normative
RBRG-L1 transfer buffer Bb : default=4   explore=1,2,4,8    unit=entries per turn
RBRG-L2 Tx buffer Bt       : default=8   explore=4,8,16     unit=entries per direction
RBRG-L2 reserved Tx Br     : default=1   explore=1,2        unit=entries per direction
die link latency Ld        : default=4   explore=1,4,8      unit=cycles
```

`1 ≤ Br < Bt`. One reserved entry is the least that SWAP needs: it frees one
eject-queue entry at a time ([[DLK-SWAP-001]]).

## Thresholds {#PRM-THR-001}
<!-- ndf: kind=option level=should layer=L2 status=draft since=0.1 refines=TAG-I-001 unit=cycles default=1 explore=1,2,4,8 couples-with=PRM-QD-001,PRM-BRG-001 -->

```text ndf:normative
I-tag threshold Ti         : default=1   explore=1,2,4,8    unit=cycles
deadlock threshold Td      : default=64  explore=16,64,256  unit=cycles
resolution exit Tx_exit    : default=Bt-Br explore=1..Bt-Br unit=occupied Tx entries
```

`Ti = 1` reads the paper's "unable to obtain a ring slot for a certain cycle" as
one failed cycle. `Td` is more than a lap of the default instance's longest ring
under every hop setting explored, so that a station starved for less than a lap —
which the I-tag resolves on its own — does not enter resolution. `Tx_exit = Bt − Br`
leaves the mode as soon as the unreserved entries are not all full.

## Build constraints {#CON-BUILD-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-TIME-001 -->

Until [[Q-007]] is answered, every implementation of this tree MUST be synthesised, placed and routed against this period and these I/O delays, and MUST report its timing against them ([[D-0010]]):

```text ndf:normative
clock period      1000 ps   on clk   the period the flow builds against, not a requirement
input delay       200 ps    20 % of the period, on every non-clock input
output delay      200 ps    20 % of the period, on every output
```

1000 ps is the starting point [[D-0008]] chose until a layout says what the implementation closes at. It is a target for the flow and not a requirement on the block: [[CON-TIME-001]] keeps its ⟨TBD⟩, and a closure at this period answers nothing [[Q-007]] asks. `scripts/ndf2constraints.py` writes an SDC from these rows, and
its `--gate` holds `pnr/constraint.sdc` to them constraint for constraint.
