# Stages and artifacts — the shape of their entries

What a `stages:` or `artifacts:` entry in `harness.yaml` is made of, and what
each field obliges `scripts/flow.sh` to do. These clauses fix the schema. The
stage list itself stays in the manifest ([[STG-MAP-001]], [[D-0004]]).

Each field table is read by `scripts/tests/test_harness_ndf_schema.py`
([[VER-SCHEMA-001]]), the same way as the tables in `roles.md`.

## A stage entry {#STG-STAGE-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-MAP-001
     derived-from=harness.yaml -->

Each key under `stages:` is a stage's name, and the order of the keys MUST be
the order the flow runs them in. Each entry MUST use no field outside this
table, MUST carry every `required` one, and MUST give only the values listed
where a row lists them. An `optional` row can still be required by another
field. `reuse-why` is an example: it is required beside `reuse`.

```text ndf:normative
title        required   what the stage does
map          required   who owns it, in the short form the stage table prints
why          optional   why the stage is shaped as it is
tier         optional   verification: it checks the stage above it
run          optional   bash | python | direct: how owner is invoked
owner        optional   the command, one per line
body         optional   shell: the logic is a function stage_<name>() in flow.sh
missing      optional   the MISSING report: a headline, then one reason per line
requires     optional   a path that must exist, or the stage reports missing
needs        optional   tool on PATH -> why the stage needs it
needs-impl   optional   required | rtl: the kind of source the stage needs
needs-stage  optional   an earlier stage whose success this one needs
gap          optional   what to call the stage when it reports a gap
owed         optional   the roles a stage with no owner would consume
on-fail      optional   soft
on-exit-2    optional   partial
reuse        optional   never
reuse-why    optional   why reuse is never, required beside it
gate-title   optional   a sub-step with its own row in the stage table
gate-map     optional   that sub-step's owner column
```

`needs-stage` MUST name a stage declared earlier ([[STG-MAP-003]]). `owed` MUST
name roles declared under `roles:`.

## A stage does exactly one thing {#STG-STAGE-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-STAGE-001
     derived-from=harness.yaml -->

A stage without `requires:` MUST have exactly one of these three fields:

- `owner:`, a command to run;
- `body:`, a function in `flow.sh`;
- `missing:`, a gap to report, which is what marks the stage as not implemented.

A stage with `requires:` MUST have `missing:` together with one of `owner:` and
`body:`. It runs its command for a design whose required path exists, and
reports `missing:` for a design whose path does not.

## How a stage runs {#STG-STAGE-003}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-STAGE-001
     derived-from=harness.yaml -->

The flow MUST run each line of `owner:` through the runner `run:` names, and a
later line MUST run only if the line before it succeeded. A tool named in
`needs:` that is not on `PATH` MUST make the stage FAIL, never skip.

Without the source that `needs-impl:` names, the stage MUST report MISSING
rather than fail inside its scripts:

- `required` needs a pyCircuit source;
- `rtl` needs RTL of any provenance.

A `<key>` placeholder in `owner:` MUST be one of the keys the flow substitutes:

```text ndf:normative
name ndf src top build tests surface surface-test variant gen repo python
```

The substitution MUST be textual, done by the shell at the moment the stage
runs. A value expanded earlier would be the one that was true when the run
started, and the relax-clock search rewrites `variant` while the run is in
progress.

## What a failure does {#STG-STAGE-004}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-STAGE-001
     depends-on=CHR-GOAL-002 derived-from=harness.yaml -->

A stage's non-zero exit MUST be recorded as FAIL. Without `on-fail:` it MUST
also stop the run, and with `on-fail: soft` the run continues. With
`on-exit-2: partial`, an exit of 2 MUST be recorded as PARTIAL, meaning the
stage ran and answered part of its question, and not as FAIL.

## An artifact entry {#STG-ART-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-MAP-001
     derived-from=harness.yaml -->

Each key under `artifacts:` names one file or directory the flow reads or
writes. Each entry MUST use no field outside this table, MUST carry every
`required` one, and MUST give only the values listed where a row lists them:

```text ndf:normative
path         required   repo-relative, templated on the design
by           optional   the stage that writes it; absent for an input to the flow
from         optional   the artifacts its stage read to produce it; absent for an input
kind         optional   clauses | pyloc | file | report | measured | dir | none: how to draw it
title        optional   the box's first line, required when kind is given
note         optional   the box's second line
at           optional   a column and a row in the figure, overriding the derived place
collect      optional   keep | stamp: copied into the run record, or fingerprinted there
records      optional   stimulus: the file is a stimulus tally the summary totals
presence     optional   optional: its absence is not evidence, and why says what writes it
when         optional   pycircuit | vendored: the kind of design that writes this file
why          optional   why the row is shaped as it is
```

`by` MUST name a stage, and every `from` entry MUST name an artifact. An artifact
with `collect` MUST have `by`. An artifact with `presence: optional` MUST have
`why`. `when` MUST NOT be used as a general per-design override. A stage that a
design does not run is answered by that design's `flow:` row
([[DES-FLOW-001]]).

## What is current {#STG-ART-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-ART-001
     derived-from=harness.yaml -->

What a stage last wrote MUST count as current only if both of these hold:

- every artifact whose `by` names the stage is present, apart from those with
  `presence: optional`;
- none of them is older than any artifact it was made `from`.

A stage whose artifacts carry no `from` MUST be reported `unknown` and run again,
not assumed current. `reuse: never` takes a stage out of this model in both
directions: it is never current, and it never makes a stage after it stale.
