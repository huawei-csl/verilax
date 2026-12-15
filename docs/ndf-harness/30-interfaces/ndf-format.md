# The NDF tree — the input the harness is handed

[[CHR-GOAL-001]] starts from "a new NDF tree". These clauses say what that tree
is: how a clause is written, what its metadata may say, how the ladder and the
authority order are declared, and what `ndf.yaml` and the change log carry.
They are the normative statement of the format that
[`designs/NDF.md`](../../../designs/NDF.md) explains in prose ([[D-0010]]).
Where the two disagree, these clauses win, and the disagreement is recorded as
a `Q-*`.

`scripts/ndf.py` is the mechanism. Its rules are bound to these clauses through
[[VER-FMT-001]], and its vocabulary and manifest reader through
[[VER-FMT-002]]. This file does not restate a rule's code.

## A tree follows one format {#FMT-TREE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001
     derived-from=designs/NDF.md -->

Every `designs/<name>/ndf/` tree, and this one, MUST be written in the format
these clauses state. A tree's own `README.md` MUST state only its authority, its
layout, its deltas from this format, and its status. It inherits everything
else from here and does not restate it:

```text ndf:normative
Authority     the three rungs of FMT-AUTH-001, what fills each, what breaks a tie
Layout        the areas this tree has, and the prefix each holds
Conventions   only the deltas from this format
Status        the baseline, and what is genuinely unsettled
```

A harness that can read one tree can read all of them only because they share
one format. A tree that departs from it says so under Conventions, and a
departure that is not written there is a defect in the tree.

## A clause is a heading, an anchor, one metadata comment and a body {#FMT-CLAUSE-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=FMT-TREE-001
     derived-from=designs/NDF.md -->

A clause MUST be a Markdown heading that carries an anchor `{#ID}`, followed by
exactly one `<!-- ndf: … -->` comment, followed by its body. The body MUST run
to the next heading that carries an anchor or that is no deeper than the
clause's own. An unanchored deeper heading stays inside the clause above it,
and so do the references under it. A line inside a fenced block is never a
heading, whatever it begins with: a `#` comment in a shell or YAML example
neither ends the clause nor opens one ([[D-0018]]).

A fenced block tagged `text ndf:normative` MUST be read as part of the clause's
substance. The numbers, tables and equations inside it are the clause, not an
illustration of it.

## An ID is assigned once {#FMT-ID-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=FMT-TREE-001
     derived-from=designs/NDF.md -->

A clause's ID MUST have the shape `PREFIX-AREA-NUMBER`, or `PREFIX-NUMBER` for
`D-*` and `Q-*`, with `PREFIX` registered under `id-prefixes:` in the tree's
`ndf.yaml` ([[FMT-MAN-001]]). An ID MUST NOT change once assigned, MUST NOT be
reused after a clause is retired, and MUST NOT be renumbered when the clause
moves between files. `scripts/ndf.py new-id` allocates the next number from the
working tree and from git history, so that a retired number does not come back.

## `[[ID]]` is the only reference {#FMT-REF-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=FMT-TREE-001
     derived-from=designs/NDF.md -->

One clause MUST cite another as `[[ID]]` or `[[ID | display text]]`. A bare
path or a section number is not a reference, and nothing checks it. A `[[…]]`
inside inline code is a literal example and MUST NOT be counted as an edge. One
inside a fenced block is a real reference. Every reference MUST resolve to a
clause in a tracked file of the same tree.

## Normative keywords belong to normative kinds {#FMT-KW-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=FMT-TREE-001
     derived-from=designs/NDF.md -->

The RFC-2119 keywords MUST, MUST NOT, SHOULD and MAY carry a clause's
obligation. A clause of kind `req`, `constraint`, `verif` or `objective` MUST
contain at least one, unless it is `level=tbd`. A clause of kind `info` MUST NOT say MUST
or SHALL. A `level=must` clause MUST NOT use a word under the tree's
`lint: ban-words:`, because each of them writes a sentence that has no failing
case.

## The metadata vocabulary {#FMT-META-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=FMT-CLAUSE-001
     derived-from=designs/NDF.md -->

The metadata comment holds `key=value` pairs separated by whitespace, wrapping
onto as many continuation lines as it takes. A clause MUST use no key outside this table
and the 0.2 keys of [[FMT-SPELL-001]]. Where a row lists values, the value MUST
be one of them:

