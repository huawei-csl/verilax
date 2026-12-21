# Verification / Acceptance Criteria

What would have to be run to accept the CVA6 + Ara complex, and what has
actually been run. These are not the same set, and this file is written so the
difference is legible: each criterion states the test, then states its current
status, and "no such test exists" is a status like any other.

What the missing tests would run against is specified beside this file, in
[`model.md`](model.md): what a reference model must be ([[VER-REF-001]]), the
configuration and comparison it is held to ([[VER-CFG-001]]), and where the
programs come from ([[VER-CORPUS-001]]) — all under [[D-0004]]'s boundary.

Two conditions recur and are stated once here. The whole verification surface is
one Verilator 5.044 model plus directed firmware — there is no ISA co-simulation,
no architectural test suite, no formal proof, no UVM environment, and no cocotb
testbench for this complex ([[ISA-CONF-002]]). And two of the three directed
regressions that do exist run on the *vendored* `ara_soc` top rather than on the
design of record ([[SOC-VARIANT-001]]), so they have never executed against the
integration this tree describes.

## RVV 1.0 conformance {#VER-RVV-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none
     verifies=ISA-RVV-001,ISA-CONF-002
     origin=soc-workspace:hw/vendor/ara/FUNCTIONALITIES.md#L3
     origin-status=interpretation -->

A differential test MUST execute every vector instruction the configuration
claims to implement on `cva6ara_tb_verilator` and on an independent RVV 1.0
reference model, from equivalent initial architectural state, and compare after
each instruction: the architectural vector register state, `vl`, `vtype`,
`vstart`, `vxrm`, `vxsat`, `fflags`, the ordered memory events, and the fault
outcome. Coverage MUST span every element width the configuration accepts
(8, 16, 32 and 64 bits, [[DEF-SEW-001]]), every `LMUL` setting including the
fractional ones, a non-zero `vstart`, and the tail and mask policies. Every
access pattern in [[VLSU-OPS-001]] MUST appear, fault-only-first and the segment
forms included, because those are where the implementation and the specification
have the most room to differ.

**No such test exists.** No reference model is wired into any flow; the strongest
evidence today is bit-exactness between a vector kernel and a scalar reference
compiled from the same C source, inside `fw/gemm` and `fw/attention`. That checks
the kernel, not the instruction set: it exercises the handful of instructions
GCC chose, and it compares the implementation against another compilation rather
than against the architecture. [[Q-006]].

## Scalar conformance {#VER-SCALAR-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none
     verifies=ISA-CONF-001,ISA-CONF-002
     origin=soc-workspace:docs/benchmarks/coremark-2026-07-07.md#L42
     origin-status=interpretation -->

The scalar host MUST be checked against an RV64GC reference the same way, and
the check MUST include the parts of the surface no current workload touches:
Sv39 translation and its page faults ([[CVA6-MMU-001]]), the S-mode and U-mode
privilege transitions ([[CVA6-PRIV-001]]), the counters `RVZicntr` and `RVZihpm`
enable, and the atomics of RVA.

**No such test exists, and the untested part is larger than it looks.** The
scalar evidence is `fw/hello_world` (bit-identical at 7,625 cycles / 3,751
instret) and one iteration of the CoreMark workload (458,583 cycles, 2.18
iterations per million cycles on `cva6ara_soc`, cached RAM, cold cache; not a
CoreMark score). Neither is a conformance test.

More pointedly, no firmware on the `cva6ara` board ever writes `satp` or leaves
machine mode: `start.S` sets up registers, enables FP and vector state, copies
`.data`, zeroes `.bss` and calls `main`, all in M-mode ([[SOC-BOOT-001]]). Sv39
translation, the S/U privilege surface, and — with `NrPMPEntries` overridden to 0
([[ISA-EXT-001]]) — the absence of any protection behind it, have therefore never
been exercised on this SoC at all.

## Reduction deadlock regression {#VER-DEADLOCK-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none
     verifies=ARA-INFLIGHT-001
     origin=soc-workspace:hw/vendor/ara-patches/README.md#L117,soc-workspace:hw/sim/Makefile#L260
     origin-status=paraphrase -->

