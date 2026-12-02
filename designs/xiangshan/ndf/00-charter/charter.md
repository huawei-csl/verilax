# Charter — XiangShan Kunminghu at MinimalConfig

Intent, goals, non-goals, and the two boundaries this tree draws: what of
XiangShan is projected, and *which XiangShan* is projected. The design is the
Chisel elaborated from `top.XiangShanSim` at `CONFIG=MinimalConfig`, pinned at
`a355c552`; the substance is the configuration and parameter sources listed
under `sources.authoritative` in [`../ndf.yaml`](../ndf.yaml), with the
measurement of record cited only as reference ([[D-0005]]).

## Intent {#CHR-000}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1
     origin=xiangshan:src/main/scala/top/Top.scala#L85,xiangshan:src/main/scala/xiangshan/XSTile.scala#L34
     origin-status=interpretation -->

The design is **one out-of-order, superscalar RV64 core with its private cache
hierarchy**, elaborated as a single tile in a single-core SoC. Instructions are
fetched under branch prediction into a fetch target queue, decoded eight at a
time, renamed onto physical register files, issued out of order from distributed
issue queues, and retired in order through a reorder buffer
([[FE-BPU-001]], [[BE-RENAME-001]], [[BE-ROB-001]]).

The core is `XSCore`; the tile is `XSTile`, which is that core plus `L2Top` and
nothing else ([[ARCH-TILE-001]]). Around the tile sit an L2, a last-level cache,
and the interrupt and debug blocks the SoC provides ([[ARCH-TOP-001]],
[[MEM-L2-001]], [[MEM-LLC-001]], [[SOC-ABSENT-001]]).

Two things separate this tree from every other one in this repository, and both
are stated normatively below rather than left to a reader. **The design exists at
more than one size**, and the one projected here is the small one, because it is
the only one anything measured ([[CHR-SCOPE-003]], [[D-0001]]). And **the
design is vendored and elaborated here, but not simulated here** — the Chisel
sits under [`../hw/xiangshan`](../hw/README.md) at its pin, the toolchain that
elaborates it is installed by `hdl/scripts/chisel-toolchain.sh`, and the
simulator top is not built ([[CHR-EVID-001]], [[D-0006]], [[D-0007]],
[[Q-006]]).

## Goals {#CHR-GOAL-001}
<!-- ndf: kind=arch level=should layer=L0 status=draft since=0.1
     origin=soc-workspace:models/xiangshan/RESULTS.md#L30
     origin-status=paraphrase -->

This projection SHOULD achieve:

1. **A per-clock throughput figure that can be compared with the other cores in
   this project's family**, over an instruction stream demonstrated identical
   rather than assumed so ([[CON-SAME-001]], [[VER-CM-001]]).
2. **One configuration named on every number.** The generator's default is a
   different and much larger core, so a figure carrying no configuration string
   names nothing ([[CFG-SEL-001]], [[CON-IPC-001]]).
3. **An explicit account of what this repository cannot establish** — no
   operating point, so no seconds, no energy, no area and no power
   ([[CON-NOSIGNOFF-001]]); no simulator here, so no run of the design to
   re-check ([[CHR-EVID-001]], [[Q-006]]).
4. **A checkable comparison between this tree and the source it projects**, so
   that every parameter a clause states is re-read out of the pinned Chisel on
   every run rather than trusted ([[VER-PARAM-001]], [[CFG-PIN-001]]).

## What the design is {#CHR-SCOPE-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1
     origin=xiangshan:src/main/scala/xiangshan/XSTile.scala#L39,xiangshan:src/main/scala/top/Top.scala#L85
     origin-status=paraphrase -->

The projected unit is the tile and the SoC that carries exactly one of them:

```text ndf:normative
XSTop            Top.scala:85              the SoC — one tile, LLC, interrupt and debug blocks
XSTileWrap       XSTileWrap.scala:37       the reset/clock wrapper around one tile
XSTile           XSTile.scala:34           one core plus its L2 top, and nothing else
XSCore           XSCore.scala:77           frontend, backend, memory block
L2Top            (instantiated XSTile.scala:40)   L2 cache, bus error unit, interrupt sinks
```

