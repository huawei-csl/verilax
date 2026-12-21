# Acceptance — what checks each contract

Each criterion here names the executable that checks it (`model=`). None of them
restates the manifest: each one says which contract a check holds, and the check
reads `harness.yaml` and every `design.yaml` itself. `scripts/wt.sh verify` runs
every one of them before any commit lands on `main`.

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
refuses a design whose manifest is not YAML, whose `flow:` table names an
undeclared stage, uses a verdict other than `run`, `n/a` and `unserved`, skips a
stage without a reason, or repeats its class's default; and `harness.py check`
refuses a stage whose default leaves a class unanswered ([[DES-FLOW-002]]). `scripts/tests/test_design_manifest.py` holds the same
properties as tests.

## The report's verdicts and numbers {#VER-REP-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1
     verifies=HAR-VRD-001,HAR-VRD-003,HAR-PROV-004,HAR-PROV-005
     model=scripts/tests/test_harness_manifest.py -->

`scripts/tests/test_harness_manifest.py` MUST pass on every commit that lands on
`main`. It checks that an unaddressed role reports `unbound` and not `MISSING`,
that a role's `n/a` is derived from its stages and carries the design's own
reason, that an `unserved` stage does not excuse a role, that an optional role
nothing binds is `n/a` with the fixed reason, and that every command of
`scripts/harness.py`, `report` among them, runs over the real tree.

It also holds the second number of [[HAR-VRD-003]] to `harness.yaml`: the line
`report` prints MUST equal the counts of `generated`/`agentic`, other and
`vendored` roles read from the manifest. That is the half of [[HAR-PROV-005]]
a test can read ([[D-0007]]). The other half, that a vendored role's `why:`
names its owner, is prose and nothing checks it.

## The field tables are the manifests' shape {#VER-SCHEMA-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1
     verifies=HAR-PROV-001,STG-MAP-001,HAR-CLASS-001
     model=scripts/tests/test_harness_ndf_schema.py -->

`scripts/tests/test_harness_ndf_schema.py` MUST pass on every commit that lands
on `main`. It holds the three contracts named in `verifies=` through their L2
field tables: [[HAR-ROLE-001]], [[HAR-GEN-001]], [[STG-STAGE-001]],
[[STG-ART-001]] and [[DES-MAN-001]]. It reads each table out of its clause at
run time and checks three things:

- every key that an entry under `roles:`, `generators:`, `stages:` or
  `artifacts:` uses is a row of its clause's table;
- every `required` row is on every entry;
- every `design.yaml` carries the `required` rows of [[DES-MAN-001]].

One case adds an undeclared key to a stage and expects the check to fail, so the
test cannot pass by reading nothing.

The rules that sit beside the tables are checked by the scripts of
[[VER-MAN-001]] and [[VER-DES-001]], not by this test. Those rules are
[[HAR-BIND-002]], [[HAR-BIND-003]], [[STG-STAGE-002]], [[DES-FLOW-001]] and
[[DES-HAR-001]].

## The command-line tables are the scripts' interface {#VER-CLI-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1
     verifies=STG-MAP-001,STG-MAP-002,CHR-GOAL-002
     model=scripts/tests/test_harness_ndf_cli.py -->

`scripts/tests/test_harness_ndf_cli.py` MUST pass on every commit that lands on
`main`. It holds the tables of [[CLI-HAR-001]], [[CLI-DES-001]],
[[CLI-ENV-001]], [[CLI-STG-001]] and [[CLI-FLOW-001]] to the live scripts:
- the subcommands are exactly those listed;
- every variable `env` and `stage-env` print is a row or a family, and every
  fixed row is printed (for every design, in order, for `env`);
- `flow.sh --help` lists exactly the options in the table;
- each tabular command of [[CLI-OUT-002]], [[CLI-OUT-003]], [[CLI-OUT-004]],
  [[CLI-OUT-006]] and [[CLI-OUT-007]] prints the header row its clause states.

