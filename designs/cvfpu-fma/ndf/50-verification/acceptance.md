# Verification — acceptance criteria

## The fetched package is the pinned one {#VER-PIN-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=CHR-INTENT-001
     model=designs/cvfpu-fma/tests/test_cvfpu_fma.py -->

`hdl/scripts/pulp-suite.sh check cvfpu-fma` MUST pass before any other check
reads the sources: the archive was checked against its SHA-256 when fetched, and
the extracted `cvfpu/` tree and the package's shared files are checked against
their content digests every time ([[D-0002]]).

## The synthesis file list elaborates to the stated configuration {#VER-ELAB-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=PRM-CFG-001
     depends-on=VER-PIN-001,PRM-DER-001 model=designs/cvfpu-fma/tests/test_cvfpu_fma.py -->

The variant's `filelist.f` MUST elaborate with `cvfpu_fp32_fma_synth` as top
under Verilator without an error, and every value of [[PRM-CFG-001]]'s and
[[PRM-DER-001]]'s normative blocks MUST equal the value of the parameter of that
name in the elaborated design. The test reads the expected values out of the
clauses.

## The ports and the modules {#VER-PORT-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=IO-PORT-001,ARCH-TOP-001
     depends-on=VER-ELAB-001 model=designs/cvfpu-fma/tests/test_cvfpu_fma.py -->

The elaborated wrapper MUST have exactly the ports [[IO-PORT-001]]'s normative
block names, each of the width it gives and in the direction its suffix gives,
and exactly the modules [[ARCH-TOP-001]]'s block names.

## Every operation against an exact reference {#VER-ARITH-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit
     verifies=ARITH-OP-001,ARITH-RND-001,ARITH-ZERO-001,SPC-NAN-001,SPC-INF-001,SPC-BOX-001,FLAG-SET-001,FLAG-UF-001
     depends-on=VER-PIN-001 model=designs/cvfpu-fma/tests/test_cvfpu_fma.py -->

The wrapper, compiled by Verilator around a vector bench, MUST return for every
vector the result and the flags that `tests/fp32_fma_ref.py` computes. That
reference rounds the exact rational result of [[ARITH-OP-001]] once, in Python
fractions with no host floating point, under the rules of [[ARITH-RND-001]],
[[ARITH-ZERO-001]], [[SPC-NAN-001]], [[SPC-INF-001]], [[SPC-BOX-001]] and
[[FLAG-SET-001]], with IEEE tininess after rounding. The vectors are:

```text ndf:normative
directed   every rounding mode 0-5 x every operation x the special operands
random     50000 from a fixed seed: random words, near-zero and near-overflow
           exponents, near-cancelling addends, 5 % with a random boxing mask
```

Every difference MUST be one of [[FLAG-UF-001]]'s class, and the directed
vectors MUST include at least one of that class, so the exception is checked
rather than merely tolerated.

## The handshake passes through {#VER-HS-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=HS-PASS-001
     depends-on=VER-ARITH-001 model=designs/cvfpu-fma/tests/test_cvfpu_fma.py -->

On every vector of [[VER-ARITH-001]], which drives the six handshake and
side-band inputs with random bits, each output of [[HS-PASS-001]]'s normative
block MUST equal the input its row names.

## The suite's UVM regression {#VER-TB-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none verifies=ARITH-RND-001,SPC-NAN-001,FLAG-SET-001
     depends-on=VER-PIN-001 model=designs/cvfpu-fma/tests/test_cvfpu_fma.py -->

The suite's `cvfpu_tb` — OpenHW's CVFPU UVM environment with its MPFR-based
reference model, restricted to binary32 arithmetic for this variant — MUST pass
all 300 of its cases (6 test classes x 50 seeds, 10 transactions each), built
and run by `hdl/scripts/pulp-suite.sh testbench cvfpu-fma` with the suite's
pinned Verilator `08bbef72`; the test runs it when `PULP_SUITE_TESTBENCH=1`,
about twenty minutes. The regression skips four vector classes by design, among
them [[FLAG-UF-001]]'s.

## The routed design against the suite's constraints {#VER-TIME-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none verifies=CON-CLK-001
     depends-on=VER-PIN-001 -->

`scripts/flow.sh --design cvfpu-fma synth pnr` MUST report `pnr` as closed: the
suite's SDC read from the fetched package (`pnr/constraint.sdc`), ASAP7 RVT,
setup at TT and hold at FF, every setup and hold slack non-negative and no DRC
violation in `build/pnr/pnr.txt`. The flow's own verdict is the check; it runs
on demand, not on every test run. On 2026-12-09 it did not close ([[Q-002]]).
