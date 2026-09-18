# SoC Integration Surface

The interface between the CVA6 + Ara complex and the SoC it sits in: the address
map it fetches and loads from, the crossbar that routes those accesses, how it
boots, how it terminates, and which pieces of a conventional RISC-V platform are
deliberately not there. The complex itself is [[ARCH-TOP-001]]; everything in
this file is the context around it, and the boundary between the two is drawn by
[[CHR-SCOPE-001]].

The memory map has one source of truth and it is a specification file, not RTL:
`hw/spec/variants/baseline_cva6.hjson`, from which `topgen-lite.py` generates
both the SystemVerilog package and the firmware header. Neither generated file
may be edited, and `make spec-check` enforces that in CI.

## Memory map and reset vector {#SOC-MAP-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=soc-workspace:hw/spec/variants/baseline_cva6.hjson#L21,soc-workspace:hw/rtl/soc/variants/baseline_cva6/cva6ara_soc_pkg.sv#L8
     origin-status=verbatim -->

The complex MUST see exactly four address regions, and every address decode in
the SoC MUST be built from the generated package rather than from literals
(`cva6ara_soc.sv:134-147`):

```text ndf:normative
region  base           size           bytes      kind          xbar idx
rom     0x0001_0000    0x0001_0000     64 KiB    ROM, on-chip     0
ram     0x8000_0000    0x0004_0000    256 KiB    RAM, on-chip     1
csr     0x4000_0000    0x0000_1000      4 KiB    MMIO, TL-UL      2
uart    0x4000_1000    0x0000_1000      4 KiB    MMIO, TL-UL      3

RESET_VECTOR = 32'h0001_0000            cva6ara_soc_pkg.sv:23
end address is exclusive; NrAXISlaves = 4
```

Base and size are 32-bit constants zero-extended to the 64-bit crossbar rule
type, so nothing in the map lies above 4 GiB even though `AxiAddrWidth` is 64.

The map is what makes CVA6's region rules coherent: ROM and RAM are both in the
cacheable set and the executable set, and the two MMIO regions are the
non-idempotent set ([[CVA6-REGION-001]]). ROM's membership of the cacheable set
is load-bearing rather than cosmetic — instruction fetch from an uncached ROM
cost a 5.6x CoreMark slowdown before it was added.

RAM at 256 KiB is the whole of the complex's writable memory. There is no DRAM
behind it ([[SOC-ABSENT-001]]), so the working set of any workload MUST fit,
and the linker script places the stack at the top of it.

## Crossbar configuration {#SOC-XBAR-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=SOC-MAP-001
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L115
     origin-status=verbatim -->

The four regions MUST be routed by one `axi_xbar` with a single slave port —
the complex's one outgoing AXI master ([[ARCH-AXI-001]]) — configured as:

```text ndf:normative
NoSlvPorts           1        (NrAXIMasters)
NoMstPorts           4        (NrAXISlaves)
NoAddrRules          4
MaxMstTrans          4
MaxSlvTrans          4
FallThrough          1'b0
LatencyMode          axi_pkg::CUT_MST_PORTS
PipelineStages       0
UniqueIds            1'b0
AxiIdWidthSlvPorts   AxiSocIdWidth = 5
AxiIdUsedSlvPorts    AxiSocIdWidth = 5
AxiAddrWidth         64
AxiDataWidth         AxiWideDataWidth = 32 * NrLanes = 64
```

`AxiDataWidth` here is the wide width and therefore moves with `NrLanes`
([[PRM-AXIDW-001]]); at the configuration of record it coincides with CVA6's
narrow 64 bits. The 5-versus-4 ID-width inconsistency inherited from upstream is
[[ARCH-AXI-002]] and [[Q-007]]; it does not affect routing, because the crossbar
is given `AxiSocIdWidth` consistently on both sides.

## Out-of-map access {#SOC-DEC-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L174,soc-workspace:docs/architecture/cva6ara-soc-top.md#L271
     origin-status=paraphrase -->

An access matching none of the four rules MUST return `DECERR`. The crossbar is
instantiated with `en_default_mst_port_i = '0`, so there is no default slave and
no silent absorption of a stray address.

That guarantee covers the *region* decode only, and one layer below it the
guarantee does not hold. Inside the two MMIO regions, `err_o` from the
OpenTitan `tlul_adapter_host` is dropped by the bridge, so an access to a bad
offset within the 4 KiB CSR or UART window returns garbage data instead of a bus
error ([[SOC-PERIPH-001]]). Firmware MUST NOT rely on a fault to detect a wrong
register offset, and any driver written against this SoC MUST treat an MMIO read
as unvalidated. The SoC workspace records the swallowing as a stated open risk
(`docs/architecture/cva6ara-soc-top.md:271-273`, [[Q-008]]).

