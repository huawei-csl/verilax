# The stage map — the flow's shape, in one place

`scripts/flow.sh` is a driver, not an implementation. The clauses here say where
the flow's shape lives and what keeps the copies of it from drifting apart.

## The flow's shape is declared once {#STG-MAP-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001
     derived-from=harness.yaml -->

These facts MUST be declared once, in the catalogue under
`10-architecture/manifest/`, from which `harness.yaml` is rebuilt byte for byte
([[D-0006]]):

- the order of the stages;
- each stage's command and fail policy;
- for every file the flow writes, what it was made from and the stage that
  wrote it.

`scripts/flow.sh`, `scripts/design.py` and the run report MUST read them from
`harness.yaml`, through `scripts/harness.py`. None of them may keep its own
list, and `harness.yaml` MUST be exactly what the catalogue rebuilds.

A stage MAY keep a body in `flow.sh` when its logic is not a single command, but
its place in the order and its artifacts are still declared in the manifest
([[D-0003]]).

## Every design answers for every stage {#STG-MAP-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-002
     depends-on=STG-MAP-001 derived-from=harness.yaml -->

Every design's `design.yaml` MUST give a verdict for every stage the manifest
declares, `run` or one of the two skips of [[HAR-VRD-002]]. A stage added to the
manifest MUST make the tree fail its check until every design has answered for
it. A new stage is a change to `harness.yaml` and to every `design.yaml`, never
to `flow.sh` alone.

## Roles and stages name each other {#STG-MAP-003}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=STG-MAP-001
     derived-from=harness.yaml -->

Every stage that a role names as one of its consumers MUST be declared under
`stages:`. A dependency between stages MUST name an earlier stage that exists,
and the graph of artifacts MUST have no cycle. A stage whose dependency is unmet
is skipped rather than failed. A dependency that can never be met would
therefore skip its stage on every run, and the check refuses it before the run
starts.
