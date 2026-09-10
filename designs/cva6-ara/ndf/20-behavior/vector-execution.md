# Vector Execution Behavior

L1 contracts and L2 mechanisms for how Ara runs the instructions the accelerator
port hands it: how many are in flight, how dependencies between them are
resolved, and what the non-lane functional units do. Projected from
`ara_sequencer.sv`, `ara_pkg.sv`, `ara_dispatcher.sv`, `sldu.sv` and `vmfpu.sv`
in the SoC workspace. Ara's structural parameters — lanes, register file, functional-unit
inventory — are in [`../10-architecture/vector-unit.md`](../10-architecture/vector-unit.md).

## In-flight vector instructions {#ARA-INFLIGHT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000 origin=soc-workspace:hw/vendor/ara/hardware/include/ara_pkg.sv#L22,soc-workspace:hw/vendor/ara/hardware/src/ara_sequencer.sv#L67 origin-status=interpretation -->

Ara MUST hold at most `NrVInsn` = 8 vector instructions in flight at once. The
sequencer ([[DEF-SEQ-001]]) MUST allocate each accepted instruction the lowest
free ID from an 8-bit running bitmap, MUST accept at most one instruction per
cycle, and MUST refuse a new one whenever the bitmap is full or the target
functional unit's queue is full ([[ARA-IQ-001]]).

Instructions MUST be accepted in program order and MAY complete out of order:
each ID is released as soon as every processing element running it reports
`vinsn_done` ([[DEF-PE-001]], [[ARA-PE-001]]). Ara MUST report itself idle
exactly when the running bitmap is empty, and that idle signal is what a vector
CSR access and a `vsetvl` with a shrinking `vlmul` wait on ([[ACC-CSR-001]]).

One instruction MAY occupy more than one processing element. A masked
instruction also runs on the mask unit ([[DEF-MASKU-001]]); a reduction also
runs on the slide unit ([[ARA-SLDU-001]]). Both MUST set the running bit for
every element involved, and the ID MUST NOT be freed until all of them are done.

Because every one of those 8 instructions arrived non-speculatively
([[ACC-ISSUE-001]]), the sequencer MUST NOT implement flush, replay, or
checkpoint. There is no path by which an in-flight vector instruction can be
cancelled, only completed or trapped ([[ACC-EXC-001]]).

## Global hazard table {#ARA-HAZ-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ARA-INFLIGHT-001 origin=soc-workspace:hw/vendor/ara/hardware/src/ara_sequencer.sv#L124,soc-workspace:hw/vendor/ara/hardware/src/ara_sequencer.sv#L476 origin-status=paraphrase -->

Dependencies between in-flight vector instructions MUST be tracked as an 8 × 8
bit matrix — one row per instruction ID, each row naming the IDs that instruction
depends on — computed once at acceptance and exported to every lane's operand
requester ([[DEF-OPQ-001]], [[ARA-OPQ-001]]).

The sequencer MUST build a row from two per-architectural-register lists, each
holding one `{instruction id, valid}` entry per vector register: the most recent
in-flight **writer**, and the most recent in-flight **reader**. Four hazard
vectors MUST be formed from them at acceptance:

```text ndf:normative
hazard_vs1   RAW  the in-flight writer of vs1, when use_vs1
             WAR  the in-flight reader of vd,  when use_vd
hazard_vs2   RAW  the in-flight writer of vs2, when use_vs2
             WAR  the in-flight reader of vd,  when use_vd
hazard_vm    RAW  the in-flight writer of v0,  when the instruction is masked
             WAR  the in-flight reader of vd,  when use_vd
hazard_vd    WAW  the in-flight writer of vd,  when use_vd
row[id] = hazard_vd | hazard_vm | hazard_vs1 | hazard_vs2
```

Write-after-read MUST be recorded into all three source vectors rather than into
`hazard_vd`, because the lanes apply each vector to the corresponding operand
fetch. Only the most recent reader and the most recent writer of a register are
tracked; a register with two in-flight readers keeps only the younger one.

A row MUST be masked by the running bitmap every cycle, so a dependency
disappears the moment the instruction it names retires. Hazards MUST be resolved
at operand-fetch granularity inside the lanes, not by stalling issue: this is
what lets two independent vector instructions occupy the lanes at once, and it is
the whole reason the table is exported rather than kept private to the sequencer.

Two cases MUST stall acceptance outright instead, because they cannot be chained:
an instruction that reads no vector operand at all, if its row is non-empty; and
the slide cases enumerated in [[ARA-SLDU-001]].

