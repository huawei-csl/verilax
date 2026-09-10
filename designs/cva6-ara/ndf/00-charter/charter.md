# Charter — CVA6 + Ara Vector CPU Complex

Intent, goals, non-goals, and the projection boundary of this tree. The complex
is `cva6ara_system` as instantiated by the SoC workspace's `cva6ara_soc`, variant
`baseline_cva6`; the substance is the RTL and configuration packages listed
under `sources.authoritative` in [`../ndf.yaml`](../ndf.yaml), with the SoC workspace's
prose cited only where it carries rationale a source file does not.

## Intent {#CHR-000}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1
     origin=soc-workspace:hw/rtl/soc/cva6ara_system.sv#L20,soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L24
     origin-status=interpretation -->

The complex is **one single-issue, in-order RV64 scalar core with one coupled
long-vector unit**, executing the instruction stream of a single hart. The
scalar core is CVA6 in the `cv64a6_imafdcv_sv39` configuration
([[CVA6-CFG-001]]); the vector unit is Ara at `NrLanes = 2`, `VLEN = 2048`,
`ELEN = 64`, holding an 8 KiB vector register file ([[ARA-CFG-001]],
[[ARA-VRF-001]]). Both sit in one clock domain behind one AXI master port
([[ARCH-TOP-001]], [[ARCH-CLK-001]], [[ARCH-AXI-001]]).

Ara is not an autonomous core. It has no instruction fetch, no architectural
program counter, and no privilege state of its own: every vector instruction it
executes is issued to it by CVA6 after that instruction has reached the top of
CVA6's scoreboard, and its result and its exception return to CVA6's scoreboard
under the same `trans_id` ([[ACC-001]], [[ACC-ISSUE-001]], [[ACC-RESP-001]]).
Address translation is CVA6's ([[ACC-MMU-001]]). What the two cores do **not**
share is a data cache: Ara's memory traffic leaves on its own AXI port and never
enters CVA6's D-cache ([[MEM-BYPASS-001]], [[MEM-COH-001]]).

## Goals {#CHR-GOAL-001}
<!-- ndf: kind=arch level=should layer=L0 status=draft since=0.1
     origin=soc-workspace:docs/adr/0002-vector-core-ara.md#L24,soc-workspace:docs/adr/0002-vector-core-ara.md#L32
     origin-status=paraphrase -->

The complex SHOULD achieve:

1. RVV 1.0 vector execution attached to an RV64GC host, from **open-source RTL
   and open-source EDA only** — the sourcing posture ADR-0002 pins for the whole
   project, which is why Ara was adopted rather than written
   ([[ISA-RVV-001]], [[ISA-CONF-001]]).
2. **One configuration carried end to end** — the same `NrLanes = 2`,
   `VLEN = 2048` point simulated, synthesized and placed
   ([[D-0006]], [[VER-SYNTH-001]]), with the lane count and vector length left
   as the two declared exploration axes ([[PRM-LANES-001]], [[PRM-VLEN-001]]).
3. Vector throughput measurable against the scalar host **on the same SoC**, so
   that a reported speedup is a property of this complex and not of two
   different memory systems ([[CON-VPERF-001]]).
4. Physical closure of the flat top at the 10 ns target on ASAP7
   ([[CON-FREQ-001]], [[CON-AREA-001]]).

## What the complex is {#CHR-SCOPE-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1
     origin=soc-workspace:hw/rtl/soc/cva6ara_system.sv#L129,soc-workspace:hw/rtl/soc/cva6ara_system.sv#L215
     origin-status=paraphrase -->

The projected unit is the module `cva6ara_system` and its five children:

```text ndf:normative
i_ariane            cva6                 cva6ara_system.sv:129   scalar host
i_ariane_axi_dwc    axi_dw_converter     cva6ara_system.sv:169   narrow 64 b -> wide
i_axi_inval_filter  axi_inval_filter     cva6ara_system.sv:195   D$ invalidation snoop
i_ara               ara                  cva6ara_system.sv:215   vector unit
i_system_mux        axi_mux              cva6ara_system.sv:252   2 slave ports -> 1 master
```

Its boundary is: one AXI master port out; `clk_i` and `rst_ni` in;
`boot_addr_i`, `hart_id_i` and a 2-bit `irq_i` in. The CVA6-to-Ara accelerator
port and Ara's MMU channel are **internal** to this boundary and cross no module
port of `cva6ara_system` ([[ACC-PORT-001]]).

Everything outside that module — the crossbar, ROM, RAM, the CSR and UART TL-UL
blocks — is **context**. It is projected only where it constrains the complex:
the memory map the region rules are built from ([[SOC-MAP-001]],
[[CVA6-REGION-001]]), the reset vector driven into `boot_addr_i`
([[ARCH-BOOT-001]], [[SOC-BOOT-001]]), the decode error an out-of-map access
returns ([[SOC-DEC-001]]), and the machine-level resources the SoC does not
provide at all ([[SOC-ABSENT-001]]).

