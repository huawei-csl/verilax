# `designs/rv32i/hw-spire/` — the same RV32I core, in Spire HDL

rv32i's second front end, and the first control-heavy design in it.
[`../hw/`](../hw/README.md) is the core written in pyCircuit; this directory
is the same core written in
[Spire HDL](../../../toolchains/README.md#spire--spire-hdl-a-second-front-end),
so the two front ends can be compared on decode, a register file and memory
ports rather than on a datapath. It is a *variant of rv32i*, not a second
design: it has rv32i's NDF, top module, ports, tests, constraints, clock and
`flow:` table, and only the source and how it is emitted differ. fir's and
fir10ghz's `hw-spire/` came first.

```sh
scripts/flow.sh --design rv32i --hdl spire            # the whole flow, into designs/rv32i/build/spire/
scripts/flow.sh --design rv32i --hdl spire --to rtl   # just the Verilog: designs/rv32i/build/spire/rv32i_core.v
```

`--hdl spire` selects the `rtl-spire:` block of [`../design.yaml`](../design.yaml)
(`root`, `entry`, `module`, `reset: sync`). `impl-gate`, `backends` and
`check-pycc` are `n/a` for it (they exist only for a pyCircuit source); every
other stage runs on Spire's Verilog. It needs Spire at its pin
(`toolchains/spire` at `393b434`), for `reset=False`.

| File | What it is | Clauses |
| --- | --- | --- |
| [`rv32i_core.py`](rv32i_core.py) | `Rv32iCore`, a `spire.Component`: decode, immediates, two AND-OR read ports on the register file, the ALU and its one barrel shifter, branch and jump targets, the data port, the halt flag and its cause, `pc` | `ARCH-TOP-001`, `ARCH-PORT-001`, `EXEC-*`, `CORE-*`, `MEM-*`, `ENC-*` |

The constants are `../hw/rv32i_params.py`'s, imported rather than repeated:
it is plain Python, so Spire's interpreter reads the same file pyCircuit's
compiler does.

## The same core, structure for structure

It is `../hw/rv32i_core.py` written in Spire's words: the same state
(`pc_q` as a word index, `halt_q`, `fault_q`, `x1`..`x31`), the same decode,
the same read ports (entry `xN` selected by `rs == N`, so `x0` reads zero with
no cell), the one shifter serving SLL through bit reversal, a separate
`pc + 4` adder, the same halt priority, and #161's cuts on the data port and
the write enable. Two things needed saying differently:

- **The register file has no reset** (CORE-RF-003, D-0006): 31
  `Register(..., reset=False)`s, emitted in a clock-only always block.
- **The reset is pyCircuit's, like for like** (decided 2026-12-16):
  synchronous, active-high `rst`, not ARCH-PORT-001's `rst_ni` — Q-009 stays
  open for both front ends. What EXEC-RESET-001 asks of the ports while reset
  is asserted (`rtl.in-reset`: a NOP on `imem_rdata_i`, `halt_o`/`fault_o` at
  0/000) cannot be written in a Spire source, which cannot read the reset Spire
  attaches. So `hdl/scripts/spire_export.py` emits Spire's module as
  `rv32i_core_core` and a generated `rv32i_core` around it that holds those
  ports — the same three 2:1 muxes pyCircuit's wrapper applies.

## What holds the two together

- **Sequential equivalence with the pyCircuit RTL from reset.** A miter of the
  two flattened designs (`miter -equiv`, the reset forced in cycle 0 and the
  outputs compared from cycle 1, `rst` free afterwards, every latch from zero,
  ABC `dprove`) proves every output port equal in every cycle for every input
  sequence, in 0.3 s. Two controls fail it as they must: one `^` of the core
  turned into `|` (counterexample at frame 14), and the wrapper's NOP replaced
  by `addi x1, x0, 1` (frame 1). The register file starts at zero on both sides
  there, as AIGER latches do.
- **rv32i's tests**, run on the Spire Verilog: `conform-rtl` compares every
  port in every cycle against the cycle reference over the corpus (65 533
  cycles, 622 streams, all matched), `conform-synth` the same over the mapped
  netlist, and `test_ports_are_arch_port_001` reads the port list off the
  wrapper. `isa` is PARTIAL exactly as for pyCircuit's core (594 of 594
  streams agree; the retire points it does not reach are the same).
- **`lec`** proves the mapped netlist flat: 1095 of 1095 points (P-0016's
  register map, #168e).