`make -C hw/sim test-masku` MUST pass all eleven `fw/ara_deadlock_test` variants,
and a hang MUST be reported as a failure rather than as a timeout to be
re-tried — the 120 s timeout in the target exists precisely because the failure
mode is a hang.

T11 is the true reproducer: a mask-compare loop with a `vredsum.vs` epilogue,
which GCC generates from ordinary auto-vectorized code. CVA6 dispatches ahead, so
the reduction enters the VALU instruction queue while earlier results are still
in flight; the unpatched pin re-initialises reduction sequencing state as soon as
the next instruction to issue is a reduction, corrupts the inter-lane reduction
handshake, and deadlocks the core — CVA6's commits stop at a loop `vle32.v` and
the model spins forever. The fix gates re-initialisation on
`result_queue_cnt_d == '0`. T11 MUST hang the pristine pin and MUST exit SUCCESS
with `0001-ara-masku-valu-fixes-ianfield-fork.patch` applied; a regression that
only checks the patched build proves nothing, because T1-T10 pass either way.

**Status: passing, on the wrong top.** The target builds `ara_tb_verilator`
(`hw/sim/Makefile:66`), so it runs the vendored `ara_soc` at NrLanes=2 /
VLEN=2048 — not `cva6ara_soc`. The dispatch behaviour that triggers the bug is
CVA6's ([[ACC-ISSUE-001]]) and is common to both tops, but the regression has
never executed against the design of record and MUST be re-targeted.

## vfirst.m directed test {#VER-VFIRST-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none
     verifies=ISA-RVV-001,ARA-INFLIGHT-001
     origin=soc-workspace:hw/vendor/ara-patches/README.md#L150,soc-workspace:hw/sim/Makefile#L280
     origin-status=paraphrase -->

`make -C hw/sim test-vle8ff` MUST pass phases P1, P2, P3, P4, P6 and P7 and the
full index sweep, and the sweep MUST compare the returned index exactly:

```text ndf:normative
index sweep   0, 1, 15, 16, 17, 31, 32, 33, 100, 255
each phase is its own ELF -- the failure is stateful, so phases
cannot share a binary
```

Two independent defects are under test, and they fail differently.

(A) **Stranded operands.** `vfirst.m` ended the instruction the moment it found
its first set bit, leaving the source-mask operand words the lanes were still
delivering for the rest of `vl` unacknowledged in the per-lane MASKU operand
queue. The next mask instruction consumed them as its own input: the first mask
sequence a program runs is correct and every later one is wrong, and with enough
accumulated residue the mask unit deadlocks. A test that runs one mask sequence
per program MUST NOT be counted as covering this.

(B) **An `lzc` off-by-one** in the index accumulator, under-reporting by
`floor(idx/16)` — measured 16->15, 17->16, 31->30, 32->30, 33->31, 100->94,
255->240. This one is silent: the program terminates normally with a wrong
answer, which is why the exact-index requirement above is not optional.

The fix removes the early exit, so `vfirst.m` now always takes
`ceil(vl / VfirstParallelism)` MASKU cycles at `VfirstParallelism = 16`
([[ARA-MASKU-001]]) — the cost `vcpop.m` already paid.

