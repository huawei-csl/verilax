# `tb_cva6ara_soc` — the testbench source, and what it still needs

The SoC workspace's Verilator testbench for the `baseline_cva6` SoC, adopted with the RTL
it drives: `cva6ara_tb_verilator.sv` (the SV top), `cva6ara_tb.cpp` (the C++ main
and the UART/memory hookup) and the `Makefile` that builds them.

**The sources are used; the `Makefile` is not.**
[`hdl/scripts/cppsim.sh`](../../../../../hdl/README.md) verilates
`cva6ara_tb_verilator.sv` with `cva6ara_tb.cpp` as its `--exe`, so this testbench
is what the `cppsim` stage builds a model from and what `fwsim` runs programs
on. Measured 2026-09-14: the model builds in 669 s and `hello_world` reports
`Core Test *** SUCCESS *** (exit code = 0)` on it.

What is NOT used is the `Makefile`. Its first act is
`SIM := $(abspath ../../sim)` — the SoC workspace's `hw/sim`, the Verilator full-system
flow that produces the Bender file list, applies the patch set, builds the model
and owns the `simutil` C++ that `cva6ara_tb.cpp` links against. That tree is not
adopted: `cppsim.sh` does those four jobs instead, from this repository's own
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
