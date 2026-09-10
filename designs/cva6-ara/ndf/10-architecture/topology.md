# Top-Level Architecture

The CPU complex `cva6ara_system`: what it contains, what crosses its boundary, and
the clock, AXI, hart and boot contracts that hold for all of it. Projected from
`hw/rtl/soc/cva6ara_system.sv` and the parameters `hw/rtl/soc/cva6ara_soc.sv`
binds into it.

## The complex {#ARCH-TOP-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=soc-workspace:hw/rtl/soc/cva6ara_system.sv#L20,soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L376
     origin-status=paraphrase -->

The complex MUST consist of exactly one scalar core, exactly one vector unit, and
the AXI glue between them and the SoC:

```text ndf:normative
i_ariane            cva6                one scalar host
i_ara               ara                 one vector unit
i_ariane_axi_dwc    axi_dw_converter    narrow 64 b -> wide, AxiMaxReads 2
i_axi_inval_filter  axi_inval_filter    on Ara's write path, MaxTxns 4
i_system_mux        axi_mux             2 slave ports -> 1 master port
```

The scalar host is [[CVA6-CFG-001]]; the vector unit is [[ARA-CFG-001]]. Every
parameter that sizes the two is bound at the SoC and passed in:
`NrLanes`, `VLEN`, `OSSupport`, the four Ara feature enums, and the fully built
`CVA6Cfg` struct. The complex MUST NOT be parametrized independently of the SoC
that instantiates it; the configuration of record is one point in that parameter
space ([[D-0006]]).

Two data paths leave the cores and one leaves the complex. The scalar core's
narrow AXI master goes through the width converter; Ara's wide AXI master goes
through the invalidation filter; the mux joins them into the single master port
([[ARCH-AXI-001]]). The accelerator port and Ara's MMU channel connect the two
cores **inside** this boundary and appear on no port of `cva6ara_system`
([[ACC-PORT-001]], [[ACC-MMU-001]]).

## Clock and reset {#ARCH-CLK-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L49,soc-workspace:hw/syn/designs/cva6ara_soc/constraint.sdc#L35
     origin-status=interpretation -->

The complex MUST run on a single clock and a single reset:

- one clock input `clk_i`, driving the scalar core, the vector unit, every lane,
  and all AXI glue, with one `create_clock` of period 10000 ps in the sign-off
  constraints ([[CON-FREQ-001]]);
- one asynchronous, active-low reset input `rst_ni`, shared by both cores and
  declared a false path (`set_false_path -from [get_ports rst_ni]`).

There MUST be no clock domain crossing inside the complex, and therefore no
synchronizer on any signal between the scalar core and the vector unit: the
accelerator port, the MMU channel and the invalidation path are all synchronous
single-cycle interfaces in one domain. A future second clock domain would
invalidate the timing model of every interface clause in this tree
([[CHR-NG-001]]).

## AXI ports {#ARCH-AXI-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L83,soc-workspace:hw/rtl/soc/cva6ara_system.sv#L169
     origin-status=paraphrase -->

The complex MUST present **one** AXI master port to the SoC, aggregating two
internal masters:

```text ndf:normative
AxiNarrowDataWidth  = 64                 scalar core port      cva6ara_soc.sv:83
AxiWideDataWidth    = 32 * NrLanes = 64  Ara port, xbar width  cva6ara_soc.sv:38,86
AxiAddrWidth        = 64                                       cva6ara_soc.sv:39
AxiUserWidth        = 1                                        cva6ara_soc.sv:40
```

The scalar core's narrow port MUST reach the wide domain through
`axi_dw_converter` with `AxiMaxReads = 2`. Ara MUST drive exactly one AXI master
port, of the wide width; it has no second port and no separate instruction path.
The `axi_mux` MUST have `NoSlvPorts = 2` with all five channel spill registers
enabled (`SpillAr`, `SpillR`, `SpillAw`, `SpillW`, `SpillB`), and its slave order
MUST be `{ara_axi_req_inval, ariane_axi_req}` — the scalar core on slave port 0,
Ara on slave port 1.

