# Scalar Host — CVA6 as Configured

The scalar core of the complex: the configuration of record, its issue and commit
width, its caches, its MMU, its privilege surface, and the region rules the SoC
overrides into it. Projected from
`hw/vendor/ara/hardware/deps/cva6/core/include/cv64a6_imafdcv_sv39_config_pkg.sv`,
its `build_config_pkg.sv` derivation, and `gen_usr_cva6_config()` in
`hw/rtl/soc/cva6ara_soc.sv`. Upstream CVA6 internals this integration merely
inherits are out of scope ([[CHR-SCOPE-002]]).

## Configuration of record {#CVA6-CFG-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-000
     origin=soc-workspace:hw/sim/Makefile#L70,soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/include/cv64a6_imafdcv_sv39_config_pkg.sv#L13
     origin-status=paraphrase -->

The scalar core MUST be CVA6 in the `cv64a6_imafdcv_sv39` configuration, selected
by the Bender target of the same name, and reaching the core through **three**
composition stages. A clause MUST quote a parameter from the stage that finally
sets it:

1. the **base package** `cv64a6_imafdcv_sv39_config_pkg.sv`, which builds a
   `config_pkg::cva6_user_cfg_t`;
2. the **SoC override** `gen_usr_cva6_config()`, which rewrites the AXI widths,
   every floating-point format enable, the PMP entry count and all three region
   rule sets before the config leaves `cva6ara_soc` (cva6ara_soc.sv:312-354);
3. the **derivation** `build_config_pkg::build_config()`, which computes the
   dependent fields — issue ports, writeback ports, fetch width — from the
   overridden user config (cva6ara_soc.sv:360).

The base values that survive stages 2 and 3 unchanged:

```text ndf:normative
XLEN                 64      config_pkg:13     RVC   1              config_pkg:25
NrCommitPorts        2       config_pkg:15     RVA   1              config_pkg:28
SuperscalarEn        0       config_pkg:86     RVB   0              config_pkg:29
NrScoreboardEntries  8       config_pkg:58     RVH   0              config_pkg:30
MmuPresent           1       config_pkg:76     RVV   1              config_pkg:31
RVS 1 / RVU 1        M,S,U   config_pkg:119    RVZiCond 0           config_pkg:32
RVZicntr 1 / RVZihpm 1       config_pkg:114    CvxifEn  0           config_pkg:24
PerfCounterEn        1       config_pkg:72     XFVec    0           config_pkg:109
NOCType   NOC_TYPE_AXI4_ATOP config_pkg:135    AxiBurstWriteEn 0    config_pkg:148
DebugEn              1       config_pkg:147    MaxOutstandingStores 7  config_pkg:146
```

`RVV = 1` is what makes this complex a vector machine: `build_config` derives
`EnableAccelerator = CVA6Cfg.RVV`, and that single bit instantiates the
accelerator dispatcher, adds the accelerator writeback port, and enables the
shared-MMU channel ([[ACC-001]], [[ACC-PORT-001]]).

## Issue, commit and writeback {#CVA6-ISSUE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000
     origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/include/build_config_pkg.sv#L52,soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/cva6.sv#L1925
     origin-status=interpretation -->

The scalar core MUST be **single-issue and in-order**:

```text ndf:normative
SuperscalarEn        0                          config_pkg:86
NrIssuePorts         1   (SuperscalarEn ? 2 : 1) build_config_pkg:52
NrCommitPorts        2                          config_pkg:15
NrScoreboardEntries  8                          config_pkg:58
NrRgprPorts          2   (SuperscalarEn ? 4 : 2) build_config_pkg:97
NrWbPorts            5   (4 + the accelerator)   build_config_pkg:24,99
```

Single issue in this complex is **not** a free configuration choice. CVA6 asserts
`!(SuperscalarEn && EnableAccelerator)` and fails elaboration with *"Accelerator
is not supported by superscalar pipeline"*, so as long as Ara is attached the
core MUST remain at `NrIssuePorts = 1`. A design-space exploration that widens
issue MUST be treated as removing the vector unit, not as a parameter change
([[PRM-LANES-001]], [[CHR-SCOPE-002]]).

