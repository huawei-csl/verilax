# Charter — Ibex, minimal configuration

Intent and boundary. The sources are fetched at a pin ([[VER-PIN-001]]); the
configuration and ports are checked against the elaborated sources on every test
run, and the suite's three testbenches run with its pinned simulator
([[VER-COMP-001]], [[VER-SYS-001]], [[VER-COSIM-001]]).

## Core intent {#CHR-INTENT-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The design MUST be lowRISC's Ibex, as the PULP benchmark suite prepares it in
its `minimal` variant, at the one package version `hdl/scripts/pulp-suite.sh`
pins: a 32-bit RISC-V core in a small configuration — integer, multiply and
divide, compressed instructions, machine and user mode, a two-stage pipeline,
no caches, no physical memory protection, no branch prediction and none of the
security hardening ([[PRM-CFG-001]], [[ISA-BASE-001]]).

## Block boundary {#CHR-SCOPE-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The boundary is the suite's synthesis wrapper, `ibex_minimal_synth`, around
`ibex_top` ([[ARCH-TOP-001]], [[IO-PORT-001]]): the core, its register file and
its memory ports, without memories, a bus, a debug module or a peripheral. This
tree MUST NOT add to the boundary, remove from it or re-partition it; where the
flow needs something the package does not provide, that is a recorded patch
beside the flow and a decision record here, never an edit to a clause's subject.

## The tree projects; it does not generate {#CHR-SCOPE-002}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

Every microarchitectural clause in this tree MUST be read from the pinned
sources and labelled with how it was read (`origin-status=`). A clause MUST NOT
be written from upstream's documentation, from the general shape of a RISC-V
core, or from memory of either; a fact the sources do not settle is an open
question. No hardware description is generated from these clauses: the
implementation is upstream's SystemVerilog ([[D-0001]]).
