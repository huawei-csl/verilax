# Vector Unit — Ara as Configured

The vector unit's structure: sizing, the vector register file and its physical
realization, the lane, the processing elements, and the per-lane functional
units. Projected from `hw/vendor/ara/hardware/include/ara_pkg.sv`,
`hardware/src/ara.sv`, `hardware/src/lane/*`, and the parameters
`hw/rtl/soc/cva6ara_soc.sv` binds. Instruction-level behavior — in-flight
instructions, hazards, `vl`/`vtype` — is in `../20-behavior/`; upstream mechanisms
this integration only inherits are out of scope ([[CHR-SCOPE-002]]).

## Configuration of record {#ARA-CFG-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-000
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L26,soc-workspace:hw/vendor/ara/hardware/include/ara_pkg.sv#L17
     origin-status=paraphrase -->

The vector unit MUST be Ara at this parametrization, and every clause in this
tree that quotes a vector number MUST quote it at this point:

```text ndf:normative
NrLanes       2                              cva6ara_soc.sv:26   hw/sim/Makefile:50
VLEN          2048 b                         cva6ara_soc.sv:27   hw/sim/Makefile:51
ELEN          64 b     (package localparam)  ara_pkg.sv:17
NrVInsn       8        in-flight vector insn ara_pkg.sv:22
MaxNrLanes    16       elaboration bound     ara_pkg.sv:25
OSSupport     1        shared-MMU path on    cva6ara_soc.sv:28
FPUSupport    FPUSupportHalfSingleDouble     cva6ara_soc.sv:30
FPExtSupport  FPExtSupportEnable             cva6ara_soc.sv:32   vfrec7, vfrsqrt7
FixPtSupport  FixedPointEnable               cva6ara_soc.sv:34
SegSupport    SegSupportEnable               cva6ara_soc.sv:36
```

`NrLanes` and `VLEN` are the two parameters the simulation flow overrides at
elaboration (`-GNrLanes`, `-GVLEN`, hw/sim/Makefile:365), and they are the tree's
two declared exploration axes ([[PRM-LANES-001]], [[PRM-VLEN-001]]). `ELEN` is
not: it is a package constant, so 64-bit elements are the architectural ceiling
of this unit and no configuration of this integration raises it
([[ISA-RVV-001]], [[DEF-ELEN-001]]).

Elaboration MUST fail outside the guards `ara.sv:664-682` enforce: `NrLanes` a
non-zero power of two no greater than `MaxNrLanes`; `VLEN` a non-zero power of two
no smaller than `ELEN`. `NrLanes = 2`, `VLEN = 2048` satisfies every one of them.

`OSSupport`, `FPExtSupport`, `FixPtSupport` and `SegSupport` are all enabled.
The last three MUST be read as part of the architectural surface this complex
claims — external reciprocal and reciprocal square-root estimates, fixed-point
arithmetic, and segment memory operations ([[VLSU-OPS-001]], [[ISA-RVV-001]]).
`OSSupport` is not an arithmetic feature: it gates the shared-MMU path between
the two cores ([[ACC-MMU-001]]).

## Vector register file {#ARA-VRF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000
     origin=soc-workspace:hw/vendor/ara/hardware/src/ara.sv#L75
     origin-status=interpretation -->

The vector unit MUST hold the 32 architectural vector registers RVV defines, each
`VLEN` = 2048 bits wide, in a register file totalling
`32 x 2048 b` = `65536 b` = **8 KiB**. There is no vector register rename, no
spill path, and no second copy: the 8 KiB is the entire vector architectural
state, and it is not addressable by the scalar core ([[DEF-VRF-001]]).

The file MUST be distributed across the lanes rather than centralized — Ara sizes
it as `VRFSizePerLane = (VLEN / NrLanes) * 32` and instantiates one array per lane
([[ARA-VRF-002]]) — so the register count, the register width and the lane count
together fix the per-lane array, and none of the three can be changed
independently of the other two.

