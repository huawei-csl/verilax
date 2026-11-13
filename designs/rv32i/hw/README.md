# `designs/rv32i/hw/` — the implementation

The pyCircuit source for the minimal RV32I core, written by an agent from
[`../ndf/`](../ndf/README.md) alone against `scripts/ndf2rtl.py`'s five-gate
acceptance test (TODO #135), and ported by hand to pyCircuit 6's source
language, which is captured and never run. `hdl/scripts/gen-rtl.sh --design
rv32i` compiles `rv32i_params.py` and then `rv32i_core.py` as two source units
(the core imports the constants by bare name), links them rooted at
`rv32i_core.Rv32iCore` (`rtl.module` in `design.yaml`) and emits the physical
RTL, wrapped as `rv32i_core` with ARCH-PORT-001's port names.

| File | What it is | Clauses |
| --- | --- | --- |
| [`rv32i_core.py`](rv32i_core.py) | the core: `pc`, halt flag and cause, `x1`–`x31`, and the one combinational chain between them | `ARCH-TOP-001`, `ARCH-PORT-001`, `EXEC-CPI-002`, `EXEC-DEC-001`, `CORE-RF-002`, `CORE-ALU-001`, `CORE-SHIFT-001`, `EXEC-BR-001`, `MEM-LS-002`, `EXEC-HALT-002` |
| [`rv32i_params.py`](rv32i_params.py) | every constant, quoted from its clause | `PRM-RESET-001`, `EXEC-HALT-003`, `ENC-MAP-001` |

The structure follows the parameters at their defaults: pipeline depth 1
(`PRM-PIPE-001`), a barrel shifter (`PRM-SHIFT-001`; one five-stage right
shifter, with `SLL` as the bit-reversed `SRL`), and a flip-flop register file
with two combinational 32:1 read multiplexers (`PRM-RF-001`) — a 31-entry
`ac.table` of 32-bit words, `xN` at entry N-1, indexed twice. `pc[1:0]` is not
stored — it is always zero (`CORE-PC-001`).

**What the toolchain decides instead of the NDF** —
[`Q-009`](../ndf/open/Q-009.md): the clock and reset ports are pyCircuit's
generated `pyc_clk` / `pyc_rst`, active high and synchronous, which the wrapper
names `clk` / `rst`, not `clk_i` / `rst_ni`. pyCircuit 6 has no source
expression for the reset, which shapes two things:

- the ports `EXEC-RESET-001` constrains *while* reset is asserted — before the
  edge that resets `pc` and the halt flag — are held by the generated wrapper,
  not by this source: `rtl.in-reset` in [`../design.yaml`](../design.yaml)
  names them and `hdl/scripts/pyc_export.py --in-reset` puts one 2:1 mux on
  each (TODO #159a). The core reads a NOP (`addi x0, x0, 0`) on
  `imem_rdata_i`, so it writes no register, makes no data access and sets no
  halt — what pyCircuit 4's `~rst` in `commit` did — and `halt_o` / `fault_o`
  read `0` / `000` instead of the state the reset interrupts;
- the register file is declared without an initializer, which is how this
  repository's pyCircuit 6 pin spells a register with no reset: reset leaves
  `x1`–`x31` as they were (`CORE-RF-003`), in the RTL and the netlist alike.

## Build and check

```sh
bash hdl/scripts/gen-rtl.sh --design rv32i --check   # -> designs/rv32i/build/rv32i_core.v
python scripts/ndf2rtl.py --design rv32i --gate-only # the five gates
pytest designs/rv32i/tests                           # model, corpus, and the core, every port every cycle
```

The conformance tests drive the emitted Verilog under Verilator; `conform.sh`
points the same tests at the mapped and the routed netlists.
