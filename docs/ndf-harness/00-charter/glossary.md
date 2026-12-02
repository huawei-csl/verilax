# Glossary

The terms this tree uses in a sense narrower than everyday English.

## Role {#DEF-ROLE-001}
<!-- ndf: kind=def layer=L1 status=draft since=0.1 derived-from=harness.yaml -->

One part of the skeleton a design of a given class is owed: an implementation, an
oracle, a stimulus vocabulary, a timing constraint set. A role has a provenance
([[HAR-PROV-001]]), a binding that resolves it to a path, and the stages that
consume it. `harness.yaml` under `roles:` holds the list.

## Stage {#DEF-STAGE-001}
<!-- ndf: kind=def layer=L1 status=draft since=0.1 derived-from=harness.yaml -->

One step of `scripts/flow.sh`: a command, a fail policy, and the artifacts it
writes. `harness.yaml` under `stages:` holds the order of the stages and
everything else about them ([[STG-MAP-001]]).

## Class {#DEF-CLASS-001}
<!-- ndf: kind=def layer=L1 status=draft since=0.1 derived-from=harness.yaml -->

What kind of design something is, which decides the roles it is owed and what
conformance means for it. There are two classes, `dataflow` and `compute`
([[HAR-CLASS-001]]).

## Generator {#DEF-GEN-001}
<!-- ndf: kind=def layer=L1 status=draft since=0.1 derived-from=harness.yaml -->

A script in this repository that produces a role from a design's NDF tree.
`harness.yaml` under `generators:` names each generator, including the ones that
do not exist yet. A generator that is named but not implemented is a finding,
not an omission.

## RTL {#DEF-RTL-001}
<!-- ndf: kind=def layer=L1 status=draft since=0.1 -->

Register-transfer-level hardware description: the Verilog that `rtl` emits
from a pyCircuit source, or SystemVerilog a design vendors and names itself.
The physical stages map RTL of either provenance.

## GDS {#DEF-GDS-001}
<!-- ndf: kind=def layer=L1 status=draft since=0.1 -->

The routed layout `pnr` writes, `6_final.gds`. It is the end of the flow that
[[CHR-GOAL-001]] names, and the input that `signoff` checks.

## ORFS, ASAP7 and the PDK {#DEF-ORFS-001}
<!-- ndf: kind=def layer=L1 status=draft since=0.1 -->

OpenROAD-flow-scripts, the Makefile place-and-route flow vendored at
`toolchains/openroad`, and ASAP7, the predictive 7 nm process design kit
(**PDK**) it ships as a platform. Both are vendored, and neither is a role ([[HAR-PROV-005]]).

## SDC {#DEF-SDC-001}
<!-- ndf: kind=def layer=L1 status=draft since=0.1 -->

Synopsys Design Constraints, the Tcl file of timing constraints a design's
`constraints` role resolves to: `designs/<name>/pnr/constraint.sdc`, or
`FLOW_SDC` ([[CLI-ENV-001]]). The flow reads one fact from it, the clock period
that `set clk_period` states in ps, and hands the whole file to ORFS.

## MISSING {#DEF-MISSING-001}
<!-- ndf: kind=def layer=L1 status=draft since=0.1 -->

Two uses with one meaning, which is that the repository owes something it does
not have. For a role, it is the verdict for an artifact that has an address but
is not on disk ([[HAR-VRD-001]]). For a stage, it is the verdict for exit 42,
or for a stage this repository does not implement ([[STG-STAGE-004]]).

## A stage's verdict {#DEF-VERDICT-001}
<!-- ndf: kind=def layer=L1 status=draft since=0.1 -->

What a run records for one stage. There are eight values.

- **ok**: the stage ran and stood behind its result.
- **FAIL**: it ran, and its exit was neither 0, 2 on a partial stage, nor a
  42 that [[STG-STAGE-004]] reads as MISSING.
- **MISSING**: the repository owes the stage and cannot run it ([[DEF-MISSING-001]]).
- **PARTIAL**: it ran and answered part of its question.
- **KILLED**: it was stopped by a signal.
- **n/a**: the design's `flow:` row skips it.
- **reused**: freshness vouched for what it last wrote.
- **not-run**: it was selected and never ran.

[[STG-STAGE-004]] maps exit codes to these, and [[CLI-SPAN-002]] gives the
`not-run` gate.

## README {#DEF-README-001}
<!-- ndf: kind=def layer=L1 status=draft since=0.1 -->

A tree's `README.md`, at the root of the tree. It carries the four sections of
[[FMT-TREE-001]] and nothing the format already states. Unqualified, it means
the tree's own README and not the repository's top-level `README.md`. The
second is named by its path where a clause means it.

## YAML {#DEF-YAML-001}
<!-- ndf: kind=def layer=L1 status=draft since=0.1 -->

The data format of `harness.yaml`, `design.yaml` and `ndf.yaml`. Each one is
read by a hand-written reader for its own subset, not by a YAML library, so
that the shell stages and the linter run before anything is installed. Tests
hold the readers of `harness.yaml` and `ndf.yaml` to a real YAML parser
([[FMT-MAN-001]]).
