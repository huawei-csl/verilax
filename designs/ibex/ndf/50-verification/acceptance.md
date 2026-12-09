# Verification — acceptance criteria

## The fetched package is the pinned one {#VER-PIN-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 verifies=CHR-INTENT-001
     model=designs/ibex/tests/test_ibex.py -->

`hdl/scripts/pulp-suite.sh check ibex` MUST pass before any other check reads
the sources: the archive was checked against its SHA-256 when fetched, and the
extracted `ibex/` tree and the package's shared files are checked against their
content digests every time ([[D-0002]]).

## The synthesis file list elaborates to the stated configuration {#VER-ELAB-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 verifies=PRM-CFG-001
     depends-on=VER-PIN-001,PRM-DER-001 model=designs/ibex/tests/test_ibex.py -->

The variant's `filelist.f`, with the one package [[D-0003]] adds, MUST elaborate
with `ibex_minimal_synth` as top under Verilator without an error, and every
value of [[PRM-CFG-001]]'s and [[PRM-DER-001]]'s normative blocks MUST equal the
value of that parameter of the elaborated `ibex_top` or, for the derived values,
of the design. The test reads the expected values out of the clauses.

## The ports, their structs and the modules {#VER-PORT-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 verifies=IO-PORT-001,MEM-PORT-001,ARCH-TOP-001
     depends-on=VER-ELAB-001 model=designs/ibex/tests/test_ibex.py -->

The elaborated wrapper MUST have exactly the ports [[IO-PORT-001]]'s normative
block names, each of the width it gives and in the direction its suffix gives;
`inputs_i` and `outputs_o` MUST have exactly the fields [[MEM-PORT-001]]'s block
names, in that order; and the design MUST consist of exactly the modules
[[ARCH-TOP-001]]'s block names.

## The testbenches simulate the configuration that is built {#VER-BENCH-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 verifies=PRM-DBG-001
     depends-on=VER-ELAB-001 model=designs/ibex/tests/test_ibex.py -->

Each of the suite's two testbench tops — `ibex_riscv_compliance`, with the
suite's `-GRV32ZC=3`, and `ibex_simple_system`, which the co-simulation also
uses — elaborated from its own file list, MUST instantiate an `ibex_top` whose
parameters equal the wrapper's in every parameter except the four
[[PRM-DBG-001]] names.

## The RISC-V compliance programs {#VER-COMP-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 verifies=ISA-BASE-001,ISA-EXCL-001
     depends-on=VER-BENCH-001 model=designs/ibex/tests/test_ibex.py -->

The suite's `ibex_riscv_compliance_tb` MUST pass all 84 of its programs —
44 `rv32i`, 8 `rv32im`, 25 `rv32imc`, 6 `rv32Zicsr`, 1 `rv32Zifencei` — each
run to its end and its signature compared word by word with the reference, and
MUST list none of [[ISA-EXCL-001]]'s four. Built and run by
`hdl/scripts/pulp-suite.sh testbench ibex` with the suite's pinned Verilator
`ea338be9`; the test runs it when `PULP_SUITE_TESTBENCH=1`.

## A program runs on the simple system {#VER-SYS-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 verifies=BOOT-ADDR-001,MEM-PORT-001
     depends-on=VER-BENCH-001 model=designs/ibex/tests/test_ibex.py -->

The suite's `ibex_simple_system_tb` MUST run upstream's `hello_test` from the
boot address to its software-reported success, under the same command and
condition as [[VER-COMP-001]].

## CoreMark, co-simulated {#VER-COSIM-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 verifies=ISA-BASE-001,MEM-MIS-001
     depends-on=VER-BENCH-001 model=designs/ibex/tests/test_ibex.py -->

The suite's `ibex_cosim_tb` MUST run CoreMark (10 iterations, its CRC checked by
the program) with every retired instruction compared against lowRISC's Spike at
the commit Ibex's CI pins, under the same command and condition as
[[VER-COMP-001]].
