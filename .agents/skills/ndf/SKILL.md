---
name: ndf
description: Write, edit, review or check an NDF normative description under designs/<name>/ndf/. Use when adding or refining a clause, allocating a clause ID, raising an open question (Q-*), recording a decision (D-*), closing one into clause edits, reading `scripts/ndf.py check` / `coverage` / `trace` output, fixing a lint finding, starting a new tree, or explaining what `owed` means. A clause edit is never just an edit: it lands with its change-log entry, and with the Q or D that records why.
---

# NDF — the normative description, and what it costs to change one

`designs/<name>/ndf/` is not documentation of a design. It **is** the design,
written as numbered clauses that can be cited, refined, contradicted and
checked. Three trees here are readable end to end and run the format in its two
modes: [`fir`](../../../designs/fir/ndf/README.md) and
[`rv32i`](../../../designs/rv32i/ndf/README.md) project nothing — the clauses
are the design, and a disagreement with any future RTL is a defect in the RTL —
while [`cva6-ara`](../../../designs/cva6-ara/ndf/README.md) projects RTL another
repository owns. `fir` is the smallest and is meant to be read first.

## Where the authority is

| | |
|---|---|
| [`docs/ndf-harness/30-interfaces/ndf-format.md`](../../../docs/ndf-harness/30-interfaces/ndf-format.md) | **the format, as clauses** (`FMT-*`). The normative statement of clause anatomy, metadata, the ladder, authority, provenance, layout, the manifest and the change log. `scripts/tests/test_ndf_format_schema.py` holds its vocabulary and manifest tables to `ndf.py` and every `ndf.yaml`. |
| [`designs/NDF.md`](../../../designs/NDF.md) | **the format, explained.** The same rules in prose, with the examples and the reasons. Read it before writing anything. Where it and the `FMT-*` clauses disagree, the clauses win. |
| a tree's own `ndf/README.md` | that tree's **authority order, layout, deltas and status** — and *only* the deltas. It inherits the rest from `NDF.md` rather than restating it. |
| [`toolchains/normative_language/`](../../../toolchains/normative_language/README.md) | **upstream NDF 0.2** — `normative_language.md` is the format's own specification, `schemas/` its JSON schemas, `crates/` the pinned Rust knowledge compiler. It is the source of the 0.2 spelling and of `conforms-to=` / `tracks=`. Its `ndf` binary is not built here. |
| `scripts/ndf.py` | **what actually runs here.** Stdlib-only, one file, `--design <name>`. Every rule below is its rule. |
| `scripts/ndf-check.sh` | the **gate** around it — per-design budget, three severities, the flow's `spec` stage. |

The rule that follows: the `FMT-*` clauses say what a clause is, and `ndf.py`
says whether yours is one. Where they disagree, the clauses win and `ndf.py`
has a bug, but do
not land a tree that the linter refuses without saying so in the change log.

## Read the tree before you touch it

```sh
python3 scripts/ndf.py designs                      # the trees --design accepts
python3 scripts/ndf.py --design fir check           # every rule, counts per rule
python3 scripts/ndf.py --design fir check --all     # every finding, not the first 10
python3 scripts/ndf.py --design fir coverage        # VER-COV-001: musts vs. acceptance
python3 scripts/ndf.py --design fir status          # open questions, by blocked clause
python3 scripts/ndf.py --design fir options         # kind=option parameters and ranges
python3 scripts/ndf.py --design fir trace CHR-GOAL-001   # the refines= subtree
python3 scripts/ndf.py --design fir diff spec-v0.1..HEAD
```

`trace` is the one to run before adding a clause: it prints the ladder you are
about to hang something off, so you extend a chain instead of starting a
parallel one. `status` is the one to run before answering a question — it may
already be asked. Both also take `--format json`, and `--rev <ref>` reads the
tree at a git ref instead of the working copy.

## The clause

A heading, an anchor, one metadata comment, a body:

````markdown
## Critical path {#CON-TIME-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-RATE-001 depends-on=CON-TECH-001 -->

The clock period MUST cover the longest of these paths, all of which start at a
register output and end at a register input ([[PRM-ACCW-001]]):

```text ndf:normative
clock period      500 ps          = 2 GHz, one accepted sample per cycle
input delay       100 ps          20 % of the period, on every non-clock input
```
````

- **The anchor is the identity.** `{#ID}` is `PREFIX-AREA-NUMBER` with the
  prefix registered in `ndf.yaml`. It is assigned once, never reused, never
  renumbered, and survives moves between files.