Its boundary is the tile's outward bus, the interrupt sinks the SoC drives into
the memory block, and the reset and clock the wrapper distributes. The L1
instruction and data caches, the page-table walker and the L2 are **inside** this
boundary; the last-level cache is outside it ([[MEM-LLC-001]], [[ARCH-NOC-001]]).

Everything outside the tile is **context**. It is projected only where it
constrains the design or where the measurement of record depended on it: the
console the simulation SoC provides ([[SOC-UART-001]]), the memory it models
([[SOC-MEM-001]]), and the machine-level resources it does not carry at all
([[SOC-ABSENT-001]]).

## The projection boundary {#CHR-SCOPE-002}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1
     origin=xiangshan:src/main/scala/top/Configs.scala#L77,xiangshan:src/main/scala/xiangshan/Parameters.scala#L81
     origin-status=interpretation -->

This tree projects **the elaborated parameter surface and the topology that
surface sizes**. It MUST NOT be read as a specification of XiangShan's
microarchitecture in general.

A clause here MUST state something the configuration fixes — a parameter
`MinimalConfig` sets, a default it inherits and this tree has read, a structure
whose size follows from one of those, or a number a run measured. A fact that
would read identically for any XiangShan at any configuration — the replacement
policy inside a TAGE table, the arbitration inside the operand requester, the
exact stage-by-stage handshake of the load pipeline — belongs to the OpenXiangShan
project at pin `a355c552`, and MUST NOT be restated here as though this tree
owned it. Restating it would create a second, unmaintained copy of a contract
that moves when the pin moves.

Where a contract this tree **does** own needs an upstream mechanism that is not
projected, the gap MUST be recorded as an `open/Q-*` item and the clause MUST
cite it. An invented mechanism is forbidden: nothing here can check one, because
nothing here simulates this design ([[CHR-EVID-001]], [[Q-006]]).

Two consequences follow, and both are load-bearing:

1. **Layer depth is not uniform.** L0 and L1 cover the whole tile; L2 exists only
   where the configuration pins a number — the predictor tables
   ([[FE-BPU-002]]), the queue depths ([[MEM-LQ-001]], [[MEM-SQ-001]]), the cache
   geometries ([[MEM-DC-001]], [[MEM-L2-001]]), the register files
   ([[BE-PRF-001]]). Absence of an L2 clause is a statement of boundary, not an
   omission.
2. **The boundary moves only with the pin.** Raising it can turn an inherited
   default into an overridden one, or delete a parameter a clause cites. A pin
   move MUST therefore be treated as a change to this tree's inputs and recorded
   in `NDF_changes.md` ([[CFG-PIN-001]], [[D-0002]]).

## The configuration of record {#CHR-SCOPE-003}
<!-- ndf: kind=req level=must layer=L0 status=draft since=0.1
     origin=xiangshan:src/main/scala/top/Configs.scala#L77,soc-workspace:models/xiangshan/RESULTS.md#L221
     origin-status=interpretation -->

Every clause in this tree that states a size, a depth, a width or a capacity MUST
be read at **`MinimalConfig`**, `n = 1`, pin `a355c552` — the configuration
[[CFG-SEL-001]] names and [[CFG-PIN-001]] pins.

`MinimalConfig` is not XiangShan's default and is not the Kunminghu core as the
project ships it. It is a small elaboration of the same architecture: eight-wide
decode and rename over a **48-entry** reorder buffer, 64-entry integer and
floating-point register files, ten-entry issue queues, and a 16 KB L1I / 32 KB
L1D / 128 KB L2 hierarchy behind a 4 MB last-level cache ([[BE-ROB-001]],
[[BE-PRF-001]], [[BE-IQ-001]], [[FE-ICACHE-001]], [[MEM-DC-001]],
[[MEM-L2-001]], [[MEM-LLC-001]]).

It is the configuration of record for exactly one reason, and the reason is not
that it is the interesting one: **it is the only configuration of this design
that anything in this project has ever run** ([[CHR-EVID-001]], [[D-0001]]). A
clause that quoted a `DefaultConfig` number would be quoting a machine no run
here has produced a cycle from.

