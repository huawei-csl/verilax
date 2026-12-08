# `designs/fir/hw-spire/` — the same FIR, in Spire HDL

fir's second front end. [`../hw/`](../hw/README.md) is the design written in
pyCircuit; this directory is the same block written in
[Spire HDL](../../../toolchains/README.md#spire--spire-hdl-a-second-front-end),
so the two front ends can be compared on one design through the whole flow.
It is a *variant of fir*, not a second design: it has fir's NDF, top module,
ports, tests, clock and `flow:` table, and only the source and how it is
emitted differ.

```sh
scripts/flow.sh --design fir --hdl spire            # the whole flow, into designs/fir/build/spire/
scripts/flow.sh --design fir --hdl spire --to rtl   # just the Verilog: designs/fir/build/spire/fir6_top.v
scripts/design.py show fir                          # "hdl  pyCircuit   (also: --hdl spire)"
```

`--hdl spire` selects the `rtl-spire:` block of [`../design.yaml`](../design.yaml)
(`root`, `entry`, `module`, `reset: sync`). The run builds under
`designs/fir/build/spire/` and keeps its record and report there, so fir's own
status board — its pyCircuit runs — is not touched. `impl-gate`, `backends` and
`check-pycc` are `n/a` for it (they exist only for a pyCircuit source); every
other stage runs on Spire's Verilog. [`docs/ndf-harness`](../../../docs/ndf-harness/README.md)
D-0030 states the route.

| File | What it is | Clauses |
| --- | --- | --- |
| [`fir6_top.py`](fir6_top.py) | `Fir6Top`, a `spire.Component`: the six cells, the broadcast sample net, the valid pipeline, the output adder and register | `ARCH-BLOCK-001`, `ARCH-CHAIN-001`, `IO-SIG-001`, `FIR-LAT-001` |
| [`mac_cell.py`](mac_cell.py) | `mac_cell()`: one cell's coefficient register, Baugh-Wooley rows, the two 3:2 layers to the stage register, the three to the (sum, carry) pair | `MAC-CELL-001`, `MAC-REC-001`, `IO-COEF-001`, `ARCH-RESET-001` |

## The same circuit

It is `../hw/`'s carry-save cell (D-0014, D-0015) bit for bit: the same rows in
the same order, the same cut, the same 717 flip-flops, the same synchronous
active-high `rst` clearing every register. It came from the experiment that
first measured Spire, [`../experiments/spire/gen.py cs`](../experiments/spire/README.md),
with that script's reset workaround gone: Spire 0.4.0 had only an asynchronous
reset, and the pinned Spire attaches the reset the manifest names
(`spire.Reset`, `toolchains/README.md`).

What holds the two together:

- **fir's tests**, all of them. `conform-rtl` drives the 99 simulation tests
  through the emitted Verilog under Verilator, against the same oracle as the
  pyCircuit RTL, and the structural tests (`test_params.py`) read the same
  clauses out of it — port list, synchronous reset, six cells, 717 register
  bits, one adder, no multiplier.
- **Sequential equivalence with the pyCircuit RTL**, from reset:
  `designs/fir/experiments/spire/lec.py cs <spire.v> <pycircuit.v> <include> <out>`
  proves it with ABC `dprove` in about a second, and a one-bit change to the
  Baugh-Wooley correction constant fails both it and the simulation suite.

## Where Spire's netlist differs

- **Flat.** Spire 0.4.0 inlines sub-components, so the emitted `fir6_top` is one
  module and a cell is a Python function, not a module. The cells are named
  through their registers, `cell<k>_coef`, `cell<k>_p<i>`, `cell<k>_acc_s`,
  `cell<k>_acc_k`, and [`../tests/fir6_netlist.py`](../tests/fir6_netlist.py)
  reads them by that prefix. The one structural test that counts port
  connections between cell instances (`test_the_sample_net_is_the_only_broadcast`)
  has no instances to count and is skipped for a Spire netlist, with its reason.
- **One process.** Every register is in one `always @(posedge clk)` with
  `if (rst)` first, where pyCircuit instantiates a `dff`/`dffe` primitive per
  register.
- **No IR, no C++ model.** Spire elaborates by running Python and emits Verilog
  directly, so the `rtl` stage writes no `<top>.ir` and there is nothing for
  `backends` to lower.
