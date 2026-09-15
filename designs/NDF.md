# NDF — the Normative Description Format

The convention every `designs/<name>/ndf/` tree in this repository follows.
This file is the authority on the format; a tree's own `ndf/README.md` states
its *authority*, its *layout* and whatever it does **differently**, and inherits
the rest from here rather than restating it. Each tree names this file under
`sources: reference:` in its `ndf.yaml`, which is the machine-readable half of
the same statement.

A normative description is not documentation of a design. It is the design,
written as numbered clauses that can be cited, refined, contradicted and
checked — with a refinement ladder from intent to mechanism, explicit
provenance for every borrowed fact, and explicit holes where nothing has been
decided yet.

## The clause

A **clause** is a heading, an anchor, a metadata comment, and a body:

```markdown
## Transfer function {#FIR-TF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 -->

For every accepted sample index `n >= 0`, the block MUST produce ...
```

- **ID** — `PREFIX-AREA-NUMBER`, declared in `ndf.yaml` under `id-prefixes:`.
  The anchor `{#ID}` is what makes the clause addressable; the ID never changes
  and is never reused.
- **Cross-reference** — `[[ID]]`, or `[[ID | display text]]`. This is the only
  way one clause cites another; a bare path or section number is not a
  reference and nothing checks it.
- **Normative keywords** — MUST / MUST NOT / SHOULD / MAY, RFC-2119, and only
  inside `kind=req`, `kind=constraint` and `kind=verif` clauses. A `kind=info`
  clause is non-normative and may not use them.
- **Normative blocks** — a fenced block tagged ```` ```text ndf:normative ````
  carries substance, not illustration: the numbers and equations inside it are
  part of the clause.

## Metadata

One `<!-- ndf: ... -->` comment per clause, `key=value` separated by
whitespace, wrapping onto continuation lines as needed.

| Key | Values | What it says |
| --- | --- | --- |
| `kind=` | `req` `constraint` `verif` `arch` `def` `option` `info` `decision` `question` | what sort of statement this is |
| `level=` | `must` `should` `may` `tbd` | the normative strength; `tbd` is a hole, not a weak requirement |
| `layer=` | `L0` `L1` `L2` `L3` | position on the refinement ladder |
| `status=` | `draft` `stable` `open` `resolved` | how settled the clause is |
| `since=` | `0.N` | the baseline in which the current substance entered |
| `refines=` | `ID` | the clause one rung up the ladder |
| `origin=` | `<repo>:<path>#<anchor>` | where a projected fact was read out of |
| `origin-status=` | `verbatim` `paraphrase` `interpretation` | how far the clause is from that source |
| `derived-from=` | path`#`target | a source *document* the clause restates |
| `depends-on=` `conflicts-with=` `verifies=` `affects=` `blocks=` `couples-with=` | `ID` | the remaining edges, declared in `ndf.yaml` under `edges:` |
| `unit=` `default=` `explore=` | — | on `kind=option` clauses: the design-space parameter's units, its default, and the range worth exploring |
| `model=` | path | binds a verification clause to the executable that does the checking |
| `date=` `author=` | — | on `decisions/D-*` and `open/Q-*` |

### Two spellings of this table

The upstream format — [NDF 0.2](../toolchains/normative_language/normative_language.md)
§4, the one the Rust compiler in `toolchains/normative_language/` parses — writes
four of these keys and five of these values the long way: `modality=` for
`level=`, `refinement=` for `layer=`, `status=active` for `status=stable`, and
`requirement` `definition` `architecture` `verification` `information` for
`req` `def` `arch` `verif` `info`. It also splits `status=superseded-by=ID`
into `status=superseded superseded-by=ID`, and requires YAML front matter
(`doc_id`, `status`, `authority`, `owner`) on every file.

A tree may be written either way and **`scripts/ndf.py` reads both**: it folds
0.2 into the short forms above once, at parse time, so every rule in it asks
one question. Which spelling a tree uses is the tree's own business — one that
projects a design whose upstream is on 0.2 should be on 0.2, so a clause can be
compared with the upstream clause it came from without a translation step in
between. A tree with no such upstream has no reason to prefer either.

0.2 adds two keys with no short form, because they have no meaning in a single
tree: `conforms-to=` and `tracks=` take `ndf://project/ID` identities in another
project, resolved against the exact revisions `ndf.lock` pins. `scripts/ndf.py`
accepts them and does not resolve them — that is the pinned compiler's job, and
a local rule that tried would call every one of them dangling.

## The refinement ladder

`L0` intent → `L1` contract → `L2` mechanism → `L3` executable, linked by
`refines=`. A clause states one thing at one level. "The block computes this
transfer function" is L1; "the chain holds six MAC cells wired thus" is L2; the
two are different clauses and the second `refines=` the first. Collapsing them
is what makes a specification unfalsifiable — there is no longer a contract to
hold the mechanism against.

## Provenance, and the three honesties

A tree either **is** the design or **projects** one that exists elsewhere, and
the difference has to be visible clause by clause:

- `derived-from=` points at a source *document* the clause restates.
- `origin=` points at *source or configuration* the clause was read out of.
- `origin-status=` grades the distance: `verbatim` the source says exactly
  this; `paraphrase` the source says this in other words; `interpretation` a
  human concluded this from the source, and the source does not say it.

