# Vector Load/Store Unit

L1 contracts and L2 mechanisms for Ara's path to memory: the AXI port it owns,
how the address generator turns a vector memory instruction into AXI
transactions, which access patterns exist, and how a faulting access is
reported. Projected from `vlsu.sv`, `addrgen.sv`, `vldu.sv`, `vstu.sv` and
`FUNCTIONALITIES.md` in the SoC workspace. What this unit does *not* do to CVA6's caches
is in [`memory.md`](memory.md).

## Vector memory access contract {#VLSU-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000 origin=soc-workspace:hw/vendor/ara/hardware/src/vlsu/vlsu.sv#L6,soc-workspace:hw/vendor/ara/hardware/src/ara.sv#L60 origin-status=interpretation -->

The VLSU ([[DEF-VLSU-001]]) MUST be the only path between the vector register
file ([[DEF-VRF-001]]) and memory. Every vector load and every vector store MUST
go through it, and no other part of Ara may issue a memory transaction.

Four properties MUST hold at this boundary:

- **One master.** The VLSU MUST drive Ara's single AXI master port
  ([[DEF-AXI-001]], [[ARCH-AXI-001]]), of width `AxiDataWidth` = 32 × `NrLanes`
  = 64 bits in this configuration ([[PRM-AXIDW-001]]).
- **Virtual addresses.** Every address MUST be translated by CVA6's Sv39 MMU
  over the accelerator port ([[ACC-MMU-001]]) whenever translation is enabled.
- **No scalar cache.** The VLSU MUST NOT read or write CVA6's data cache
  ([[MEM-BYPASS-001]]).
- **No concurrency guarantee.** The unit's own header states that there are no
  guarantees regarding concurrency and coherence with the scalar core's
  load/store unit. That statement MUST be treated as normative
  ([[MEM-COH-001]], [[MEM-ORD-001]]).

Loads and stores MUST be served by two independent units — a load unit on the
AXI read channel and a store unit on the write channel — sharing one address
generator ([[VLSU-ADDR-001]]).

## Ports {#VLSU-PORT-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=VLSU-001 origin=soc-workspace:hw/vendor/ara/hardware/src/vlsu/vlsu.sv#L49,soc-workspace:hw/vendor/ara/hardware/src/vlsu/vlsu.sv#L128 origin-status=verbatim -->

The VLSU MUST present exactly two processing-element ports to the sequencer, and
the index of each MUST be fixed:

```text ndf:normative
pe_req_ready_o[0] / pe_resp_o[0]   OffsetLoad    the vector load unit
pe_req_ready_o[1] / pe_resp_o[1]   OffsetStore   the vector store unit
```

Together with the slide and mask units these make up the four non-lane
processing elements of `NrPEs` = `NrLanes` + 4 ([[ARA-PE-001]]). The address
generator MUST NOT occupy a port of its own: it is driven from the same
`pe_req` broadcast and acknowledges separately over `addrgen_ack_o`.

Ara's AXI master MUST be registered by an `axi_cut` on all five channels before
it leaves the VLSU, which costs one cycle in each direction and is a deliberate
timing break on the longest wires in the complex ([[CON-SLEW-001]]).

## Address generation {#VLSU-ADDR-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=VLSU-001 origin=soc-workspace:hw/vendor/ara/hardware/src/vlsu/addrgen.sv#L628,soc-workspace:hw/vendor/ara/hardware/src/vlsu/addrgen.sv#L667 origin-status=paraphrase -->

One address generator MUST serve both the load and the store unit, driving the
AXI `AR` and `AW` channels. Every transaction it emits MUST use `BURST_INCR` and
`CACHE_MODIFIABLE`.

Its AXI-side state machine MUST implement these states, and the ordering
constraints they encode:

```text ndf:normative
AXI_ADDRGEN_IDLE                       waiting for an accepted vector mem op
AXI_ADDRGEN_WAITING_CORE_STORE_PENDING blocked while CVA6 has stores in flight
AXI_ADDRGEN_WAIT_TRANSLATION           blocked on a dTLB miss
AXI_ADDRGEN_AXI_DW_STORE_MISALIGNED    store misaligned to the AXI strobe width
AXI_ADDRGEN_REQUESTING                 emitting AR/AW and queueing to VLDU/VSTU
```

Three of those states MUST be understood as contracts rather than as
implementation detail:

- **Waiting for the scalar core.** Before emitting any address, the generator
  MUST stall while `core_st_pending_i` is asserted — that is, while CVA6 reports
  outstanding scalar stores and consistency mode is on. This is the Ara-side
  half of scalar/vector ordering, complementing the CVA6-side interlocks
  ([[ACC-ORDER-001]], [[ACC-CONS-001]], [[MEM-ORD-001]]).
