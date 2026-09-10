# ISA Conformance Surface

What architectural surface the CVA6 + Ara complex presents in the `cva6ara_soc`
`baseline_cva6` configuration, and where the evidence for that surface stops.
The substance is the CVA6 configuration package, the SoC's overrides of it, Ara's
`ara_pkg`, and the firmware build flags; the RISC-V unprivileged, privileged and
vector specifications remain the authority on what any of these names mean.

## ISA surface of record {#ISA-CONF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000
     origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/include/cv64a6_imafdcv_sv39_config_pkg.sv#L13,soc-workspace:fw/gemm/Makefile#L27
     origin-status=paraphrase -->

The complex MUST present RV64IMAFDC with the "V" vector extension, Sv39 paging
and all three privilege modes. The configuration target is
`cv64a6_imafdcv_sv39`; the flags that make up the surface are:

```text ndf:normative
XLEN            64                                     config pkg :13
RVF / RVD       1 / 1   (re-asserted by the SoC override)   :17, :94-95
RVC             1                                           :25
RVA             1                                           :28
RVV             1       (CVA6ConfigVExtEn)                  :31
RVS / RVU       1 / 1   -> M / S / U                        :119-120
MmuPresent      1       (Sv39)                              :76
RVZicntr        1  RVZihpm 1  PerfCounterEn 1               :114-115, :72
XF16            1       (flipped on by the SoC override)    cva6ara_soc.sv:318-322

firmware        -march=rv64gcv -mabi=lp64d                  fw/gemm/Makefile:25-29
```

The XF16 flag is set at the SoC boundary, not in the configuration package: the
package leaves it 0 and `gen_usr_cva6_config()` drives it from
`FPUSupport[3]`. Anything read from the package alone MUST be re-checked against
that function before it is quoted ([[CVA6-FPU-001]]).

Vector state, vector instruction semantics and the `vl`/`vtype` model are the
vector specification's, not this tree's ([[ARA-VL-001]]); the vector CSRs are
implemented in Ara's dispatcher rather than in CVA6's `csr_regfile`
([[ACC-CSR-001]]).

## Vector extension surface {#ISA-RVV-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000
     origin=soc-workspace:hw/vendor/ara/README.md#L6,soc-workspace:hw/vendor/ara/FUNCTIONALITIES.md#L7
     origin-status=paraphrase -->

The vector extension MUST be RVV version 1.0. Two of its parameters are fixed by
the implementation rather than chosen per configuration:

```text ndf:normative
ELEN   64    hard-coded, not a parameter    ara_pkg.sv:17, FUNCTIONALITIES.md:7
VLEN   2048  a parameter, set to 2048       cva6ara_soc.sv:27, hw/sim/Makefile:51
```

`ELEN = 64` is a ceiling on the largest single vector element, and Ara states it
as a constant of the design rather than a configurable: an element width above
64 bits MUST NOT be assumed available at any `NrLanes` or `VLEN`
([[DEF-ELEN-001]], [[ARA-CFG-001]]). `VLEN` is configurable and its exploration
range is [[PRM-VLEN-001]]; at the configuration of record the architectural
vector register file is 32 registers of 2048 bits ([[ARA-VRF-001]]).

The implemented instruction surface is the one `FUNCTIONALITIES.md` enumerates:
unit-stride, strided, indexed, fault-only-first, every segment flavour and
whole-register memory access ([[VLSU-OPS-001]]), with the arithmetic surface
bounded by the FPU format configuration in [[ARA-FPU-001]]. Where that file and
the vector specification disagree, the specification defines the instruction and
this configuration simply does not implement it.

## Absent architecture {#ISA-EXT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-NG-001
     origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/include/cv64a6_imafdcv_sv39_config_pkg.sv#L29,soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L324
     origin-status=verbatim -->

The following are absent from the configuration of record and MUST NOT be
presented as available:

```text ndf:normative
RVB     (Zba/Zbb/Zbs bit manipulation)   0    config pkg :29
RVH     (hypervisor)                     0                :30
RVZiCond                                 0                :32
XF16ALT / XF8 / XF8ALT / XFVec           0                :19-22
CvxifEn                                  0                :24
NrPMPEntries    8 in the package, 0 after the SoC override    cva6ara_soc.sv:324
FPUSupport (Ara)  FPUSupportHalfSingleDouble = 6'b111000        cva6ara_soc.sv:30
                  -> FP64 / FP32 / FP16 only; no FP8, no FP8alt, no bfloat
DOTP unit                                DISABLED         vmfpu.sv:868
```

Two of these carry consequences beyond a missing mnemonic.

