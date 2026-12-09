# cvfpu-fma — verification harness

| File | What it is | harness.yaml role |
| --- | --- | --- |
| [`test_cvfpu_fma.py`](test_cvfpu_fma.py) | five acceptance criteria of [`acceptance.md`](../ndf/50-verification/acceptance.md): the fetched package against its pin (VER-PIN-001); the synthesis file list elaborated by Verilator, its parameters against `PRM-CFG-001` and `PRM-DER-001` (VER-ELAB-001); the wrapper's ports, their widths, and its modules (VER-PORT-001); about 92 000 operations through the compiled wrapper against the exact reference (VER-ARITH-001) and its handshake outputs against their inputs (VER-HS-001); with `PULP_SUITE_TESTBENCH=1`, the suite's 300-case UVM regression (VER-TB-001). Expected values are read out of the clauses | — |
| [`fp32_fma_ref.py`](fp32_fma_ref.py) | the exact reference: the rational result rounded once, IEEE 754-2019 flags with tininess after rounding, the RISC-V NaN rules; Python fractions, no host floating point | — |
| [`fma_vec_tb.sv`](fma_vec_tb.sv) | the vector bench: one operation per line in, the wrapper's outputs per line out | — |
| [`conftest.py`](conftest.py) | the package's location, or a skip on a host that has not fetched it | — |

The vector check takes about ten seconds and needs any Verilator 5 on `PATH`.
**The suite's UVM regression** (VER-TB-001) runs only with
`PULP_SUITE_TESTBENCH=1`: it takes the suite's pinned Verilator, Z3, MPFR and
GMP, which `hdl/scripts/pulp-suite.sh simulator cvfpu-fma` and `deps` install
host-locally, and about twenty minutes on 24 cores.
