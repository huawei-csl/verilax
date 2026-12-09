# Charter — CV32E40P, default configuration

Intent and boundary. The sources are fetched at a pin ([[VER-PIN-001]]); the
configuration and ports are checked against the elaborated sources on every test
run, and the suite's two programs run with its pinned simulator
([[VER-HELLO-001]], [[VER-IRQ-001]]).

## Core intent {#CHR-INTENT-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The design MUST be OpenHW Group's CV32E40P, as the PULP benchmark suite
prepares it in its `default` variant, at the one package version
`hdl/scripts/pulp-suite.sh` pins: a 32-bit RISC-V core executing RV32IMC in
machine mode, with none of its optional features — no
PULP extensions, no cluster interface, no floating point
([[PRM-CFG-001]], [[ISA-BASE-001]]).

## Block boundary {#CHR-SCOPE-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The boundary is `cv32e40p_core` itself, with its default parameters: the suite
adds no wrapper ([[ARCH-TOP-001]], [[IO-PORT-001]]). Memories, a bus, a debug
module and an interrupt controller are outside it. This tree MUST NOT add to the
boundary, remove from it or re-partition it; where the flow needs something the
package does not provide, that is a recorded patch beside the flow and a
decision record here, never an edit to a clause's subject.

## The tree projects; it does not generate {#CHR-SCOPE-002}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

Every microarchitectural clause in this tree MUST be read from the pinned
sources and labelled with how it was read (`origin-status=`). A clause MUST NOT
be written from upstream's documentation, from the general shape of a RISC-V
core, or from memory of either; a fact the sources do not settle is an open
question. No hardware description is generated from these clauses: the
implementation is upstream's SystemVerilog ([[D-0001]]).
