# NDF — Ibex, minimal configuration

This folder is the normative description of lowRISC's Ibex as the PULP
benchmark suite (pulp-platform/eda-benchmarks) prepares it in its `minimal`
variant: a 32-bit RISC-V core executing RV32IMC with Zcb and Zcmp in machine and
user mode, two pipeline stages, a flip-flop register file, the fast multiplier,
and no cache, branch predictor, memory protection or security hardening. It is
one of the four suite designs projected here, beside `serial-link`, `cvfpu-fma`
and `cv32e40p`.

**The sources are fetched at a pin, and the suite's testbenches run.**
`hdl/scripts/pulp-suite.sh` fetches them outside the repository and checks them
against their digests ([[VER-PIN-001]], [[D-0002]]). The configuration, the
ports and the modules are checked against the elaborated sources on every test
run, as is the configuration each testbench top simulates ([[VER-BENCH-001]]):
it differs from the synthesised one in the debug module's four addresses
([[PRM-DBG-001]]). The suite's 84 compliance programs, its simple system and
CoreMark co-simulated against Spike run with its pinned Verilator.

## Authority

This tree **projects**: it describes a design other people wrote, as
[`../../serial-link/`](../../serial-link/ndf/README.md) does.

1. **The RISC-V unprivileged and privileged specifications** — external and
   normative for the instruction set. Where the core departs from the
   architectural tests, [[ISA-EXCL-001]] lists it.
2. **The suite's package at the pin** — for everything else. A clause is read
   from it and says how (`origin=pulp-suite#ibex/<path>`, `origin-status=`); it
   is never written from upstream's documentation ([[CHR-SCOPE-002]]).

## Layout

```text
ndf/
  ndf.yaml              manifest
  NDF_changes.md        change log
  00-charter/           CHR-*   intent and boundary
  10-architecture/      ARCH-*  the modules and the pipeline; PRM-* the compiled configuration
  20-behavior/          ISA-*   BOOT-*  MEM-*  IRQ-*  the instruction set, boot, the memory
                                ports, interrupts
  30-interfaces/        IO-*    the wrapper's ports
  40-constraints/       CON-*   the suite's ASAP7 SDC; the power grid's IR-drop limit
                        PRM-*   the flow freedoms: five ORFS knobs, kind=option
  50-verification/      VER-*   the pin, the elaboration, the benches' configuration, the
                                suite's three testbenches
  decisions/            D-*     decision records
  open/                 Q-*     open questions
```

## Conventions

Identical to [`../../NDF.md`](../../NDF.md). **No groups.** Paths in `origin=`
are relative to the package's `ibex/` directory, which
`hdl/scripts/pulp-suite.sh where ibex` prints.

## Status

Baseline `spec-v0.1`, `status=draft`. Five of the eight acceptance criteria run
on every test run; the three that run the suite's testbenches run when
`PULP_SUITE_TESTBENCH=1`, and on 2026-12-09 all 86 of their cases passed. The
fetch enable and the interrupts are driven by a bench of this repository's on
every test run ([[VER-IRQ-001]], [[Q-001]] closed); The routed design is checked against the suite's
ASAP7 constraints through the flow and does not meet them ([[VER-TIME-001]],
[[Q-002]]).
