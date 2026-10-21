# Charter — what the harness is for

The harness is the part of this repository that is not a design: the manifest
that says what a design is owed, the scripts that produce it, and the flow that
carries a design from its NDF tree down to a routed layout. This file states what
it is for, and what it is not.

## The target {#CHR-GOAL-001}
<!-- ndf: kind=req level=must layer=L0 status=draft since=0.1 derived-from=README.md -->

Given a new NDF tree and the `design.yaml` beside it, the harness MUST carry the
design to a routed GDS, together with a verification harness that the NDF itself
specifies, without an artifact that a person writes by hand for that design.

This is the sentence at the top of the repository's README. It is an L0 intent,
and the harness does not meet it today. Most of the roles a design needs still
arrive with a person. Stating an intent that is not yet met is not a
contradiction, but it would become one if the harness stopped measuring how far
it is from meeting it. [[HAR-VRD-003]] therefore makes that distance a number
the report has to print, and [[D-0005]] records why the clause stays at
`level=must` instead of becoming a `should`. Every contract in this tree refines
this one or [[CHR-GOAL-002]].

## A gap is reported, never skipped {#CHR-GOAL-002}
<!-- ndf: kind=req level=must layer=L0 status=draft since=0.1 derived-from=README.md -->

Whatever the harness cannot do for a design MUST appear in what it reports for
that design, as a named row with its reason. It MUST NOT be left out of the
report because no stage ran.

The objection is about what a report is for. A flow that skips what it cannot do
and reports the rest reads as a flow that did everything, and the reader cannot
tell the two apart. [[HAR-VRD-001]] and [[HAR-VRD-002]] are this clause applied
to a role and to a stage.

## Scope {#CHR-SCOPE-001}
<!-- ndf: kind=info layer=L0 status=draft since=0.1 -->

In scope: `harness.yaml`; `scripts/harness.py`, `scripts/design.py` and
`scripts/flow.sh`, which read it; the generators it names (`ndf2rtl`,
`ndf2harness`, and the ones it names as missing); and each stage's owning script.

Out of scope, each for its own reason:

- **The designs.** Each `designs/<name>/ndf/` is its own tree, and this tree says
  only what the harness owes every one of them.
- **The NDF format.** `designs/NDF.md` is a format specification in prose and the
  authority on it. Bringing it into clause form is later work (TODO #132f), and
  until then this tree follows it and does not restate it.
- **How agents work on this repository.** Worktrees, landing, claiming TODO items
  and dispatching sessions are about the people and agents who change the
  repository, not about what the harness does for a design.

There is no architecture authority. A harness has no programmer-visible state for
an external specification to own, so the manifest says `none`.

## Three manifests, three questions {#CHR-SCOPE-002}
<!-- ndf: kind=info layer=L0 status=draft since=0.1 derived-from=harness.yaml -->

Three files describe a design, and each answers a different question:

```text
designs/<name>/ndf/ndf.yaml   what the design IS
designs/<name>/design.yaml    where its implementation, build tree and tests LIVE
harness.yaml                  what has to EXIST for it, what PRODUCES each part,
                              and what the flow DOES with it
```

This tree adds no fourth file of that kind. It states the contracts that
`harness.yaml` implements, and `harness.yaml` remains the one place that holds
the mechanism: the roles, the bindings, the stages and the artifacts. A clause
here that started to list stages would be a second copy of the stage map, which
is the thing [[STG-MAP-001]] forbids ([[D-0004]]). A clause may still name an
entry as an example, or as the subject of a rule about one stage. What it may
not do is hold the catalogue.
