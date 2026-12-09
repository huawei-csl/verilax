# serial-link — verification harness

| File | What it is | harness.yaml role |
| --- | --- | --- |
| [`test_serial_link.py`](test_serial_link.py) | five acceptance criteria of [`acceptance.md`](../ndf/50-verification/acceptance.md): the fetched package against its pin (VER-PIN-001); the synthesis file list elaborated by Verilator, its parameters against `PRM-DER-001` and `PRM-CFG-001` (VER-ELAB-001); the register offsets and reset values against `slink_reg.sv` (VER-REG-001); the top's ports (VER-PORT-001) and the layers elaborated (VER-STRUCT-001). Expected values are read out of the clauses | — |
| [`conftest.py`](conftest.py) | the package's location, or a skip on a host that has not fetched it | — |

**The upstream testbench** (VER-TB-001) runs only with `PULP_SUITE_TESTBENCH=1`:
it needs the suite's pinned Verilator and Z3, which `hdl/scripts/pulp-suite.sh
simulator serial-link` and `deps` install host-locally, and the twelve cases
with reads take up to an hour each in Z3.
