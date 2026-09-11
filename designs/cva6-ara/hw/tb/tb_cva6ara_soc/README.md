# `tb_cva6ara_soc` — the testbench source, and what it still needs

The SoC workspace's Verilator testbench for the `baseline_cva6` SoC, adopted with the RTL
it drives: `cva6ara_tb_verilator.sv` (the SV top), `cva6ara_tb.cpp` (the C++ main
and the UART/memory hookup) and the `Makefile` that builds them.

**Nothing in this repository runs it, and the `Makefile` will not work here as
it stands.** Its first act is `SIM := $(abspath ../../sim)` — the SoC workspace's
`hw/sim`, the Verilator full-system flow that produces the Bender file list,
applies the patch set, builds the model and owns the `simutil` C++ that
`cva6ara_tb.cpp` links against. That tree is not adopted: it is a build
infrastructure for a simulation no stage here asks for, and
[`../../../design.yaml`](../../design.yaml) marks this design's
simulation-driven stages `n/a` — the SoC workspace owns the verification of what it
vendors (`Q-006`).

So the files are here as **the record of how this design is exercised**, which is
what a `compute`-class design's NDF needs to be able to point at, and not as a
runnable target. Running it takes three things this repository does not have:

| Needed | Why |
| --- | --- |
| the SoC workspace's `hw/sim` | the flist, the model build and the `simutil` C++ this links against |
| `bender` + a CVA6 checkout | the RTL under test — see [`../../README.md`](../../README.md) |
| Verilator, and the patch set applied | `apply.sh` first, or the model compiles code the clauses do not describe |

If a simulation leg is ever owed to this design here, the honest order is: a
flist built from `../../soc/lint.f` and `../../soc/cva6ara_rtl.f` (which is why
those two were adopted and repathed), then this testbench on top of it. Until
then, `../../README.md` § *What the flow does with this* is the current state,
and it says nothing runs.
