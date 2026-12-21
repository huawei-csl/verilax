# Verification — acceptance criteria

## The fetched package is the pinned one {#VER-PIN-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=CHR-INTENT-001
     model=designs/cv32e40p/tests/test_cv32e40p.py -->

`hdl/scripts/pulp-suite.sh check cv32e40p` MUST pass before any other check
reads the sources: the archive was checked against its SHA-256 when fetched, and
the extracted `cv32e40p/` tree and the package's shared files are checked
against their content digests every time ([[D-0002]]).

## The synthesis file list elaborates to the stated configuration {#VER-ELAB-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=PRM-CFG-001
     depends-on=VER-PIN-001,PRM-DER-001 model=designs/cv32e40p/tests/test_cv32e40p.py -->

The variant's `filelist.f` MUST elaborate with `cv32e40p_core` as top under
Verilator without an error, and every value of [[PRM-CFG-001]]'s and
[[PRM-DER-001]]'s normative blocks MUST equal the value of the parameter of that
name in the elaborated design. The test reads the expected values out of the
clauses.

## The ports and the modules {#VER-PORT-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=IO-PORT-001,MEM-PORT-001,ARCH-TOP-001
     depends-on=VER-ELAB-001 model=designs/cv32e40p/tests/test_cv32e40p.py -->

The elaborated core MUST have exactly the ports [[IO-PORT-001]]'s normative
block names, each of the width it gives and in the direction its suffix gives;
every name in [[MEM-PORT-001]]'s block MUST be one of them; and the design MUST
consist of exactly the modules [[ARCH-TOP-001]]'s block names.

## The testbench simulates the core that is built {#VER-BENCH-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=PRM-CFG-001,ARCH-CG-001
     depends-on=VER-ELAB-001 model=designs/cv32e40p/tests/test_cv32e40p.py -->

The suite's `tb_top`, elaborated from its own file list, MUST instantiate a
`cv32e40p_core` with exactly the wrapper's parameters, and its file list MUST
name every RTL file of the synthesis file list, the behavioural clock gate of
[[ARCH-CG-001]] included.

## Hello world {#VER-HELLO-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none verifies=BOOT-ADDR-001,BOOT-FETCH-001,MEM-PORT-001
     depends-on=VER-BENCH-001 model=designs/cv32e40p/tests/test_cv32e40p.py -->

The suite's `tb_top` MUST run upstream's `hello_world` from the boot address to
its software-reported success, built and run by `hdl/scripts/pulp-suite.sh
testbench cv32e40p` with the suite's pinned simulator, the PyPI package
`verilator==5.48.0`; the test runs it when `PULP_SUITE_TESTBENCH=1`.

## Interrupts {#VER-IRQ-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none verifies=IRQ-MAP-001
     depends-on=VER-BENCH-001 model=designs/cv32e40p/tests/test_cv32e40p.py -->

Under the same command and condition as [[VER-HELLO-001]], the suite's
`interrupt` program MUST pass: it raises every unmasked interrupt in sequence,
all at once and at random through the bench's memory-mapped interrupt
generator, and checks that each is served.

## The RISC-V compliance programs {#VER-ISA-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=ISA-BASE-001
     depends-on=VER-PIN-001 model=designs/cv32e40p/tests/test_cv32e40p.py -->

The core MUST pass every program of the RISC-V compliance suite the package
ships for Ibex, each run to its end and its signature compared word by word with
the reference:

```text ndf:normative
84 programs    44 rv32i, 8 rv32im, 25 rv32imc, 6 rv32Zicsr, 1 rv32Zifencei
harness        tests/compliance/cv32e40p_compliance_tb.sv: Ibex's compliance top with
               cv32e40p_core in place of ibex_top, the package's bus.sv and
               riscv_testutil.sv unchanged, RAM at 0x0, test device at 0x20000
start          boot_addr_i 0x80 and mtvec_addr_i 0x0, the addresses Ibex derives from
               its boot address 0x0
```

The programs and references are the package's, built for Ibex's harness; the
harness is this repository's, so the check is not the suite's own. It runs on
every test run under any Verilator 5, and the test also runs one program against
another's reference, which MUST fail.

## The routed design against the suite's constraints {#VER-TIME-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none verifies=CON-CLK-001
     depends-on=VER-PIN-001 -->

`scripts/flow.sh --design cv32e40p synth pnr` MUST report `pnr` as closed: the
suite's SDC read from the fetched package (`pnr/constraint.sdc`), ASAP7 RVT,
setup at TT and hold at FF, every setup and hold slack non-negative and no DRC
violation in `build/pnr/pnr.txt`. The flow's own verdict is the check; it runs
on demand, not on every test run. On 2026-12-09 it did not close ([[Q-002]]).