What it does not check is the behaviour each row describes, such as what
`freshness` prints or why `flow.sh` exits 3. That is what the rest of
`scripts/tests` checks. A rebuilt script is accepted when this file and those
tests pass against it. The exit order of [[CLI-FLOW-001]] is checked by
[[VER-VRD-001]]'s `run_rc` cases and by `scripts/tests/test_unserved_verdict.py`;
the run record of [[CLI-FLOW-002]] is checked by no test yet.

## A generated role reproduces {#VER-GEN-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1
     verifies=HAR-PROV-002 model=scripts/tests/test_generated_reproduces.py -->

`scripts/tests/test_generated_reproduces.py` MUST pass on every commit that
lands on `main`. For every role marked `generated`, and every design whose class
admits it and which does not resolve it `n/a`, it runs the generator's
`reproduce:` command ([[HAR-GEN-001]]) twice into two scratch directories. The
two trees MUST be equal byte for byte and MUST NOT be empty. A generator with no
`reproduce:` fails the test. So does an exemption that names no decision record.
A design that resolves the role `n/a` (its consuming stages are all `n/a`, or
the role is optional and nothing binds it) does not owe it, and is not run.

Two roles are `generated`. `perf-params` ([[D-0017]]) is optional; one design
binds it, and this repository does not carry that design, so in a checkout
without it it has no case. `constraints` ([[D-0053]]) is owed by every design
of both classes, and is run for each of them. The test prints the cases it
holds, so an empty run reads as empty rather than as a pass. Toy generators show that it can fail: one writes the time,
one writes nothing. It does not check the first sentence of [[HAR-PROV-002]],
that the script reads the design's NDF tree.

## The Python tables are the scripts' module interface {#VER-API-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1
     verifies=STG-MAP-001,CHR-GOAL-001
     model=scripts/tests/test_harness_ndf_api.py -->

`scripts/tests/test_harness_ndf_api.py` MUST pass on every commit that lands on
`main`. For each row of [[CLI-API-001]] to [[CLI-API-007]], it checks that the
module defines the name with the listed kind, that a function's parameter names
match the listed signature, and that a string constant has the listed value.

The tables are what lets a rebuilt script be judged by the real gate,
`scripts/tests`. Without them, a rebuild fails at import before any behaviour is
tested. The fifth clean-room rebuild (2026-10-26) shows the gap: it passed 271
of the 603 tests, and nine test modules never collected.

What it does not check is that the tables are complete. Completeness comes from
re-running the trace in `python-api.md` after the suite changes.

## Every tree passes the format's linter {#VER-FMT-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1
     verifies=FMT-TREE-001,FMT-LADDER-001,FMT-HOLE-001 model=scripts/ndf.py -->

`scripts/ndf.py --design <tree> check` MUST report no error for a tree that a
change touches. `scripts/wt.sh verify` runs it for each tree a branch touches,
and for every tracked tree, this one included, when the branch changes
`scripts/ndf.py` or `30-interfaces/ndf-format.md`; and `scripts/tests/test_ndf_lint.py` holds each rule against fixtures.
The rules are the mechanism of [[FMT-CLAUSE-001]] through [[FMT-LOG-001]]:
`duplicate-id`, `dangling-ref`, `id-prefix`, `metadata-schema`,
`keyword-discipline`, `ban-words`, `layer-refines`, `author-required`,
`edge-target`, `derived-from`, `comment-tombstone`, `glossary-drift` and
`due-care`.

It does not check [[FMT-AUTH-001]]'s tie rule, [[FMT-PROV-001]]'s grading,
or [[FMT-LOG-001]]'s requirement that an entry lands with its change. Each is a
judgement about the content, which a linter cannot read.

## The format's vocabulary and manifest are the linter's {#VER-FMT-002}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1
     verifies=FMT-TREE-001,FMT-AUTH-001
     model=scripts/tests/test_ndf_format_schema.py -->

