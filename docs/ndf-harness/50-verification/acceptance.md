# Acceptance — what checks each contract

Each criterion here names the executable that checks it (`model=`). None of them
restates the manifest: each one says which contract a check holds, and the check
reads `harness.yaml` and every `design.yaml` itself. `scripts/wt.sh verify` runs
all three of them before any commit lands on `main`.

## The manifest describes this repository {#VER-MAN-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1
     verifies=HAR-PROV-001,HAR-CLASS-001,STG-MAP-001,STG-MAP-003
     model=scripts/harness.py -->

`scripts/harness.py check` MUST exit 0 on every commit that lands on `main`, and
so MUST `scripts/tests/test_harness_manifest.py` and
`scripts/tests/test_stage_manifest.py`. Between them they refuse:

- a role whose provenance is not one of the declared four;
- a role that names a stage `stages:` does not declare;
- a stage dependency that names a later stage or a stage that does not exist;
- an artifact graph with a cycle;
- a design whose class the manifest does not know.

The stage-manifest tests also check that the flow reads the stage list the same
way the manifest states it.

## Every design answers for every stage {#VER-DES-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1
     verifies=STG-MAP-002,HAR-VRD-002 model=scripts/design.py -->

`scripts/design.py check` MUST exit 0 on every commit that lands on `main`. It
refuses a design whose `flow:` table lacks a row for a declared stage, names an
undeclared one, uses a verdict other than `run`, `n/a` and `unserved`, or skips a
stage without a reason. `scripts/tests/test_design_manifest.py` holds the same
properties as tests.

## The report's verdicts and numbers {#VER-REP-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1
     verifies=HAR-VRD-001,HAR-VRD-003,HAR-PROV-004
     model=scripts/tests/test_harness_manifest.py -->

`scripts/tests/test_harness_manifest.py` MUST pass on every commit that lands on
`main`. It checks that an unaddressed role reports `unbound` and not `MISSING`,
that a role's `n/a` is derived from its stages and carries the design's own
reason, that an `unserved` stage does not excuse a role, and that every command
of `scripts/harness.py`, `report` among them, runs over the real tree.

What it does not check is the substance of the two numbers in [[HAR-VRD-003]].
It checks that `report` runs, not what it prints.
