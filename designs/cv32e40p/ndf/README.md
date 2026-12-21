# NDF — CV32E40P, default configuration

This folder is the normative description of OpenHW Group's CV32E40P as the PULP
benchmark suite (pulp-platform/eda-benchmarks) prepares it in its `default`
variant: a 32-bit RISC-V core executing RV32IMC in machine mode, with none of
its optional features — no PULP extensions, no cluster interface, no floating
point. It is the fourth of the suite designs projected here, beside
`serial-link`, `cvfpu-fma` and `ibex`.

**The sources are fetched at a pin, and the suite's two programs run.**
`hdl/scripts/pulp-suite.sh` fetches them outside the repository and checks them
against their digests ([[VER-PIN-001]], [[D-0002]]). The configuration, the
ports and the modules are checked against the elaborated sources on every test
run, as is the core the testbench simulates ([[VER-BENCH-001]]). The suite's
`hello_world` and `interrupt` programs run with its pinned simulator, and the
84 RISC-V compliance programs the package ships for Ibex run on this core in a
harness of this repository's ([[VER-ISA-001]]).

## Authority

This tree **projects**: it describes a design other people wrote, as
[`../../serial-link/`](../../serial-link/ndf/README.md) does.

1. **The RISC-V unprivileged and privileged specifications** — external and
   normative for the instruction set.
2. **The suite's package at the pin** — for everything else. A clause is read
   from it and says how (`origin=pulp-suite#cv32e40p/<path>`,
   `origin-status=`); it is never written from upstream's documentation
   ([[CHR-SCOPE-002]]).

## Layout

```text
ndf/
  ndf.yaml              manifest
  NDF_changes.md        change log
  00-charter/           CHR-*   intent and boundary
  10-architecture/      ARCH-*  the modules and the clock gate; PRM-* the compiled configuration
  20-behavior/          ISA-*   BOOT-*  MEM-*  IRQ-*  the instruction set, boot, the memory
                                ports, interrupts
  30-interfaces/        IO-*    the core's ports
  40-constraints/       CON-*   the suite's ASAP7 SDC; the power grid's IR-drop limit
                        PRM-*   the flow freedoms: five ORFS knobs, kind=option
  50-verification/      VER-*   the pin, the elaboration, the bench's configuration, the
                                suite's two programs
  decisions/            D-*     decision records
  open/                 Q-*     open questions
```

## Conventions

Identical to [`../../NDF.md`](../../NDF.md). **No groups.** Paths in `origin=`
are relative to the package's `cv32e40p/` directory, which
`hdl/scripts/pulp-suite.sh where cv32e40p` prints.

## Status

Baseline `spec-v0.1`, `status=draft`. Five of the seven acceptance criteria
run on every test run, the compliance programs among them ([[Q-001]], closed);
the two that run the suite's programs run when `PULP_SUITE_TESTBENCH=1`, and on
2026-12-09 both passed. The routed design is checked against the suite's
ASAP7 constraints through the flow and does not meet them ([[VER-TIME-001]],
[[Q-002]]).
