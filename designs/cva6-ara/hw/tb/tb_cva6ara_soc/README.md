# `tb_cva6ara_soc` — the testbench source, and what it still needs

The SoC workspace's Verilator testbench for the `baseline_cva6` SoC, adopted with the RTL
it drives: `cva6ara_tb_verilator.sv` (the SV top), `cva6ara_tb.cpp` (the C++ main
and the UART/memory hookup) and the `Makefile` that builds them.

**The sources are used; the `Makefile` is not.**
[`hdl/scripts/rtlsim.sh`](../../../../../hdl/README.md) verilates
`cva6ara_tb_verilator.sv` with `cva6ara_tb.cpp` as its `--exe`, so this testbench
is what the `rtlsim` stage builds a model from and what `conform-rtl` runs
programs on. Measured 2026-09-14: the model builds in 669 s and `hello_world` reports
`Core Test *** SUCCESS *** (exit code = 0)` on it.

What is NOT used is the `Makefile`. Its first act is
`SIM := $(abspath ../../sim)` — the SoC workspace's `hw/sim`, the Verilator full-system
flow that produces the Bender file list, applies the patch set, builds the model
and owns the `simutil` C++ that `cva6ara_tb.cpp` links against. That tree is not
adopted: `rtlsim.sh` does those four jobs instead, from this repository's own
file lists, and it is the thing to read rather than this `Makefile`. The
`Makefile` is kept as the record of how the SoC workspace drives the same sources.

Three things the model build needs, none of them in this repository:

| Needed | Why |
| --- | --- |
| `bender`, and a `bender checkout` | CVA6 and Ara's other deps — see [`../../README.md`](../../README.md) |
| the patch set applied, AFTER that checkout | a checkout reverts the CVA6-side fixups |
| Verilator, and libelf from the same prefix | the testbench loads the program image out of an ELF |

If a simulation leg is ever owed to this design here, the honest order is: a
flist built from `../../soc/lint.f` and `../../soc/cva6ara_rtl.f` (which is why
those two were adopted and repathed), then this testbench on top of it. Until
then, `../../README.md` § *What the flow does with this* is the current state,
and it says nothing runs.

## Two deltas from the SoC workspace's copy, both for the gate-level legs

`conform-synth` and `conform-pnr` run these same programs on a NETLIST rather
than on the RTL (`hdl/scripts/rtlsim.sh --leg`). Two things in this testbench
assumed the RTL, and both are overrides with the old behaviour as the default —
an ordinary RTL-leg run is byte-for-byte what it was.

| What | Why the RTL never needed it |
| --- | --- |
| `cva6ara_tb.cpp` — the two backdoor scopes read `CVA6ARA_ROM_SCOPE` / `CVA6ARA_RAM_SCOPE` | memutil resolves a scope by name and calls DPI functions exported from it. After synthesis `tc_sram` is gone and the array is inside the SRAM macro, so the path is longer by a generate block and an instance. The RTL pair are still the defaults. |
| `cva6ara_tb.cpp` — the power-on reset delay reads `CVA6ARA_RESET_DELAY` | The simulator releases reset before its loop and asserts it five cycles in, so the design free-runs first. Verilator zero-initialises RTL registers, so that is invisible; ASAP7 flops present QN, so a netlist comes up with `exit_o` ALL ONES and the run ended on cycle 0 with code `0x7fff_ffff`. Real silicon is held in reset before its clock runs, which a delay of 0 models. Default is still 5, so `fwsim`'s published 15 198-cycle figure does not move. |

One behavioural fix that is not an override: the EOC watcher now reads
`rst_ni && exit_o[0]`, the way the UART sink beside it already read
`rst_ni && uart_tx_valid`. Sampling end-of-test during reset was never right;
only the RTL's zero-initialised registers hid it.
