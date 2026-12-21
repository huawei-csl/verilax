# Constraints — technology, timing, area, power, physical design

The paper's implementation, stated as the targets a reproduction is measured
against. The paper's technology is not one this repository has, so every
absolute figure here is read through [[CON-TECH-001]] and [[D-0020]].

## Technology {#CON-TECH-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 origin=tc23#VI-A origin-status=verbatim refines=CHR-GOAL-001 depends-on=D-0020 -->

The paper's figures were obtained in:

```text ndf:normative
technology     GlobalFoundries 22FDX, fully depleted SOI
signoff corner SS, 0.72 V, 125 °C        timing target
typical corner TT, 0.80 V, 25 °C         reported frequency, power, energy
SPM banks      SRAM macros, 1 KiB each
tools          Synopsys Fusion Compiler 2022.03 (implementation),
               PrimeTime 2022.03 (power)
```

A reproduction here MUST state the technology it uses and MUST compare
absolute frequency, area and power with the paper's only through a declared
normalization; proportions and cycle counts compare directly. This tree's is
ASAP7 RVT at TT (0.70 V, 25 °C), SRAMs as FakeRAM2.0 macros, normalized per
kind of figure as [[D-0020]] states.

## Frequency {#CON-TIME-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 origin=tc23#VI-B origin-status=verbatim refines=CON-TECH-001 -->

```text ndf:normative
target     500 MHz at SS/0.72 V/125 °C
achieved   482 MHz at SS/0.72 V/125 °C
achieved   600 MHz at TT/0.80 V/25 °C  ≈ 60 gate delays per cycle
```

The target is §VI-A's, 482 MHz §VI-B's, and 600 MHz with its 60 gate delays
the abstract's and §I's.

The design MUST close at a clock period of about **60 gate delays** of its
technology at the typical corner — a gate delay read as the FO4 delay of the
minimum inverter ([[D-0020]] item 4) — the technology-independent form of the
paper's 600 MHz — with the 1/3/5-cycle latencies of [[ICN-LAT-001]]
unchanged. Meeting a shorter period by adding interconnect latency is not a
reproduction.

## The critical path is between groups {#CON-TIME-002}
<!-- ndf: kind=constraint level=should layer=L2 status=draft since=0.1 origin=tc23#VI-B origin-status=verbatim refines=CON-TIME-001 -->

In the paper the frequency-limiting path is the interconnect joining two
groups: 40 % wire delay, 60 % gate delay over 28 gates, half of them buffers.
A reproduction SHOULD find the same path class limiting, and SHOULD report its
wire/gate split.

## The deepest logic path is in the IPU {#CON-TIME-003}
<!-- ndf: kind=constraint level=should layer=L2 status=draft since=0.1 origin=tc23#VI-B origin-status=verbatim refines=CON-TIME-001 -->

The paper's deepest logic path is 35 gates, in the IPU, and is not the
limiting one. The IPU's pipelining ([[CORE-IPU-001]]) SHOULD keep it within
the period of [[CON-TIME-001]].

## Build constraints {#CON-BUILD-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-TIME-001 depends-on=D-0049 -->

[[CON-TIME-001]] states its target in gate delays, not as a period, so the
numbers the flow builds the hardened tile against are stated here, apart from
it ([[D-0049]]). They are the flow's targets, not a requirement on the block:
the block meets [[CON-TIME-001]] or it does not, whatever these rows say.
Every implementation MUST be built and timed against exactly these
constraints:

```text ndf:normative
clock period      3000 ps   on clk_i
input delay       300 ps    10 % of the period, on every input but the clock port
output delay      300 ps    10 % of the period, on every output
reference pin     the clock pin of the first edge-triggered register
false path        from rst_ni
```

The period is [[D-0006]]'s reading of the 60 gate delays in ASAP7 RVT
through this flow. The I/O share is a budget for the neighbouring tile's
part of each remote port's path, not a measurement of it, and the reference
pin times the ports against a clock pin of this tile, which stands in for
the neighbour's register on the same clock tree. `pnr/constraint.sdc` is the
SDC the flow runs, written by hand; `scripts/ndf2constraints.py --gate`
holds it to these rows.

## Area {#CON-AREA-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 origin=tc23#VI-B origin-status=verbatim refines=CON-TECH-001 -->

```text ndf:normative
cluster    12.8 mm², 3.58 mm × 3.58 mm
group      1.74 mm × 1.74 mm, 11 958 kGE ≈ 12 MGE
vs. 2020   1.6× smaller, same worst-case frequency (482 MHz)
```

12.8 mm² and 1.6× are §VI-B's; the dimensions Fig. 11's; 11 958 kGE Fig. 12's.
A reproduction MUST report cluster and group area, in mm² of its technology
and in gate equivalents ([[DEF-GE-001]]); the kGE figure is the one that
compares across technologies.