- **Misaligned stores.** A store whose address is not aligned to the AXI strobe
  width MUST be re-issued with a reduced effective transfer size — the largest
  power-of-two byte count that keeps the beats aligned — because the store unit
  cannot shift data between the lanes and the bus. The cost is a narrower bus
  for the whole instruction.
- **One direction at a time.** The generator MUST NOT enqueue a read request
  while write requests are still pending in the queue it hands to the load and
  store units, or the reverse; it waits for that queue to drain before switching
  direction. A vector load and a vector store therefore MUST NOT be issued
  concurrently, however independent they are.

## Burst construction {#VLSU-BURST-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=VLSU-ADDR-001 origin=soc-workspace:hw/vendor/ara/hardware/src/vlsu/addrgen.sv#L855,soc-workspace:hw/vendor/ara/hardware/src/vlsu/addrgen.sv#L915 origin-status=interpretation -->

AXI bursts MUST be generated only for unit-stride accesses. Every other access
pattern MUST emit one single-beat transaction per element.

```text ndf:normative
unit-stride (VLE / VSE)   AWLEN/ARLEN = min(256, beats to the 4 KiB page end) - 1
                          size = the effective AXI data width
strided                   one transaction per element, LEN = 0, size = EEW
indexed                   one transaction per element, LEN = 0, size = EEW
```

An AXI transaction MUST NOT cross a 4 KiB page boundary. The generator clamps
the aligned end address to `…FFF` within the starting page and pre-computes the
next page's base, so a vector spanning pages becomes one burst per page. This
also keeps one transaction inside one translation ([[ACC-MMU-002]]).

The single-beat rule for strided and indexed accesses is the dominant
performance fact of this unit and MUST NOT be optimised away in analysis: an
`e64` strided vector of `vl` elements costs `vl` AXI transactions on a 64-bit
port, against `ceil(vl/8)` beats for the unit-stride form of the same data
([[CON-VPERF-001]]).

## Supported access patterns {#VLSU-OPS-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000 origin=soc-workspace:hw/vendor/ara/FUNCTIONALITIES.md#L9,soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L36 origin-status=verbatim -->

The VLSU MUST implement the following RVV 1.0 memory access patterns
([[ISA-RVV-001]]), at every EEW up to `ELEN` = 64 ([[DEF-ELEN-001]]):

```text ndf:normative
unit-stride            vle<eew>          vse<eew>
strided                vlse<eew>         vsse<eew>
indexed                vluxei / vloxei   vsuxei / vsoxei
fault-only-first       vle<eew>ff.v      --
segment, unit-stride   vlseg<nf>e        vsseg<nf>e
segment, strided       vlsseg<nf>e       vssseg<nf>e
segment, indexed       vluxseg / vloxseg vsuxseg / vsoxseg
whole-register         vl<nf>re<eew>.v   vs<nf>r.v
```

Segment operations MUST be present because `SegSupport` is `SegSupportEnable` in
this build, which instantiates the sequencer that expands each segment
instruction into per-field micro-operations ([[ARA-CFG-001]]). With that
parameter cleared the sequencer degenerates to a pass-through and Ara raises no
illegal-instruction fault in its place — a build without it is a different
design, outside this projection ([[CHR-SCOPE-002]]).

Ordered and unordered indexed forms are distinguished at decode but MUST NOT be
assumed to differ in the transaction order Ara emits ([[VER-RVV-001]]).

## Faults from vector memory access {#VLSU-EXC-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=VLSU-001 origin=soc-workspace:hw/vendor/ara/hardware/src/vlsu/addrgen.sv#L376,soc-workspace:hw/vendor/ara/hardware/src/vlsu/addrgen.sv#L239 origin-status=interpretation -->

A vector memory access MUST report faults through the address generator's
exception outputs, which Ara's dispatcher forwards to CVA6 on the accelerator
response ([[ACC-EXC-001]]).

```text ndf:normative
EEW-misaligned base address   ILLEGAL_INSTR, tval = 0, raised before any
                              AXI transaction is emitted, state -> IDLE
translation fault             the exception CVA6's MMU returned, unchanged
fault-only-first, element 0   reported as an ordinary fault
fault-only-first, element >0  no trap; vl is truncated to the faulting index
```

Alignment MUST be checked against the element width, not against the bus: an
address is misaligned when its low `log2(EEW/8)` bits are non-zero. Ara MUST
raise this itself and MUST NOT ask the MMU to — `mmu_misaligned_ex_o` is tied
low for exactly this reason ([[ACC-MMU-002]]).

On any fault the generator MUST also export the element index at which the
instruction stopped, so that `vstart` (for a trap) or `vl` (for a
fault-only-first load) names it ([[ARA-VL-001]]). Masked-off elements MUST NOT be
assumed to be exempt from these checks in the way RVV 1.0 requires — the RTL
records EEW misalignment and page faults on masked elements as an unresolved
limitation. Which way the RTL actually behaves is not established and is
[[Q-011]]; the two directed tests that would settle it are named there.
