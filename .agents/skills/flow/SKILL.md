---
name: flow
description: Run the NDF-to-GDS flow for one design, and change what the flow IS. Use when running or debugging `scripts/flow.sh`, reading a run's report, adding or changing a stage, declaring an artifact a stage writes, answering for a stage in a design's `flow:` table, or explaining why a stage is `n/a`, `unserved`, MISSING or PARTIAL. Adding a stage means editing `harness.yaml` and every `design.yaml` — never `flow.sh` alone.
---

# The flow, and the manifest that shapes it

`scripts/flow.sh --design <name>` takes one design from its NDF specification to
GDS. It is a **driver**, not an implementation: the stage list, each stage's
command, its fail policy and every file it writes come from
[`harness.yaml`](../../../harness.yaml), and which of those stages a given design
runs comes from that design's own `design.yaml`. Four stages keep a bash body in
`flow.sh` because their logic is not a command; everything else about the flow is
data (TODO #91, #92).

**The rule that follows from that:** a request to add, remove or change a stage is
a change to `harness.yaml` and to every `designs/*/design.yaml`. Editing
`flow.sh` is the exception, not the starting point — and `scripts/design.py check`
will refuse the tree until every design has answered for the new stage.

## Running it

```sh
scripts/flow.sh --design fir                # every stage in order, gaps reported
scripts/flow.sh --designs                   # what --design accepts, and what each can run
scripts/flow.sh --list                      # the stage map (= scripts/harness.py stages)
scripts/flow.sh --design fir --to rtl       # stop after a stage
scripts/flow.sh --design fir --from synth   # resume from one
scripts/flow.sh --design fir rtl backends   # only these, in the manifest's order
scripts/flow.sh --design fir --exclude pnr  # everything but these
scripts/flow.sh --design fir --dry-run      # print each stage's command, run nothing
```

`--exclude` subtracts from whatever else was selected — the whole flow, a
`--from`/`--to` window or a named list — and it repeats and takes a
comma-separated list. It is an invocation's own claim and nothing more: an
excluded stage is simply not in the run, the way the stages after `--to` are
not, and it never becomes an `n/a` in a report.

Also `-k/--keep-going` (do not stop at the first failure), `--allow-missing`
(exit 0 despite unimplemented stages), `--no-report`, and the two clock flags —
`--clock-ns <ns>` measures an exploration beside the target, `--relax-clock`
searches for a period the design closes at. The two are mutually exclusive.

**One design per run, one build root per design.** Everything a run generates
lands in `designs/<name>/build/`, its record in
`designs/<name>/reports/status/`; both are gitignored, because a run's record is
an artifact of the tree and not a change to it. A pid lock at
`designs/<name>/build/.flow.pid` refuses a second concurrent run of the same
design — two runs share every artifact path under that root and would garble each
other's evidence. **Never kill a lock holder without asking**; check it is really
stale with `ps -p <pid>` first.

**Verdicts, and the distinctions the flow never collapses:**

| Verdict | What it claims |
| --- | --- |
| `ok` | the stage ran and stood behind its result |
| `FAIL` | it ran and refused this tree. Stops the run unless the stage is `on-fail: soft` |
| `PARTIAL` | exit 2 from a stage whose manifest says `on-exit-2: partial` — it answered part of its question and said which part. Never stops the run |
| `MISSING` | the repository owes this design the stage and has not written it. Exit 42 |
| `n/a` | this design has no need of what the stage does, with its own manifest's reason |
| `unserved` | it IS owed what the stage does and this repository cannot provide it (skipped like `n/a`, but it never excuses a harness role) |
| `KILLED` | the run was signalled |

Run exit: `1` any FAIL, `2` any MISSING (unless `--allow-missing`), `3` any
PARTIAL, `0` otherwise.

**Host prerequisites**, none of them in the repository: `hdl/scripts/local.env`
(sourced first if present; real environment variables win) sets `PYTHON` — an
interpreter with `click`, `pyyaml` and `pytest` — plus `PYCIRCUIT_ROOT`, `PYCC`,
`MLIR_PREFIX` and the OpenROAD/yosys/verilator binaries. Without it the `deps`
stage says which one is missing. See [`toolchains/README.md`](../../../toolchains/README.md)
for building `pycc`. If a stage dies for a missing module, a missing tool or a
`pycc` that will not start, check `local.env` exists before debugging the stage.

## Three manifests, and what each one owns

| File | Question it answers | Read it with |
| --- | --- | --- |
| `designs/<name>/ndf/ndf.yaml` | what the design **is** — normatively | `scripts/ndf.py` |
| `designs/<name>/design.yaml` | where its things **live**, and which stages it **runs** | `scripts/design.py` |
| `harness.yaml` | what a design of each class is **owed**, and what the flow **does** | `scripts/harness.py` |

Never parse any of them a second time — each has one reader, and the readers are
stdlib-only so the shell stages can call them before anything is installed.

```sh
scripts/harness.py stages          # the stage map: order, what each stage is, who owns it
scripts/harness.py roles           # every role a design is owed, its binding, its generator
scripts/harness.py report          # the gap list, every design × every role
scripts/harness.py show fir        # one design, every role resolved to a path
scripts/harness.py check           # exit non-zero if the manifest lies
scripts/design.py stages fir       # one design's answer for all 28 stages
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

**3. Every `designs/*/design.yaml`, `flow:` — a row for the new stage.** The
table answers for *every* stage, in the flow's order, and `design.py check`
refuses a manifest with a row missing. That is deliberate: a new stage is a
question each design has to answer, and an inclusion list would let silence
answer it by skipping.

```yaml
flow:
  ...
  <name>:        run
  <name>:        n/a       <why this design has no need of what the stage does>
  <name>:        unserved  <why the repository cannot serve it, though it is owed>
```

Pick the verdict honestly. `n/a` and `unserved` are different claims and
`harness.py` reads them apart — an `unserved` stage never lets a harness role
report `n/a`. A skip with no reason fails `check`.

**4. `README.md` — the stage table and the counts.** The root README's stage
table is the flow's shape restated for a reader who has not opened
`harness.yaml`, so it is part of the same edit: a row for the stage, in the
manifest's order, in column 1 if it carries the design forward and in column 3
of its parent's row if it is `tier: verification`. The prose counts beside it
(the stage total, the 11 + 17 split, the number with a body in `flow.sh`) and
the per-design `N / 28` figures in **both** `README.md` and
`designs/README.md` move with it.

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

## Adding a design

`scripts/design-consistency.py scaffold <name>` prints the whole file set in
checkable order; [`designs/README.md`](../../../designs/README.md) has the
`design.yaml` shape. The design declares its paths and its `flow:` table; it
declares nothing about what a stage *is*. A design that needs a stage nobody has
written yet is the one case that also adds to `harness.yaml`.

## The manifest's YAML subset — three traps

`harness.py:read_yaml` is a reader for this file's shape, not a YAML
implementation, and `scripts/tests/test_harness_manifest.py` asserts it agrees
with a real parser over the whole file. So, in `harness.yaml`:

- **No `yes`/`no`/`true`/`false`.** PyYAML coerces them to booleans and this
  reader keeps strings. Use a value that says something: `tier: verification`,
  `needs-impl: required`, `on-exit-2: partial`.
- **No bare integers in lists.** `at: 5 0`, not `at: [5, 0]`.
- **No `: ` or ` #` inside a plain scalar**, and no quoting to escape it — the
  quotes survive this reader and not the other. Prose goes in a `|` block, which
  is what `why:`, `note:` and `missing:` are for.
- No sequences of maps (`- key: v`); both blocks are maps keyed by name.

## Before calling it done

```sh
scripts/harness.py check                     # the manifest against the flow it drives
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
