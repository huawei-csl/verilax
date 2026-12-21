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
default      required   what a design that does not list the stage answers: run, a verdict and why, or one per class (DES-FLOW-002)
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
admits-partial optional by-block: a PARTIAL needs-stage admits it on a design hardened by block (D-0039)
gap          optional   what to call the stage when it reports a gap
owed         optional   the roles a stage with no owner would consume
on-fail      optional   soft
on-exit-2    optional   partial
on-exit-42   optional   missing: the owner's exit 42 means MISSING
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

The runner MUST prefix each command line as follows. A stage with no `run:` is
`direct`:

```text ndf:normative
run      prefix
bash     bash<space>
python   ${PYTHON}<space>
direct   nothing
```

A `<key>` placeholder in `owner:`, `gap:`, `requires:` or `missing:` MUST be one
of these keys. It is rewritten, as text, to the shell variable beside it:

```text ndf:normative
key            shell variable
name           ${DESIGN}
ndf            ${DESIGN_NDF}
src            ${DESIGN_RTL_ROOT}
top            ${DESIGN_TOP:-top}
build          ${DESIGN_BUILD}
tests          ${DESIGN_TESTS}
surface        ${DESIGN_SURFACE}
surface-test   ${DESIGN_SURFACE_TEST}
variant        ${PNR_VARIANT}
gen            ${GEN_DIR}
repo           ${REPO_DIR}
python         ${PYTHON}
```

After the rewrite, the prefixed `owner:` line MUST be split into words the
way `shlex` splits them. Each word MUST then be double-quoted, escaping `\`
and `"`, so that a quoted argument such as `-m "not needs_sim"` stays one word.
A `requires:`, `gap:` or `missing:` line MUST be quoted whole in the same way,
because it is a sentence or a path and must not be split. `stage-env` then
single-quotes the whole value for the assignment (CLI-STG-001). The shell
therefore expands `${...}` when the stage runs, not when the manifest is read. A value expanded earlier would be the one that was true when the run
started, and the relax-clock search rewrites `${PNR_VARIANT}` while the run is
in progress. The rewrite leaves a key outside the table as written, and `harness.py check`
MUST refuse any stage that uses one. A misspelt key is therefore reported,
never silently passed to the shell.

An artifact's `path:` takes the same keys, plus `<signoffdir>`. Resolved for a
`stat` rather than for the shell, the keys become the design's values
directly, `<variant>` becomes the run's pnr variant (`base` at the design's own
clock), and `<signoffdir>` becomes `signoff`, or `signoff/<variant>` for any
other variant. A `note:` MAY also use `<gdsnote>` and `<hdl>`, which only the
report figure fills, from the run's `meta.tsv`: `<hdl>` is the front end the
run built from, `Spire` for a `--hdl spire` run and `pyCircuit` otherwise. The
figure MUST NOT draw an artifact whose `hdl:` names another front end than the
run's; it MUST draw that artifact's inputs straight to its outputs instead, so a
Spire run's source leads to `<top>.v` under `rtl`.

## The order of a stage's own checks {#STG-STAGE-005}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-STAGE-002
     derived-from=scripts/flow.sh -->

Once a stage is to run, after the pre-run verdicts of [[STG-STAGE-004]],
`flow.sh` MUST take these steps in order, and the first that ends the stage
decides its exit:

```text ndf:normative
1  body: shell            call stage_<name>() and return its status
2  no owner:              print missing:'s headline and reasons; exit 42
3  needs-impl:            required: DESIGN_HAS_IMPL must be 1; rtl: DESIGN_HAS_RTL must be 1; else exit 42
4  needs:                 each tool must be on PATH; else a warning naming the tool and why, exit 1
5  requires:              the path must exist; else print missing:; exit 42
6  owner: lines           run each in turn; the first non-zero status is the stage's,
                          except that 42 becomes 1 unless the stage has on-exit-42: missing
```

When step 6 turns a 42 into 1, `flow.sh` MUST say so, in red: `[flow] <stage>:
its command exited 42, which this stage does not use for MISSING — a failure`.
The stages that speak the protocol are `FLOW_MISSING_42` ([[CLI-STG-001]]).

A stage with no `needs-impl:` skips step 3. A value other than `rtl` MUST be
treated as `required`, the stricter of the two. A missing tool is a FAIL, never a skip, because a
verification stage that skips reports green over a hole.

## What a failure does {#STG-STAGE-004}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-STAGE-001
     depends-on=CHR-GOAL-002 derived-from=harness.yaml -->

Before a stage runs, the flow MUST give it a verdict without running it in
three cases, checked in this order:

1. the design's `flow:` row skips it: `n/a`, with that row's reason;
2. its `needs-stage:` ran earlier in this run with a verdict other than `ok`,
   `reused` or `n/a`: `not-run`, naming that stage and verdict. A predecessor
   that is not in this run does not block it;
3. `--reuse` was given and freshness calls it current: `reused`.

Otherwise the stage runs, and its exit status MUST map to its verdict as
follows:

```text ndf:normative
exit      verdict   and then
0         ok        its inputs and outputs are fingerprinted
42        MISSING   the run continues; steps 2, 3 and 5 of STG-STAGE-005 exit 42 by construction,
                    and an owner only when the stage has on-exit-42: missing
2         PARTIAL   only for a stage with on-exit-2: partial; the run continues
other     FAIL      the run stops, unless on-fail: soft or --keep-going
signal    KILLED    the run stops
```

Each verdict MUST be appended to `<run>/run.tsv` as one line:
`stage<TAB>verdict<TAB>seconds`, followed by `<TAB>reason` when the verdict has
one. A stage that ran to its exit status MUST also carry what it cost, as
`<TAB><TAB>cpu_s<TAB>peak_rss_kib` after the seconds (the reason column empty):
the user plus system CPU seconds of every process the stage ran and waited for,
and the peak resident set in KiB of its largest single process, both from
`getrusage(RUSAGE_CHILDREN)` of the shell that ran it, read after the exit
status is recorded. A stage whose cost could not be read MUST be recorded
without the two columns, never with a zero; a `KILLED` stage carries none
([[D-0035]]).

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
vouches      optional   never: as an input it can make a stage stale, never by itself current
fingerprint  optional   make | keys <key>... | except <glob>...: digest an input over what a stage reads of it
when         optional   pycircuit | vendored: the kind of design that writes this file
hdl          optional   pycircuit | spire: the front end that writes this file, among designs whose rtl runs
oracle       optional   golden | firmware | differential: the kind of conform oracle that writes this file
why          optional   why the row is shaped as it is
```

`by` MUST name a stage, and every `from` entry MUST name an artifact. An artifact
with `collect` MUST have `by`. An artifact with `presence: optional` MUST have
`why`, and so MUST one with `vouches: never`. An artifact with a `make` or `keys`
`fingerprint` MUST NOT have `by`; `keys` MUST name at least one key and
`except` at least one glob ([[STG-FRESH-003]], [[D-0033]], [[D-0056]]). An artifact with `hdl` applies only
to a design whose view ([[DES-SYN-001]]) is in that front end, where the `rtl:`
block's view is `pycircuit`. An artifact with `oracle` applies only to a design
whose `conform-*` oracle is of that kind, derived from what the design carries:
`differential` when it has `sim/verif/conform_gate.sh`, else `golden` when it
declares a test root, else `firmware` when its `rtlsim` runs; `conform.sh` MUST
run on the same answer ([[D-0057]]). `when` MUST NOT be used as a general per-design override, and neither MUST `hdl` or `oracle`. A stage that a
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