- **A clause body runs to the next heading that carries an anchor or is no
  deeper than its own**, so an unanchored `### …` subsection stays inside the
  clause that owns it. Refs under it belong to that clause.
- **`[[ID]]`** — or `[[ID | display text]]` — is the only cross-reference. A
  bare path or section number is not one and nothing checks it. A `[[ref]]`
  inside inline code is a literal example and is ignored; inside a fenced block
  it is a real edge.
- **RFC-2119 keywords** (MUST / MUST NOT / SHOULD / MAY) belong in `req`,
  `constraint` and `verif` clauses, and the linter requires at least one there
  unless `level=tbd`. A `kind=info` clause may not say MUST or SHALL at all.
- ```` ```text ndf:normative ```` marks a block as substance: the numbers inside
  it are part of the clause, and `scripts/ndf_surface.py` reads rows out of it.
- **One testable obligation per clause.** "The block computes this transfer
  function" is L1; "the chain holds six MAC cells wired thus" is L2; they are
  two clauses and the second `refines=` the first. Collapsing them is what makes
  a specification unfalsifiable — there is no longer a contract to hold the
  mechanism against.

## Metadata, and the two spellings

One `<!-- ndf: … -->` per clause, `key=value` separated by whitespace, wrapping
onto continuation lines as needed. The vocabulary `ndf.py` enforces:

| Key | Legal values |
|---|---|
| `kind=` | `req` `constraint` `verif` `arch` `def` `option` `objective` `info` `decision` `question` |
| `level=` | `must` `should` `may` `tbd` — `tbd` is a hole, not a weak requirement |
| `layer=` | whatever `ndf.yaml` declares, normally `L0` `L1` `L2` `L3` |
| `status=` | `draft` `stable` `deprecated` `superseded-by=ID`; on `kind=question`, `open` `resolved` `closed` |
| `since=` | `0.N` — the baseline the current substance entered |
| edges | `refines=` `depends-on=` `conflicts-with=` `verifies=` `derived-from=` `affects=` `blocks=` `couples-with=` |
| provenance | `origin=` `origin-status=` (`verbatim` `paraphrase` `interpretation`) |
| `authority=` | `architecture` `microarchitecture` `reference` — the rung of `NDF.md` § Authority that owns the fact. Optional; `reference` only on `kind=info`, and `architecture` never with `origin-status=interpretation` |
| `kind=option` | `unit=` `default=` `explore=` |
| `kind=objective` | `rates=` `reference=` — one per tree: exchange rates against area over `area` `energy` `period`, and the figures where the score is 0 (`FMT-OBJ-001`); see `ndf.py objective` |
| `kind=verif` | `gate=` — how strongly it is discharged today: the rung of the strongest stage that runs its tests, on `docs/ndf-harness` `HAR-FREE-002`'s ladder (read at run time; `coverage` splits by it). Never the rung the text wishes for, and absent is not a finding (`FMT-META-001`, harness `D-0047`) |
| other | `model=` (a verif clause's executable), `date=` `author=` (on D-\* and Q-\*) |

Anything else is an `unknown metadata key` error. `status=superseded-by=ID` must
name a clause that exists.

**The 0.2 spelling is equally legal and `ndf.py` folds it at parse time**:
`modality=`→`level=`, `refinement=`→`layer=`, `requirement`/`definition`/
`architecture`/`verification`/`information`→`req`/`def`/`arch`/`verif`/`info`,
`status=active`→`stable`, and `status=superseded superseded-by=ID` → the packed
form. 0.2 also adds `domain=`, YAML front matter (`doc_id`, `status`,
`owner`, and an `authority` that grades the file normative, informative or
generated — the file's standing, not the clause key above), and
`conforms-to=` / `tracks=` for `ndf://project/ID` identities in a locked
dependency graph — `ndf.py` accepts those two keys and
deliberately does **not** resolve them; that is the pinned compiler's job.

Which spelling a tree uses is the tree's own business, and **you match the tree
you are editing.** A tree projecting a design whose upstream is on 0.2 should be
on 0.2, so a clause diffs against its upstream twin with no translation step. A
tree with no such upstream has no reason to prefer either. Never mix the two in
one tree.

## The refinement ladder

`L0` intent → `L1` contract → `L2` mechanism → `L3` executable, linked by
`refines=`. The linter enforces three edges, and reports all three as **owed**
rather than as errors, because clearing one means *authoring a clause*:

- `layer=L2` with no `refines=`;
- `layer=L1` with no `refines=`, unless `kind` is `arch`, `def` or `info` —
  those may be the top of their own tree;
- `layer=L3 kind=verif` with no `verifies=` — an acceptance criterion that
  checks no contract.

The rule fires on the *absence* of the edge and does not check what it points
at, so pasting `refines=` at any live ID silences it and means nothing. Point it
at the clause that is actually one rung up, or leave the finding owed. (An L2
that refines only an L0 **is** checked, as a warning: it has an edge, pointed
one rung too high, and that is an edit.)

**All layers stay alive.** L0 is never deleted when L2 exists. When an L2 change
contradicts its L1 parent, that is a reconciliation of the pair — sometimes the
mechanism was wrong, sometimes the contract genuinely changed, and the second is
a visible, deliberate act with a `D-*` behind it.

## Allocating an ID — never invent one

```sh
python3 scripts/ndf.py --design fir new-id CON          # -> CON-002
python3 scripts/ndf.py --design cva6-ara new-id ARA LANE # -> ARA-LANE-002
python3 scripts/ndf.py --design fir new-id Q            # -> Q-011
python3 scripts/ndf.py --design fir new-id D            # -> D-0010
```

It reads git history as well as the working tree, so a number that was used and
retired does not come back on a different clause, and it pads to the width the
tree already uses. A prefix the manifest does not register is refused — register
it in `ndf.yaml` first, with a comment saying what it holds, and only when no
existing prefix fits.

## Editing a clause

1. **Never delete one.** Mark it `status=superseded-by=NEW-ID` or
   `status=deprecated` — both need human confirmation — keep it in the tree, and
   record the pair in the change log. `diff` prints removals under *"never legal
   — supersede instead"*.
2. **`since=` is not yours to bump.** A new clause may carry a tentative
   `since=`; changing an existing one, or bumping `baseline:` in `ndf.yaml` or
   the README, needs explicit human approval. Record in the change-log entry
   whether it was given.
3. **A disagreement is never resolved silently.** A clause that contradicts an
   implementation, a measurement or a source document becomes a `D-*` (why the
   fact is what it is) or a `Q-*` (what is not decided) — in the same change.
4. **Say what it invalidates.** A resized owned fact needs a row in the tree's
   surface map (`designs/<name>/tests/data/ndf_rtl_surface.yaml`, read by
   `scripts/ndf_surface.py`); a changed `level=must` parameter can flip a
   published area or cycle number. An unrecorded invalidation is how a number
   outlives the fact behind it. A `kind=option` value that moves, in the
   clause or in the constant the surface map binds to it, is a freedom used:
   the commit says `Uses: <design>:<ID>=<value>` (and `Cleared-by: <stage>`),
   or `wt.sh verify` refuses it (`docs/ndf-harness` HAR-FREE-003).
5. **Re-run the gate**, and the surface test if the design has one. A new
   clause or `D-*` in a tree with a surface map needs a bucket row there
   (`D-00NN: meta  # …` for a decision). `wt.sh verify` does not check it, so
   the `params` stage FAILs in main afterwards with "UNTRIAGED clauses": run
   `scripts/flow.sh --design <d> spec params` in the worktree before landing.

## Open questions — `open/Q-NNN.md`

One file per question. What makes it a question rather than a note is that it
names what it **blocks** and what would **close** it.

```markdown
# Q-010: The 500 ps closure has a 3 % margin, no derate, and no power figure {#Q-010}
<!-- ndf: kind=question status=open since=0.1 date=2026-09-18 author=<who> blocks=CON-TIME-001,CON-TECH-001 -->

[[CON-TIME-001]] states 500 ps and [[CON-TECH-001]] names the technology it is
measured at. Three things about that measurement are weaker than the clauses
read, and this question holds all three because they have one answer.

**The margin is 15 ps.** … what is actually true, with the number.

**Three readings, and they differ in what the tree would have to state:**

1. **Leave [[CON-TIME-001]] as it is** — … Cost: …
2. **Add a margin requirement** — … Cost: …
3. **Split the clause** — … Cost: …

Reading 1 is what is written, because 2 states something untrue today and 3
needs a flow that does not exist yet.

**What would close it:** a multi-corner run with a derate, a leakage figure at
this design's activity, and a `signoff` stage that returns `ok`.

**Source.** This tree, [[D-0009]], and the place-and-route run of 2026-09-18.
```