`scripts/tests/test_ndf_format_schema.py` MUST pass on every commit that lands
on `main`. It reads the tables of [[FMT-META-001]], [[FMT-SPELL-001]] and
[[FMT-MAN-001]] out of the clauses at run time. It holds them equal to
`ndf.py`'s accepted keys, enumerated values, edge keys and fold tables, and to
every `ndf.yaml` in the repository. It also checks that `ndf.py`'s own reader
agrees with a YAML parser on each key it reads.

It does not check that a README's Authority section agrees with its
`sources:` ([[FMT-AUTH-002]]). One is prose.

## An agentic role's gate, and a dataflow tree's oracle {#VER-CONTRACT-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1
     verifies=HAR-PROV-003,HAR-CLASS-002
     model=scripts/tests/test_harness_ndf_contracts.py -->

`scripts/tests/test_harness_ndf_contracts.py` MUST pass on every commit that
lands on `main`. For [[HAR-PROV-003]], it checks that every role marked
`agentic` names a generator that is itself `agentic`, whose `script:` is a file
this repository tracks and whose `gate:` and `evidence:` are not `none`
([[HAR-GEN-001]]). It also checks that the `gate:` chain is the list of gates
the script's `gates_for()` runs, in order.

For [[HAR-CLASS-002]], it checks every design of class `dataflow`. Its oracle,
cycle reference and stimulus vocabulary MUST resolve `present` through an
`ndf-meta:` binding, which is a clause of the design's own tree, and its oracle
MUST pass `ndf2harness.py`'s `independent` gate.
`scripts/tests/test_ndf2harness.py` holds that gate and the `bound` gate against
fixtures.

It does not check that the agent's own report never counts as the verdict, or
that the flow measures a dataflow design's latency rather than reading it back
from the clause. Both are properties of code paths, not of the manifests.

## Every quoted figure against its physical bound {#VER-BND-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1
     verifies=HAR-BND-001
     model=scripts/tests/test_bounds.py -->

`scripts/tests/test_bounds.py` MUST pass on every commit that lands on `main`.
On a synthetic build shaped like the flow's, it shows each bound of
[[HAR-BND-002]] to [[HAR-BND-006]] holding, and then broken by the one figure
that breaks it; a bound whose evidence is missing reads `unchecked`, never
`held`. For [[HAR-BND-001]] it checks that a broken bound fails its stage on the
board, that the stage's own verdict comes back once the bound holds, and that a
stage which failed on its own is left as it was. It holds the clauses of
`20-behavior/bounds.md` and `scripts/bounds.py`'s `BOUNDS` to each other both
ways, with the classes each binds.

It does not render a board end to end, and it cannot tell that a bound is the
right one: only that each stated bound is checked as stated.

## A branch that measures less is refused {#VER-MEAS-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1
     verifies=HAR-MEAS-001
     model=scripts/tests/test_measure_guard.py -->

`scripts/tests/test_measure_guard.py` MUST pass on every commit that lands on
`main`, and `scripts/wt.sh verify` MUST run `scripts/measure_guard.py` as a gate.
In throwaway repositories the test removes a test function, a test file,
counter references, a corpus program and corpus vectors, and shows each
refused; it shows tests split across a directory and a renamed file passing,
and a loss approved only by a cited decision of the affected tree that names
the path. The guard's own tests sit in `scripts/tests`, so the gate protects
them as it protects every other ([[HAR-MEAS-002]]).

## The noise floor: its samples, its arithmetic, and the board's row {#VER-NOISE-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1
     verifies=HAR-NOISE-001,HAR-NOISE-004
     model=scripts/tests/test_noise.py -->

`scripts/tests/test_noise.py` MUST pass on every commit that lands on `main`. It
shows a seeded `synth.sh` script renaming and then sorting, after the first
`check` and before any optimisation, in a directory of its own, and an unseeded
one unchanged; a seed yosys would refuse refused first; the `pnr` sample
permuted after `proc` and handed to ORFS as its source, never through ORFS's
pre-`proc` canonicalize hook. On a synthetic build root it shows
that only seeded records are samples, the floor is the spread and never below
the printed resolution, `noise.yaml` round-trips, a delta at most the floor is
within noise, two sets of samples are separated only beyond their noise, and the
board's row shows a floor or `unmeasured`. Every `noise.yaml` in the tree parses
and names a commit and at least two seeds.

