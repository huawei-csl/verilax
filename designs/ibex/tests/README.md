# ibex — verification harness

| File | What it is | harness.yaml role |
| --- | --- | --- |
| [`test_ibex.py`](test_ibex.py) | the acceptance criteria of [`acceptance.md`](../ndf/50-verification/acceptance.md). On every run, with any Verilator 5 on `PATH`: the fetched package against its pin (VER-PIN-001); the synthesis file list elaborated, `ibex_top`'s parameters against `PRM-CFG-001` and the derived values against `PRM-DER-001` (VER-ELAB-001); the ports, their widths, the fields of the two port structs and the modules (VER-PORT-001); each testbench top's `ibex_top` against the wrapper's (VER-BENCH-001); fetch enable and every interrupt driven on the wrapper by this repository's bench (VER-IRQ-001). With `PULP_SUITE_TESTBENCH=1`: the suite's 84 compliance programs, its simple system and CoreMark against Spike (VER-COMP-001, VER-SYS-001, VER-COSIM-001). Expected values are read out of the clauses | — |
| [`irq/ibex_irq_tb.sv`](irq/ibex_irq_tb.sv), [`irq/irq_test.S`](irq/irq_test.S) | the bench and program of VER-IRQ-001; the program is assembled by clang-18 with no linker | — |
| [`conftest.py`](conftest.py) | the package's location, or a skip on a host that has not fetched it | — |

The every-run checks take about five seconds. The suite's testbenches need its
pinned Verilator, Spike and libelf, which `hdl/scripts/pulp-suite.sh simulator
ibex` and `deps` install host-locally; with a warm compiler cache they take
under a minute.
