# `designs/aes/hw/` — the implementation

Empty. Nothing implements [`../ndf/`](../ndf/README.md) yet, and the flow's
`impl` stage reports that as a gap.

What belongs here is the pyCircuit source written from the clauses — the top
module `aes128_top` that [`../design.yaml`](../design.yaml) already names — and
nothing copied from another AES core: the reference the design is measured
beside ([CON-REF-001](../ndf/40-constraints/constraints.md)) stays where it is,
in the place-and-route toolchain's own tree.
