# Glossary — CVA6 + Ara Vector CPU Complex

Terms of art used across this tree, in the spelling every clause uses. Terms
whose architectural meaning belongs to the RISC-V specifications are defined here
only as **this complex realizes them**; the specifications remain the authority
on what they mean ([[CHR-SCOPE-002]]).

## Ara {#DEF-ARA-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/README.md#L5,soc-workspace:hw/rtl/soc/cva6ara_system.sv#L215
     origin-status=paraphrase -->

**Ara** is the vector unit: a PULP-Platform RVV 1.0 vector processor, vendored at
`hw/vendor/ara`, instantiated once as `i_ara` inside the complex. It has no
instruction fetch and no architectural program counter; it receives decoded
32-bit vector instructions from the scalar core and returns results, exceptions
and floating-point flags to it ([[ACC-001]], [[ARA-CFG-001]]).

## CVA6 {#DEF-CVA6-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/Bender.yml#L13,soc-workspace:hw/vendor/ara/Bender.lock#L33
     origin-status=paraphrase -->

**CVA6** is the scalar host core: a 64-bit (`XLEN = 64`) in-order RISC-V
application core, instantiated once as `i_ariane`. In this complex it is not the
upstream OpenHW Group core but the **PULP fork**, pulled in as a Bender
dependency of Ara at revision `99eac9a6`, in the `cv64a6_imafdcv_sv39`
configuration ([[CVA6-CFG-001]]). It owns architectural sequencing: fetch,
decode, issue, address translation, commit, and all privileged state.

## Lane {#DEF-LANE-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/src/lane/lane.sv#L34
     origin-status=paraphrase -->

A **lane** is one replicated slice of Ara's vector datapath: a 64-bit datapath
with its own slice of the vector register file, its own operand queues, and its
own copy of the per-lane functional units. This complex has `NrLanes = 2`
([[ARA-LANE-001]]). The lane width is `ELEN` — 64 bits — so lane count and
element width are independent quantities.

## Vector register file (VRF) {#DEF-VRF-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/src/ara.sv#L75,soc-workspace:hw/syn/designs/cva6ara_soc/MEMORY-INVENTORY.md#L54
     origin-status=paraphrase -->

The **VRF (vector register file)** is the store of the 32 architectural vector
registers, striped across the lanes rather than held in one array: each lane owns
`VLEN / NrLanes` bits of every vector register ([[ARA-VRF-001]],
[[ARA-VRF-002]]). Here it totals 8 KiB and is realized as 16 single-port
**SRAM** macros from the **ASAP7** FakeRAM2.0 set. It is not addressable by the
scalar core.

## VLEN {#DEF-VLEN-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L27,soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/include/config_pkg.sv#L59
     origin-status=interpretation -->

**VLEN** is the RVV vector register length in bits — 2048 in this complex, so one
architectural vector register holds 2048 bits and the 32 of them hold 8 KiB
([[ARA-VRF-001]]).

**The name is overloaded, and the two meanings differ by a factor of 32 here.**
CVA6's own configuration struct also carries a field named `VLEN`, documented as
*"Virtual address Size (in bits)"* and set to 64 in the base package. A clause,
a review comment or a waveform naming `VLEN` MUST say which of the two it means;
this tree always means the vector register length unless it says
"CVA6 `cfg.VLEN`" ([[CVA6-MMU-001]]).

## ELEN {#DEF-ELEN-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/include/ara_pkg.sv#L17
     origin-status=verbatim -->

**ELEN** is the maximum size of a single vector element, in bits. In Ara it is a
package localparam fixed at 64 — *"Ara only supports vector elements up to 64
bits"* — not a configuration knob of this integration ([[ARA-CFG-001]],
[[ISA-RVV-001]]). It is also the width of a lane datapath and of one VRF word.

## SEW and EEW {#DEF-SEW-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/include/rvv_pkg.sv#L20
     origin-status=paraphrase -->

**SEW (selected element width)** is the element width the `vtype` CSR currently
selects; **EEW (effective element width)** is the width an individual operand of
an instruction is accessed at, which may differ from SEW for widening, narrowing
and indexed-memory instructions. The encodings this complex accepts are Ara's
`vew_e`: 8, 16, 32 and 64 bits, bounded above by ELEN ([[ARA-VL-001]]).

## LMUL {#DEF-LMUL-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/include/rvv_pkg.sv#L32
     origin-status=paraphrase -->

**LMUL (vector length multiplier)** is the `vtype` field that groups vector
registers so that one instruction operates on 1, 2, 4 or 8 of them, or on a
fraction 1/2, 1/4 or 1/8 of one. It multiplies the element count an instruction
touches; it does not change VLEN, the VRF size, or the number of architectural
vector registers ([[ARA-VL-001]]).

## Vector functional unit (VFU) {#DEF-VFU-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/include/ara_pkg.sv#L364
     origin-status=paraphrase -->