## VRF structure and physical realization {#ARA-VRF-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ARA-VRF-001
     origin=soc-workspace:hw/vendor/ara/hardware/src/ara.sv#L73,soc-workspace:hw/syn/designs/cva6ara_soc/MEMORY-INVENTORY.md#L54
     origin-status=paraphrase -->

Per lane, the VRF MUST be organized as:

```text ndf:normative
MaxVLenPerLane     = VLEN / NrLanes           = 1024 b        ara.sv:73
VRFSizePerLane     = MaxVLenPerLane * 32      = 32768 b = 4 KiB   ara.sv:75
NrVRFBanksPerLane  = 8                                        ara_pkg.sv:928
NumWords per bank  = VRFSize / NrBanks / DataWidth = 64       vector_regfile.sv:38
word width         = DataWidth = $bits(elen_t) = 64 b
total              = 2 lanes x 32768 b = 65536 b = 8 KiB
```

Physically it MUST be 16 single-port SRAM macros — `NrLanes` x
`NrVRFBanksPerLane` = 2 x 8 — realized as `fakeram7_64x64` in the ASAP7 flow
(MEMORY-INVENTORY.md:54,76). They are the largest instance count of any macro
geometry in the SoC, and their placement is one of the two macro footprints the
composed top has to route across ([[CON-SLEW-001]]).

A vector register's chunk MUST start at the same byte offset in every lane:
`vaddr(vid) = vid * (VLENB / NrLanes / 8)` = `vid * 16` here, so each vector
register spans exactly 2 words in each bank of each lane. This configuration sits
on the point Ara's own note calls the extensively tested one —
`VLEN / NrLanes = 1024` with 8 banks (ara_pkg.sv:930-943) — which is why no clause
in this tree projects bank-conflict behavior at other ratios ([[Q-010]]).

## Lane {#ARA-LANE-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ARA-CFG-001
     origin=soc-workspace:hw/vendor/ara/hardware/src/lane/lane.sv#L34
     origin-status=paraphrase -->

Each lane MUST be a 64-bit datapath — `DataWidth = $bits(elen_t) = ELEN` — built
from five submodules:

```text ndf:normative
lane_sequencer       lane.sv:238   per-lane instruction control
operand_requester    lane.sv:315   VRF bank requests, .NrBanks(NrVRFBanksPerLane)
vector_regfile       lane.sv:395   this lane's 8 VRF banks
operand_queues_stage lane.sv:435   the nine operand queues
vector_fus_stage     lane.sv:494   this lane's ALU and multiplier/FPU
```

The lane datapath width MUST NOT be confused with the element width: a lane
processes 64 bits per cycle regardless of SEW, so one lane retires one 64-bit
element, two 32-bit elements, four 16-bit elements or eight 8-bit elements per
cycle ([[ARA-MUL-001]], [[DEF-SEW-001]]). Lane count multiplies that; it does not
widen it.

Every lane MUST be identical. There is no asymmetric lane, no lane-0 special
case in the datapath, and no per-lane parameter in this configuration.

## Processing elements {#ARA-PE-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ARA-CFG-001
     origin=soc-workspace:hw/vendor/ara/hardware/src/ara.sv#L45
     origin-status=interpretation -->

Ara MUST expose `NrPEs = NrLanes + 4` = **6** scheduling endpoints to its
sequencer: the 2 lanes at indices `0..NrLanes-1`, and four global units at
`NrLanes` plus the offsets `OffsetLoad`, `OffsetStore`, `OffsetMask`,
`OffsetSlide` (ara_pkg.sv:374-376) — the vector load unit, the vector store unit,
the mask unit and the slide unit ([[DEF-PE-001]]).

The seven VFU identities (`NrVFUs = 7`, ara_pkg.sv:364) are not the same
enumeration and MUST NOT be substituted for it: `VFU_Alu` and `VFU_MFpu` are
per-lane units reached through a lane PE, and `VFU_None` is not a PE at all.