## Area breakdown {#CON-AREA-002}
<!-- ndf: kind=constraint level=should layer=L2 status=draft since=0.1 origin=tc23#fig12 origin-status=verbatim refines=CON-AREA-001 -->

The paper's group, in kGE, with each entry's share of its parent:

```text ndf:normative
group 11 958      tiles ×16 11 182 (94 %)  SPM interconnect 381 (3 %)
                  AXI 275 (2 %)            DMA 120 (1 %)
tile  699         cores ×4 216 (31 %)      SPM banks 265 (38 %)
                  SPM interconnect 64 (9 %) instruction cache 115 (17 %)
                  AXI 39 (5 %)
core  54          Snitch 26 (48 %)         IPU 25 (46 %)      rest 3 (6 %)
I$    115         L1 lookup 63 (55 %)      L0 ×4 45 (39 %)
                  L1 handler 5 (5 %)       refill 2 (1 %)
```

A reproduction SHOULD match these shares — the tile dominates, the banks
and the cores dominate the tile, the group-level interconnect, AXI and DMA
together stay under 10 % ([[VER-AREA-001]]).

## Power {#CON-POW-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 origin=tc23#fig17 origin-status=verbatim refines=CON-TECH-001 -->

The paper's power, at TT/0.80 V/25 °C and 600 MHz, executing *matmul*:

```text ndf:normative
cluster       ≈ 1.5 W over the kernels; 1.67 W on matmul (Table I)
by component  cores 56 %, SPM interconnect 30 %, SPM banks 7 %
group  412 mW tiles ×16 379 (92 %)   SPM interconnect 28 (6.7 %)
              DMA 4 (1 %)            AXI 1 (0.3 %)
tile   23.7   cores ×4 14.6 (61 %)   SPM interconnect 6 (26 %)
              SPM 2 (8 %)            cache 1 (4 %)     AXI 0.1 (1 %)
core   3.6    Snitch 2.2 (61 %)      IPU 0.9 (25 %)    rest 0.5 (14 %)
I$     1.0    L1 lookup 0.1 (7 %)    L0 ×4 0.9 (89 %)  L1 handler 0.1 (4 %)
```

A reproduction MUST report its power with this breakdown, and SHOULD show the
same ranking: most power in computation, the interconnect second despite its
size ([[VER-POW-001]]).

## Measurement method {#CON-METH-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 origin=tc23#VI-A origin-status=verbatim refines=CHR-GOAL-001 -->

Results MUST be measured the way the paper measured them, or the difference
declared:

- performance — cycle-accurate RTL simulation of the full cluster;
- power and energy — switching activity from a post-layout gate-level
  simulation at the reported frequency, annotated onto the routed netlist at
  the typical corner;
- the network study — traffic generators in place of the cores
  ([[VER-TG-001]]).

## Implementation flow {#CON-FLOW-001}
<!-- ndf: kind=constraint level=should layer=L2 status=draft since=0.1 origin=tc23#VI-B origin-status=paraphrase refines=CON-TIME-001 -->

The implementation SHOULD be bottom-up in two levels: each **group
implemented flat** — the tile hierarchy dissolved so interconnects route
through the tiles — then the four groups integrated into the cluster as hard
macros. The paper credits the flat group with better utilization and a smaller
footprint than its 2020 tile-by-tile flow.

## Floorplan {#CON-FLOOR-001}
<!-- ndf: kind=constraint level=should layer=L2 status=draft since=0.1 origin=tc23#VI-C origin-status=paraphrase refines=CON-FLOW-001 -->

Within a group the tiles' SRAM macros SHOULD be placed in a 4×4 grid with the
upper half flipped, opening a central area for the interconnects; each tile's
logic clustered around its macros and drawn toward the center; the remote
crossbars placed toward their pins, between tiles; the AXI tree and RO cache on
the left edge. The cluster places the four groups 2×2 with routing channels
between them (Fig. 11).

## Power-grid IR drop {#CON-IR-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 depends-on=D-0045 refines=CON-TECH-001 -->

The paper states no power-integrity budget. This tree's ([[D-0045]]):

```text ndf:normative
static IR drop    5 % of VDD   worst drop on any supply net, at the corner pnr analyses
dynamic IR drop  10 % of VDD   worst drop under switching activity
```

Every hardened block's power grid MUST keep its worst static IR drop, on VDD
and as a rise on VSS, below the static row, and its worst dynamic drop below
the dynamic row. Both are fractions of the corner's supply, so [[D-0020]]
normalizes neither. `design.yaml`'s `ir-limit:` names this clause, and the
`ir-em` stage reads the static row out of it; the dynamic row is not measured
yet.