```text ndf:normative
kind            req constraint verif arch def option objective info decision question
level           must should may tbd
layer           a key under the tree's layers:
status          draft stable deprecated superseded-by=ID
status          open resolved closed          on kind=question only
since           0.N
authority       architecture microarchitecture reference
origin          <repo>:<path>#<anchor>
origin-status   verbatim paraphrase interpretation
derived-from    <path>#<target>
refines         ID list
depends-on      ID list
conflicts-with  ID list
verifies        ID list
affects         ID list
blocks          ID list
couples-with    ID list
unit            on kind=option
default         on kind=option
explore         on kind=option
rates           on kind=objective only: metric:rate list (FMT-OBJ-001)
reference       on kind=objective only: metric:value list (FMT-OBJ-001)
model           the executable a verif clause is checked by
gate            on kind=verif only: a rung of HAR-FREE-002
perf-model      the design's performance model, never its golden one (D-0014)
date            on kind=decision and kind=question
author          on kind=decision and kind=question
```

`level=tbd` is a hole, not a weak requirement ([[FMT-HOLE-001]]).
`status=superseded-by=ID` MUST name a clause that exists. A `decision` and a
`question` MUST carry `author=`.

`gate=` says how strongly a `verif` clause is discharged today: the rung, on the
strength ladder of [[HAR-FREE-002]], of the strongest check that runs it. Its
value MUST be one of that clause's rungs, read out of it at run time, and it
MUST NOT appear on a clause of another kind. It describes the check that exists,
never the one the clause would like: a clause whose test runs in the
simulation stages carries `gate=simulation` even when its text calls the
property provable. A `verif` clause with no `gate=` is not a finding;
`scripts/ndf.py coverage` counts it apart, and splits the clauses and the
contracts they verify by rung ([[D-0047]]).

## Two spellings, one per tree {#FMT-SPELL-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=FMT-META-001
     derived-from=designs/NDF.md -->

The upstream format, NDF 0.2 (`toolchains/normative_language/normative_language.md`
§4), spells some of [[FMT-META-001]] the long way. A tree MAY be written in
either spelling, and MUST NOT mix the two. `scripts/ndf.py` MUST fold the long
spelling into the short one at parse time:

```text ndf:normative
modality=                             level=
refinement=                           layer=
kind=requirement                      kind=req
kind=definition                       kind=def
kind=architecture                     kind=arch
kind=verification                     kind=verif
kind=information                      kind=info
status=active                         status=stable
status=superseded superseded-by=ID    status=superseded-by=ID
```

0.2 adds keys with no short form, which a tree MAY use:

```text ndf:normative
domain          a 0.2 clause's domain
superseded-by   the second half of 0.2's split status
conforms-to     an ndf://project/ID in a locked dependency graph
tracks          a prospective ndf://project/ID; valid only with expected=absent
expected        the state tracks= expects
```

`scripts/ndf.py` MUST accept `conforms-to=` and `tracks=` and MUST NOT resolve
them. That is the pinned compiler's job, against `ndf.lock`. A tree that
projects a design whose upstream is written in 0.2 SHOULD be written in 0.2, so
that a clause can be diffed against its upstream twin.

## An objective relates the caps {#FMT-OBJ-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=FMT-META-001 -->

A tree's caps bound one figure each, and none says what one figure is worth
in another: an area cap with no power term forbids every area-for-power move
by construction. A tree MAY state that as one `kind=objective` clause, and
MUST NOT state more than one. Its metadata carries the exchange rates and the
run they are scored from:

```text ndf:normative
rates=<metric>:<rate>,...        a percent of each figure is worth <rate>
                                 percent of area; at least two figures
reference=<metric>:<value>,...   the same figures, measured: where 0 is

metric   area     post-route design area, µm²
         energy   energy per cycle, pJ: power from a simulated trace x its period
         period   achieved clock period, ps: 10^6 / post-route Fmax

score  = sum of rate x 100 x ln(figure / reference), in percent of area;
         lower is better, and two runs' difference does not depend on reference
```

Every rate and reference value MUST be a positive number, and the two lists
MUST name the same figures. Every figure is one where lower is better, so no
rate carries a sign. The caps stay hard bounds: a run that breaks one MUST NOT
be scored, and a run missing a rated figure MUST NOT be scored on the rest.
`rates=` and `reference=` MUST NOT appear on any other kind.

