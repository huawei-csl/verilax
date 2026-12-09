# Constraints — the power grid

## Power-grid IR drop {#CON-IR-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-CLK-001 -->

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