Two commit ports against one issue port means retirement, not execution, is the
wide end: at most one instruction enters the 8-entry scoreboard per cycle and up
to two leave it. The fifth writeback port exists only because
`EnableAccelerator` is set; it is the port over which Ara's results re-enter the
scoreboard ([[ACC-RESP-001]]).

## Fetch width {#CVA6-FETCH-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=CVA6-ISSUE-001
     origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/include/build_config_pkg.sv#L167
     origin-status=paraphrase -->

The frontend MUST fetch 32 bits per cycle and MUST extract up to 2 instructions
from that fetch:

```text ndf:normative
FETCH_WIDTH      = SuperscalarEn ? 64 : 32          = 32   build_config_pkg:167
INSTR_PER_FETCH  = FETCH_WIDTH / (RVC ? 16 : 32)    = 2    build_config_pkg:169
FETCH_ALIGN_BITS = $clog2(FETCH_WIDTH / 8)          = 2    build_config_pkg:168
```

`INSTR_PER_FETCH = 2` is a consequence of RVC being enabled, not of issue width:
two *compressed* instructions fit one 32-bit fetch, while issue remains one
instruction per cycle ([[CVA6-ISSUE-001]]). Turning RVC off would halve it to 1
and change nothing about issue.

## Pipeline stages as the RTL instantiates them {#CVA6-PIPE-001}
<!-- ndf: kind=info level=may layer=L2 status=draft since=0.1 refines=CVA6-CFG-001
     origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/cva6.sv#L708,soc-workspace:docs/report/report.tex#L424
     origin-status=interpretation -->

`cva6.sv` instantiates these stage modules, and no other structure names a
pipeline depth:

```text
i_frontend      frontend       cva6.sv:708
i_id_stage      id_stage       cva6.sv:734
i_issue_stage   issue_stage    cva6.sv:864
i_ex_stage      ex_stage       cva6.sv:967
i_commit_stage  commit_stage   cva6.sv:1117
i_csr_regfile   csr_regfile    cva6.sv:1164
i_controller    controller     cva6.sv:1309
```

**"Six-stage" is prose, not RTL.** The SoC workspace's report describes the core that way;
the RTL enumerates no stage count, and the module list above is five stages plus
two non-stage units — a CSR file and a flush controller. The number of clock
cycles an instruction spends between fetch and commit additionally depends on
`NrLoadPipeRegs`, `NrStorePipeRegs` and cache behavior ([[CVA6-CACHE-002]]), so a
stage count taken from the report is not a latency this tree can be held to. This
clause records the structure that exists and declines to name a depth
([[D-0002]]).

## Caches {#CVA6-CACHE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000
     origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/include/cv64a6_imafdcv_sv39_config_pkg.sv#L43,soc-workspace:hw/syn/designs/cva6ara_soc/MEMORY-INVENTORY.md#L52
     origin-status=paraphrase -->

The scalar core MUST have two private L1 caches and no L2:

```text ndf:normative
I$   4096 B   4-way   128 b line     config_pkg:43,44,45
D$   8192 B   4-way   256 b line     config_pkg:46,47,48
```

They MUST be realized as single-port SRAM macros: 4 x `64 x 128` for the I$ data
array, 4 x `64 x 256` for the D$ data array, and 4 x `64 x 47` plus 4 x `64 x 46`
for the tag arrays (MEMORY-INVENTORY.md:52-56). The D$ line width of 256 b = 32 B
is also the granularity of the invalidation filter's line address
([[MEM-INVAL-001]]).

Neither cache is shared with the vector unit. Ara's traffic never enters the D$
([[MEM-BYPASS-001]]), and Ara has no instruction stream to fetch, so the I$ serves
the scalar core alone.