- `author=` is required by the linter on every `question` and `decision`.
- `blocks=` names the clauses the question holds up; `ndf.py status` groups by
  it, so a question with no `blocks=` is invisible to the one command that
  exists to find it.
- **Enumerate the options with their costs**, including the option that is
  currently written. A question that only says "undecided" leaves the next
  reader to redo the analysis.
- **Name what would close it** in terms of evidence — a measurement, a run, a
  human choice — not "decide this".
- A question may reference a clause that does not exist yet; the linter
  classifies that dangling ref as `reserved` and asks for a `level=tbd`
  placeholder rather than calling it broken.

## Decision records — `decisions/D-NNNN.md`

A decision record captures the **why**, including the human instruction that
drove it. The workflow rule is unconditional: *any instruction that changes
design intent terminates as a clause edit or a decision record, usually both, in
the same commit.* Nothing normative may live only in a chat log.

```markdown
# D-0009: 500 ps, and the two things that were spent to reach it {#D-0009}
<!-- ndf: kind=decision status=draft since=0.1 date=2026-09-18 author=<who> affects=CON-TIME-001,PRM-ACCW-001,MAC-CELL-001 -->

**Context.** What was true before, with the numbers that made the question live.

**Decision.** What is now the case, naming every clause it moves.

**What was spent.** The costs, one subsection each — this record exists so that
neither looks free.

**Alternatives rejected.** (a) … rejected because … (b) … rejected on the
measurement.

**Source.** Where the substance came from: the session, the run, the document.
```

- `affects=` lists every clause the decision moves. It is how a reader gets from
  a clause back to its reason.
- **State what it cost.** A decision that reads as costless is the shape that
  looks fine until someone measures it — the FIR tree's `D-0009` names a
  weakened structural claim and an unmeasured leakage figure, and opened a `Q-*`
  for the second.
- **Rejected alternatives carry their reason**, and the reason is a measurement
  where one exists. "Rejected as insufficient" and "rejected as wrong" are
  different findings and the record should say which.

## Closing a question

A closure is one change containing four things:

1. the **`Q-*` updated in place** — `status=open` → `closed` (or `resolved`), a
   short admonition at the top saying when and pointing down, and a
   `## Closed: <what settled it>, YYYY-MM-DD` section at the foot with the
   evidence, what it closed, and **what it did not close**. `blocks=` stays
   rather than being cleared, so the clauses it held can still be read back to
   it; `status` is what says it no longer holds them;
2. a **`D-*`** recording the choice and its cost, if intent moved;
3. the **clause edits** themselves — a `level=tbd` becoming `must`, a ⟨TBD⟩
   marker becoming a number, a `default=` moving;
4. the **change-log entry** naming all of it.

If the closure leaves something uncovered, open the next `Q-*` in the same
change rather than letting a clause read like signoff when it is not.

## The change log

Every tree carries `NDF_changes.md`, newest entry first, one entry per landed
change, **written in the same change as the clause edits**. Never edit an
earlier entry except to append a `Correction (YYYY-MM-DD):` line.

```markdown
### YYYY-MM-DD — <one-line title>

- **Author:** <name> · **Commit:** <sha or "uncommitted">
- **Scope:** <area/file(s)> · prefixes `<XXX>` · baseline `spec-v0.N`
- **Kind:** added | refined | superseded | deprecated | decision | question | manifest | baseline
- **Source:** <document § section> — where the substance came from
- **Clauses added:** `<ID>` …
- **Clauses modified:** `<ID>` (what changed; `since=` bumped? approved by whom?)
- **Invalidates:** <numbers, surface-map rows, generated artifacts>
```

Provenance names commits only: `Author` is a name or `agent`, and no entry,
`Source` or decision names a session, a dispatcher or a TODO id (the TODO
list is private; `designs/NDF.md` says why). A new entry writes
`**Commit:** this entry's`.

It indexes into the four things the tree already records — `since=`,
`decisions/`, `open/`, the README's Status — rather than repeating them, and it
answers the one question none of them does: *what changed in this commit, and
out of which document.*

## The gate

```sh
scripts/ndf-check.sh --design fir              # budget: did this change make it worse?
scripts/ndf-check.sh --design fir --strict     # what flow.sh's `spec` stage runs
scripts/ndf-check.sh --changed <files…>        # only the trees those files belong to
scripts/ndf-check.sh --design fir --update     # re-baseline the budget (deliberate)
```

**Three severities, because "wrong" and "unwritten" are different findings.**