`NrPMPEntries = 0` removes physical memory protection entirely. A program
running in S-mode or U-mode MUST be confined by Sv39 translation alone
([[CVA6-MMU-001]], [[CVA6-PRIV-001]]); there is no second mechanism behind it.

`CvxifEn = 0` is not merely an absent extension — it is the flag that decides
which of two mutually exclusive coupling mechanisms CVA6 builds. This complex
uses the accelerator port, and any description of it as CVXIF-coupled is wrong
([[ACC-PORT-001]], [[D-0001]]).

## Floating-point and vector state enable {#ISA-STATE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=soc-workspace:fw/hello_world/boards/cva6ara/start.S#L27
     origin-status=paraphrase -->

Both extension-state fields reset to Off. Software MUST write them before it
executes its first floating-point or vector instruction:

```text ndf:normative
mstatus.FS  bits [14:13]   <- 2'b11 (Dirty)
mstatus.VS  bits [10:9]    <- 2'b11 (Dirty)
```

The boot code does this as its third action, before any `.data` copy, and its
comment states the reason plainly: Ara is off at reset
(`fw/hello_world/boards/cva6ara/start.S:27-30`, [[SOC-BOOT-001]]). Firmware that
skips the write MUST expect an illegal-instruction trap on the first vector
instruction, not silent scalar execution.

## Specification-version provenance {#ISA-VER-001}
<!-- ndf: kind=info level=may layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/vendor/ara/README.md#L6,soc-workspace:fw/gemm/Makefile#L27
     origin-status=interpretation -->

One of the three architecture authorities this tree defers to is pinned in
the SoC workspace and two are not.

The vector extension is pinned: Ara's README names RVV version 1.0 and links the
ratified tag. The base unprivileged specification and the privileged
architecture carry no version anywhere in the repository — not in the
configuration package, not in the SoC top, not in the design documents, not in
the firmware build. What exists instead is a configuration *name*
(`cv64a6_imafdcv_sv39`) and a compiler flag (`-march=rv64gcv`), and the flag
carries no version suffixes, so the revision actually assembled against is
whichever the toolchain defaults to on the machine that built the firmware.

This is a provenance hole rather than a design choice: nothing about the RTL
depends on it, but a question that turns on a specification revision — which
`vsetvl` encodings are reserved, when a CSR field became WARL, what a given
revision requires of `mstatus.VS` — cannot be answered from this repository, and
so cannot be answered from this tree either. Clauses here consequently cite RVV
1.0 by version and cite the base and privileged architectures by name only.
Closing it needs a decision recorded outside the projection boundary
[[CHR-SCOPE-002]] describes, not a reading of the RTL. [[Q-012]] tracks it
and names what the determination costs.

## Conformance evidence {#ISA-CONF-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002
     origin=soc-workspace:hw/sim/Makefile#L66,soc-workspace:hw/vendor/ara-patches/README.md#L42
     origin-status=interpretation -->

[[ISA-CONF-001]] and [[ISA-RVV-001]] state what the configuration *claims*. They
are configuration facts read out of parameter packages, and they MUST NOT be
restated as conformance results.

The evidence that exists today is:

```text ndf:normative
model        Verilator 5.044 (pinned, AGENTS.md:58)
             ara_tb_verilator  on the vendored ara_soc   (make sim)
             cva6ara_tb_verilator on cva6ara_soc           (make sim-cva6ara)
workloads    hello_world, fw/gemm, fw/attention, fw/vec_axpy, CoreMark x1
checks       program exit code; bit-exact vector-vs-scalar cross-check
             inside a single workload, compiled from the same source
directed     make test-masku (11 variants), make test-vle8ff
             -- both on ara_tb_verilator, not on cva6ara_soc
```

The evidence that does not exist is the kind that establishes conformance: there
is **no ISA-level co-simulation** — no Spike or other reference model is wired
into any flow — no architectural test suite, no RVV compliance suite, no formal
proof, no UVM environment, and no cocotb testbench for this complex
(`hw/tb/tb_cva6ara_soc/Makefile` is a delegating wrapper around the Verilator
full-system flow and says so in its own header).

A bit-exact vector-versus-scalar cross-check compares two compilations of one
kernel against each other. It establishes that the kernel computes what the
scalar reference computes; it establishes nothing about instructions the kernel
does not execute, and nothing about either path being architecturally correct.
Statements that this complex is RV64GCV-conformant MUST NOT be made from the
evidence above. [[VER-RVV-001]] and [[VER-SCALAR-001]] state what would have to
run instead; [[Q-006]] tracks the gap.
