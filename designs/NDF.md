# NDF — the Normative Description Format

The convention every `designs/<name>/ndf/` tree in this repository follows.
Its normative statement is the `FMT-*` clauses of the harness's own tree,
[`docs/ndf-harness/30-interfaces/ndf-format.md`](../docs/ndf-harness/30-interfaces/ndf-format.md),
which a test holds to `scripts/ndf.py` and to every `ndf.yaml`. This file
explains those clauses, with the examples and the reasons. Where the two
disagree, the clauses win, and the disagreement is a defect here (the harness
tree's D-0010). A tree's own `ndf/README.md` states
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
| `kind=` | `req` `constraint` `verif` `arch` `def` `option` `objective` `info` `decision` `question` | what sort of statement this is |
| `level=` | `must` `should` `may` `tbd` | the normative strength; `tbd` is a hole, not a weak requirement |
| `layer=` | `L0` `L1` `L2` `L3` | position on the refinement ladder |
| `status=` | `draft` `stable` `open` `resolved` | how settled the clause is |
| `since=` | `0.N` | the baseline in which the current substance entered |
| `refines=` | `ID` | the clause one rung up the ladder |
| `authority=` | `architecture` `microarchitecture` `reference` | the rung of [Authority](#authority) that owns the fact the clause states |
| `origin=` | `<repo>:<path>#<anchor>` | where a projected fact was read out of |
| `origin-status=` | `verbatim` `paraphrase` `interpretation` | how far the clause is from that source |
| `derived-from=` | path`#`target | a source *document* the clause restates |
| `depends-on=` `conflicts-with=` `verifies=` `affects=` `blocks=` `couples-with=` | `ID` | the remaining edges, declared in `ndf.yaml` under `edges:` |
| `unit=` `default=` `explore=` | — | on `kind=option` clauses: the design-space parameter's units, its default, and the range worth exploring |
| `rates=` `reference=` | `metric:number,…` over `area` `energy` `period` | on the one `kind=objective` clause: what a percent of each figure is worth in percent of area, and the figures where the score is 0 (see [The objective](#the-objective)) |
| `model=` | path | binds a verification clause to the executable that does the checking |
| `gate=` | a rung of the strength ladder (`docs/ndf-harness`'s `HAR-FREE-002`, strongest first, from `proof` down to `none`) | on `kind=verif`: how strongly the clause is discharged today, the rung of the strongest check that runs it. `scripts/ndf.py` reads the rungs out of that clause; `ndf.py coverage` splits the verif clauses, and the contracts they verify, by rung |
| `perf-model=` | path | names the design's performance model (`harness.yaml`'s `perf-model` role); kept apart from `model=` so neither is read as the other |
| `date=` `author=` | — | on `decisions/D-*` and `open/Q-*` |

### Two spellings of this table

The upstream format — [NDF 0.2](../toolchains/normative_language/normative_language.md)
§4, the one the Rust compiler in `toolchains/normative_language/` parses — writes
four of these keys and five of these values the long way: `modality=` for
`level=`, `refinement=` for `layer=`, `status=active` for `status=stable`, and
`requirement` `definition` `architecture` `verification` `information` for
`req` `def` `arch` `verif` `info`. It also splits `status=superseded-by=ID`
into `status=superseded superseded-by=ID`, and requires YAML front matter
(`doc_id`, `status`, `authority`, `owner`) on every file. That front-matter
`authority:` — `normative`, `informative` or `generated` — grades a *file*'s
standing and is not the clause key above, which names the owner of one fact;
`scripts/ndf.py` reads no front matter and folds nothing between the two.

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

## The objective

A tree's caps bound one figure each: `CON-AREA` the area, `CON-TIME` the
period, a power clause the energy. None says what one figure is worth in
another, so an area cap with no power term forbids every area-for-power move by
construction, and an optimiser that has to trade takes the rate from its
prompt. A tree states that rate in one `kind=objective` clause:

```text
<!-- ndf: kind=objective level=should layer=L1 ... rates=area:1,energy:1,period:3
     reference=area:861,energy:3.887,period:112.14 -->

score = sum of rate x 100 x ln(figure / reference)   in percent of area, lower is better
```

`area` is the post-route design area, `energy` the energy per cycle from a
simulated trace (power times its period), `period` the achieved period
(10^6 / Fmax). Lower is better for all three. The reference fixes where zero
is and nothing else: two runs' difference does not depend on it. The caps stay
hard bounds, and a run that breaks one, or lacks a rated figure, is not scored.
A tree states at most one objective, never by default: a rate is a requirement
and needs a source. The board prints the score; `scripts/noise.py ab` and
`objective` judge an A/B on it. `scripts/ndf.py check` warns on a tree with a
`CON-AREA-*` cap and a `CON-POW*`/`CON-PWR*` figure and no objective. The
normative statement is the harness tree's `FMT-OBJ-001`.

## The refinement ladder

`L0` intent → `L1` contract → `L2` mechanism → `L3` executable, linked by
`refines=`. A clause states one thing at one level. "The block computes this
transfer function" is L1; "the chain holds six MAC cells wired thus" is L2; the
two are different clauses and the second `refines=` the first. Collapsing them
is what makes a specification unfalsifiable — there is no longer a contract to
hold the mechanism against.

## Authority

A tree states what a design is, and it does not own every fact it states. Some
are owned by something outside it, and a clause that restates one of those is
right only while the owner agrees. **Authority** is the statement of who owns
which kind of fact, in what order, and what breaks a tie when two owners
disagree. It is the first thing a tree's README says, because every other
judgement about the tree depends on it: whether a clause is a contract or a
transcription, whether a disagreement is a defect in the clause or in the thing
it describes, and which document a reader opens to check a number.

Three rungs, in falling order. A tree names what fills each, or says the rung
is empty; it never leaves one implicit.

1. **Architecture authority** — external and normative. It owns the
   programmer-visible facts: instruction semantics, encodings, the register
   model, legality, faults, memory ordering. For a processor that is an ISA.
   For a dataflow block there is none — a filter has no programmer-visible
   architecture to conform to — and the tree says `none` rather than leaving
   the entry blank. A clause MUST NOT redefine anything this rung owns. Where
   the architecture lets an implementation choose, the clause says which choice
   and cites the licence for it; where the design does what the architecture
   does not permit, the clause declares the deviation instead of burying it;
   and a clause naming something the architecture does not have is an
   extension proposal and says so.
2. **Microarchitecture authority** — what owns everything else: structure,
   ports, timing, the things the architecture deliberately leaves to an
   implementation. This rung is where a tree's mode shows:
   - A tree that **projects** a design that exists elsewhere names the thing
     that exists — RTL and the configuration packages that size it, Chisel at
     a pin, a paper. The source is the design; prose describing the source is
     not. A clause that disagrees with the source is a defect in the clause.
   - A tree that **is** the design names `this tree`. There is no source
     document behind it and no implementation in front of it; the clauses are
     the design, and a clause that disagrees with any implementation, model,
     estimate or document is a defect in that thing.

   A projecting tree names `this tree` as well, last, for every fact the source
   leaves unstated. Each such fact is visibly the tree's own —
   `origin-status=interpretation`, `level=tbd`, or an `open/Q-*` — and is never
   written as if the source had said it. That is what makes a tie inside this
   rung impossible by construction: where the source states a fact the clause
   restates it, and where the tree goes further the clause says so.
3. **Reference** — everything that describes the design without owning a fact
   of it: design documents, reports, measured results, generated files, and
   this file, which is the authority on the format and on no fact of any
   design. Reference is used for rationale and for numbers, and is never a
   tie-breaker against the rungs above it. Two kinds belong here although they
   look authoritative. A document *about* an authoritative source is reference
   even when the source's own authors wrote it: the report beside
   [`cva6-ara`](cva6-ara/ndf/README.md)'s RTL names a coupling the RTL does not
   implement, and the tree follows the RTL. And anything **generated from** an
   authoritative source is reference by construction — a run cannot overrule
   the configuration that produced it, and a generated package cannot disagree
   with its own input — so citing either as authority would move the authority
   off the thing that owns it ([`xiangshan`](xiangshan/ndf/README.md),
   [`cva6-ara`](cva6-ara/ndf/ndf.yaml)).

**What breaks a tie.** The higher rung. Between the architecture and the
microarchitecture, the architecture wins and the clause records a deviation.
Between an authoritative source and reference, the source wins however official
the reference looks. Between the source and `this tree`, no tie is possible,
for the reason above.

**Vendoring does not move authority.** Copying a source into this repository —
the ISA chapter, the RTL and its patch set, the Chisel at a pin — makes a
citation checkable: what a clause cites, a reader can open. It does not make
this repository the owner. The design of record stays with whoever tapes it
out, and where the copy and the original differ, the README says which is the
design of record and measures the delta rather than asserting there is none. A
pin move is a change to the tree's inputs and gets a change-log entry even when
no clause moves.

**One owner per fact.** A fact has one authority, and every other place the
fact appears cites the owner instead of restating the value. A number
transcribed into a test, a surface map, a configuration or a generated file is
a second authority — two copies of one fact is one fact and one future lie —
which is why a tree's surface map carries no NDF numbers and reads each value
out of the clause at run time (`scripts/ndf_surface.py`).

**Declared twice, and the two agree.** The README's Authority section states
the order in prose: the rungs this tree has, what fills each, what breaks a
tie. `sources:` in `ndf.yaml` states it as a list the tooling can read —
`architecture-authoritative:`, `authoritative:`, `reference:` — with `none` for
an empty rung, `this tree` for the tree itself, a path for a document in this
repository, and for one outside it the qualifier that `origin=` cites.

**On the clause.** The order is restated per fact: `authority=` names the
rung that owns the fact a clause states — `architecture`, `microarchitecture`
or `reference` — so that a disagreement says which side is wrong before anyone
reads the body, and so that the order can be read off a clause without the
README. `origin=` and `origin-status=` then say how the clause stands to that
owner, which is why two combinations are contradictions and `scripts/ndf.py`
refuses them: `authority=architecture` with `origin-status=interpretation`,
since a fact the architecture does not state is not the architecture's; and
`authority=reference` on anything but a `kind=info` clause, since reference
owns no fact a clause can bind on. The key is optional — no tree writes it
yet — and a tree that adopts it writes it on every clause, so that its absence
never has to be read as a claim.

**Below the tree.** Within this repository the trees are the ground truth for
microarchitecture and parametrization. When a number in RTL, a cycle model, an
area estimate or a document disagrees with the clause that owns it, the clause
wins — or the disagreement is recorded as a `decisions/D-*` or an `open/Q-*`.
It is never resolved silently, in either direction.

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

**`sources:`** is the README's [Authority](#authority) section as a list, and
the two MUST agree: what the README names as a rung is what the manifest lists
under it, and nothing the manifest lists is absent from the README. An entry
under `reference:` that could pass for a source — a generated package, a
results report — carries a comment saying why it is not one.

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
   line. The log is history; a rewritten history is worth nothing. The one
   exception was made once, for the public release (2026-12): every entry's
   session, dispatcher and TODO ids were replaced by the commit that landed
   it, and nothing else in an entry changed.
3. **No silent divergence.** If the change was forced by a fact the tree did not
   state, or by a contradiction with a source, the entry MUST name the
   `open/Q-*` or `decisions/D-*` that records it.
4. **State the authority order when it is in play.** It is the order under
   [Authority](#authority): architecture authority first, then the
   microarchitecture authority — the tree's own clauses, or the source the
   tree projects — then reference. A clause naming something the architecture
   authority does not accept is an extension proposal and says so.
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

The author is a person's name, or `agent` for work an agent did. Provenance —
the author line, a `Source`, a decision's or question's record of who chose
what — names **commits**, never a session, a dispatcher's name or a TODO id:
those live in the maintainers' private list and mean nothing to a reader of
this repository. An entry cannot know its own sha, so it is written as
`this entry's` and is the commit that adds the entry.

## Inheriting from this file

A tree's `ndf/README.md` carries four sections and nothing that belongs here:

- **Authority** — the three rungs of [Authority](#authority), with what fills
  each in this tree, or `none`, and what breaks a tie. It is the one section
  that is never inherited: this file sets its shape and nothing else.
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