A tree that caps area (a `CON-AREA-*` clause) and states a power figure (a
`CON-POW-*`, `CON-PWR-*` or `CON-POWER-*` clause) with no objective is warned:
`scripts/ndf.py check` reports it under `objective`. An objective is stated
per tree and never defaulted, because a rate is a requirement and needs a
source ([[D-0042]]).

`kind=objective` is spelled the same in the 0.2 dialect, which has no kind of
its own for it. The pinned compiler does not parse it yet, so a tree whose
upstream is written in 0.2 SHOULD NOT state one until the upstream format
carries the kind under the same spelling.

## The refinement ladder {#FMT-LADDER-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=FMT-TREE-001
     derived-from=designs/NDF.md -->

A clause states one thing at one rung of `L0` intent, `L1` contract, `L2`
mechanism and `L3` executable, and is linked one rung up by `refines=`:

```text ndf:normative
L2                         MUST carry refines=
L1                         MUST carry refines=, unless kind is arch, def or info
L3 kind=verif              MUST carry verifies=
L2 refining only an L0     SHOULD refine the L1 between them
```

A finding against the first three rows is `owed`, not an error: clearing it
means writing a clause. `refines=` MUST point at the clause one rung up that the
clause actually refines, and not at any live ID that silences the rule. Every
layer stays alive. An L0 MUST NOT be deleted because an L2 exists. An L2 that
contradicts its L1 is a reconciliation of the pair, with a `D-*` behind it.

## Three rungs of authority {#FMT-AUTH-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=FMT-TREE-001
     derived-from=designs/NDF.md -->

A tree MUST say who owns each kind of fact it states, in three falling rungs,
naming what fills each one or `none`. It MUST NOT leave a rung implicit:

```text ndf:normative
architecture        external and normative: the programmer-visible facts. none for a
                    block with no programmer-visible state
microarchitecture   everything else: the source the tree projects, and this tree, last,
                    for what the source leaves unstated; or this tree alone
reference           describes the design and owns no fact: documents, reports,
                    measurements, generated files, designs/NDF.md
```

A tie MUST be broken by the higher rung. Between the architecture and the
microarchitecture the architecture wins and the clause records a deviation.
Between a source and reference the source wins. Between a source and
`this tree` no tie is possible, because each fact the tree adds is visibly its
own: `origin-status=interpretation`, `level=tbd`, or an `open/Q-*`.

A fact MUST have one owner, and every other place it appears MUST cite that
owner instead of restating the value. Vendoring a source into this repository
makes a citation checkable and MUST NOT be read as moving the authority. A pin
move is a change to the tree's inputs and gets a change-log entry.

## Authority on the clause {#FMT-AUTH-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=FMT-AUTH-001
     derived-from=designs/NDF.md -->

The README's Authority section and `sources:` in `ndf.yaml` ([[FMT-MAN-001]])
MUST name the same rungs and the same owners. The key `authority=` restates the
rung per clause. It is optional, and a tree that adopts it MUST write it on
every clause. Two combinations contradict themselves and MUST be refused:

```text ndf:normative
authority=architecture with origin-status=interpretation
authority=reference    on any kind but info
```

## Provenance is graded {#FMT-PROV-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=FMT-AUTH-001
     derived-from=designs/NDF.md -->

A clause that restates a source document MUST name it in `derived-from=`. A
clause read out of source or configuration MUST name it in `origin=`, and MUST
grade the distance in `origin-status=`:

```text ndf:normative
verbatim         the source says exactly this
paraphrase       the source says this in other words
interpretation   a person concluded this; the source does not say it
```

A projecting tree with no `interpretation` clause is either trivial or
understating how much reading it took.

## Holes are explicit {#FMT-HOLE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-002
     derived-from=designs/NDF.md -->

What a tree has not decided MUST be stated as one of three holes, and never as
silence:

```text ndf:normative
level=tbd     the clause exists, its substance does not
⟨TBD: …⟩      a hole inside an otherwise settled clause
open/Q-NNN    a question with an author, and blocks= naming what it holds up
```