## Per-unit instruction queues {#ARA-IQ-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ARA-INFLIGHT-001 origin=soc-workspace:hw/vendor/ara/hardware/include/ara_pkg.sv#L103,soc-workspace:hw/vendor/ara/hardware/src/ara_sequencer.sv#L300 origin-status=verbatim -->

Each of the 7 functional-unit slots ([[DEF-VFU-001]]) MUST have its own
instruction queue, and the sequencer MUST keep a counter per slot and refuse a
new instruction for a slot whose counter has reached that slot's depth. No queue
may exceed `MaxVInsnQueueDepth` = 4.

```text ndf:normative
VFU_Alu        4     integer ALU, integer reductions
VFU_MFpu       4     multiplier and FPU, FP reductions
VFU_SlideUnit  2     slides, and the inter-lane phase of every reduction
VFU_MaskUnit   1     mask logic, vcpop, vfirst, viota, vrgather, vcompress
VFU_LoadUnit   4     vector loads
VFU_StoreUnit  4     vector stores
VFU_None       1     scalar-result moves (vmv.x.s, vfmv.f.s)
Vaddrgen       4     the address generator's own queue, inside the VLSU
```

The mask unit's depth of 1 is a hard property of the design, not a tuning
choice: Ara is stated to work only at `MaskuInsnQueueDepth` = 1. Every masked
instruction runs on the mask unit ([[ARA-INFLIGHT-001]]), so back-to-back masked
instructions MUST serialize there regardless of how independent they are
([[ARA-MASKU-001]], [[CON-VPERF-001]]).

## `vl` and `vtype` are RVV's, not this tree's {#ARA-VL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 origin=soc-workspace:hw/vendor/ara/hardware/src/ara_dispatcher.sv#L645 origin-status=interpretation -->

The meaning of `vl`, `vtype`, `vstart`, `SEW`, `LMUL` and `vill`
([[DEF-SEW-001]], [[DEF-LMUL-001]]) MUST be taken from RVV 1.0
([[ISA-RVV-001]]). This tree MUST NOT restate them, and no clause here may be
read as redefining them.

What this projection does state is the legality bounds Ara enforces when it
decodes a `vsetvl`-family instruction, and the `VLMAX` it derives, because both
are properties of *this* build:

```text ndf:normative
SEW  <= ELEN                     vsew > log2(ELEN/8) sets vill
LMUL != LMUL_RSVD                the reserved encoding sets vill
log2(ELENB) + vlmul >= vsew      fractional LMUL too small for SEW sets vill
VLMAX = (VLEN/8 >> vsew) scaled by vlmul     VLEN 2048, ELEN 64
```

On any of the three legality violations above, Ara MUST write
`vtype = {vill:1, vsew:EW8, vlmul:LMUL_1}` and `vl = 0` rather than trap, and
MUST return the new `vl` on the response's `result` ([[ACC-RESP-001]],
[[ARA-CFG-001]], [[DEF-ELEN-001]]).

`vstart` MUST be cleared to zero by every vector instruction that completes
without an exception, and MUST NOT be cleared by a vector CSR access. It changes
otherwise only on an explicit CSR write and on a fault, where it names the
element the instruction stopped at ([[ACC-EXC-001]], [[VLSU-EXC-001]]).

## Slide unit {#ARA-SLDU-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ARA-INFLIGHT-001 origin=soc-workspace:hw/vendor/ara/hardware/src/sldu/sldu.sv#L6,soc-workspace:hw/vendor/ara/hardware/src/ara_sequencer.sv#L256 origin-status=interpretation -->

The slide unit ([[DEF-SLDU-001]]) MUST provide the inter-lane element path that
the lanes themselves do not have, and MUST therefore serve two unrelated duties:

- **Slides.** `vslideup` and `vslidedown` and their `vslide1*` forms, which move
  elements between lanes ([[DEF-SHUFFLE-001]]).
- **The inter-lane phase of every reduction.** `vredsum`..`vwredsum` execute on
  the integer ALU *and* the slide unit; `vfredusum`..`vfwredosum` on the FPU
  *and* the slide unit. The lanes reduce their own elements; the slide unit
  combines the per-lane partial results through a logarithmic tree, then returns
  the scalar to one lane.

