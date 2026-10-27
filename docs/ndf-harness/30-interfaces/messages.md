# Messages — the words the checks print

The suite asserts on what `design.py check` and `harness.py check` say, not only
on whether they refuse, for example "soc is n/a with no reason" or "is not one
of". These tables give every message each check can emit, as a template:
`{…}` holds the expression interpolated there, and `!r` means its `repr`.
`scripts/tests/test_harness_ndf_api.py` re-renders the messages from each
script's source and checks that the table matches them exactly ([[VER-API-001]]).

Each problem is one line. A check prints every one it finds, and exits 1 if
there are any ([[CLI-DES-001]], [[CLI-HAR-001]]).

## `design.py`: problems, gaps and derived reasons {#CLI-MSG-001}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=DES-MAN-001
     derived-from=scripts/design.py -->

`problems()` and `_check_signoff_drc()` MUST return these messages. `gaps()`
MUST return the `gap` rows, for paths that are declared but not yet on disk.
`stage_verdict()` MUST give the two `derived` reasons for a `params` or `unit`
row that its field decides:

```text ndf:normative
from | template
_check_signoff_drc | signoff-drc: {' '.join(decks)} is not the whole deck — either full/deep, or each of {', '.join(sorted(SIGNOFF_DRC_SPLIT))} exactly once
_check_signoff_drc | signoff-drc: is set but the signoff row does not say run
_check_signoff_drc | signoff-drc: {spec!r} is not <deck>/<engine> with a deck of {', '.join(SIGNOFF_DRC_ENGINES)}
_check_signoff_drc | signoff-drc: {deck} runs on {'/'.join(sorted(SIGNOFF_DRC_ENGINES[deck]))}, not {engine!r} (hdl/scripts/signoff.sh says why)
problems | no build: root — the design has nowhere to write
problems | no ndf: tree
problems | {', '.join(design.legacy)} — the flow is one `flow:` table now, a row per stage saying run, n/a or unserved (TODO #91)
problems | ndf: {design.ndf} does not exist
problems | no flow: table — nothing says which stages this design runs
problems | rtl.root is set but rtl.top is not — nothing names the top module
problems | rtl.root is set but rtl.entry is not — nothing names the file to run
problems | build: {design.build} is also {other}'s build root — two designs would overwrite each other's artifacts
problems | flow: no row for {stage!r} — every stage needs an answer
problems | flow: {stage!r} is not a stage (see scripts/flow.sh --list)
problems | flow: {stage} says {verdict!r}, which is not one of {', '.join(VERDICTS)}
problems | flow: {stage} says run and {field_name} is empty — the stage has nothing to act on
problems | flow: {stage} is {verdict} with no reason — an unexplained skip is a suppression
problems | flow: {stage} says n/a and {field_name} names {value} — one of the two is wrong
gap | rtl.entry {design.entry} — the impl stage
gap | tests {design.tests} — the unit stage
gap | surface {design.surface} — the params stage
gap | surface test {design.surface_test} — the params stage
derived | no clause-to-code surface map is declared for this design
derived | no test root is declared for this design
```

The signoff-drc check reads two constants, and `design.py` MUST define them
with these values:

```text ndf:normative
SIGNOFF_DRC_ENGINES   full: deep · metal: deep, tiled · front: deep · lup: deep
SIGNOFF_DRC_SPLIT     metal, front, lup
```

A `signoff-drc:` value is a space-separated list of `<deck>/<engine>`. It MUST
be either `full/deep` alone, or each of the split decks exactly once, and it is
allowed only when the design's `signoff` row says `run`.

## `harness.py check` {#CLI-MSG-002}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-HAR-001
     derived-from=scripts/harness.py -->

`harness.py check` MUST print these messages, one per problem, then `ok: 0
problem(s)` or `FAIL: <n> problem(s)`:

```text ndf:normative
from | template
check | role {name}: generator {gen!r} is not declared under generators:
check | role {name}: provenance {role.get('provenance')!r} is not declared
check | stages: {extra or absent} is in one of stages: and scripts/design.py STAGES and not the other
check | stages: the same names in a different ORDER from scripts/design.py STAGES — the order IS the flow
check | stage {name}: no map: — the stage table has a column for who owns it
check | stage {name}: reuse: {stage['reuse']} and no reuse-why: — --freshness prints that line as the verdict's reason
check | stage {name}: reuse-why: with no reuse: — it explains nothing
check | artifact {name}: no path:
check | artifact {name}: written by {art['by']!r}, which is not a stage
check | artifact {name}: drawn (it has a kind) and has no title
check | artifact {name}: at {at!r} is not a column and a row
check | artifact {name}: collected, and nothing says which stage wrote it
check | artifact {name}: presence: optional and no why: — say what writes it
check | artifact {name}: vouches {art['vouches']!r} — only `never` means anything
check | artifact {name}: vouches: never and no why: — say what it cannot answer for
check | {name}: no `class:` — nothing says which harness this design needs
check | {name}: class {klass!r} is not one of {', '.join(manifest['classes'])}
check | role {name}: class {klass!r} is not declared under classes:
check | role {name}: {stage!r} is not a flow.sh stage (see scripts/design.py STAGES)
check | role {name}: binding kind {kind!r} is not declared under bindings:
check | stage {name}: requires: needs both a command and the missing: body to report when the path is not there
check | stage {name}: names {how + ['missing'] * bool(stage.get('missing')) or 'none'} of owner/body/missing — a stage runs a command, or has a body here, or reports a gap
check | stage {name}: {field} {value!r} is not one of {allowed}
check | stage {name}: needs-stage {need_stage!r} is not a stage in this file
check | stage {name}: owed {role!r} is not a role in this file
check | artifact {name}: made from {src!r}, which is not an artifact
check | artifact {name}: {field} {value!r} is not one of {allowed}
check | artifact {name}: is made, transitively, from itself
check | generator {gen}: writes {role!r}, which is not a role
check | {name}: harness.{role} is not a role in harness.yaml
check | {name}: {r['role']} resolves to {r['path']} via {r['via']} and also to {', '.join(r['conflicts'])} — two addresses for one artifact
check | stage {name}: needs-stage {need_stage!r} does not run before it
check | stage {name}: <{left}> is not a template key ({', '.join(SHELL_VARS)})
check | generator {gen}: claims {role!r}, which names {manifest['roles'][role].get('generator')!r} instead
check | {name}: harness.{role} belongs to {'/'.join(role_classes(manifest['roles'][role]))}, not to {klass}
```
