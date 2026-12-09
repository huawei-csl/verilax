# Charter — CVFPU fused multiply-add, binary32

Intent and boundary. The sources are fetched at a pin ([[VER-PIN-001]]), and the
unit is checked operation by operation against an exact reference
([[VER-ARITH-001]]) and by the suite's own regression ([[VER-TB-001]]).

## Unit intent {#CHR-INTENT-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The design MUST be CVFPU's fused multiply-add unit, `fpnew_fma`, as the PULP
benchmark suite prepares it in its `fp32_fma` variant, at the one package
version `hdl/scripts/pulp-suite.sh` pins: one IEEE 754 binary32 fused
multiply-add, its add, subtract and multiply special cases, and the RISC-V
rules for NaNs and flags, with no pipeline register ([[ARCH-TOP-001]]).

## Block boundary {#CHR-SCOPE-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The boundary is the suite's synthesis wrapper, `cvfpu_fp32_fma_synth`, around
`fpnew_fma` ([[ARCH-TOP-001]], [[IO-PORT-001]]). The rest of CVFPU — the other
formats, the other operation groups, the operation-group slices and the
top-level arbitration — is outside it. This tree MUST NOT add to the boundary,
remove from it or re-partition it; where the flow needs something the package
does not provide, that is a recorded patch beside the flow and a decision record
here, never an edit to a clause's subject.

## The tree projects; it does not generate {#CHR-SCOPE-002}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

Every microarchitectural clause in this tree MUST be read from the pinned
sources and labelled with how it was read (`origin-status=`). A clause MUST NOT
be written from upstream's documentation, from the general shape of a
floating-point unit, or from memory of either; a fact the sources do not settle
is an open question. No hardware description is generated from these clauses:
the implementation is upstream's SystemVerilog ([[D-0001]]).