The source comment above the localparam says *"`NrLanes + 3` processing
elements"* while listing four global units and while the code computes
`NrLanes + 4`. The code is the authority ([[D-0002]]); the count is 6.

## Per-lane floating point {#ARA-FPU-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ARA-CFG-001
     origin=soc-workspace:hw/vendor/ara/hardware/src/lane/vmfpu.sv#L847,soc-workspace:hw/vendor/ara/hardware/include/ara_pkg.sv#L89
     origin-status=paraphrase -->

Each lane MUST carry one fpnew instance, configured:

```text ndf:normative
Width          64            vmfpu.sv:848      one element per cycle at ELEN
EnableVectors  1             vmfpu.sv:849      internal SIMD sub-word packing
EnableNanBox   1             vmfpu.sv:850
FpFmtMask      from FPUSupport = FP64, FP32, FP16; no FP8, no bfloat16   vmfpu.sv:851
ADDMUL   PARALLEL   DIVSQRT  MERGED   NONCOMP  PARALLEL                  vmfpu.sv:864
CONV     MERGED     DOTP     DISABLED                                    vmfpu.sv:868
PipeConfig     DISTRIBUTED                                               vmfpu.sv:869
DivSqrtSel     fpnew_pkg::THMULTI                                        vmfpu.sv:875
LatFCompEW64 5  EW32 4  EW16 3  EW8 2                        ara_pkg.sv:89-92
LatFDivSqrt 3   LatFNonComp 1   LatFConv 2   LatFDotp 0      ara_pkg.sv:95-98
```

Two of these are load-bearing and MUST be carried into any performance claim:

- **DOTP is disabled.** No fused dot-product instruction is implemented, so
  `LatFDotp = 0` describes an absent unit and MUST NOT be read as a
  zero-latency one.
- **`DivSqrtSel` is patched, not upstream.** `THMULTI` replaces the upstream PULP
  divide/square-root unit at build time; the substitution is a property of
  the SoC workspace's flow, its motivation and its unverified numerics are
  [[ARA-DIVSQRT-001]], [[D-0007]] and [[Q-003]], and the resulting unit ends the
  worst setup path of the placed design ([[CON-TIME-001]]).

At 64 bits per lane, `EnableVectors` gives 2 FP32 fused multiply-adds per lane
per cycle, so the arithmetic peak of this configuration is **4 FP32 MAC/cycle**
at `NrLanes = 2`. A claim of 2 MAC/cycle understates the machine by a factor of
two ([[CON-VPERF-001]]).

## Per-lane integer multiplier {#ARA-MUL-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ARA-CFG-001
     origin=soc-workspace:hw/vendor/ara/hardware/src/lane/simd_mul.sv#L8,soc-workspace:hw/vendor/ara/hardware/include/ara_pkg.sv#L83
     origin-status=paraphrase -->

Each lane MUST carry one `simd_mul`, operating on 64-bit-wide elements and
producing 64 bits per cycle once its pipeline is full. Its operand is a packed
union, so one unit covers every SEW:

```text ndf:normative
w64   1 x 64 b    w32   2 x 32 b    w16   4 x 16 b    w8   8 x 8 b   simd_mul.sv:46-51
LatMultiplierEW64 1   EW32 1   EW16 1   EW8 0                        ara_pkg.sv:83-86
```

Throughput MUST therefore be read in bits, not in elements: one lane multiplies
one 64-bit, two 32-bit, four 16-bit or eight 8-bit element pairs per cycle, and
two lanes double each figure. The `EW8` latency of 0 means the 8-bit path is
combinational into the result register, not that an 8-bit multiply is free of
issue cost ([[ARA-IQ-001]]).

## Mask unit parallelism {#ARA-MASKU-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ARA-CFG-001
     origin=soc-workspace:hw/vendor/ara/hardware/src/masku/masku.sv#L203,soc-workspace:hw/vendor/ara/hardware/include/ara_pkg.sv#L912
     origin-status=paraphrase -->

The mask unit's throughput MUST be taken per operation class, from these
constants at `NrLanes = 2` and `DataWidth = 64`:

```text ndf:normative
VcpopParallelism      16                          masku.sv:203   vcpop.m
VfirstParallelism     16                          masku.sv:204   vfirst.m
VrgatherParallelism   1                           masku.sv:158   vrgather
VmLogicalParallelism  NrLanes*DataWidth = 128     masku.sv:163   mask logic
VmsxfParallelism      NrLanes < 4 ? 2 : NrLanes/2 = 2   masku.sv:167   vmsbf/vmsif/vmsof
ViotaParallelism      NrLanes < 4 ? 2 : NrLanes/2 = 2   masku.sv:177   viota, vid
NrMaskFUnits          2   (MaskFUAlu, MaskFUMFpu) ara_pkg.sv:912
```

These are **not** all functions of the lane count, and a clause MUST NOT scale
them as if they were. Mask-logical work is 128 bits per cycle and does scale with
`NrLanes`; `vcpop.m` and `vfirst.m` are time-multiplexed at a fixed 16 bits per
cycle, so they cost `ceil(vl / 16)` mask-unit cycles at any lane count;
`vrgather` is one element per cycle; `viota` and the set-before-first family are
pinned to 2 by the `NrLanes < 4` branch, so raising the lane count to 4 or more
changes their formula, not merely their value ([[PRM-LANES-001]]).

`vfirst.m` additionally carries a SoC-workspace patch that removes an early exit, so
it always takes the full `ceil(vl / 16)` cycles ([[VER-VFIRST-001]], [[Q-002]]).

## Operand queues {#ARA-OPQ-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ARA-LANE-001
     origin=soc-workspace:hw/vendor/ara/hardware/include/ara_pkg.sv#L922
     origin-status=paraphrase -->

Each lane MUST have `NrOperandQueues = 9` operand queues, one per operand port
that can be outstanding against the VRF banks at the same time:

```text ndf:normative
AluA  AluB                  integer ALU, two source operands
MulFPUA  MulFPUB  MulFPUC   multiplier / FPU, three source operands (fused ops)
MaskB  MaskM                mask unit operand and mask register
StA                         vector store data
SlideAddrGenA               slide unit and address generator
                            ara_pkg.sv:922-925
```

The queue count MUST be read as the width of the lane's read-port demand: nine
queues over eight VRF banks is what the operand requester arbitrates
([[ARA-LANE-001]]), and it is why three-operand fused floating-point work can
proceed without serializing operand fetch ([[ARA-FPU-001]]).

The source comment above the localparam says *"There are seven operand
queues"* while the localparam is 9 and the enum lists nine names. The
localparam and the enum are the authority ([[D-0002]]).

## Element layout across lanes {#ARA-SHUFFLE-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ARA-VRF-002
     origin=soc-workspace:hw/vendor/ara/hardware/include/ara_pkg.sv#L378
     origin-status=paraphrase -->

The elements of a vector register MUST be shuffled across lanes in the RVV 0.9
style, with the striping distance `SLEN` equal to the lane width — 64 bits — and
not held lane-contiguously. An element's lane is therefore a function of its
index **and** of the element width: at `SEW = 64` consecutive elements alternate
between lanes; at narrower SEW the pattern interleaves within each 64-bit word
first (ara_pkg.sv:378-395).

Three consequences are normative:

1. Any operation whose operands cross lane boundaries — slides, reductions,
   gathers — MUST go through the slide unit, because no lane can reach another
   lane's VRF banks ([[ARA-SLDU-001]], [[DEF-SLDU-001]]).
2. A change of SEW changes which lane holds a given element, so a program that
   reinterprets a vector register at a different SEW MUST rely on RVV's defined
   semantics for that reinterpretation and not on a lane-layout assumption
   ([[ARA-VL-001]]).
3. The layout is microarchitectural. It is invisible to a program that stays
   within architectural vector state, and this tree MUST NOT expose it as a
   programmer-visible property ([[ISA-RVV-001]]).
