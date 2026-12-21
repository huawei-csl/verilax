# Constraints — the flow freedoms this design declares

The layout of this design is held to [[CON-CLK-001]] and nothing in the RTL may
change. What a search for a better layout MAY change is the physical flow's
configuration, and only the five knobs below, each within its stated range
([[D-0004]]). Their defaults are the values `../../pnr/config.mk` runs today
(the two synthesis knobs are OpenROAD-flow-scripts' own defaults, which that
file leaves unset). The clock period ([[CON-CLK-001]]) and the cell library's
threshold flavour are not freedoms: a variant that moves either is outside this
envelope.

## Core utilisation {#PRM-UTIL-001}
<!-- ndf: kind=option level=may layer=L2 status=draft since=0.1 refines=CON-CLK-001
     unit=percent default=40 explore=30..60 couples-with=PRM-DENS-001,PRM-ASPECT-001 -->

```text ndf:normative
CORE_UTILIZATION   : default=40   explore=30..60   unit=percent
```

The floorplan's core area is the synthesised cell area over this fraction. A
higher value shrinks the die and lengthens nothing by itself, but leaves the
placer less room; it couples with the placement density ([[PRM-DENS-001]]) and
the core's shape ([[PRM-ASPECT-001]]).

## Placement density add-on {#PRM-DENS-001}
<!-- ndf: kind=option level=may layer=L2 status=draft since=0.1 refines=CON-CLK-001
     unit=fraction default=0.20 explore=0.10..0.30 couples-with=PRM-UTIL-001 -->

```text ndf:normative
PLACE_DENSITY_LB_ADDON   : default=0.20   explore=0.10..0.30   unit=fraction
```

Global placement's target density is its computed lower bound plus this
add-on. A larger add-on packs cells closer, shortening wires at the cost of
routing congestion.

## Core aspect ratio {#PRM-ASPECT-001}
<!-- ndf: kind=option level=may layer=L2 status=draft since=0.1 refines=CON-CLK-001
     unit=height/width default=1 explore=0.5..2 couples-with=PRM-UTIL-001 -->

```text ndf:normative
CORE_ASPECT_RATIO   : default=1   explore=0.5..2   unit=height/width
```

The core's height over its width. The pins are placed by the flow, so the
shape is free; it moves wire length between the two routing directions.

## Synthesis mapping goal {#PRM-ABC-001}
<!-- ndf: kind=option level=may layer=L2 status=draft since=0.1 refines=CON-CLK-001
     unit=flag default=0 explore=0,1 -->

```text ndf:normative
ABC_AREA   : default=0   explore=0,1   unit=flag
```

`0` maps the netlist with ABC's speed script, `1` with its area script. The
mapped logic is equivalent either way; its area and depth are not.

## Hierarchical synthesis {#PRM-HIER-001}
<!-- ndf: kind=option level=may layer=L2 status=draft since=0.1 refines=CON-CLK-001
     unit=flag default=0 explore=0,1 -->

```text ndf:normative
SYNTH_HIERARCHICAL   : default=0   explore=0,1   unit=flag
```

`0` flattens the design before mapping, `1` keeps the modules the flow's size
threshold keeps. Flattening optimises across module boundaries; keeping them
bounds what synthesis may merge.