`interpretation` is the load-bearing one. A projection with no
`interpretation` clauses is either trivial or lying about how much reading it
took.

## Holes are explicit

Three mechanisms, and none of them is silence:

- `level=tbd` — the clause exists, its substance does not.
- `⟨TBD: ...⟩` — a hole inside an otherwise settled clause.
- `open/Q-*` — a question with an owner, and `blocks=` naming what it holds up.

A disagreement between a clause and an implementation, a number, or a source
document is never resolved silently. It becomes a `decisions/D-*` (why the fact
is what it is) or an `open/Q-*` (what is not decided).

## Layout

```text
ndf/
  ndf.yaml              manifest: ID prefixes, layers, edges, sources, lint config
  README.md             this tree's authority, layout, deltas from this file, status
  NDF_changes.md        change log: one entry per landed change to this tree
  00-charter/           scope, goals, non-goals (CHR-*), glossary (DEF-*)
  10-architecture/      structure — what the thing is made of
  20-behavior/          the bulk: normative behavior, per subsystem
  30-interfaces/        conformance mappings, encodings, external surfaces
  40-constraints/       CON-* constraints, PRM-* design-space options
  50-verification/      VER-* — acceptance.md (what MUST be checked) and
                        model.md (what does the checking)
  decisions/            D-* decision records — the "why"
  open/                 Q-* open questions and tracked holes
```

An area with nothing to say is omitted, not left empty.

## The manifest

`ndf.yaml` declares what the tooling needs to know and what a reader needs to
check the tree against:

```yaml
project: <short name>
title: <one line>
baseline: spec-v0.N

sources:
  architecture-authoritative:   # owns programmer-visible state, or `none`
  authoritative:                # owns everything else — a document, or `this tree`
  reference:
    - ../../NDF.md              # the conventions this tree follows

id-prefixes: [...]              # PREFIX-AREA-NUMBER, one comment per prefix
layers:   {L0: intent, L1: contract, L2: mechanism, L3: executable}
edges:    [refines, depends-on, conflicts-with, verifies, derived-from, affects, blocks]
groups:   {}                    # named clause-prefix sets, or {} for none
lint:
  ban-words: [appropriately, as needed, etc., handle, support]
  require-keyword-in-req: true
```

**Groups** are named, transitively-inheriting sets of clause prefixes that
model an *optional feature layer over a baseline* — something a reader could
select or leave out. A tree whose every clause is baseline declares
`groups: {}` and says so in its README; using a group for anything else makes
a filterable view out of something nobody can actually choose.

**`ban-words`** is not style policing. Each banned word is a way of writing a
sentence that cannot be checked: "handles X appropriately" has no failing case.

## The change log

Every tree carries `NDF_changes.md`, newest entry first. The tree already
records change four other ways, and none of them answers *"what changed in this
commit, and out of which document"*: `since=` says which baseline the substance
entered, `decisions/D-*` says why a fact is what it is, `open/Q-*` says what is
not decided, and the README's Status says which baseline the tree is at. The
log answers the missing question and **indexes into** those four rather than
repeating them.

1. **One entry per landed change** — per commit, or per coherent set of commits
   landed together. Write the entry in the same change as the clause edits, not
   afterwards.
2. **Never edit an earlier entry**, except to append a `Correction (YYYY-MM-DD):`
   line. The log is history; a rewritten history is worth nothing.
3. **No silent divergence.** If the change was forced by a fact the tree did not
   state, or by a contradiction with a source, the entry MUST name the
   `open/Q-*` or `decisions/D-*` that records it.
4. **State the authority order when it is in play.** Architecture authority
   first, then the tree's own clauses for microarchitecture, then the source
   documents. A clause naming something the architecture authority does not
   accept is an extension proposal and says so.
5. **`since=` is not the author's to bump.** A new clause MAY carry a tentative
   `since=`, but the value — and any `baseline:` bump in `ndf.yaml` or the
   README — needs explicit human approval. Record in the entry whether it was
   given.
6. **Never delete a clause.** Mark it `status=superseded-by=NEW-ID` or
   `status=deprecated` (both need human confirmation), keep it, and record the
   pair in the log.
7. **Say what the change invalidates.** A resized owned fact needs a row in the
   tree's surface map; a changed `level=must` parameter can flip a published
   area or cycle number. An unrecorded invalidation is how a number outlives
   the fact behind it.

### Entry template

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

## Inheriting from this file

A tree's `ndf/README.md` carries four sections and nothing that belongs here:

- **Authority** — what owns each kind of fact, and what breaks a tie.
- **Layout** — the areas this tree actually has, and the prefix each holds.
- **Conventions** — *only the deltas.* "Identical to `../../NDF.md`,
  except: …" is the whole section for a tree with no deltas. Real deltas look like `origin=` in place of
  `derived-from=`, no groups, or an extra citation shape of the tree's own.
- **Status** — the baseline, and what is genuinely unsettled.

The three trees here run the format in two of its modes: `cva6-ara` projects
RTL another repository owns, while `rv32i` and `fir` project nothing — there is
no source and no implementation, so the clauses *are* the design and a
disagreement between a clause and any future RTL is a defect in the RTL. A
format that only ever ran in one mode would not have been tested.