## Write-through store path {#CVA6-CACHE-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=CVA6-CACHE-001
     origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/include/cv64a6_imafdcv_sv39_config_pkg.sv#L74,soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/include/cv64a6_imafdcv_sv39_config_pkg.sv#L56
     origin-status=paraphrase -->

The data cache MUST be of type `config_pkg::WT` — write-through — with:

```text ndf:normative
DCacheType             config_pkg::WT     config_pkg:74
WtDcacheWbufDepth      8                  config_pkg:56
MaxOutstandingStores   7                  config_pkg:146
NrLoadBufEntries       2                  config_pkg:62
NrLoadPipeRegs         1                  config_pkg:60
NrStorePipeRegs        0                  config_pkg:61
DcacheFlushOnFence     0                  config_pkg:50
```

Write-through is the property the scalar-to-vector ordering argument rests on: a
committed scalar store holds no dirty line, so it becomes visible to Ara's
independent AXI master once it has drained the 8-entry write buffer, with at most
7 stores outstanding at a time. This tree MUST NOT extend that argument to the
opposite direction — a vector write is not made visible to the scalar core by the
cache type, only by the invalidation filter ([[MEM-ORD-001]], [[MEM-COH-001]],
[[ACC-ORDER-001]]).

## Branch prediction {#CVA6-BP-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=CVA6-FETCH-001
     origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/include/cv64a6_imafdcv_sv39_config_pkg.sv#L64
     origin-status=paraphrase -->

The frontend MUST carry these predictor structures, and no others:

```text ndf:normative
RASDepth     2      return address stack        config_pkg:64
BTBEntries   32     branch target buffer        config_pkg:65
BHTEntries   128    branch history table        config_pkg:66
```

A return-address stack of 2 bounds correctly-predicted call nesting at two
levels, which is a scalar-code property only: vector instructions are issued
non-speculatively from the top of the scoreboard and are never on a mispredicted
path ([[ACC-ISSUE-001]]).

## Address translation {#CVA6-MMU-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000
     origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/include/cv64a6_imafdcv_sv39_config_pkg.sv#L162
     origin-status=paraphrase -->

The complex MUST contain exactly one MMU, CVA6's, implementing Sv39:

```text ndf:normative
MmuPresent        1      config_pkg:76
InstrTlbEntries   16     config_pkg:162
DataTlbEntries    16     config_pkg:163
UseSharedTlb      0      config_pkg:164
SharedTlbDepth    64     config_pkg:165   (unused while UseSharedTlb = 0)
cfg.VLEN          64     config_pkg:82    virtual address width, not RVV VLEN
```

Ara MUST translate through this MMU over the accelerator port's `acc_mmu_*`
channel rather than owning a TLB ([[ACC-MMU-001]], [[ACC-MMU-002]]), so the
16-entry data TLB is shared between all scalar and all vector accesses and is a
contention point neither core can size independently.

`SharedTlbDepth = 64` MUST NOT be quoted as a structure of this design: the
shared TLB is disabled, and the field is inert. `cfg.VLEN = 64` is the virtual
address width and has nothing to do with the vector register length of 2048
([[DEF-VLEN-001]]).

## Privilege and protection {#CVA6-PRIV-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000
     origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/include/cv64a6_imafdcv_sv39_config_pkg.sv#L119,soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L324
     origin-status=interpretation -->

The core MUST implement all three privilege modes — `RVS = 1` and `RVU = 1` on
top of M-mode (config_pkg:119-120) — and MUST provide **no** physical memory
protection. The base package asks for 8 PMP entries
(`CVA6ConfigNrPMPEntries = 8`, config_pkg:70); `gen_usr_cva6_config()` overrides
it to `cfg.NrPMPEntries = 0`. The override is the value that reaches the core, so
software MUST NOT expect a programmable PMP region, and the machine-mode memory
protection surface of this complex is empty ([[ISA-EXT-001]], [[CHR-NG-001]]).

