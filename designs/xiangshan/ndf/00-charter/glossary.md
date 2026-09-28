# Glossary — XiangShan Kunminghu at MinimalConfig

Terms of art used across this tree, in the spelling every clause uses. Terms
whose architectural meaning belongs to the RISC-V specifications are defined here
only as **this design realizes them**; the specifications remain the authority on
what they mean ([[CHR-SCOPE-002]]).

## XiangShan {#DEF-XS-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:README.md#L1,soc-workspace:hw/vendor/AGENTS.md#L30
     origin-status=paraphrase -->

**XiangShan** is the open-source high-performance RISC-V processor project of the
Beijing Institute of Open Source Chip, written in Chisel. This tree projects it
at pin `a355c552`, branch `kunminghu-v3` ([[CFG-PIN-001]]). The project name
names a *generator*, not a machine: what it elaborates depends entirely on the
configuration it is given ([[CFG-SEL-001]]).

## Kunminghu {#DEF-KMH-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:src/main/scala/xiangshan/Parameters.scala#L81,soc-workspace:hw/vendor/AGENTS.md#L30
     origin-status=interpretation -->

**Kunminghu** is XiangShan's third-generation microarchitecture and the family
this tree projects: an out-of-order superscalar RV64GCVH core with an eight-wide
decode and rename path. It names the *architecture*, and the parameters that
size it come from a configuration on top of it. "Kunminghu" and
`DefaultConfig` are commonly used as if they were the same thing; in this tree
they are not, and [[CHR-SCOPE-003]] is which one every number belongs to.

## MinimalConfig {#DEF-MIN-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:src/main/scala/top/Configs.scala#L77
     origin-status=paraphrase -->

**`MinimalConfig`** is the named configuration this tree projects: a composition
that keeps Kunminghu's pipeline shape and shrinks nearly every structure it
sizes ([[CFG-SEL-001]], [[CHR-SCOPE-003]]). It is a class in `Configs.scala`,
selected by a `CONFIG=` string on the generator's command line, and it is **not**
that command line's default ([[CFG-SEL-001]]).

## cde, and configuration precedence {#DEF-CDE-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:rocket-chip/cde/cde/src/chipsalliance/rocketchip/config.scala#L118
     origin-status=verbatim -->

**cde** is the configuration library XiangShan inherits from rocket-chip. A
configuration is a partial function from a key to a value, and configurations
compose with `++`. Its own comment states the precedence: *"x orElse y: settings
in 'x' overrule settings in 'y'"*, and `a ++ b` is `a.orElse(b)`. So in a
left-to-right chain the **leftmost** term wins, and a later term's setting for
the same key is dead code that still reads like a specification
([[CFG-PREC-001]], [[Q-001]]).

## Out-of-order execution {#DEF-OOO-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:src/main/scala/xiangshan/XSCore.scala#L77
     origin-status=interpretation -->

**Out-of-order** here means that an instruction may execute once its operands are
ready rather than in program order, and that architectural state is updated in
program order at retirement. The three structures that make the pair possible are
the register rename map, the issue queues and the reorder buffer
([[BE-RENAME-001]], [[BE-IQ-001]], [[BE-ROB-001]]).

## Reorder buffer (ROB) {#DEF-ROB-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:src/main/scala/xiangshan/Parameters.scala#L114,xiangshan:src/main/scala/top/Configs.scala#L103
     origin-status=paraphrase -->

The **reorder buffer** is the in-order retirement window: every renamed
instruction occupies one entry from dispatch until it commits or is squashed, so
its depth bounds how many instructions may be in flight. `RobSize` is 48 at the
configuration of record and 352 at the default ([[BE-ROB-001]],
[[PRM-ROB-001]]).

## Rename buffer (RAB) {#DEF-RAB-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:src/main/scala/xiangshan/Parameters.scala#L115,xiangshan:src/main/scala/top/Configs.scala#L104
     origin-status=interpretation -->