A disagreement between a clause and an implementation, a measurement or a
source document MUST become a `decisions/D-*` (why the fact is what it is) or
an `open/Q-*` (what is not decided), in the same change. It MUST NOT be
resolved silently in either direction. A question SHOULD enumerate its readings
with their costs, including the one that is written, and SHOULD name the
evidence that would close it.

## The layout {#FMT-LAYOUT-001}
<!-- ndf: kind=req level=should layer=L2 status=draft since=0.1 refines=FMT-TREE-001
     derived-from=designs/NDF.md -->

A tree SHOULD use these areas, and an area with nothing to say SHOULD be
omitted rather than left empty:

```text ndf:normative
ndf.yaml          the manifest (FMT-MAN-001)
README.md         FMT-TREE-001's four sections
NDF_changes.md    the change log (FMT-LOG-001)
00-charter/       scope, goals, non-goals (CHR-*), glossary (DEF-*)
10-architecture/  structure
20-behavior/      normative behavior, per subsystem
30-interfaces/    conformance mappings, encodings, external surfaces
40-constraints/   CON-* constraints, PRM-* design-space options
50-verification/  VER-*: acceptance.md, and model.md where a model checks it
decisions/        D-* decision records
open/             Q-* open questions
```

A tree MAY name its areas differently and says so under Conventions.

A **delta tree** carries only what it replaces of a sibling design's tree. It
MUST name that tree among its `sources:` as `../../<design>/ndf`, and an area it
omits is then that tree's area, inherited and not missing. A tree that names no
such sibling inherits nothing, and an omitted area is simply absent
([[D-0018]]).

## The manifest, `ndf.yaml` {#FMT-MAN-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=FMT-TREE-001
     derived-from=designs/NDF.md -->

Every tree's `ndf.yaml` MUST use no top-level key outside this table, and MUST
carry every `required` one:

```text ndf:normative
project       required   short name
title         required   one line
baseline      required   spec-v0.N; bumped only with human approval (FMT-LOG-001)
sources       required   architecture-authoritative, authoritative, reference (FMT-AUTH-002)
id-prefixes   required   the registered prefixes, one comment each saying what it holds
layers        required   L0 L1 L2 L3 and their names
edges         required   the edge keys the tree uses
groups        required   named sets of prefixes for an optional feature layer, or {}
lint          required   ban-words and require-keyword-in-req
```

`sources:` MUST carry all three rungs, with `none` for an empty one, and its
`reference:` list MUST include `designs/NDF.md`, by whatever relative path
reaches it. `scripts/ndf.py` reads the file with its own reader, not a YAML
library: two-space nesting, `- item  # comment` lists, `key: value` scalars and
`[a, b]` flow sequences. A key it cannot read is a rule that does not fire, so
the reader MUST agree with a YAML parser on every key it reads. A tree with no
optional feature layer MUST declare `groups: {}` and say so in its README.

## The change log {#FMT-LOG-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=FMT-HOLE-001
     derived-from=designs/NDF.md -->

Every tree MUST carry `NDF_changes.md`, newest entry first. It answers the
question nothing else in the tree does: *what changed in this commit, and out
of which document*. It indexes into `since=`, `decisions/`, `open/` and the
README's Status, and does not repeat them.

1. There MUST be one entry per landed change, written in the same change as the
   clause edits.
2. An earlier entry MUST NOT be edited, except to append a
   `Correction (YYYY-MM-DD):` line.
3. An entry forced by a fact the tree did not state, or by a contradiction with
   a source, MUST name the `Q-*` or `D-*` that records it.
4. `since=` on an existing clause, and `baseline:`, MUST NOT change without
   explicit human approval. The entry records whether approval was given.
5. A clause MUST NOT be deleted. It is marked `status=superseded-by=NEW-ID` or
   `status=deprecated`, with human confirmation, and the pair is logged.
6. The entry MUST say what the change invalidates: a surface-map row, a
   published number, a generated artifact, or `nothing`.

Each entry carries these fields:

```text ndf:normative
### YYYY-MM-DD — <one-line title>
Author      <name> · Commit <sha, or "uncommitted">
Scope       <area/files> · prefixes · baseline
Kind        added | refined | superseded | deprecated | decision | question | manifest | baseline
Source      where the substance came from
Clauses added
Clauses modified   what changed; since= bumped, and approved by whom
Invalidates
```