At `NrLanes = 2` the narrow and wide widths are numerically equal, so the width
converter is a pass-through in width but not in latency or in outstanding-read
capacity. A clause that reasons about vector memory bandwidth MUST take the width
from `32 * NrLanes` and not from the equality that happens to hold here
([[PRM-AXIDW-001]], [[VLSU-PORT-001]]).

## AXI ID widths {#ARCH-AXI-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ARCH-AXI-001
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L87,soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L99
     origin-status=interpretation -->

ID widths MUST follow the arithmetic the SoC computes:

```text ndf:normative
AxiIdWidth      = 5                                   cva6ara_soc.sv:41  (parameter)
NrAXIMasters    = 1                                   cva6ara_soc.sv:68
AxiSocIdWidth   = AxiIdWidth - $clog2(NrAXIMasters)   = 5   cva6ara_soc.sv:87
AxiCoreIdWidth  = AxiSocIdWidth - 1                   = 4   cva6ara_soc.sv:88
```

Both core-side channel families — `ariane_axi_*` and `ara_axi_*` — MUST be built
from `axi_core_id_t`, 4 bits wide; the `system_*` family leaving the complex MUST
be built from `axi_id_t`, 5 bits wide. The mux consumes exactly the one bit of
difference to encode which of its two slave ports a transaction came from, which
is why `AxiCoreIdWidth` is `AxiSocIdWidth - 1` and not a free parameter.

**The value handed to the scalar core's configuration disagrees with the structs
it is wired to.** `gen_usr_cva6_config()` sets `cfg.AxiIdWidth = AxiIdWidth = 5`,
while the AXI channel types the same SoC passes into that core carry 4-bit IDs,
and `cva6ara_system` is instantiated with `.AxiIdWidth(AxiCoreIdWidth)`. The
structs are what is on the wire, so the core-side ID field MUST be read as 4 bits
wide. The disagreement is benign in this configuration only because of what the
core drives: its cache adapters form IDs as `{'0, arb_idx}` with at most bit 1
set, so every emitted ID fits in 4 bits and the truncation loses leading zeros
only. It is inherited verbatim from upstream `ara_soc` and is recorded, not
repaired, as [[Q-007]].

## Single hart {#ARCH-HART-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L421,soc-workspace:hw/rtl/soc/cva6ara_system.sv#L38
     origin-status=interpretation -->

The complex MUST present exactly one RISC-V hart. Its identity arrives on the
port `hart_id_i`, `HartIdWidth = 4` bits wide, and the SoC MUST drive it with
`'0`, so `mhartid` reads 0.

`hart_id_i` being a port and not a constant is the one multi-instance
affordance in the complex: a top that instantiated several of them would give
each a different value, and `HartIdWidth` bounds how many can be distinguished
before upper instances alias onto lower ones. The SoC of record instantiates one
([[CHR-NG-001]]), so no clause in this tree may assume a second hart, an
inter-hart interrupt, or hart-to-hart memory ordering ([[SOC-ABSENT-001]]).

## Boot address {#ARCH-BOOT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L420,soc-workspace:hw/rtl/soc/variants/baseline_cva6/cva6ara_soc_pkg.sv#L23
     origin-status=interpretation -->

The reset vector MUST enter the complex on the input port `boot_addr_i`, 64 bits
wide, and MUST NOT be compiled into it. The SoC drives it with
`64'(cva6ara_soc_pkg::RESET_VECTOR)` = `0x0000_0000_0001_0000`, the base of the
boot ROM ([[SOC-MAP-001]], [[SOC-BOOT-001]]).

Two consequences are normative for this tree. A clause MUST NOT quote the reset
address as a property of the scalar core; it is a property of the SoC that drives
the port, and the memory map that fixes it is generated from
`hw/spec/variants/baseline_cva6.hjson`. And because the same generated package
supplies `ROM_BASE` both to this port and to the cacheable and executable region
rules, a change to the map MUST be propagated to both or the core will fetch its
first instruction from a region it does not consider executable
([[CVA6-REGION-001]]).