Its datapath MUST be one element wide — `$bits(elen_t)` = 64 bits, as in a lane
([[ARA-LANE-001]]) — and its instruction queue MUST be 2 deep, the shallowest of
any multi-entry unit ([[ARA-IQ-001]]).

Slides MUST NOT be chained freely, and the sequencer MUST refuse to accept them
while the named hazards stand ([[ARA-HAZ-001]]):

```text ndf:normative
VSLIDEUP     stalls on hazards against vd, vs1 or vs2
VSLIDEDOWN   stalls on hazards against vs1 or vs2
```

`vslide1down` and `vslide1up` are covered by the same rule even though two
cycles of waiting would let them chain; the RTL records that as an unexploited
optimisation, not as a requirement.

## Element-layout reshuffle {#ARA-RESHUFFLE-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ARA-VL-001 origin=soc-workspace:hw/vendor/ara/hardware/src/ara_dispatcher.sv#L161,soc-workspace:hw/vendor/ara/hardware/src/ara_dispatcher.sv#L493 origin-status=interpretation -->

Ara stores a vector register's elements shuffled across lanes in an order that
depends on the element width it was written with ([[ARA-SHUFFLE-001]]). The
dispatcher MUST therefore remember, per architectural vector register, the EEW
its current contents were written with, and MUST physically rewrite a register
before an instruction reads or overwrites it at a different EEW.

The rewrite MUST be performed by injecting, into the normal instruction stream,
a `VSLIDEDOWN` with stride 0, unmasked, `LMUL_1`, `vstart` 0, and `vl` covering
the whole register — one injected operation per architectural register, in the
order `vd`, `vs2`, `vs1`. While injecting, the dispatcher MUST hold
`acc_resp.req_ready` low, so the accelerator port stalls and no new instruction
enters Ara ([[ACC-PORT-002]]).

Two consequences MUST be designed around rather than assumed away. A reshuffle
runs on the slide unit ([[ARA-SLDU-001]]), the narrowest unit in the machine, so
it costs on the order of a full register traversal. And it is triggered by
ordinary mixed-width code — a loop that writes `v1` at `e32` and later reads it
at `e16` pays it every time. The RTL already elides the cases it can prove
unnecessary: a destination written in full from `vstart` 0, and a source that is
the same register as another operand already being reshuffled.

## THMULTI floating-point divide and square root {#ARA-DIVSQRT-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ARA-FPU-001 origin=soc-workspace:hw/vendor/ara/hardware/src/lane/vmfpu.sv#L875,soc-workspace:hw/vendor/ara-patches/README.md#L18 origin-status=interpretation -->

Each lane's FPU MUST instantiate the T-Head C910 multi-format divide/square-root
unit — `fpnew_pkg::THMULTI` — as a `MERGED` unit with `LatFDivSqrt` = 3 pipeline
stages ([[ARA-FPU-001]]). The scalar core's FPU MUST use the same unit
([[CVA6-FPU-001]]).

**This is a change the SoC workspace makes to upstream Ara, not a property Ara ships
with.** Upstream hardcodes `DivSqrtSel = PULP`, the PULP/Lei "MVP" iterative
unit, in both fpnew instances; `hw/vendor/ara-patches/apply-divsqrt-thmulti.sh`
rewrites both at build time, because vendored IP is never edited by hand. Any
consumer of this projection MUST apply the same substitution, or it is
specifying a different circuit.

The reason is tooling, not arithmetic. The MVP unit's unrolled radix-2 iteration
network contains **structural false combinational loops** — 35 of them in this
SoC. Verilator reports `UNOPTFLAT`, yosys `CHECK` reports "found logic loop", and
OpenSTA cannot trace a timing arc through them, which makes every synthesis-level
timing number meaningless. Patching only one of the two instances is not enough;
the residual instance keeps its loops in the netlist. THMULTI is loop-free, is
fpnew's own default, and its only format gap is FP8 / FP8alt, which this
configuration does not implement ([[ISA-EXT-001]]).

Two facts MUST travel with this clause. The substitution is applied by both the
simulation and the synthesis flows, so on this point sim and synth agree — unlike
[[Q-002]]. And **its numerics are unverified**: the only firmware exercising the
patched design uses vector add, so a passing simulation shows the SoC still
elaborates and boots, not that `vfdiv` and `vfsqrt` produce correct results. A
directed test is required before the results are trusted ([[VER-DIVSQRT-001]],
[[Q-003]]). The unit is also the endpoint of the worst setup path in the
implemented design ([[CON-TIME-001]]).