- `error` — something the tree says that is wrong; the fix is an edit.
- `owed` — something the tree does not yet say; the fix is a **clause**.
- `warning` — advisory, and worth tightening.

The budget lives at `designs/<name>/ndf-lint-budget.tsv`, one row per rule,
three columns of counts. A rule **over** budget fails; a rule **under** budget
is reported so the number gets tightened by whoever earned it — tighten it in
the change that earned it, not later. A rule with no budget line fails as
`NEW RULE`. The report lands at `designs/<name>/build/ndf-lint.txt` and names
every finding, grouped by severity then rule.

`--strict` refuses any error at all, budget or no budget, and reports **PARTIAL**
(exit 2) for a tree whose only findings are owed — the specification is sound as
far as it goes and says how far. That is the flow's reading; the budget is the
per-commit reading. The twelve rules are `duplicate-id`, `dangling-ref`,
`comment-tombstone`, `edge-target`, `metadata-schema`, `id-prefix`,
`keyword-discipline`, `ban-words`, `layer-refines`, `author-required`,
`derived-from`, `glossary-drift`, plus `due-care` which needs `--base <ref>`.

`check --propose-stubs` prints paste-ready clauses for every dangling ref,
classified — `untracked` (`git add` the file), `malformed`, `retired` (write the
tombstone), `reserved` (write the `level=tbd` placeholder the question names),
`typo`, `unknown`. Read the class before writing the clause; a count says the
tree is broken, a class says what the fix is.

## Starting a new tree

`designs/<name>/ndf/` needs, at minimum:

- **`ndf.yaml`** — `project`, `title`, `baseline`, `sources:`
  (`architecture-authoritative`, `authoritative`, and `reference:` including
  `../../NDF.md`), `id-prefixes:` with one comment per prefix, `layers:`,
  `edges:`, `groups: {}` unless a genuine optional feature layer exists, and
  `lint:` with `ban-words` and `require-keyword-in-req`. `ndf.py` reads this
  file with a small hand-written reader, not a YAML library: two-space nesting,
  `- item  # comment` lists, `key: value` scalars, `[a, b]` flow sequences.
  Anything fancier is silently ignored, which becomes a rule that does not fire.
- **`README.md`** — exactly four sections: **Authority** (what owns each kind of
  fact, and what breaks a tie), **Layout**, **Conventions** (*only the deltas*
  from `NDF.md`), **Status** (the baseline, and what is genuinely unsettled).
- **`NDF_changes.md`** with its first entry.
- the area directories that have something to say — `00-charter/`,
  `10-architecture/`, `20-behavior/`, `30-interfaces/`, `40-constraints/`,
  `50-verification/`, `decisions/`, `open/`. **An area with nothing to say is
  omitted, not left empty.**
- **`designs/<name>/ndf-lint-budget.tsv`**, created once with
  `scripts/ndf-check.sh --design <name> --update` from a tree you have looked at.
- `spec: run` in `designs/<name>/design.yaml` — see the
  [`flow`](../flow/SKILL.md) skill for the stage table.

## What reads the NDF downstream

An edit here is not contained here. `scripts/ndf_surface.py` compares every
mapped clause fact against the code that implements it and the map carries **no
NDF numbers** — every row names an extraction read out of the clause at run
time, so a reworded normative block is an error rather than a silent zero.
`scripts/ndf2rtl.py` and `scripts/ndf2harness.py` drive a design's clauses to
its implementation and to its verification harness. `50-verification/` is what
the second one reads, which is why an acceptance criterion that names no
mechanism to check it is a real gap and not a formality.

## Pitfalls

- **Inventing an ID.** Always `new-id`. Reusing a retired number is the one
  breakage the format cannot recover from.
- **Answering a lint finding with the shape of an answer.** `refines=` at any
  live ID, a `verifies=` at the nearest clause, a ⟨TBD⟩ deleted rather than
  resolved — all silence the rule and none of them is the work.
- **Writing a `req` clause with no MUST.** It is not a requirement, and the
  linter says so. Either give it a keyword or make it `kind=info`.
- **`handle` / `support` / `appropriately` / `as needed` / `etc.` in a
  `level=must` clause.** Not style policing: "handles X appropriately" has no
  failing case, which is the whole objection.
- **A second authority.** Never transcribe a clause's number into a test, a
  config or a map — cite the clause and read the value out of it. Two copies of
  a fact is one fact and one future lie.
- **Editing the clause and not the log.** The entry lands in the same change, or
  it does not land.
