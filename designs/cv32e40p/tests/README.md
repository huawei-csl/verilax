# cv32e40p — verification harness

| File | What it is | harness.yaml role |
| --- | --- | --- |
| [`test_cv32e40p.py`](test_cv32e40p.py) | the acceptance criteria of [`acceptance.md`](../ndf/50-verification/acceptance.md). On every run, with any Verilator 5 on `PATH`: the fetched package against its pin (VER-PIN-001); the synthesis file list elaborated, the core's parameters against `PRM-CFG-001` and the derived values against `PRM-DER-001` (VER-ELAB-001); the ports, their widths and the modules (VER-PORT-001); the testbench's core and file list against the synthesised one (VER-BENCH-001); Ibex's 84 compliance programs on this core, and the control that a wrong reference fails (VER-ISA-001). With `PULP_SUITE_TESTBENCH=1`: the suite's `hello_world` and `interrupt` programs (VER-HELLO-001, VER-IRQ-001). Expected values are read out of the clauses | — |
| [`compliance/cv32e40p_compliance_tb.sv`](compliance/cv32e40p_compliance_tb.sv) | the compliance harness: Ibex's compliance top with `cv32e40p_core` in place of `ibex_top`, the package's `bus.sv` and `riscv_testutil.sv` unchanged | — |
| [`conftest.py`](conftest.py) | the package's location, or a skip on a host that has not fetched it | — |

The every-run checks take about ten seconds. The two programs need the suite's
pinned PyPI Verilator, which `hdl/scripts/pulp-suite.sh simulator cv32e40p`
installs; `testbench` drops any other Verilator from `PATH` for it, because its
wrapper would otherwise run that one.
