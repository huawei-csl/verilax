# What the reporting commands print

[[CLI-HAR-001]] and [[CLI-DES-001]] name each subcommand. These clauses fix what
the reporting ones print, closely enough that a rebuilt script's output reads
the same to a person and to the tests. Colour is added only when stdout is a
terminal, and it never changes a column's width.

`scripts/tests/test_harness_ndf_cli.py` runs each tabular command and compares
its header row with the clause's `header` row ([[VER-CLI-001]]).

## The table shape {#CLI-OUT-001}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-HAR-001
     derived-from=scripts/harness.py -->

Every table that `harness.py` and `design.py` print MUST have this shape:

- a header row;
- a rule row of `-` the width of each column;
- one row per item.

Columns MUST be separated by two spaces, and each MUST be as wide as its widest
cell, measured without colour codes. Every cell except the last is padded to
its column's width. A missing value MUST be printed as `—`, never as an empty
cell. A header MAY be empty, as `show`'s verdict column is.

## `harness.py roles` {#CLI-OUT-002}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-OUT-001 -->

One table, one row per role, in manifest order:

```text ndf:normative
header  role  classes  scope  first binding  generator  provenance
```

`classes` MUST be comma-joined without spaces. `first binding` MUST be the
first entry of `bound-by:`, written as it appears there.

## `harness.py show <design>` {#CLI-OUT-003}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-OUT-001 -->

The output MUST contain, in this order:

1. a title line, `<name> — <title>`;
2. indented label lines: `class` (`<class> — <class title>`), `manifest` and
   `ndf`;
3. a blank line;
4. one table, one row per role the design's class requires or admits, in manifest
   order. Its second column is the verdict and has no header text;
5. a blank line;
6. the line `  <n> present · <n> MISSING · <n> unbound · <n> n/a`.

```text ndf:normative
header  role  bound by  artifact
```

The `bound by` cell MUST be one of:

- `design.yaml <field>`;
- `ndf <clause> <key>=`;
- `derived`;
- `repository`;
- the `n/a` reason.

## `harness.py report [<design>]` {#CLI-OUT-004}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-OUT-001 -->

The output MUST contain, in this order:

1. the line `Harness coverage — what exists, per design and per role`;
2. a table with one row per role and one column per design. Each design's
   cell holds the role's verdict, or `—` when the role belongs to the other
   class;
3. the note explaining `—` and `from`;
4. an `Unbound` section, listing `<design>  <role>  would be bound by
   <bindings>` for every unbound role, or `none`;
5. a `Generators` table;
6. the two numbers of [[HAR-VRD-003]].

Without a design argument, `report` MUST also print the TODO burn-down and the
worktree list. Those are governance and outside this tree's scope.

```text ndf:normative
header  role  from  <design>…
header  generator  script  provenance  roles  exists
```

`exists` MUST be `yes` or `NO`.

## `harness.py stages` {#CLI-OUT-005}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-HAR-001 -->

`stages` MUST print a title line, `Stage map — (i) implemented, (-) missing.
Verification stages are indented.`, then a blank line. Then it prints one line
per stage, and one more line for each `gate-title`:

```text ndf:normative
line  "  " mark "  " [two more spaces when tier is verification] name title map
```

Here `mark` is `i` for a stage with an `owner` or a `body`, and `-` otherwise.
Name and title are padded to their columns' widths. A `gate-title` row is
written as `(gate)`, with its `gate-title` as the title and its `gate-map` as
the map. After the stages, the command prints the `stage-notes:` entries as
indented paragraphs.

## `harness.py freshness <design>` {#CLI-OUT-006}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-OUT-001 -->

The output MUST be a title line,
`<name> — <build>/ against <its sources>`, then a blank line, then one table
with one row per stage:

```text ndf:normative
header  stage  verdict  written  newest input  why
```

`verdict` MUST be one of `current`, `stale`, `absent`, `unknown`, `always`,
`n/a` and `MISSING`, decided by [[STG-FRESH-002]]. Times are
`YYYY-MM-DD HH:MM`, or `—`. A `why` longer than the column is cut short with
`…`. With `--artifacts`, there is one row per file instead. With `--shell`, the
verdicts are printed as eval-able assignments instead of a table.

## `design.py list` {#CLI-OUT-007}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-OUT-001 -->

One table, one row per design with a `design.yaml`, sorted by name:

```text ndf:normative
header  design  top  rtl root  build root  impl  stages
```

`impl` MUST be `yes` or `no`. `stages` MUST be `<run>/<all>`. Trees with an
`ndf/` but no `design.yaml` MUST then be named on one line as
specification-only.

## `design.py show` and `design.py stages` {#CLI-OUT-008}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-DES-001 -->

`show` MUST print a title line, `<name> — <title>`, and then label lines
padded to one column:

- `manifest`, `ndf`, `rtl root`, `top`;
- `entry`, followed by `(present)` or `(MISSING — this is the impl stage)`;
- `build`, `class`, `tests`, `surface`;
- `surface ✓` when the surface test exists;
- `budget`;
- then each stage verdict and each gap.

`stages` MUST print one line per stage, in stage order, then a blank line and
`  <run> of <all> stages apply to <name>`:

```text ndf:normative
line  "  " stage-padded-to-12 " run"
line  "  " stage-padded-to-12 " n/a   " reason
line  "  " stage-padded-to-12 " unserved   " reason
```