It does not run a sample, and it cannot tell that N seeds were enough: only that
the floor recorded is the one the samples show.

## The freedom record and its gate {#VER-FREE-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1
     verifies=HAR-FREE-001,HAR-FREE-003,HAR-FREE-004
     model=scripts/tests/test_freedoms.py -->

`scripts/tests/test_freedoms.py` MUST pass on every commit that lands on
`main`, and `scripts/wt.sh verify` MUST run `scripts/freedoms.py check` as a
gate. In throwaway repositories the test moves an option's `default=`, a
normative row alone, and the constant a surface map binds to the option, and
shows each refused until a `Uses:` trailer names the clause, with or without
the design; a must clause's constant moved, and a new option clause, pass; a
malformed trailer fails. It shows the ledger reading a trailer back with its
stage, rung, decisions and the board's counts, refusing evidence from other
design sources or a dirty tree, ranking a use with no stage `review` or `none`,
listing an undeclared move, and printing every rung even when it is empty. For
[[HAR-FREE-004]] it shows a proposal complete only with its candidates written
before the change, one `chosen` line naming the value taken, and a `scored`
line; candidates written with the change are no prediction; a user's pick owes
no proposal; a `Proposed-by:` naming neither, or both, fails the gate. It
holds the ladder of [[HAR-FREE-002]] to `harness.yaml`: every stage it names
is a verification stage, named once.

It cannot see a `level=may` clause taken up in prose, and it cannot tell that
the stage a change names is the one that clears it: only that the record says
which stage was named and what that stage measured on those sources.

## The objective's format, score and A/B {#VER-OBJ-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1
     verifies=HAR-OBJ-001,HAR-OBJ-002 depends-on=FMT-OBJ-001
     model=scripts/tests/test_objective.py -->

`scripts/tests/test_objective.py` MUST pass on every commit that lands on
`main`. On throwaway trees it shows `scripts/ndf.py` reading an objective's
rates and reference, refusing a malformed list, an unknown figure, a
non-positive value, lists that name different figures, a second objective and
`rates=` on another kind, and warning on a tree that caps area and states a
power figure with no objective. It shows the score zero at the reference, the
difference of two runs independent of it, and no score from a run missing a
figure; the report's row scored, not scored for a missing or default-activity
energy, and not scored outside the caps; `noise.py objective` within noise,
above the floor, and refusing a claim where a floor is missing; and `ab`'s
row marked partial when a rated figure has no synth measure. It holds
fir10ghz's own clause to the format.

It cannot check that a tree's rates are the right ones: only that a run is
scored by the rates the tree states.


## One table of verdict cases runs through both halves {#VER-VRD-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1
     verifies=HAR-VRD-004 model=scripts/tests/test_stage_verdict.py -->

`scripts/tests/test_stage_verdict.py` MUST pass on every commit that lands on
`main`. One table of cases runs through `scripts/verdict.py` and through
`hdl/scripts/verdict.sh`, and both halves MUST give each case's verdict
([[HAR-VRD-004]]); the five silent-green fixes of 2026-12-02 are cases of it. It
also scans the stage scripts: none that a stage's owner or map names may end in
a bare `exit 42`/`return 42`, nor a bare `exit 2` where its stage is
`on-exit-2: partial` (a usage error exiting 2 there would read as PARTIAL);
every script that calls a `verdict_*` function MUST source
`verdict.sh`; and `flow.sh` MUST read each stage's exit through
`verdict_of_rc` and the run's through `verdict_run_rc`.

It does not check that a stage asks the right question of the library — that
`lec.sh` counts a top not proven transitively as unanswered, say. Those are the
stage clauses ([[STG-BODY-009]] to [[STG-BODY-011]]) and each stage's own tests.
