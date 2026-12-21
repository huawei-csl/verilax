# Constraints

Rate, timing, technology, resources, and the reference this design is measured
beside.

## Sustained rate {#CON-RATE-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 -->

With `in_valid` and `out_ready` held high the block MUST accept one request
every 11 cycles,
indefinitely, with no cycle lost between blocks:

```text ndf:normative
throughput = 128 bits / (11 x clock period)
```

The cycle in which a result is taken is the cycle that accepts the next request
([[ARCH-CTRL-001]]). A consumer that holds `out_ready` low for `k` cycles moves
the next acceptance by `k` cycles and loses nothing ([[IO-BP-001]]).

## Clock period {#CON-TIME-001}
<!-- ndf: kind=constraint level=tbd layer=L2 status=draft since=0.1 refines=CON-RATE-001 depends-on=CON-TECH-001 -->

The clock period is ⟨TBD⟩ ([[Q-001]]). This tree does not state a requirement
it has not decided.

What has been measured, as information and not as a requirement: the
implementation in `designs/aes/hw/` closes at 660 ps in ASAP7 at the typical
corner with RVT cells, and not at the 380 ps probe, where its worst path is
about 600 ps ([[D-0005]]). The flow builds against 660 ps until [[Q-001]]
closes.

The longest register-to-register path is known in shape: from `state` through
one S-box, MixColumns and the round-key XOR back to `state`, in parallel with
`rkey` through RotWord, one S-box and a chain of four word XORs into the same
XOR ([[ARCH-ROUND-001]], [[ARCH-KEY-001]]).

## Reference technology {#CON-TECH-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-RATE-001 -->

Every timing, area and power figure this tree comes to state MUST be measured in
the ASAP7 7 nm predictive process, at the typical corner, with the cell
threshold flavour named beside the figure. Which flavour the requirement is
stated against is part of [[Q-001]].

## Resource count {#CON-RES-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=ARCH-BLOCK-001 -->

An implementation MUST contain exactly:

```text ndf:normative
state register bits     128
round-key register bits 128
control register bits     5      round (4) and out_valid (1)
S-box instances          20      16 in SubBytes, 4 in the key step
memories                  0
```

261 register bits in all. Registers a synthesis tool adds or removes without
changing behaviour at the ports are outside this count; a second copy of the
round function is not.

## The reference benchmark {#CON-REF-001}
<!-- ndf: kind=constraint level=should layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 depends-on=CON-TECH-001 -->

The design's measured area, cell count, slack and power SHOULD be reported
beside those of `aes_cipher_top` — the OpenCores AES core as OpenROAD-flow-scripts
carries it, AES-128 encryption at one round per cycle — taken through the same
flow, at the same clock period and the same settings ([[D-0001]]).

The comparison is between two implementations of one function, not a
requirement to match either's structure: the reference's latency and ports are
its own, not [[AES-LAT-001]]'s and [[IO-SIG-001]]'s, so throughput is compared
per block and not per cycle. The limits OpenROAD-flow-scripts publishes
for it are regression thresholds, not measurements, and MUST NOT be quoted as
its result.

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

## Build constraints {#CON-BUILD-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-TIME-001 -->

Until [[Q-001]] is answered, every implementation of this tree MUST be synthesised, placed and routed against this period and these I/O delays, and MUST report its timing against them ([[D-0006]]):

```text ndf:normative
clock period      660 ps          the period the flow builds against, not a requirement
input delay       132 ps          20 % of the period, on every non-clock input
output delay      132 ps          20 % of the period, on every output
```

660 ps is the nearest period this implementation closes at in RVT ([[D-0005]]). It is a target for the flow and not a requirement on the block: [[CON-TIME-001]] keeps its ⟨TBD⟩, and a closure at this period answers nothing [[Q-001]] asks. `scripts/ndf2constraints.py` writes an SDC from these rows, and
its `--gate` holds `pnr/constraint.sdc` to them constraint for constraint.