**Status: passing, on the wrong top, and unreported upstream.** Like
[[VER-DEADLOCK-001]] it runs on `ara_tb_verilator`. Both defects are in the
pinned upstream RTL and neither has been reported to the Ara project
(#H104), so a submodule bump MUST re-verify rather than assume the fix
survived. The patch under test is also the one that is not applied in synthesis
([[VER-SYNTH-001]]).

## Divide and square-root numerics {#VER-DIVSQRT-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation
     verifies=CVA6-FPU-001,ISA-RVV-001
     origin=soc-workspace:hw/vendor/ara-patches/README.md#L42
     origin-status=verbatim -->

A directed `rv64gcv` test MUST compare `vfdiv`, `vfrdiv`, `vfsqrt`, `vfrec7`,
`vfrsqrt7` and the scalar `fdiv` / `fsqrt` results against an IEEE-754 reference
at every format the configuration implements (FP16, FP32, FP64 —
[[ISA-EXT-001]]), and MUST include the cases an iterative unit gets wrong
independently of its normal path: signed zeros, infinities, quiet and signalling
NaNs, subnormal inputs and outputs, and every rounding mode. The `fflags` each
case raises MUST be compared, not only the result value.

**No such test exists, and the unit under it was swapped.**
`apply-divsqrt-thmulti.sh` replaces `DivSqrtSel = PULP` with `THMULTI` — the
T-Head C910 unit — in **both** fpnew instances: Ara's per-lane `vmfpu.sv:875`
and CVA6's scalar `fpu_wrap.sv:539` ([[ARA-DIVSQRT-001]], [[D-0007]]). Patching
only one leaves the other's false combinational loops in the netlist, so the
swap is all-or-nothing and it changes the scalar core's arithmetic as well as
the vector unit's.

The only evidence behind it is that `fw/hello_world` still passes, and the SoC workspace
states in its own patch registry exactly what that is worth: hello_world
"exercises only vector *add*, not FP div/sqrt — so a sim 'PASS' confirms the SoC
still elaborates and boots with the new unit, **not** that div/sqrt results are
correct."

Two things MUST NOT be mistaken for verification here. THMULTI's only format gap
is FP8 and FP8alt, which this configuration does not implement — that argument
establishes the swap is *structurally* admissible and says nothing about
numerics. And the substituted unit holds the worst setup path
([[CON-TIME-001]]), so it is the best-characterised block in the design for
timing and the least characterised for correctness. [[Q-003]].

## Coherence and invalidation {#VER-COH-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none
     verifies=MEM-COH-001
     origin=soc-workspace:hw/vendor/ara/hardware/src/vlsu/vlsu.sv#L7
     origin-status=paraphrase -->

A test MUST show both halves of the invalidation contract, because only one of
them is a guarantee.

Positive: a cache line written by Ara and subsequently read by CVA6 through its
data cache MUST return the new value while `acc_cons_en` is set, with the
`axi_inval_filter` snooping Ara's write channel and pushing the address into the
D$ ([[MEM-INVAL-001]]). The test MUST cross the filter's own limits — its line
width is 32 bytes and it tracks at most 4 transactions — so it MUST include more
than four concurrent invalidating writes and a write that is not line-aligned.

Negative: with `acc_cons_en` clear, or under an access pattern the filter does
not cover, stale data MUST be observable. There is no hardware coherence in this
complex, and a test suite that only demonstrates the positive case invites the
reader to infer one. Ara's own VLSU header states the position: there are no
guarantees regarding concurrency and coherence with the scalar core's load/store
unit.

**No such test exists.** Every measured workload to date keeps its scalar and
vector working sets disjoint, so the filter has never been stressed.

## Scalar/vector ordering interlocks {#VER-ORD-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none
     verifies=ACC-ORDER-001,MEM-ORD-001
     origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/acc_dispatcher.sv#L118
     origin-status=paraphrase -->

A test MUST exercise each of the three issue interlocks in CVA6's accelerator
dispatcher separately, and MUST show the ordering they buy:

```text ndf:normative
(1) an ACCEL instruction while the dispatcher is not ready
(2) a scalar LOAD  with an in-flight accelerator store        (acc_cons_en only)
(3) a scalar STORE with any in-flight accelerator load/store  (acc_cons_en only)
```

For (2) and (3) the scalar access MUST observe the vector access's effect, and
the matching negative test with `acc_cons_en` clear MUST show the interlock
absent — the two conditional interlocks are the only ordering mechanism between
the scalar and vector memory paths, and Ara does not go through CVA6's data cache
at all ([[MEM-BYPASS-001]]).

**No such test exists.** [[MEM-ORD-001]] additionally has no mechanism clause
below it, so there is currently nothing at L2 for this criterion to check
against.

## Boot to exit {#VER-BOOT-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation
     verifies=SOC-BOOT-001,SOC-MAP-001,ISA-STATE-001
     origin=soc-workspace:hw/sim/Makefile#L340
     origin-status=paraphrase -->

`make -C hw/sim sim-cva6ara` MUST fetch from `0x0001_0000`, run `start.S` through
its five steps, enter `main`, and terminate by writing `(code << 1) | 1` to the
CSR `EXIT` register at `0x4000_000C`, which the harness reads out of `exit_o`
([[SOC-EXIT-001]]). `fw/hello_world` MUST exit with code 0.

**Status: passing.** 7,625 cycles / 3,751 instret on `cva6ara_tb_verilator`, with
the ELF side-loaded through the `memutil` DPI backdoor.

This is the only end-to-end check the design of record has, and it MUST NOT be
read as more than one. It confirms that the SoC elaborates, that the map decodes,
that the boot sequence and the `mstatus` enables work, and that one program
reaches its exit path. It exercises vector *add* and nothing else in the vector
unit.

## Simulation and synthesis must be the same design {#VER-SYNTH-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none
     verifies=ARA-CFG-001,CVA6-CFG-001
     origin=soc-workspace:hw/vendor/ara-patches/README.md#L204
     origin-status=verbatim -->

The RTL that is simulated and the RTL that is synthesized MUST be the same RTL,
and the applied patch set MUST be recorded in the build artifacts of both.

**They are not the same, and the divergence is undetectable from either
artifact.** All patches here are build-time transforms; the vendored IP is never
edited by hand. Of the five that touch this complex:

```text ndf:normative
                                   hw/sim   synth   form
apply-divsqrt-thmulti.sh            yes      yes    idempotent script
apply-dispatcher-np2-loopbreak.sh   yes      yes    idempotent script
0001-ara-masku-valu-fixes-...       yes      NO     git patch
0002-ara-masku-vfirst-fixes         yes      NO     git patch
```

The synthesis source generator applies only the two idempotent *scripts* and
otherwise reads whatever the shared Ara working tree happens to hold. So a netlist built after a
simulation build contains the patches and one built from a pristine checkout does
not — the result depends on build order, not on any recorded configuration.

The consequences are concrete. Patch 0002 adds a flop (`vfirst_found_q`) and
changes MASKU control ([[ARA-MASKU-001]]); the SoC workspace records that the existing
place-and-route results predate it and that nothing was re-synthesized for it.
Every figure in [[CON-FREQ-001]], [[CON-AREA-001]] and [[CON-POWER-001]]
therefore describes a netlist whose `vfirst.m` behaviour differs from the
simulated design's, and [[VER-VFIRST-001]]'s passing result describes a design
that was never synthesized.

Until one patch set drives both paths, a simulation result MUST NOT be cited as
evidence about the synthesized design, and a timing or area result MUST NOT be
cited as evidence about the simulated one. [[Q-002]].

## Coverage statement {#VER-COV-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit
     verifies=CHR-SCOPE-002 -->

Every `level=must` L1 contract inside this tree's projection boundary MUST be
either the target of a `verifies=` edge or listed here as a deliberate gap, and
`ndf coverage` MUST keep reporting the gaps until they close. Nothing in this
file may be closed by asserting that a test would pass.

At `spec-v0.1` the honest summary is that nine of the ten criteria above describe
tests that do not exist. Three results exist:

```text ndf:normative
VER-BOOT-001      passing, on cva6ara_soc          one program, vector add only
VER-DEADLOCK-001  passing, on the vendored ara_soc
VER-VFIRST-001    passing, on the vendored ara_soc, on RTL never synthesized
```

L1 contracts with no acceptance criterion at all, which MUST be reported as
uncovered rather than treated as settled: [[ACC-PORT-001]], [[ACC-ISSUE-001]],
[[ACC-RESP-001]], [[ACC-EXC-001]], [[ACC-MMU-001]], [[ACC-CSR-001]],
[[ARA-VRF-001]], [[ARA-VL-001]], [[VLSU-001]], [[VLSU-OPS-001]],
[[ARCH-AXI-001]], [[ARCH-CLK-001]], [[CVA6-ISSUE-001]], [[CVA6-CACHE-001]],
[[CVA6-MMU-001]], [[CVA6-PRIV-001]], [[SOC-DEC-001]], [[SOC-IRQ-001]],
[[SOC-ABSENT-001]].

Two structural gaps sit above the individual criteria and MUST be closed before
any of them can be trusted as acceptance rather than as smoke testing: there is
no reference model to differ against ([[ISA-CONF-002]], [[Q-006]]), and the
simulated and synthesized designs are not the same design ([[VER-SYNTH-001]],
[[Q-002]]).
