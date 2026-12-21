# NDF — CVFPU fused multiply-add, binary32

This folder is the normative description of CVFPU's fused multiply-add unit as
the PULP benchmark suite (pulp-platform/eda-benchmarks) prepares it in its
`fp32_fma` variant: one IEEE 754 binary32 fused multiply-add with its add,
subtract and multiply special cases, the RISC-V NaN and flag rules, and no
pipeline register. It is one of the four suite designs projected here, beside
`serial-link`, `ibex` and `cv32e40p`.

**The sources are fetched at a pin; the unit is checked operation by
operation.** `hdl/scripts/pulp-suite.sh` fetches them outside the repository and
checks them against their digests ([[VER-PIN-001]], [[D-0002]]). On every test
run, Verilator compiles the wrapper around a vector bench, and about 92 000
operations — every operation and rounding mode on the special operands, and
50 000 random ones — are compared with an exact reference written in Python
fractions ([[VER-ARITH-001]]). They agree on every result bit; the flags differ
in one documented class, where the unit does not raise underflow on a result
that rounds up to the smallest normal number ([[FLAG-UF-001]], [[Q-001]]).

## Authority

This tree **projects**: it describes a design other people wrote, as
[`../../serial-link/`](../../serial-link/ndf/README.md) does.

1. **IEEE 754-2019 and the RISC-V F extension** — external and normative for
   what binary32 arithmetic, its NaNs and its flags are. Where the unit departs
   from them, the clause states what the unit does and an open question records
   the departure ([[Q-001]]).
2. **The suite's package at the pin** — for everything else. A clause is read
   from it and says how (`origin=pulp-suite#cvfpu/<path>`, `origin-status=`);
   it is never written from upstream's documentation ([[CHR-SCOPE-002]]).

## Layout

```text
ndf/
  ndf.yaml              manifest
  NDF_changes.md        change log
  00-charter/           CHR-*   intent and boundary
  10-architecture/      ARCH-*  the wrapper and its modules; PRM-* the compiled configuration
  20-behavior/          ARITH-* the operations, the rounding, the datapath
                        SPC-*   NaNs, infinities, NaN-boxing
                        FLAG-*  the exception flags
                        HS-*    the handshake and the side-band fields
  30-interfaces/        IO-*    the wrapper's ports
  40-constraints/       CON-*   the suite's ASAP7 SDC; the power grid's IR-drop limit
                        PRM-*   the flow freedoms: five ORFS knobs, kind=option
  50-verification/      VER-*   the pin, the elaboration, the vector check, the UVM regression
  decisions/            D-*     decision records
  open/                 Q-*     open questions
```

## Conventions

Identical to [`../../NDF.md`](../../NDF.md). **No groups.** Paths in `origin=`
are relative to the package's `cvfpu/` directory, which
`hdl/scripts/pulp-suite.sh where cvfpu-fma` prints. `a`, `b` and `c` are
`operands_i[0]`, `[1]` and `[2]` throughout.

## Status

Baseline `spec-v0.1`, `status=draft`. Five of the six acceptance criteria run
on every test run. [[VER-TB-001]], the suite's UVM regression, runs with the
suite's pinned Verilator when `PULP_SUITE_TESTBENCH=1`; on 2026-12-09 all 300
cases passed, 4 859 operations checked against its MPFR model and 7 skipped by
its own filter. Whether the underflow difference is the unit's defect or the
contract's is open ([[Q-001]]). The routed unit is checked against the suite's
ASAP7 constraint through the flow and misses it by 1.9 ns: its path is about
3.2 ns, the target 1.3 ns ([[VER-TIME-001]], [[Q-002]]).
