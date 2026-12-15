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

`scripts/flow.sh` and the run report MUST read them from `harness.yaml` through
`scripts/harness.py`. `scripts/design.py` reads only the stage list, directly,
because `harness.py` imports it ([[CLI-DES-001]]). None of them may keep its own
list, and `harness.yaml` MUST be exactly what the catalogue rebuilds.

A stage MAY keep a body in `flow.sh` when its logic is not a single command, but
its place in the order and its artifacts are still declared in the manifest
([[D-0003]]).

## How the catalogue becomes `harness.yaml` {#STG-MAP-004}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-MAP-001 -->

`harness.yaml` MUST be the concatenation, with no separator, of the normative
blocks of every clause under `10-architecture/manifest/`. The files are taken in
order of filename and the clauses in order within each file. A clause with
`status=deprecated` is left out. Each block holds one chunk of the file, ending
in its own newline.

A chunk starts at a key line: a top-level key, or a two-space key inside one
of the mapping sections `provenance`, `verdicts`, `bindings`, `classes`,
`roles`, `generators`, `stages`, `stage-notes` and `artifacts`. It takes with
it the comment and blank lines just above it, at two spaces of indentation or
less. The first chunk also holds the file's header comment.

The file MUST stay inside the subset that `scripts/harness.py` reads:

- two-space nesting;
- `key: value` scalars, where a ` #` ends the value;
- nested maps;
- `[a, b]` flow lists;
- `|` block scalars, which end at the first non-blank line indented no deeper
  than their key;
- comment lines.

No key MAY appear twice in one map. Both readers keep the last copy without a
word, so the first would be text that nobody reads.

## Every design answers for every stage {#STG-MAP-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-002
     depends-on=STG-MAP-001 derived-from=harness.yaml -->

Every design MUST answer for every stage the manifest declares, `run` or one of
the two skips of [[HAR-VRD-002]]: by a row of its own `design.yaml`, or by its
class's default for the stage ([[DES-FLOW-002]]). A stage added to the manifest
MUST carry a default for every class, or the tree fails its check, so every
design has answered for it. A new stage is a change to `harness.yaml`, and to a
`design.yaml` only where that design is the exception, never to `flow.sh`
alone.

## Roles and stages name each other {#STG-MAP-003}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=STG-MAP-001
     derived-from=harness.yaml -->

Every stage that a role names as one of its consumers MUST be declared under
`stages:`. A dependency between stages MUST name an earlier stage that exists,
and the graph of artifacts MUST have no cycle. A stage whose dependency is unmet
is skipped rather than failed. A dependency that can never be met would
therefore skip its stage on every run, and the check refuses it before the run
starts.