The **rename buffer** holds the architectural-to-physical mapping updates that
have been renamed but not yet committed, so that the committed rename map can be
rebuilt in order. It is sized separately from the reorder buffer because one
instruction may produce several mapping updates; `RabSize` is 96 against a
`RobSize` of 48 ([[BE-RAB-001]]).

## Fetch target queue (FTQ) {#DEF-FTQ-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:src/main/scala/top/Configs.scala#L154
     origin-status=interpretation -->

The **fetch target queue** decouples branch prediction from instruction fetch: the
predictor writes fetch targets into it and the fetch unit consumes them, so a
prediction pipeline several cycles deep does not stall on a cache miss. Its depth
bounds how far ahead prediction may run ([[FE-FTQ-001]]).

## Branch prediction unit (BPU) {#DEF-BPU-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:src/main/scala/top/Configs.scala#L108
     origin-status=interpretation -->

The **branch prediction unit** is the multi-stage predictor that produces fetch
targets. At this pin it composes a main branch target buffer, a micro-TAGE, a
TAGE, a statistical corrector, an ITTAGE and a return address stack
([[FE-BPU-001]], [[FE-BPU-002]]).

## TAGE, ITTAGE and the statistical corrector {#DEF-TAGE-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:src/main/scala/top/Configs.scala#L114,xiangshan:src/main/scala/top/Configs.scala#L140
     origin-status=interpretation -->

**TAGE** is a tagged-geometric-history conditional-direction predictor: several
tables indexed by progressively longer branch histories, the longest matching tag
winning. **ITTAGE** is the same structure predicting indirect branch *targets*.
The **statistical corrector** is a small set of tables that may override TAGE's
direction when TAGE's confidence is low. Their table geometries are the clearest
example of a structure whose size is entirely a configuration choice
([[FE-BPU-002]]).

## Return address stack (RAS) {#DEF-RAS-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:src/main/scala/top/Configs.scala#L149
     origin-status=interpretation -->

The **return address stack** predicts return targets by pushing on call and
popping on return. It is split into a committed stack and a speculative queue, so
a mispredicted path can be unwound without corrupting the committed one
([[FE-BPU-002]]).

## Instruction buffer (IBuffer) {#DEF-IBUF-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:src/main/scala/top/Configs.scala#L160
     origin-status=interpretation -->

The **instruction buffer** sits between instruction fetch and decode, absorbing
the mismatch between a fetch block's worth of instructions arriving at once and
decode consuming a fixed number per cycle ([[FE-IBUF-001]]).

## Physical register file (PRF) {#DEF-PRF-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:src/main/scala/xiangshan/Parameters.scala#L121,xiangshan:src/main/scala/top/Configs.scala#L167
     origin-status=paraphrase -->

A **physical register file** holds the renamed values for one register class. This
design has five, sized independently: integer, floating-point, vector,
`v0` and `vl` ([[BE-PRF-001]]). Its entry count bounds how many instructions of
that class may be renamed and in flight at once, and is therefore a throughput
parameter rather than an architectural one.

## Issue queue {#DEF-IQ-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:src/main/scala/xiangshan/Parameters.scala#L117,xiangshan:src/main/scala/top/Configs.scala#L165
     origin-status=interpretation -->

An **issue queue** holds dispatched instructions until their operands are ready
and their functional unit is free. XiangShan distributes them per execution-unit
group rather than keeping one central window, so `IssueQueueSize` is a per-queue
depth and not the machine's total scheduling window ([[BE-IQ-001]]).

## Load queue, store queue and store buffer {#DEF-LSQ-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:src/main/scala/top/Configs.scala#L88,xiangshan:src/main/scala/top/Configs.scala#L163
     origin-status=interpretation -->

The **load queue** is a family of structures rather than one: a virtual load
queue for in-flight loads, a read-after-read queue, a read-after-write queue, a
replay queue and an uncached buffer, each sized separately
([[MEM-LQ-001]]). The **store queue** holds stores from dispatch until they
retire; the **store buffer** holds retired stores until they are written into the
data cache, and its threshold is when that drain begins ([[MEM-SQ-001]],
[[MEM-SBUF-001]]).

