---
name: flow-stage
description: Change what the flow IS — add, remove or change a stage, declare an artifact a stage writes, answer for a stage in a design's `flow:` table, add a design, or edit `harness.yaml`, `design.yaml` or a stage's script. Adding a stage means editing `harness.yaml` (with its `default:` per design class) and the README's stage table — never `flow.sh` alone; a `design.yaml` changes only where a design differs from its class. For running the flow and reading its board, the `flow` skill.
---

# Changing the flow: stages, manifests, designs

`scripts/flow.sh` is a **driver**, not an implementation: the stage list, each
stage's command, its fail policy and every file it writes come from
[`harness.yaml`](../../../harness.yaml), and which of those stages a design runs
comes from its own `design.yaml`. Four stages keep a bash body in `flow.sh`
because their logic is not a command; everything else about the flow is data
(TODO #91, #92).

**So a request to add, remove or change a stage is a change to `harness.yaml`**,
whose `default:` answers for every design of each class (TODO #197); a
`designs/*/design.yaml` changes only where a design is the exception. Editing
`flow.sh` is the exception, not the starting point. Every chunk of `harness.yaml` is also a clause of
`docs/ndf-harness/`, so after any edit to it run `scripts/ndf2manifest.py
--absorb` and commit the catalogue it rewrites; `test_ndf2manifest.py` fails until
you do.

**A run executes a frozen copy of the tree** (`.flow-src/`, TODO #156), with its
build root, board and every ignored path linked back. For a stage's code that means:

- **write only under the build root.** A write into a source path lands in the
  copy, is lost with it, and is reported as `src_written` in `meta.tsv`;
- **never `Path.resolve()` a build path and take it `relative_to` the repository
  root**: the build root is a link, and resolving it leaves the copy;
- submodules, `.venv` and the nested design clone are read live.

A run also executes a **copy of `flow.sh`** (TODO #101), kept in its record.
Installing a change to `flow.sh` while a run is live is still a `mv` over the path,
never a write in place.

## Three manifests, and what each one owns

| File | Question it answers | Read it with |
| --- | --- | --- |
| `designs/<name>/ndf/ndf.yaml` | what the design **is** — normatively | `scripts/ndf.py` |
| `designs/<name>/design.yaml` | where its things **live**, and where it differs from its class's stage defaults | `scripts/design.py` (parsed by `scripts/manifest.py`) |
| `harness.yaml` | what a design of each class is **owed**, what the flow **does**, and each stage's default per class | `scripts/harness.py` (parsed by `scripts/manifest.py`) |

Never parse any of them a second time. `ndf.yaml` has `scripts/ndf.py`
(stdlib-only); the other two have one reader between them, `scripts/manifest.py`,
on PyYAML.

```sh
scripts/harness.py stages          # the stage map: order, what each stage is, who owns it
scripts/harness.py roles           # every role a design is owed, its binding, its generator
scripts/harness.py report          # the gap list, every design × every role
scripts/harness.py show fir        # one design, every role resolved to a path
scripts/harness.py check           # exit non-zero if the manifest lies
scripts/design.py stages fir       # one design's answer for all 36 stages
scripts/design.py env fir          # the shell assignments flow.sh evals
```

## Adding or changing a stage

In this order. Steps 1–4 are always required; step 5 almost never is.

**1. `harness.yaml`, `stages:` — put the entry where it belongs in the order.**
The block's key order *is* the run order; there is no separate `order:` field to
disagree with it. A stage that checks the one above it carries
`tier: verification` and is indented in the map.

```yaml
  <name>:
    title: what it does — the middle column of the stage map
    map: hdl/scripts/<owner>.sh          # the right-hand column; not always a command
    tier: verification                   # only when it CHECKS the stage above it
    run: bash                            # bash | python | direct
    owner: hdl/scripts/<owner>.sh --design <name>
    needs-impl: required                 # it cannot act on a design with no pyCircuit source
    needs:
      <tool>: why this stage needs it    # a missing tool is a FAIL, never a skip
    requires: <repo>/<some-path>         # must exist, or the stage reports `missing:`
    gap: hdl/scripts/<owner>.sh --design <name>   # what to CALL it when it reports a gap
    on-fail: soft                        # a FAIL here does not stop the run
    on-exit-2: partial                   # exit 2 means "answered part of its question"
    on-exit-42: missing                  # the command exits 42 for MISSING; elsewhere 42 is FAIL
    reuse: never                         # it writes nothing of its own; --reuse never skips it
    reuse-why: |                         # required with `reuse:` — --freshness prints it
      why there is nothing here to reuse
    why: |
      Why it is where it is, and why its policy is what it is.
```

A stage **this repository does not implement** has no `owner:`. It carries
`missing:` — a headline then one reason per line — and `owed:`, the harness roles
it would consume, which `check` verifies are real roles:

```yaml
  <name>:
    title: ...
    map: no <thing> here
    owed: [program-runner]
    missing: |
      <the headline, which is what a reader should go and write>
      <why it does not exist here>
      <what it would take>
```

**A stage can decline to run on a predecessor that did not stand behind itself.**
`needs-stage: <stage>` skips it as `not-run` when that stage ran in this run and
returned anything but `ok` (`signoff` declares `needs-stage: pnr`). A predecessor
that is `n/a`, or not in this run (`--from signoff`, a named-stage invocation),
does not gate: there is no verdict to read.

Template keys, substituted into commands at run time: `<name>` (the design),
`<ndf> <src> <top> <build> <tests> <surface> <surface-test> <variant> <gen>
<repo> <python>`. They stay unexpanded until `flow.sh` uses them, because
`<variant>` is rewritten mid-run by the relax-clock search.

**2. `harness.yaml`, `artifacts:` — a row per file the stage writes.** `from` and
`by` are the report figure's edges, so declaring them is what puts the stage in
the picture. A stage's outputs are derived from `by:`; never list them on the
stage as well.

```yaml
  <key>:
    title: <top>.thing            # the box's first line — only when `kind` is set
    path: <build>/<top>.thing     # required
    kind: file                    # clauses|pyloc|file|report|measured — set means DRAWN
    note: a second line           # unless the run measures something better to say
    from: <the artifact it was made from>    # or [a, b] for a stage that reads two
    by: <the stage that writes it>
    collect: keep                 # keep | stamp — into the run's own record
    records: stimulus             # this file is a tally the summary totals
    presence: optional            # written only under a flag; its absence says nothing
```

Leave `at:` off. Placement is derived — column by depth in the `from` graph, row
by order within it. Fifteen artifacts predate the derivation and carry the
coordinates the figure was hand-tuned to, only so it did not move.

**One case needs a stated `at:` anyway, and it is not a matter of taste: a stage
whose input sits on the row-0 spine.** Depth is computed from the `from` graph
and never reads an `at:`, so a box descending from `gds`, `finalv` or `signoff`
— whose columns are stated, and further right than their depth — is derived to a
column the spine has already run past, and its arrow is drawn BACKWARDS into it.
`power` arrived that way and ran 186 px through the `gds` box before TODO #103
gave it `at: 7 1`. `scripts/tests/test_pnr_gate.py`'s
`test_a_box_is_never_drawn_behind_the_box_it_reads` fails the run when it happens
again and names the box to place, so this is a gate rather than a thing to
remember.

**3. The stage's `default:`, and a `flow:` row only where a design differs.**
Both manifests are YAML that `yaml.safe_load` reads, through
`scripts/manifest.py` alone. Each `stages:` entry carries `default:`, what a
design that does not list the stage answers — so a new stage is answered for
every design at once, and `scripts/manifest.py defaults <class>` prints them:

```yaml
  <name>:
    title: ...
    map: ...
    default: run                       # the same for every class
    default:                           # or one answer for every class
      verdict: unserved
      why: >-
        <why the repository cannot serve it, though every design is owed it>
    default:                           # or one per class, naming each
      dataflow:
        verdict: n/a
        why: >-
          <why a block of this class has no need of what the stage does>
      compute: run
```

A default is `run` unless the class makes the stage pointless (`n/a`) or
nothing here serves any design (`unserved`), so it never hides a gap a run
would show. Then, in each `designs/*/design.yaml` where the design is the
exception, a row in its `flow:` table:

```yaml
flow:
  <name>: run
  <name>:
    verdict: n/a                       # or unserved
    why: >-
      <why THIS design differs from its class>
```

Pick the verdict honestly. `n/a` and `unserved` are different claims and
`harness.py` reads them apart — an `unserved` stage never lets a harness role
report `n/a`. A skip with no `why` fails `check`, and so does a row that only
repeats its class's default. An inherited reason prints as `[inherited] …` on
the board, in `design.py stages` and in `harness.py report`.

**4. `README.md` — the stage table and the counts.** The root README's stage
table is the flow's shape restated for a reader who has not opened
`harness.yaml`, so it is part of the same edit: a row for the stage, in the
manifest's order, in column 1 if it carries the design forward and in column 3
of its parent's row if it is `tier: verification`. The prose counts beside it
(the stage total, the 10 + 17 split, the number with a body in `flow.sh`) and
the per-design `run / applicable` figures in **both** `README.md` and
`designs/README.md` move with it (applicable = run + `unserved`; a design's
`n/a` stages are not counted).

`scripts/tests/test_readme_flow.py` checks every one of those against the
manifest, so this step is a gate and not a courtesy — the numbers sat at *23
stages* through five additions before it existed, and no reader could tell. The
HTML comments around the two tables are what it reads; do not remove them to
silence a failure.

**5. Only if the stage's logic is not a command**, add `stage_<name>()` to
`flow.sh` and `body: shell` to its manifest entry, with `why:` saying what makes
it more than a command. Four stages qualify today: `deps` (four probes, four
different messages), `impl` (counts source, runs no tool), `pnr` (the relax-clock
search), `signoff` (its predicate is an artifact). `flow.sh` refuses to start if a
`body: shell` stage has no function.

### A stage's script: no evidence is never a pass

The release review (2026-12-01) found five scripts that turned a hole into a
green verdict. Each is fixed; the pattern is what to keep out of new code:

- **A report that is not there is a gap, not a zero.** `pnr.sh` wrote
  `drc_violations 0` when `5_route_drc.rpt` was missing, and counted hold,
  slew, fanout and cap as met when their line was absent. Parse for the line;
  no line means MISSING (exit 42 under `on-exit-42: missing`) or FAIL.
- **A check that did not reach its subject has not passed.** `lec.sh` printed
  "top not checked" / "NOT proven transitively" and exited 0. Exit 2 (PARTIAL)
  or 1, never 0 with a warning.
- **A child's exit code is read, every time.** `signoff.sh` dropped a dead DRC
  child's status and counted the previous run's record as "reused". Clear or
  date-check a record before the child that writes it starts.
- **All-skipped is not passed.** A test suite whose every test skipped for a
  missing tool reported `ok`; `scripts/pytest_or_gap.py` makes it PARTIAL. A
  stage that needs a tool declares it under `needs:`.
- **An exit code means what the stage says it means.** 42 is MISSING only from
  a stage that declares `on-exit-42: missing`; `unserved` costs the run its
  exit 0, as MISSING does.

Code that runs on another person's machine also holds to the review's
security findings (Appendix A): no `eval` of a design's data (`ndf_surface.py`
evaluates through an AST whitelist), capture only stdout of anything you then
`eval`, refuse absolute and `..` paths before `rm -rf`, and pin every download
by SHA-256 with `curl --proto =https --max-time`.

## Adding a design

`scripts/design-consistency.py scaffold <name>` prints the whole file set in
checkable order; [`designs/README.md`](../../../designs/README.md) has the
`design.yaml` shape. The design declares its paths and its `flow:` table; it
declares nothing about what a stage *is*. A design that needs a stage nobody has
written yet is the one case that also adds to `harness.yaml`.

## The manifests' YAML — three traps

`scripts/manifest.py` reads both files with PyYAML's `BaseLoader`: every scalar
stays the string written, and a key written twice is refused. So:

- **A plain scalar cannot hold `: ` or ` #`.** Prose goes in a block scalar —
  `|` in `harness.yaml`'s `why:`, `note:` and `missing:`, `>-` for a row's
  `why:` in a `design.yaml` — or in quotes.
- **No `yes`/`no`/`true`/`false` meant as words.** This reader keeps them as
  strings, but anything else that reads the file with `safe_load` gets a bool.
  Use a value that says something: `tier: verification`, `on-exit-2: partial`.
- No sequences of maps (`- key: v`); the blocks are maps keyed by name.

## Before calling it done

```sh
scripts/harness.py check                     # the manifest against the flow it drives
scripts/harness.py freshness fir             # the new stage answers for its own artifacts
scripts/design.py check                      # every design's manifest against the tree
scripts/design-consistency.py check          # the designs against each other
python -m pytest scripts/tests               # the manifests, their readers, and the READMEs
scripts/flow.sh --design fir --dry-run       # every stage's actual command
```

`--dry-run` prints the command each stage would run, for every design, without
running any of it. It is the cheapest complete check that a manifest change did
what you meant: capture it for all three designs before the change and diff it
after. Anything that differs and should not have is the finding.

Then run the thing for real — `scripts/flow.sh --design fir --to <your stage>` —
because the dry run proves the commands and not the plumbing around them.