## Boot {#SOC-BOOT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L420,soc-workspace:fw/hello_world/boards/cva6ara/start.S#L18
     origin-status=paraphrase -->

The hart MUST begin fetching at `RESET_VECTOR = 0x0001_0000`, the base of ROM.
The reset address reaches the core as a port value, not as a parameter —
`.boot_addr_i(64'(cva6ara_soc_pkg::RESET_VECTOR))` — so it is a property of this
integration and not of the core's configuration ([[ARCH-BOOT-001]]). The hart
identifier is tied to zero ([[ARCH-HART-001]]).

There is no boot ROM firmware and no first-stage loader. The program image is
placed directly into the `tc_sram` arrays by the lowRISC `memutil` DPI backdoor
before the model leaves reset (`hw/sim/Makefile:311-315`); the `tc_sram` patch
that exposes `simutil_memload` / `simutil_set_mem` exists for that purpose alone.
On silicon, ROM contents would have to arrive by some mechanism this integration
does not define.

The boot sequence the ROM image MUST perform, in order
(`fw/hello_world/boards/cva6ara/start.S`):

```text ndf:normative
:18-25   set gp (__global_pointer$) and sp (absolute load from a ROM literal --
         __stack_top is beyond `la`'s PC-relative reach from ROM)
:27-30   mstatus.FS <- 2'b11, mstatus.VS <- 2'b11        ("Ara is off at reset")
:32-42   copy .data from its ROM load address to RAM
:45-52   zero .bss
:58      call main
:63-70   write (a0 << 1) | 1 to 0x4000_000C, then wfi

link.ld:14-17   ROM 0x10000 / 64 K      RAM 0x80000000 / 256 K
```

The `mstatus` write is not optional bring-up hygiene: without it the first
vector instruction traps ([[ISA-STATE-001]]).

## Termination {#SOC-EXIT-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=SOC-BOOT-001
     origin=soc-workspace:hw/spec/blocks/csr.hjson#L51,soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L253
     origin-status=verbatim -->

A program MUST signal completion by writing the CSR block's `EXIT` register:

```text ndf:normative
cva6ara_csr, base 0x4000_0000, regwidth 32
  0x0  VERSION  ro   {MAJOR[23:16], MINOR[15:8], PATCH[7:0]}
  0x4  CTRL     rw   {SOFT_RST[1], GO[0]}
  0x8  STATUS   ro   {DONE[1], BUSY[0]}
  0xC  EXIT     rw   CODE[31:0], hwqe -- write (code << 1) | 1

exit_o = {31'b0, exit_code, exit_valid}          cva6ara_soc.sv:253
testbench convention:  if (exit_o[0]) $finish(exit_o >> 1)
```

`CTRL.SOFT_RST` has a register bit and no hardware behind it — the register
exists and the hardware ignores it (`docs/architecture/cva6ara-soc-top.md:262`).
Nothing MUST be built on it.

`exit_o` is cut from timing analysis as a quasi-static output
([[CON-FREQ-001]]), which is correct for its use and means the pin carries no
signoff timing guarantee.

## Interrupts {#SOC-IRQ-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L299,soc-workspace:hw/rtl/soc/variants/baseline_cva6/cva6ara_soc_pkg.sv#L19
     origin-status=verbatim -->

Interrupts MUST reach the hart as a flat two-bit vector OR-reduced onto a single
machine-mode external interrupt line:

```text ndf:normative
NUM_IRQS                  2
IRQ_UART_TX_WATERMARK     0
IRQ_UART_RX_WATERMARK     1

cva6ara_soc.sv:422    .irq_i({1'b0, |irq})     // {S-mode, M-mode}
```

There is no interrupt controller ([[SOC-ABSENT-001]]), so the OR-reduction
discards the source. Firmware that enables interrupts MUST disambiguate them by
reading `UART.INTR_STATE` rather than by inspecting a cause identifier.

The supervisor-mode external line is tied to zero. An S-mode kernel on this SoC
therefore MUST NOT expect to receive a device interrupt directly; every
interrupt is delivered to M-mode.

## Absent platform {#SOC-ABSENT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-NG-001
     origin=soc-workspace:hw/rtl/soc/cva6ara_system.sv#L150,soc-workspace:docs/architecture/cva6ara-soc-top.md#L256
     origin-status=paraphrase -->

The following are deliberately absent, and each is visible in the RTL as a
tie-off rather than as an omission:

