# `designs/rv32i/hw/` — the implementation

The pyCircuit source for the minimal RV32I core, written by an agent from
[`../ndf/`](../ndf/README.md) alone against `scripts/ndf2rtl.py`'s five-gate
acceptance test (TODO #135). `hdl/scripts/gen-rtl.sh --design rv32i` puts this
directory on `PYTHONPATH` and runs `rv32i_core.py --hierarchical` from the build
root, so the two files import each other by bare name.

| File | What it is | Clauses |
| --- | --- | --- |
| [`rv32i_core.py`](rv32i_core.py) | the core: `pc`, halt flag and cause, `x1`–`x31`, and the one combinational chain between them | `ARCH-TOP-001`, `ARCH-PORT-001`, `EXEC-CPI-002`, `EXEC-DEC-001`, `CORE-RF-002`, `CORE-ALU-001`, `CORE-SHIFT-001`, `EXEC-BR-001`, `MEM-LS-002`, `EXEC-HALT-002` |
| [`rv32i_params.py`](rv32i_params.py) | every constant, quoted from its clause | `PRM-RESET-001`, `EXEC-HALT-003`, `ENC-MAP-001` |

The structure follows the parameters at their defaults: pipeline depth 1
(`PRM-PIPE-001`), a barrel shifter (`PRM-SHIFT-001`; one five-stage right
shifter, with `SLL` as the bit-reversed `SRL`), and a flip-flop register file
with two combinational 32:1 read multiplexers (`PRM-RF-001`). `pc[1:0]` is not
stored — it is always zero (`CORE-PC-001`).

**What the toolchain decides instead of the NDF** —
[`Q-009`](../ndf/open/Q-009.md): the clock and reset ports are pyCircuit's
`clk` / `rst`, active high and synchronous, not `clk_i` / `rst_ni`. The outputs
`EXEC-RESET-001` constrains during reset are gated by `rst` combinationally,
and `x1`–`x31` are built with their own output as their reset value, so reset
never clears them (`CORE-RF-003`).

## Build and check

```sh
bash hdl/scripts/gen-rtl.sh --design rv32i --check   # -> designs/rv32i/build/rv32i_core.v
python scripts/ndf2rtl.py --design rv32i --gate-only # the five gates
pytest designs/rv32i/tests                           # model, corpus, and the core, every port every cycle
```

The conformance tests drive the emitted Verilog under Verilator; `conform.sh`
points the same tests at the mapped and the routed netlists.