## The projection boundary {#CHR-SCOPE-002}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/Bender.lock#L33,soc-workspace:docs/adr/0002-vector-core-ara.md#L40
     origin-status=interpretation -->

This tree projects the SoC workspace's **configuration and integration** of CVA6 and Ara.
It MUST NOT be read as a specification of upstream Ara, or of CVA6 in general.

A clause here MUST state something this integration fixes: a parameter the SoC workspace
sets, an override it applies through `gen_usr_cva6_config()`, a build-time patch
it carries, a module it instantiates and wires, or a number measured on the
resulting design. A fact that would hold for **any** Ara at any lane count, or
for **any** CVA6 in any configuration, belongs to the upstream projects — Ara at
`ab4158aeeb552a5b6f9aebed7fca0e51aa003534` and the PULP CVA6 fork at
`99eac9a649001bdf5b8f9da52e0ca73d5c48db1c` — and MUST NOT be restated here as if
this tree owned it. Restating it would create a second, unmaintained copy of a
contract that moves when the pin moves.

Where a contract this tree **does** own needs an upstream mechanism that is not
projected — an internal handshake inside a vendored unit, a queue discipline this
integration merely inherits — the gap MUST be recorded as an `open/Q-*` item and
the clause MUST cite it. An invented mechanism is forbidden: it cannot be checked
against the RTL, and it cannot be corrected when upstream changes. [[Q-010]]
tracks which upstream internals are candidates for later projection; [[D-0004]]
records this boundary as a decision, and [[D-0002]] records the companion rule
that the RTL, not the SoC workspace's prose, is what gets projected.

Two consequences follow, and both are load-bearing:

1. **Layer depth is not uniform.** L0 and L1 cover the whole complex; L2 exists
   only where the SoC workspace pins a mechanism — the lane and VRF structure it
   parametrizes ([[ARA-VRF-002]], [[ARA-LANE-001]]), the `acc_dispatcher`
   coupling it wires ([[ACC-QUEUE-001]]), the VLSU port it exposes
   ([[VLSU-PORT-001]]), the SoC map it generates ([[SOC-XBAR-001]]). Absence of
   an L2 clause is a statement of boundary, not an omission.
2. **The boundary moves only with the pins.** Raising the Ara submodule pin or
   the Bender lock revision can turn an upstream fact into a configured one, or
   invalidate a patch this tree cites ([[ARA-DIVSQRT-001]]). A pin change MUST
   therefore be treated as a change to this tree's inputs and recorded in
   `NDF_changes.md`.

## Non-goals {#CHR-NG-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L421,soc-workspace:hw/rtl/soc/cva6ara_system.sv#L152
     origin-status=interpretation -->

The complex MUST NOT be relied on for any of the following. Each is absent from
the RTL, not merely unexercised:

1. **Multicore.** One hart, `hart_id_i` tied to `'0`, one AXI master into the
   SoC (`NrAXIMasters = 1`). There is no second scalar core, no inter-hart
   interrupt, and no shared-memory synchronization across harts
   ([[ARCH-HART-001]], [[SOC-ABSENT-001]]).
2. **Hardware coherence.** CVA6's write-through D-cache and Ara's AXI master are
   not kept coherent by hardware. The `axi_inval_filter` snoops Ara's write
   channel and pushes invalidation addresses into the D-cache; that is a
   one-directional repair of one hazard, not a coherence protocol ([[MEM-COH-001]], [[MEM-INVAL-001]], [[D-0008]]).
3. **A second clock or voltage domain.** One `clk_i`, one asynchronous
   active-low `rst_ni`, one `create_clock`. No DVFS, no clock domain crossing,
   no power gating ([[ARCH-CLK-001]], [[CON-FREQ-001]]).
4. **Debug.** `debug_req_i` is tied to `'0` at the complex boundary and no debug
   module exists in the SoC, although CVA6's own `DebugEn` is 1
   ([[SOC-ABSENT-001]]).
5. **CVXIF.** `CvxifEn = 0`. The ports named `cvxif_req_o` / `cvxif_resp_i`
   carry accelerator structs, and CVA6 refuses to elaborate with both mechanisms
   enabled. Any specification of this complex written against the CVXIF contract
   describes an interface that is not present ([[ACC-PORT-001]], [[D-0001]]).
6. **Physical memory protection.** `NrPMPEntries` is overridden from 8 to 0, so
   no PMP region exists to program ([[CVA6-PRIV-001]], [[ISA-EXT-001]]).