Supervisor mode is present and usable — Sv39 translation is real
([[CVA6-MMU-001]]) — but the SoC provides no timer and no external interrupt
controller, so an operating system running here has no CLINT-based time source
([[SOC-ABSENT-001]]).

## Scalar floating point {#CVA6-FPU-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L318,soc-workspace:hw/vendor/ara/hardware/include/ara_pkg.sv#L48
     origin-status=interpretation -->

The scalar FPU's format enables MUST be taken from Ara's `FPUSupport` enum, not
from the base package. `gen_usr_cva6_config()` assigns every one of them from the
bits of `FPUSupport`, whose bit order is `{RVVD, RVVF, RVVH, RVVHA, RVVB, RVVBA}`
and whose value here is `FPUSupportHalfSingleDouble` = `6'b111000`:

```text ndf:normative
cfg.RVD     <- FPUSupport[5] = 1     FP64      cva6ara_soc.sv:320
cfg.RVF     <- FPUSupport[4] = 1     FP32      cva6ara_soc.sv:319
cfg.XF16    <- FPUSupport[3] = 1     FP16      cva6ara_soc.sv:318   base was 0
cfg.XF16ALT <- FPUSupport[2] = 0     bfloat16  cva6ara_soc.sv:321
cfg.XF8     <- FPUSupport[1] = 0     FP8       cva6ara_soc.sv:322
XFVec        = 0                     scalar only, no packed-SIMD FP  config_pkg:109
```

**`XF16` is flipped from 0 to 1 by the override.** The base package sets
`CVA6ConfigF16En = 0` (config_pkg:18); the SoC turns half precision on so that
the scalar and vector units agree on the format set. A clause quoting the scalar
FP surface MUST quote the override, and a clause quoting `XF16 = 0` from the base
package states something that never reaches the core ([[ISA-EXT-001]]).

Vector floating point is Ara's and is configured separately ([[ARA-FPU-001]]).
Both fpnew instances — the scalar one in `fpu_wrap.sv` and the per-lane ones in
`vmfpu.sv` — carry the same build-time divide/square-root substitution
([[ARA-DIVSQRT-001]], [[D-0007]]).

## Memory region rules {#CVA6-REGION-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=CVA6-CACHE-001
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L326,soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L345
     origin-status=paraphrase -->

The core's three region-rule sets MUST come from `gen_usr_cva6_config()`, built
from the generated memory-map package and never from address literals:

```text ndf:normative
NrNonIdempotentRules  2   CSR_BASE/CSR_SIZE, UART_BASE/UART_SIZE   cva6ara_soc.sv:326-332
NrExecuteRegionRules  2   ROM_BASE/ROM_SIZE, RAM_BASE/RAM_SIZE     cva6ara_soc.sv:334-340
NrCachedRegionRules   2   ROM_BASE/ROM_SIZE, RAM_BASE/RAM_SIZE     cva6ara_soc.sv:345-351
```

Each set replaces the base package's, which describes a different machine
(3 execute rules including a 0x0 page, and 1 cached rule covering RAM only,
config_pkg:140-145). The override MUST be read as the whole rule set, not as an
addition to it.

Two of these carry design intent that a reader MUST NOT undo:

- **The MMIO windows are non-idempotent.** Marking the CSR and UART blocks
  non-idempotent keeps speculative and atomic traffic off peripherals that have
  side effects on read ([[SOC-PERIPH-001]]).
- **The boot ROM is cacheable, and deliberately so.** With ROM outside the cached
  set, every instruction fetch from ROM bypasses the I-cache; the SoC workspace measured
  a 5.6x CoreMark slowdown before adding the rule (issues #47/#57). ROM is also
  in the executable set, so the reset vector is fetchable ([[ARCH-BOOT-001]]).

No rule covers an address outside the four mapped regions, so an access outside
them is neither cacheable nor executable and is answered by the crossbar with a
decode error ([[SOC-DEC-001]], [[SOC-MAP-001]]).
