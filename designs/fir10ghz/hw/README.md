# `designs/fir10ghz/hw/` — the generator

The pyCircuit 6 source for the 6-tap fixed-point systolic FIR. This directory is
the source root `hdl/scripts/gen-rtl.sh --design fir10ghz` compiles: one source
unit per file of `fir6_top.py`'s import closure, linked at `Fir6Top`
(`rtl.module` in [`../design.yaml`](../design.yaml)), so the modules import each
other by bare name. The compiler captures these files; it never runs them.

[`../ndf/`](../ndf/README.md) is the authority for every fact here. Each number
in this directory names the clause that owns it, so a value can be checked
against the specification without reading the generator
(`.agents/rules/repository.md` (in the repository this tree was scrubbed from), Design
Ground Truth). Where the tree and the implementation disagreed, the disagreement
is an `open/Q-*` — [`Q-006`](../ndf/open/Q-006.md) and
[`Q-007`](../ndf/open/Q-007.md) — and not a silent choice.

| File | What it is | Clauses |
| --- | --- | --- |
| [`fir6_top.py`](fir6_top.py) | the block: six cells, the broadcast sample net, the `y_valid` pipeline register, the output adder | `ARCH-BLOCK-001`, `ARCH-CHAIN-001`, `IO-SIG-001`, `FIR-LAT-001` |
| [`mac_cell.py`](mac_cell.py) | one cell: coefficient register, Baugh-Wooley multiply-add compressor tree, (sum, carry) accumulator pair | `MAC-CELL-001`, `MAC-REC-001`, `IO-COEF-001`, `ARCH-RESET-001` |
| [`fir_params.py`](fir_params.py) | every parameter, quoted from the clause that owns it | `PRM-TAPS-001`, `PRM-WIDTH-001`, `PRM-ACCW-001`, `FIR-RANGE-001` |

The same block in a second HDL is [`../hw-spire/`](../hw-spire/README.md),
fir10ghz's Spire variant: `scripts/flow.sh --design fir10ghz --hdl spire`.

## Configuration

The three `kind=option` parameters of
[`40-constraints/constraints.md`](../ndf/40-constraints/constraints.md) are
built at their stated defaults: six taps, `Wx = Wc = 8`, and one 18-bit
carry-save pair in every cell. Since the port to pyCircuit 6 they are literals
in `mac_cell.py` and `fir6_top.py` rather than arguments: a Module that owns
state takes no static parameter, so another point of the space is a source
edit. `tests/test_params.py` holds the literals to `fir_params.py`.

**Carry-save since 2026-10-05** ([`D-0014`](../ndf/decisions/D-0014.md), TODO
#118). Each cell spells the modified Baugh-Wooley partial products of its
coefficient and the sample bit by bit, compresses them together with the
upstream (sum, carry) pair in a tree of 3:2 compressors, and registers the two
rows that come out — no carry-propagate adder in any cell. The block's one adder
resolves cell 0's pair into `y_data`. pyCircuit's `*` cannot be used for this: it
is same-width and wrapping, and has no spelling for a product whose partial
products share a tree with other operands. The tree's row order is
[`experiments/arith-routes/gen.py cs`](../experiments/arith-routes/gen.py)'s,
the probe the structure was chosen on.

The accumulator widths cannot taper any more, because only the *sum* of a pair is
bounded and neither half can be sign-extended into a wider neighbour. The
tapered option (2026-09-18 to 2026-10-05, [`D-0009`](../ndf/decisions/D-0009.md))
is therefore not buildable; `acc_widths("tapered")` remains as the per-cell
bound the clause derives, and `"minimum"` is its maximum. The 32-bit explore
point was a `--acc-mode uniform` flag until the port to pyCircuit 6; it now
needs its own source (`W`, the adder's chunk widths and the Booth constant
edited together), and `tests/test_params.py` skips its check with that reason.

The six cells are one `MacCell` module instantiated six times.

The result port stays 32 bits ([`D-0004`](../ndf/decisions/D-0004.md)).

## Build

```sh
bash hdl/scripts/gen-rtl.sh --design fir10ghz            # -> designs/fir10ghz/build/fir6_top.v
bash hdl/scripts/gen-rtl.sh --design fir10ghz --check    # ... and elaborate under yosys
scripts/ndf2rtl.py --design fir10ghz --gate-only         # the whole acceptance gate
```

Everything generated lands under `designs/fir10ghz/build/`, which
[`../design.yaml`](../design.yaml) gives this design exclusively. Nothing there
is committed.
