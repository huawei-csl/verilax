# Charter — PULP Serial Link

Intent and boundary. The sources are fetched at a pin ([[VER-PIN-001]]) and
elaborate ([[VER-ELAB-001]]); the upstream testbench has not run here
([[Q-001]]).

## Link intent {#CHR-INTENT-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The design MUST be the PULP Serial Link as the PULP benchmark suite prepares it
in its `default` variant, at the one package version `hdl/scripts/pulp-suite.sh`
pins: an off-chip link that carries AXI4 transactions between two chips over a
few source-synchronous data lanes, in both directions at once, with credit-based
flow control, configured over APB ([[ARCH-LAYER-001]]).

## Block boundary {#CHR-SCOPE-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The boundary is the suite's synthesis wrapper, `serial_link_synth`, around
upstream's `slink` ([[ARCH-TOP-001]], [[IO-PORT-001]]). This tree MUST NOT add
to it, remove from it or re-partition it; where the flow needs something the
package does not provide, that is a recorded patch beside the flow and a
decision record here, never an edit to a clause's subject.

## The tree projects; it does not generate {#CHR-SCOPE-002}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

Every microarchitectural clause in this tree MUST be read from the pinned
sources and labelled with how it was read (`origin-status=`). A clause MUST NOT
be written from upstream's documentation, from the general shape of a serial
link, or from memory of either; a fact the sources do not settle is an open
question. No hardware description is generated from these clauses: the
implementation is upstream's SystemVerilog ([[D-0001]]).
