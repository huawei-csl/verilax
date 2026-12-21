# NDF — PULP Serial Link

This folder is the normative description of the PULP Serial Link as the PULP
benchmark suite (pulp-platform/eda-benchmarks) prepares it in its `default`
variant: an off-chip link that carries AXI4 traffic between two chips over
eight double-data-rate lanes and a forwarded clock, with credit-based flow
control and an APB register file. It is the smallest of the four suite designs
projected here, beside `cvfpu-fma`, `ibex` and `cv32e40p`.

**The sources are fetched at a pin, elaborate, and pass the suite's testbench.**
`hdl/scripts/pulp-suite.sh` fetches them outside the repository and checks them
against their digests ([[VER-PIN-001]], [[D-0002]]). The configuration, the
ports, the layers and the register map are checked against the sources
([[VER-ELAB-001]], [[VER-PORT-001]], [[VER-STRUCT-001]], [[VER-REG-001]]); the
link's behaviour by the upstream testbench under the suite's pinned simulator
([[VER-TB-001]]).

## Authority

This tree **projects**: it describes a design other people wrote, as
[`../../xiangshan/`](../../xiangshan/ndf/README.md) and
[`../../h264/`](../../h264/ndf/README.md) do.

1. **AMBA AXI4 and APB** — external and normative for the two bus interfaces.
2. **The suite's package at the pin** — for everything else. A clause is read
   from it and says how (`origin=pulp-suite#serial_link/<path>`,
   `origin-status=`); it is never written from upstream's documentation
   ([[CHR-SCOPE-002]]).

## Layout

```text
ndf/
  ndf.yaml              manifest
  NDF_changes.md        change log
  00-charter/           CHR-*   intent and boundary
  10-architecture/      ARCH-*  layers and clock domains; PRM-* the compiled configuration
  20-behavior/          PROT-*  LINK-*  PHY-*  REG-*  one file per layer, and the registers
  30-interfaces/        IO-*    the wrapper's ports
  40-constraints/       CON-*   the suite's ASAP7 SDC; the power grid's IR-drop limit
                        PRM-*   the flow freedoms: five ORFS knobs, kind=option
  50-verification/      VER-*   the pin, the elaboration, the registers, the testbench
  decisions/            D-*     decision records
  open/                 Q-*     open questions
```

## Conventions

Identical to [`../../NDF.md`](../../NDF.md). **No groups.** Paths in `origin=`
are relative to the package's `serial_link/` directory, which
`hdl/scripts/pulp-suite.sh where serial-link` prints.

## Status

Baseline `spec-v0.1`, `status=draft`. Five of the six acceptance criteria run
on every test run; [[VER-TB-001]], the one that exercises the link, runs when
`PULP_SUITE_TESTBENCH=1` and passed all 16 cases on 2026-12-09 ([[Q-001]],
closed). A sweep of the two link clocks found no receive overrun up to 64× and
the FIFO never past 7 of 32 entries, though no bound is proved ([[Q-002]]); it
found instead that a link started while the other is in reset breaks the flit
framing for good ([[Q-003]]). The routed link is checked against the suite's
ASAP7 constraints through the flow and misses its 500 ps link clock by 205 ps
([[VER-TIME-001]], [[Q-004]]).
