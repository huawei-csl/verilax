# Constraints

Technology, clock, rate and size ([[D-0008]], [[D-0009]]).

## Reference technology {#CON-TECH-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-TIME-001 -->

Every timing, area and power figure this tree states MUST be measured in the
ASAP7 7 nm predictive process, at the typical corner (TT, 0.7 V, 25 °C), with
the RVT cell threshold flavour.

## Clock period {#CON-TIME-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 depends-on=CON-TECH-001 -->

The decoder MUST meet timing at this period, setup at the corner
[[CON-TECH-001]] names:

```text ndf:normative
clock period      1000 ps         = 1 GHz
input delay        200 ps         20 % of the period, on every non-clock input
output delay       200 ps         20 % of the period, on every output
```

The longest paths the structure has are a pass-unit stage — an adder and a
constant multiplier, or three adders — and the dequantiser's one multiplier
with its range check ([[ARCH-XF-001]], [[ARCH-FE-001]]).

## Decoding rate {#CON-RATE-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 depends-on=IO-IN-001,IO-OUT-001,ARCH-FE-001 -->

With `in_valid` and `out_ready` high in every cycle, a stream inside the
boundary MUST be decoded within this many cycles, counted from the cycle that
accepts the second byte of its SOI to the cycle of its `frame_done`:

```text ndf:normative
cycles  <=  10 B + 160 N + 64
            B = the stream's bytes, SOI to EOI
            N = the blocks its scan codes
```

Ten per byte is eight for its bits and two to fetch it, a stuffed zero
included; 160 per block covers at most 65 symbols with two cycles of overhead
each and the transform's tail ([[D-0009]]). A producer or consumer that stalls
adds its stalls and nothing else.

## Image size {#CON-SIZE-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 depends-on=DEC-SCOPE-001,ARCH-TOP-001 -->

The decoder MUST decode every width and height [[DEC-SCOPE-001]] admits,
1 to 65535 each, with the same storage whatever the size: the image's
dimensions reach only counters and coordinates ([[D-0008]]).

## Power-grid IR drop {#CON-IR-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-TECH-001 -->

The routed layout's power grid MUST keep the worst-case voltage drop on every
supply net within these fractions of the nominal supply (VDD) of the corner it
is analysed at. The ground net's rise above 0 V is held to the same fraction of
VDD.

```text ndf:normative
static IR drop      5 %    of VDD, worst case per net, vectorless
dynamic IR drop    10 %    of VDD, worst case per net, from switching activity
```

The static row is checked on every routed layout against the power-grid
analysis that the place-and-route flow's final report runs (the `ir-em`
stage; `design.yaml`'s `ir-limit:` points it at this clause). The dynamic
row is stated and not yet measured: no analysis here is driven by switching activity, and the stage
reports PARTIAL for that reason. Both figures are the usual physical-design
budget, set for every design in this repository on 2026-12-09 (the harness
tree's D-0038).
