# Verdicts — what the harness says about a design

[[CHR-GOAL-002]] applied twice: to a role, the unit of what a design is owed,
and to a stage, the unit of what the flow does.

## A role's verdict tells MISSING from unbound {#HAR-VRD-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-002
     derived-from=harness.yaml -->

For each role a design's class requires or admits, `scripts/harness.py report`
MUST give exactly one of these verdicts:

```text ndf:normative
present   bound to a path, and the path is on disk
MISSING   bound to a path, and the path is not there
unbound   nothing says where it lives
n/a       every stage that consumes the role is n/a for this design,
          or the role is optional and nothing binds it
```

The second `n/a` is a role the class admits and does not owe ([[HAR-ROLE-001]],
[[D-0008]]). It is not a gap, and its reason MUST be the one fixed sentence that
says so, so that a reader tells it from a stage's `n/a` by the reason alone.

`unbound` MUST be reported as a different verdict from `MISSING`. A MISSING
artifact has an address and has not been written yet. An unbound one has no
address, so no generator could write it and no gate could find it. For
[[CHR-GOAL-001]] it is the worse of the two verdicts.

## A skipped stage says which skip it is {#HAR-VRD-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-002
     derived-from=harness.yaml -->

When a design's flow skips a stage, its `design.yaml` MUST say which of two
claims the skip makes, along with the reason:

```text ndf:normative
n/a        the design has no need of what the stage does
unserved   the design is owed it, and the stage cannot provide it here
```

A role consumed only by `n/a` stages is `n/a` ([[HAR-VRD-001]]). A role whose
consuming stages are `unserved` MUST fall through to its bindings and report
`unbound` or `MISSING`, because that is its true state. A role's `n/a` MUST be
derived from the stages and never declared on the role itself. The reason is
already in `design.yaml`, and a second copy of it would eventually disagree with
the first ([[D-0002]]). The one exception is the `optional:` flag of
[[HAR-ROLE-001]]. It is a fact about the role, true for every design of the
class, and it excuses nothing that a binding resolves.

## The report states the distance to the target {#HAR-VRD-003}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001
     derived-from=README.md -->

`scripts/harness.py report` MUST state two numbers: how many of the named
generators exist, out of how many, and how many roles survive a new NDF tree
without a person, out of how many. Those two numbers are the distance between
the repository and [[CHR-GOAL-001]]. Each role that does not survive MUST be a
named row in the report, not just part of a count.

The second number MUST be out of the roles that are not `vendored`, and the
vendored roles MUST be counted on a third term of their own. A vendored role is
not a gap ([[HAR-PROV-005]]), and it does not come out of a new NDF either
([[D-0007]]):

```text ndf:normative
<survive> of <not vendored> roles survive a new NDF; the other <rest> arrive with a human; <vendored> is|are vendored.
```

`survive` counts the roles marked `generated` or `agentic`.