Consequently a number from this tree MUST NOT be presented as a property of
"XiangShan" or of "Kunminghu" without the configuration string beside it. The
generator makes that easy to get wrong: `CONFIG` defaults to `DefaultConfig`, so
a command that omits it builds the *other* core ([[CFG-SEL-001]],
[[CON-IPC-001]]).

## Non-goals {#CHR-NG-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1
     origin=soc-workspace:models/xiangshan/RESULTS.md#L96,xiangshan:Makefile#L51
     origin-status=interpretation -->

This tree MUST NOT be relied on for any of the following. Each is absent from
what was built or from what was measured, not merely unexercised:

1. **A physical implementation.** No synthesis, no floorplan, no layout and no
   operating point exist for this design anywhere in this project. Seconds,
   energy, area, power and frequency are therefore *undefined* for it rather than
   unmeasured, and no clause here may state one ([[CON-NOSIGNOFF-001]],
   [[Q-004]]).
2. **Multicore.** `NUM_CORES` is 1 and `MinimalConfig(n = 1)` tabulates one tile.
   No clause here may assume a second hart, an inter-hart interrupt, or
   hart-to-hart memory ordering ([[ARCH-HART-001]], [[SOC-ABSENT-001]]).
3. **A description of the Kunminghu core as shipped.** That is `DefaultConfig`,
   and it is a different machine at almost every number this tree states
   ([[CFG-DIVERGE-001]], [[PRM-CONFIG-001]]).
4. **A simulated design.** The Chisel is elaborated here ([[D-0007]]) and
   three clauses are read off that elaboration ([[MEM-DC-002]], [[BE-EXU-001]],
   [[BE-SNAP-001]]); the co-simulation harness and the golden model are vendored
   and still not built, so no simulator of this design runs here and nothing
   here has executed a program on it ([[Q-006]]).
5. **An independent verification of RV64GCVH conformance.** The design was
   co-simulated against a golden model in another repository, on one workload.
   Nothing in this repository can re-run that ([[ISA-CONF-002]], [[VER-DIFF-001]],
   [[Q-006]]).

## What has been measured, and where {#CHR-EVID-001}
<!-- ndf: kind=info layer=L0 status=draft since=0.1
     origin=soc-workspace:models/xiangshan/RESULTS.md#L30,soc-workspace:models/xiangshan/RESULTS.md#L400
     origin-status=paraphrase -->

The evidence behind this tree is one campaign, run in another repository, and it
is worth stating plainly what it did and did not produce — because every number
in `40-constraints/` descends from it and nothing in this repository can
reproduce it today.

```text ndf:normative
elaborated          SimTop.sv + 1929 split Verilog files        29.633 GiB peak, 5.5 min
simulator built     Verilator + difftest emu                    44.916 GiB peak, four attempts
workload booted     coremark-2-iteration.bin                    HIT GOOD TRAP, DiffTest clean
measured            CoreMark workload, 1 iteration, rv64gc -O2  239295 cycles, 333603 instructions
throughput          per clock                                   1.389 instructions per cycle
```

All five rows are the SoC workspace's, at XiangShan pin `a355c552`. **Since 2026-10-05
this repository elaborates the design too** ([[D-0007]], closing [[Q-003]]): the
tapeout-side `XSTop`, not the `SimTop` above, in 299 s and 15.4 GiB, with the
toolchain installed by `hdl/scripts/chisel-toolchain.sh`. Nothing here builds
the *simulator*, so rows two to five are still the SoC workspace's alone ([[Q-006]]).

What it did move is what can be **checked**. Every parameter in `20-behavior/`
is now re-read out of that submodule on every flow run and compared against the
clause that states it ([[VER-PARAM-001]]), and the program [[CON-IPC-001]]
measures is built here from its own sources ([[VER-SAME-001]]). The `flow:`
table in `designs/xiangshan/design.yaml` is the machine-readable form of both
halves — what is checkable here, and what is still owed to a toolchain.

What follows is the honest reading of every figure this tree carries: a
throughput number with a run behind it, measured on a machine this repository
describes but has not built.
