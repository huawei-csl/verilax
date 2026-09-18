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
| [`fir6_top.py`](fir6_top.py) | the block: six cells, the broadcast sample net, the `y_valid` pipeline register | `ARCH-BLOCK-001`, `ARCH-CHAIN-001`, `IO-SIG-001`, `FIR-LAT-001` |
| [`mac_cell.py`](mac_cell.py) | one cell: coefficient register, multiplier, adder, accumulator | `MAC-CELL-001`, `MAC-REC-001`, `IO-COEF-001`, `ARCH-RESET-001` |
| [`fir_params.py`](fir_params.py) | every parameter, quoted from the clause that owns it | `PRM-TAPS-001`, `PRM-WIDTH-001`, `PRM-ACCW-001`, `FIR-RANGE-001` |
| [`widths.py`](widths.py) | `sext_to`, the one widening helper — `pyc.add`/`mul` never widen | `FIR-EXACT-001` |

## Configuration

`fir6_top` takes the three `kind=option` parameters of
[`40-constraints/constraints.md`](../ndf/40-constraints/constraints.md) as
keyword arguments, at their stated defaults: `taps=6`, `sample_w=8`,
`coef_w=8`, `acc_mode="tapered"` — 18, 18, 18, 17, 17, 16 accumulator bits.

`acc_mode` defaulted to `"uniform"`, six times 32, until 2026-09-18.
[`Q-005`](../ndf/open/Q-005.md) had asked since the tree was written for one
synthesis point with both options built; both were built, tapered won on every
axis at once, and [`D-0009`](../ndf/decisions/D-0009.md) records the move and
what it cost. `"uniform"` is now `PRM-ACCW-001`'s explore point and stays
buildable:

```sh
PYTHONPATH=... python designs/fir/hw/fir6_top.py --hierarchical --acc-mode uniform
```

Under `tapered` the six cells are five modules, because cells 0 and 1 share a
width shape and the rest do not; under `uniform` they are one `mac_cell`
instantiated six times. `ARCH-BLOCK-001` and `MAC-CELL-001` require the cells be
identical in *composition* — the same four elements wired the same way — which
is what admits both.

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
