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

## A result nothing vouches for is never ok {#HAR-VRD-004}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-002
     depends-on=STG-STAGE-004 derived-from=hdl/scripts/verdict.sh -->

A stage script that answers in anything but 0 and 1 MUST answer through
`hdl/scripts/verdict.sh` (shell, sourced) or `scripts/verdict.py` (Python),
and the two MUST give the same verdict for the same case ([[VER-VRD-001]],
[[D-0048]]). `flow.sh` MUST read every stage's exit code through the first
(`verdict_of_rc`, [[STG-STAGE-005]]) and its own exit through `verdict_run_rc`
([[CLI-FLOW-001]]). Exit codes are 0 `ok`, 1 `FAIL`, 2 `PARTIAL`, 42 `MISSING`.
Four readings, each keeping one rule — a result that cannot be vouched for is
never `ok`:

```text ndf:normative
reading     input                                  verdict
of_rc       rc, speaks-2, speaks-42                0 ok; 2 PARTIAL only if speaks-2; 42 MISSING only if speaks-42; else FAIL
of_counts   passed, failed, unanswered             any failed FAIL; nothing passed or any unanswered PARTIAL; else ok
of_record   child rc, its record, when it started  rc not 0 or 2: died; no record: none; record older than the start: reused if rc 0, else stale; else fresh
worst       the legs' verdicts                     any FAIL FAIL; every leg MISSING MISSING; any PARTIAL or MISSING PARTIAL; no legs PARTIAL; else ok
run_rc      failed, missing, unserved, partial     1 any failed; 2 any missing or unserved unless --allow-missing; 3 any partial; else 0
```

Only `fresh` and `reused` records are a child's answer. The shell names are
`verdict_code`, `verdict_exit`, `verdict_of_rc`, `verdict_of_counts`,
`verdict_of_record`, `verdict_worst`, `verdict_run_rc` and `VERDICT_OK`,
`VERDICT_FAIL`, `VERDICT_PARTIAL`, `VERDICT_MISSING`; the Python names are
[[CLI-API-007]]'s.
