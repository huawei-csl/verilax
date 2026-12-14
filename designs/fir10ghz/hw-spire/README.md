# `designs/fir10ghz/hw-spire/` — the same FIR, in Spire HDL

fir10ghz's second front end (TODO #168g). [`../hw/`](../hw/README.md) is the
design written in pyCircuit; this directory is the same block written in
[Spire HDL](../../../toolchains/README.md#spire--spire-hdl-a-second-front-end),
so the two front ends can be compared on one design at 113 ps, where a few
picoseconds decide. It is a *variant of fir10ghz*, not a second design: it has
fir10ghz's NDF, top module, ports, tests, constraints, clock and `flow:` table,
and only the source and how it is emitted differ. fir's
[`hw-spire/`](../../fir/hw-spire/README.md) was the first; this is the second.

```sh
scripts/flow.sh --design fir10ghz --hdl spire            # the whole flow, into designs/fir10ghz/build/spire/
scripts/flow.sh --design fir10ghz --hdl spire --to rtl   # just the Verilog: designs/fir10ghz/build/spire/fir6_top.v
```

`--hdl spire` selects the `rtl-spire:` block of [`../design.yaml`](../design.yaml)
(`root`, `entry`, `module`, `reset: sync`). The run builds, records and reports
under `designs/fir10ghz/build/spire/`, so fir10ghz's own board is not touched.
`impl-gate`, `backends` and `check-pycc` are `n/a` for it (they exist only for
a pyCircuit source); every other stage runs on Spire's Verilog.

| File | What it is | Clauses |
| --- | --- | --- |
| [`fir6_top.py`](fir6_top.py) | `Fir6Top`, a `spire.Component`: the chain, the valid pipeline, the conditional-sum adder in three select stages, the output register and its sign copies, `c_in` and `c_shift` registered | `ARCH-BLOCK-001`, `ARCH-CHAIN-001`, `IO-SIG-001`, `FIR-LAT-001` |
| [`mac_cell.py`](mac_cell.py) | `mac_cell()`: one cell's sample register, Booth-encoded coefficient, five Booth rows, one 3:2 layer a stage, the accumulate in two stages, the pair in quarters under four enable copies; `booth_encode` | `MAC-CELL-001`, `MAC-REC-001`, `IO-COEF-001`, `ARCH-RESET-001` |

## The same circuit, register for register

It is `../hw/` at D-0032 bit for bit: the same 2355 register bits (CON-RES-001)
under the same names, the same Booth rows in the same order, the same cuts, the
same 16-cycle latency. Two things pyCircuit says through its structure needed a
Spire of their own, and the pin has them (`toolchains/spire` at `393b434`,
offered upstream as huawei-csl/spire-hdl#15):

- **Registers without a reset.** Only the ten valid bits and the 24 enable
  copies reset (ARCH-RESET-001); the data registers (D-0028) and the
  coefficients (D-0029) do not, because a synchronous reset's gate was ~12 ps of
  every accumulate path. Spire 0.4.0 put every register in the reset arm; here
  they are `Register(..., reset=False)`, emitted in a clock-only always block.
- **Copies synthesis must not merge.** The four enable copies a cell (D-0019,
  D-0031), the sample register, the six `c_shift` copies (D-0032) and the three
  sign copies (D-0031) are registers with the same input as another, and yosys
  folds those. `../hw/` puts each in a module (`AccEnReg`, `SampleReg`,
  `BitReg`) whose hierarchy `pnr/config.mk` keeps. A flat Spire module has no
  hierarchy, so they are `Register(..., keep=True)`: each in a `(* keep *)`
  always block of its own, which yosys carries onto the flip-flop. `(* keep *)`
  on the `reg` declaration does not do it (measured: the copies still merge).
  `pnr/config.mk` names no `SYNTH_KEEP_MODULES` for a `--hdl spire` run, since
  none of those modules exists there.

What holds the two together:

- **fir10ghz's tests**, all of them. `conform-rtl` drives the simulation suite
  through the emitted Verilog under Verilator, against the same oracle as the
  pyCircuit RTL. The reset-skew harness of IO-RST-001 (D-0026) rewrites Spire's
  reset blocks as it rewrites pyCircuit's storage primitives
  ([`../tests/fir6_sim.py`](../tests/fir6_sim.py), `skewed_verilog`). The
  structural tests ([`../tests/test_params.py`](../tests/test_params.py)) read
  the same clauses out of the flat module through
  [`../tests/fir6_netlist.py`](../tests/fir6_netlist.py): port list,
  synchronous reset, six cells of identical composition, 2355 register bits,
  which registers reset and which do not, the kept copies, eleven chunk adds
  and no multiplier. Where pyCircuit's test counts port connections between
  cell instances, the Spire branch follows each cell register's next state back
  to the registers and ports it reads: a cell reads only itself, its upstream
  neighbour and its own `c_shift` copy, and cell 5 the ports, `v4` and `c_in_q`.
- **Sequential equivalence with the pyCircuit RTL**:
  `designs/fir/experiments/spire/lec.py cs <spire.v> <pycircuit.v> <include> <out>`
  (a miter of the two flattened designs, one reset cycle at the start, every
  latch from zero, ABC `dprove`) proves `y_valid` and `y_data` equal in every
  cycle for every input sequence, in about 3 s. The registers without a reset
  start at zero on both sides there, as AIGER latches do; their correspondence
  is what lets `dprove` prove it. A one-bit change to `BOOTH_CONST` fails it.

## Result at 113 ps (TODO #168g, 2026-12-14)

Both front ends through the whole flow from one commit (`35b1f63a`, Spire
`393b434`, pyCircuit 6 `3cb1e435`), runs `status_fir10ghz_spire_35b1f63a` and
`status_fir10ghz_35b1f63a`, then three name-permuted noise samples of each
layout (`hdl/scripts/pnr.sh --scramble-seed 1..3`, the variant `noise.yaml`
measures the floor with):

| 113 ps, ASAP7 SLVT TT | area µm² | setup slack ps | Fmax MHz | violating endpoints |
| --- | --- | --- | --- | --- |
| Spire, the run | 836 | −2.9 | 8631 | 2 |
| Spire, seeds 1 / 2 / 3 | 829 / 837 / 838 | −10 / −15 / −13 | 8150 / 7816 / 7919 | 126 / 218 / 179 |
| pyCircuit 6, the run | 861 | +0.9 | 8917 | 0 |
| pyCircuit 6, seeds 1 / 2 / 3 | 865 / 861 / 864 | −4 / −0 / −0 | 8561 / 8823 / 8824 | 33 / 1 / 1 |

- **The route holds; the clock does not.** Every stage that applies runs on
  the Spire Verilog, and conform-rtl, conform-synth and conform-pnr each match
  6 499 015 of 6 499 015 results (10⁶ streams). But the layout misses 113 ps by
  3 ps in the run and by 10–15 ps in the noise samples, where pyCircuit closes
  in the run and misses by 0–4 ps. Averaged over the four layouts, Spire's
  Fmax is 7.4 % lower (8129 against 8781 MHz, ~123 against ~114 ps), above
  the 4.4 % Fmax floor `noise.yaml` states. Only one of the sixteen Spire-vs-pyCircuit
  pairings goes Spire's way (its run against pyCircuit's seed 1).
- **3 % smaller.** 836 against 861 µm² in the run, 829–838 against 861–865 in
  the samples, well past the 0.46 % area floor. It comes from synthesis: ORFS's
  yosys maps Spire's netlist to 753.7 µm² and pyCircuit's to 774.7.
- **The extra pipeline's flops are the same flops.** The RTL holds 2355
  register bits on both sides (CON-RES-001). The routed netlists hold 1541
  (Spire) and 1542 (pyCircuit) flip-flops: ORFS folds the constant bits of the
  Booth rows and cell 5's zero pair in both. `synth.sh`'s 1541 against 2355 is
  P-0017 (#168f): its pyCircuit netlist keeps a primitive per register. Every
  kept copy survives in the Spire layout: 24 enables, 48 sample bits, six
  `c_shift` and three sign copies.
- **Why slower is not isolated.** Same registers, same copies, less logic
  between them, and slower. Spire's worst path in the run is cell 0's pair to
  the output adder's first stage (`k_lo` → NOR → MAJ → XOR → `oa`). The
  samples' worst paths are inside the cells. Spire writes the same arithmetic
  in other words (`mux` selects for the Booth rows, its CSE shares common
  subexpressions across the six cells' identical trees, its `+` one bit wider
  and sliced back), and yosys and ABC map that to a smaller netlist with less
  slack. Which of those costs the picoseconds is the next question, not this
  item's.
- **`lec` FAILs, for a reason of its own.** A flat netlist pairs no registers
  by name, so `lec.sh` falls back to its after-reset SEC (P-0016, #168e). Here
  that SEC finds a mismatch rather than timing out: `y_valid` is proven equal,
  and `y_data` differs only where the reset leaves the design undefined. That
  is in frame 1, while `y_valid` is low, and in frame 17, a valid result
  computed from coefficients and pair contents never loaded after the reset
  (D-0028, D-0029, FIR-RESET-001). A miter of the mapped netlist with
  `y_data` compared only under `y_valid` still fails at frame 17. An
  after-reset SEC of this design needs the load protocol as an assumption,
  whichever front end wrote it. `conform-synth` passes the same netlist.
- **No power figure for Spire.** The flow does not run `power`, `signoff`,
  `ir-em` or `antenna` on a `pnr` that did not close.

## Where Spire's netlist differs

- **Flat.** The emitted `fir6_top` is one module; a cell is a Python function,
  and its registers are named `cell<k>_<state variable>`.
- **Blocks by kind.** The registers the reset loads share one
  `always @(posedge clk)` block with `if (rst)` first; those without a reset
  share a clock-only one; each kept register has a `(* keep *)` block.
- **No IR, no C++ model.** Spire emits Verilog directly, so the `rtl` stage
  writes no `<top>.ir` and there is nothing for `backends` to lower.
