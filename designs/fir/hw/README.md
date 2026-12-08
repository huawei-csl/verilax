# `designs/fir/hw/` — the generator

The pyCircuit source for the 6-tap fixed-point systolic FIR. This directory is a
Python package root: `hdl/scripts/gen-rtl.sh --design fir` puts it on
`PYTHONPATH` and runs `fir6_top.py --hierarchical` from inside the build tree,
so the modules import each other by bare name.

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
| [`widths.py`](widths.py) | `sext_to`, the one widening helper — `pyc.add`/`mul` never widen | `FIR-EXACT-001` |

The same block in a second HDL is [`../hw-spire/`](../hw-spire/README.md), fir's
Spire variant: `scripts/flow.sh --design fir --hdl spire`.

## Configuration

`fir6_top` takes the three `kind=option` parameters of
[`40-constraints/constraints.md`](../ndf/40-constraints/constraints.md) as
keyword arguments, at their stated defaults: `taps=6`, `sample_w=8`,
`coef_w=8`, `acc_mode="minimum"` — one 18-bit carry-save pair in every cell.

**Carry-save since 2026-10-05** ([`D-0014`](../ndf/decisions/D-0014.md), TODO
#118). Each cell spells the modified Baugh-Wooley partial products of its
coefficient and the sample bit by bit, compresses them together with the
upstream (sum, carry) pair in a tree of 3:2 compressors, and registers the two
rows that come out — no carry-propagate adder in any cell. The block's one adder
resolves cell 0's pair into `y_data`. `pyc.mul` cannot be used for this: it is
same-width and truncating, and has no spelling for a product whose partial
products share a tree with other operands. The tree's row order is
[`experiments/arith-routes/gen.py cs`](../experiments/arith-routes/gen.py)'s,
the probe the structure was chosen on.

The accumulator widths cannot taper any more, because only the *sum* of a pair is
bounded and neither half can be sign-extended into a wider neighbour. The
tapered option (2026-09-18 to 2026-10-05, [`D-0009`](../ndf/decisions/D-0009.md))
is therefore refused by the generator; `acc_widths("tapered")` remains as the
per-cell bound the clause derives, and `"minimum"` is its maximum. The 32-bit
explore point stays buildable:

```sh
PYTHONPATH=... python designs/fir/hw/fir6_top.py --hierarchical --acc-mode uniform
```

Either way the six cells are one `mac_cell` module instantiated six times.

The result port stays 32 bits either way ([`D-0004`](../ndf/decisions/D-0004.md)).

## Build

```sh
bash hdl/scripts/gen-rtl.sh --design fir            # -> designs/fir/build/fir6_top.v
bash hdl/scripts/gen-rtl.sh --design fir --check    # ... and elaborate under yosys
scripts/ndf2rtl.py --design fir --gate-only         # the whole acceptance gate
```

Everything generated lands under `designs/fir/build/`, which
[`../design.yaml`](../design.yaml) gives this design exclusively. Nothing there
is committed.
