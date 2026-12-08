# serial-link — verification harness

| File | What it is | harness.yaml role |
| --- | --- | --- |
| [`test_serial_link.py`](test_serial_link.py) | five acceptance criteria of [`acceptance.md`](../ndf/50-verification/acceptance.md): the fetched package against its pin (VER-PIN-001); the synthesis file list elaborated by Verilator, its parameters against `PRM-DER-001` and `PRM-CFG-001` (VER-ELAB-001); the register offsets and reset values against `slink_reg.sv` (VER-REG-001); the top's ports (VER-PORT-001) and the layers elaborated (VER-STRUCT-001). Expected values are read out of the clauses | — |
| [`conftest.py`](conftest.py) | the package's location, or a skip on a host that has not fetched it | — |

**The upstream testbench has not run here** (VER-TB-001). It needs the suite's
pinned Verilator, which this host does not have ([`Q-001`](../ndf/open/Q-001.md)).