## Miss status holding register (MSHR) {#DEF-MSHR-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:src/main/scala/top/Configs.scala#L292
     origin-status=interpretation -->

An **MSHR** tracks one outstanding cache miss, so their count bounds the memory-level
parallelism a cache can expose. In this design the D-cache's is `nMissEntries`,
and which value it takes is exactly the question [[Q-001]] records
([[MEM-DC-002]]).

## Translation lookaside buffer and page-table walker {#DEF-TLB-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:src/main/scala/top/Configs.scala#L200
     origin-status=interpretation -->

A **TLB** caches virtual-to-physical translations; the **page-table walker** fills
it from memory on a miss. This design has separate instruction, load, store and
hypervisor TLBs, and a shared L2 TLB behind them ([[MEM-TLB-001]]).

## CoupledL2 and OpenLLC {#DEF-L2LLC-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:src/main/scala/top/Configs.scala#L78,xiangshan:src/main/scala/top/Configs.scala#L79
     origin-status=interpretation -->

**CoupledL2** is the L2 cache the tile carries; **OpenLLC** is the CHI-side
last-level cache the SoC carries outside the tile. They are separate projects,
configured by separate strings in the same composition, and only the first is
inside this tree's boundary ([[MEM-L2-001]], [[MEM-LLC-001]], [[CHR-SCOPE-001]]).

## CHI, and the issue level {#DEF-CHI-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=xiangshan:Makefile#L52,xiangshan:src/main/scala/top/Configs.scala#L78
     origin-status=interpretation -->

**CHI** is Arm's coherent hub interface, the protocol this tile speaks outward
when CHI is enabled. `ISSUE` selects the specification revision — `E.b` at this
pin's default — and it is not cosmetic: the last-level cache reached by the
configuration of record is the CHI-side OpenLLC, so the issue string is part of
what the memory hierarchy *is* ([[ARCH-NOC-001]], [[Q-007]]).

## DiffTest and NEMU {#DEF-DIFF-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:models/xiangshan/RESULTS.md#L408,soc-workspace:hw/vendor/AGENTS.md#L62
     origin-status=paraphrase -->

**DiffTest** is XiangShan's co-simulation harness: it steps a golden model
alongside the simulated core and compares architectural state at every committed
instruction. **NEMU** is that golden model, an emulator from the same project,
consumed at the pin as a *prebuilt* shared object rather than built from source.
Together they are the only conformance evidence this tree has, and neither lives
in this repository ([[VER-DIFF-001]], [[VER-MODEL-001]], [[Q-006]]).

## CoreMark, and instructions per cycle {#DEF-CM-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:models/xiangshan/RESULTS.md#L30
     origin-status=paraphrase -->

**CoreMark** is the EEMBC scalar-integer benchmark used as this project's
cross-core workload. **IPC** is retired instructions divided by elapsed cycles
over a stated window. Neither is meaningful without three things beside it: the
configuration, the window, and the evidence that the compared cores ran the same
instructions ([[CON-IPC-001]], [[CON-WINDOW-001]], [[CON-SAME-001]]).

## The pyCircuit reimplementation {#DEF-PYC-001}
<!-- ndf: kind=def level=must layer=L1 status=deprecated since=0.1
     origin=toolchains/pycircuit/designs/XiangShan-pyc/README.md#L1
     origin-status=paraphrase -->

> **Deprecated on 2026-09-23 by [[D-0006]].** This tree no longer depends on the
> pyCircuit reimplementation for anything: it is not a source, not the code side
> of the surface map, and named by no live clause but [[VER-MODEL-002]], which
> keeps the reason it is not a reference model. The definition is kept rather
> than deleted so that [[VER-MODEL-002]] and the superseded [[D-0003]] still say
> what they are about.

**The pyCircuit reimplementation** is `toolchains/pycircuit/designs/XiangShan-pyc`,
a from-scratch cycle-aware pyCircuit description of the same architecture,
carried in this repository as part of the pinned pyCircuit toolchain. It is a
*second implementation* and never was this tree's: it targets a different
parameter point, and the Verilog it has emitted was built at reduced widths
([[VER-MODEL-002]]).