A **VFU (vector functional unit)** is one of the seven execution resources Ara's
sequencer schedules against: the integer **ALU**, the multiplier/**FPU** block,
the slide unit, the mask unit, the vector load unit, the vector store unit, and
the null unit `VFU_None`. The ALU and multiplier/FPU are replicated per lane; the
other four are global ([[ARA-PE-001]]). The FPU is an fpnew instance whose
divide/square-root sub-unit is the **THMULTI** design, computing fused
multiply-add (**FMA**) and multiply-accumulate (**MAC**) work at 64 bits per lane
per cycle ([[ARA-FPU-001]], [[ARA-DIVSQRT-001]]).

## VLSU {#DEF-VLSU-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/src/vlsu/vlsu.sv#L7
     origin-status=paraphrase -->

The **VLSU (vector load-store unit)** is Ara's memory subsystem: an address
generator, a vector load unit and a vector store unit behind Ara's single AXI
master port. It is the only path by which vector data reaches memory, and it does
not pass through the scalar core's data cache ([[VLSU-001]], [[MEM-BYPASS-001]]).

## SLDU {#DEF-SLDU-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/src/ara.sv#L581
     origin-status=paraphrase -->

The **SLDU (slide unit)** is the global VFU that moves elements *between* lanes:
vector slides, the inter-lane part of reductions, and gather-style permutations.
It exists because the element shuffle ([[DEF-SHUFFLE-001]]) makes any operation
that crosses lane boundaries a data-movement problem the lanes cannot solve
locally ([[ARA-SLDU-001]]).

## MASKU {#DEF-MASKU-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/src/masku/masku.sv#L8
     origin-status=paraphrase -->

The **MASKU (mask unit)** is the global VFU that computes on mask registers:
mask-logical operations, `vcpop.m`, `vfirst.m`, `viota`, the set-before/including/
after-first family, and vector gather. Its throughput is set by per-operation
parallelism constants rather than by the lane count alone ([[ARA-MASKU-001]]).

## Ara sequencer {#DEF-SEQ-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/src/ara_sequencer.sv#L7
     origin-status=paraphrase -->

The **Ara sequencer** is the unit that accepts a decoded vector instruction,
assigns it one of the 8 in-flight instruction slots, tracks its dependencies
against every other in-flight instruction, and dispatches per-PE requests. It is
Ara's ordering authority; it is not a scoreboard for architectural commit, which
stays with the scalar core ([[ARA-INFLIGHT-001]], [[ARA-HAZ-001]]).

## Dispatcher {#DEF-DISP-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/acc_dispatcher.sv#L14,soc-workspace:hw/vendor/ara/hardware/src/ara_dispatcher.sv#L7
     origin-status=interpretation -->

**Dispatcher** names two distinct units on the two sides of the accelerator port,
and a clause MUST say which:

- the **`acc_dispatcher`**, inside CVA6, which decides when a vector instruction
  may leave the scalar core, queues it, and returns its result to the scoreboard
  ([[ACC-ISSUE-001]], [[ACC-QUEUE-001]]);
- the **`ara_dispatcher`**, inside Ara, which decodes the 32-bit vector
  instruction word, owns the vector CSRs, and acknowledges back to CVA6
  ([[ACC-CSR-001]]).

## Operand queue {#DEF-OPQ-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/include/ara_pkg.sv#L922
     origin-status=paraphrase -->

An **operand queue** is a per-lane **FIFO** between the VRF banks and one operand
port of one functional unit, filled by the lane's operand requester and drained
by the unit. Each lane has nine of them, one per operand port that can be
outstanding at the same time ([[ARA-OPQ-001]]).

## Ara PE {#DEF-PE-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/src/ara.sv#L45
     origin-status=paraphrase -->

A **PE (processing element)** is one addressable destination of the Ara
sequencer's per-instruction requests. Ara has `NrPEs = NrLanes + 4`: the lanes,
plus the vector load unit, the vector store unit, the slide unit and the mask
unit — six of them in this configuration ([[ARA-PE-001]]). A PE is not a
thread and not a core; it is a scheduling endpoint.

## AXI, narrow and wide {#DEF-AXI-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L83
     origin-status=paraphrase -->

**AXI** is the only bus protocol in the complex. Two data widths coexist and the
tree names them consistently: the **narrow** port is the scalar core's, fixed at
`AxiNarrowDataWidth = 64` bits; the **wide** port is Ara's and the crossbar's, at
`AxiWideDataWidth = 32 * NrLanes` bits. At `NrLanes = 2` both are 64 bits wide
and the width converter between them is a pass-through in width but not in
latency ([[ARCH-AXI-001]], [[PRM-AXIDW-001]]). Behind the complex's single master
port the crossbar decodes four slaves: boot **ROM**, **RAM**, and two **MMIO**
blocks ([[SOC-MAP-001]]).

## Sv39 {#DEF-SV39-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/include/cv64a6_imafdcv_sv39_config_pkg.sv#L76
     origin-status=paraphrase -->

**Sv39** is the RISC-V page-based virtual-memory scheme with 39-bit virtual
addresses and three levels of page table. In this complex there is exactly one
**MMU** implementing it — CVA6's — with a 16-entry instruction **TLB** and a
16-entry data TLB, and Ara translates through it rather than owning one
([[CVA6-MMU-001]], [[ACC-MMU-001]]). No **PMP** entry exists alongside it
([[CVA6-PRIV-001]]).

## Invalidation filter {#DEF-INVAL-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/rtl/soc/cva6ara_system.sv#L195
     origin-status=paraphrase -->

The **invalidation filter** is `axi_inval_filter`, sitting on Ara's AXI write
path inside the complex. It observes write addresses and emits cache-line
invalidations towards CVA6's data cache when the software-visible enable
`acc_cons_en` is set. It is a snoop-and-invalidate helper, not a coherence
protocol: it carries no ownership state and repairs only the vector-writes /
scalar-reads direction ([[MEM-INVAL-001]], [[MEM-COH-001]]).

## Element shuffle {#DEF-SHUFFLE-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/include/ara_pkg.sv#L378
     origin-status=paraphrase -->

The **element shuffle** is the layout rule by which the elements of one vector
register are distributed across lanes and VRF words. Ara uses the RVV 0.9 style
striping with the striping distance `SLEN` equal to the lane width, 64 bits, so
consecutive elements of a given SEW land in different lanes and an element's lane
depends on its index *and* on SEW ([[ARA-SHUFFLE-001]]). It is a
microarchitectural layout, invisible to a program that stays within the
architectural vector state.

## trans_id {#DEF-TRANSID-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/include/ara/intf_typedef.svh#L10
     origin-status=paraphrase -->

A **`trans_id`** is CVA6's scoreboard entry index, carried out with a vector
instruction on the accelerator request and returned unchanged with its result,
its exception, and its floating-point flags. It is the only correlator between
the two cores: Ara returns no program counter and no instruction identity of its
own ([[ACC-RESP-001]], [[ACC-EXC-001]]).

## Write-through cache {#DEF-WT-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/include/cv64a6_imafdcv_sv39_config_pkg.sv#L74
     origin-status=paraphrase -->

A **write-through** cache propagates every store to memory as it is written,
holding no dirty line and needing no write-back on eviction. CVA6's data cache is
of this type (`config_pkg::WT`), which is what makes a scalar store visible to
Ara's separate AXI master once it has drained the write buffer — and what makes
the reverse direction, vector writes versus scalar reads, the hazard that needs
the invalidation filter ([[CVA6-CACHE-002]], [[MEM-ORD-001]]).

## RVV {#DEF-RVV-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/README.md#L6
     origin-status=paraphrase -->

**RVV** is the RISC-V "V" vector extension, version 1.0, of the unprivileged
**ISA**. It is the architecture Ara implements and the authority on vector
instruction semantics, `vtype`/`vl` behavior, and legality; this tree describes
how the complex implements RVV and does not restate it ([[ISA-RVV-001]],
[[ARA-VL-001]]).

## CVXIF {#DEF-CVXIF-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/include/cv64a6_imafdcv_sv39_config_pkg.sv#L24,soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/cva6.sv#L857
     origin-status=interpretation -->

**CVXIF (the CORE-V eXtension InterFace)** is CVA6's *other* coprocessor
interface, selected by `CvxifEn`. It is **not used in this complex**: the **RTL**
sets `CvxifEn = 0`, enables the accelerator port instead, and refuses to
elaborate with both — *"X-interface and accelerator port cannot be enabled at the
same time."* The term appears in this tree only to be excluded; the ports named
`cvxif_req_o` / `cvxif_resp_i` carry accelerator structs, and their names are the
reason the SoC workspace's own prose describes the wrong interface ([[ACC-PORT-001]],
[[D-0001]]).

## Accelerator port {#DEF-ACC-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/cva6.sv#L1587,soc-workspace:hw/rtl/soc/cva6ara_system.sv#L129
     origin-status=interpretation -->

The **accelerator port** is the CVA6-to-Ara coupling: the request/response struct
pair `cva6_to_acc_t` / `acc_to_cva6_t`, driven by CVA6's `acc_dispatcher` and
consumed by `ara_dispatcher`, carrying the vector instruction word, two scalar
operands, the rounding mode, the `trans_id`, the memory-ordering flags, and the
shared-MMU channel. It is enabled by `EnableAccelerator`, which this
configuration derives from `RVV = 1` ([[ACC-PORT-001]], [[ACC-PORT-002]]).

## CSR, and the CSR block {#DEF-CSR-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L243,soc-workspace:hw/spec/blocks/csr.hjson#L21
     origin-status=interpretation -->

**CSR** names two unrelated things in this design, and a clause MUST make clear
which:

- a RISC-V **control and status register** — `vtype`, `vl`, `mstatus`, `fflags` —
  read and written by `csr` instructions and, for the vector ones, owned by
  `ara_dispatcher` ([[ACC-CSR-001]], [[ISA-STATE-001]]);
- the SoC's **CSR block**, `cva6ara_csr`: a 4 KiB memory-mapped TL-UL peripheral
  at `0x4000_0000` holding `VERSION`, `CTRL`, `STATUS` and `EXIT`, next to the
  **UART** block ([[SOC-MAP-001]], [[SOC-EXIT-001]]).

The two are addressed by different mechanisms and share only the acronym.