```text ndf:normative
CLINT             none    cva6ara_system.sv:150-151  .ipi_i('0) .time_irq_i('0)
debug module      none    cva6ara_system.sv:152      .debug_req_i('0)
                          (CVA6's DebugEn is 1; the request line is tied off)
PLIC              none    flat OR into irq_i[0]     (SOC-IRQ-001)
DRAM controller   none    RAM is 256 KiB of on-chip tc_sram
real serial line  none    UART is a byte-stream interface, no baud/framing
CTRL.SOFT_RST     register only, no hardware
```

The consequences are architectural, not cosmetic. With no CLINT there is no
`mtime` and no `msip`: firmware MUST NOT use `rdtime` and MUST NOT expect a
timer interrupt. With the debug request tied low, the core's debug module
interface is unreachable however `DebugEn` is configured, so no external
debugger MAY be assumed. With no DRAM controller, [[SOC-MAP-001]]'s 256 KiB is
the entire writable address space of the complex.

## Peripheral and memory attachment {#SOC-PERIPH-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=SOC-MAP-001
     origin=soc-workspace:docs/architecture/cva6ara-soc-top.md#L80,soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L190
     origin-status=paraphrase -->

Each region MUST be attached by one of exactly two block shapes:

```text ndf:normative
ROM / RAM   cva6ara_axi_sram
              axi_atop_filter (AxiMaxWriteTxns 4)
                -> axi_to_mem (NumBanks 1)
                  -> tc_sram
            i_rom READ_ONLY=1 :190     i_ram READ_ONLY=0 :205

CSR / UART  cva6ara_axi_to_tlul
              axi_dw_converter (wide -> 32 b, AxiMaxReads 1)
                -> axi_to_mem (32 b)
                  -> tlul_adapter_host
                    -> generated reg_top
            i_csr_bridge :231   i_uart_bridge :274

UART        cva6ara_uart, byte-stream ports only, TX/RX fifo_v3 depth 16
              0x00 INTR_STATE  0x04 INTR_ENABLE  0x08 INTR_TEST
              0x0C TXDATA      0x10 RXDATA       0x14 STATUS
```

The `axi_atop_filter` in front of the memories is what keeps AXI atomics off the
SRAMs; the non-idempotent region rules are what keep CVA6's speculative and
atomic traffic off the two MMIO windows ([[CVA6-REGION-001]]). `AxiMaxReads = 1`
on the MMIO downsizer is a deliberate restriction against known
`axi_dw_converter` reordering behaviour and MUST NOT be raised without
re-qualifying that path.

The `tc_sram` instances are modelled in synthesis by FakeRAM2.0 ASAP7 macros.
Those macros MUST carry a byte write mask driven from `be_i`, because every
write path above drives one — the main RAM from `axi_to_mem`'s strobe, the
D-cache data array at `BYTE_ACCESS(1)`, Ara's register-file banks under an
element mask — and a macro without it writes whole words and corrupts the bytes
beside every sub-word store ([[D-0009]]). They still drop the reset, which no
instance uses.

So modelled, they are adequate for area, timing and place-and-route
([[CON-AREA-001]]) *and* byte-accurate. A functional claim about the synthesised
memories is therefore admissible, and what makes it so is [[VER-BOOT-001]]'s
program run against the netlist rather than against the RTL — the one reading
[[VER-SYNTH-001]] allows as evidence about the synthesized design. It stays as
narrow as that clause says: one program, boot to exit.

## The vendored ara_soc is a different SoC {#SOC-VARIANT-001}
<!-- ndf: kind=info level=may layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/sim/Makefile#L66,soc-workspace:hw/rtl/soc/cva6ara_hier_pkg.sv#L13
     origin-status=interpretation -->

Two SoC tops instantiate this complex in the SoC workspace, and only one of them is the
design of record.

`cva6ara_soc` is the design of record, with the map above. The vendored
`ara_soc`, which arrives with the Ara checkout, has a different address map, a
different peripheral set and a different exit convention. It is nonetheless the
top that most of the simulation flow runs on: `ara_tb_verilator` builds it, and
the two directed regressions execute there rather than on `cva6ara_soc`
([[VER-DEADLOCK-001]], [[VER-VFIRST-001]]). Performance figures carry the same
split — the same kernel measured on both tops differs by more than a factor of
two ([[CON-VPERF-001]]).

A third copy of the parameters exists in `cva6ara_hier_pkg.sv`, whose header is
marked ">>> ADAPT THESE <<<". The synthesis block wrappers read it, and it
carries the *vendored* `ara_soc` map rather than the one above. Numbers measured
through the hierarchical flow ([[CON-HIER-001]]) inherit that package, which is
a reason to read the block boundary rather than the memory map out of them.

Every measurement, every regression result and every cycle count in this tree
consequently names its top. One that does not name a top cannot be attributed.
