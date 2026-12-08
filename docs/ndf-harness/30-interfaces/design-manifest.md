# `design.yaml` — what a design brings to the harness

The design's own manifest, `designs/<name>/design.yaml`, as far as the harness
reads it. `scripts/design.py` is its reader. The fields a design's own flow
stages read, such as clock targets and tool caps, belong to those stages and are
not listed here.

## The fields the harness reads {#DES-MAN-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-CLASS-001
     derived-from=scripts/design.py -->

Every path in a `design.yaml` MUST be repo-relative, with no `..` and no form
relative to the design's own directory. The harness reads these fields:

```text ndf:normative
design       optional   the design's name; without it, its directory under designs/
title        optional   one line
ndf          required   its NDF tree, a directory that exists
class        required   dataflow | compute (HAR-CLASS-001)
build        required   its build root; no two designs may share one
flow         required   one row per declared stage (DES-FLOW-001)
harness      optional   role -> path, for a role bound by manifest:harness.<role>
tests        optional   its test root
surface      optional   its NDF-to-code surface map
rtl          optional   its RTL entry: source root, top module, root @ac.module, pyCircuit version and ports held in reset (DES-SYN-001)
rtl-<hdl>    optional   the same design in another front end (spire): source root, entry, root class and reset style (DES-SYN-001)
```

A design MUST write under its `build:` root and nowhere else. A run of a
`rtl-<hdl>:` view writes under `<build>/<hdl>`, which lies inside it.

Two stages are decided by a field this manifest already has, so their rows are
checked against it rather than trusted. `params` MUST NOT say `run` while
`surface:` is empty, and MUST NOT say `n/a` while `surface:` names a map. The
same two rules hold between `unit` and `tests:`.

Unlike the `harness.yaml` tables, this table is not a closed list. A design's
own stages read further keys, such as `clock-ns:` and `signoff-drc:`. The schema
test therefore checks only the `required` rows here.

## How `design.yaml` is read {#DES-SYN-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=DES-MAN-001
     derived-from=scripts/design.py -->

`scripts/design.py` reads `design.yaml` with its own reader, which MUST follow
these rules:

- **Blank and comment lines** are skipped.
- **A line at indent 0** is `key: value`. An empty value opens a section:
  `rtl`, `rtl-<hdl>`, `harness` or `flow`. A non-empty value sets a scalar, and a trailing
  ` # comment` is stripped from it. `signoff-drc:` is also whitespace-folded.
- **Under `rtl:`**, the keys are `root`, `top`, `entry`, `module`,
  `pycircuit` and `in-reset`. `entry` is the pyCircuit source file whose existence sets
  `DESIGN_HAS_IMPL`. `module` is the root `@ac.module` in `entry`, which a
  pyCircuit design MUST name. `pycircuit`, if present, MUST be `6`: pyCircuit 4
  is retired, and the key says nothing an absent one does not. `in-reset` is a
  whitespace-folded list of `<port>=<value>` (a non-negative integer, Python
  base prefixes) that only a design naming a `module` may set: each named port
  of the top reads its value while `rst` is high, held by the generated wrapper.
- **Under `rtl-<hdl>:`**, for each front end `<hdl>` that `HDLS` names
  (`spire`), the keys are `root`, `entry`, `module` and `reset`, each
  whitespace-folded, and `check` MUST refuse a block that lacks one, sets any
  other key, names a front end outside `HDLS`, shares `rtl.root`, puts its
  `entry` outside its `root`, or gives a `reset` that is not `sync|async
  [active-low] [port=<name>]` ([[CLI-MSG-001]]). Only a design with `rtl.root`
  and `rtl.top` may declare one. The block is the same design written in
  another HDL: it shares `rtl.top`, the ports, `tests:` and the `flow:` table,
  and `top` is not a key it takes.
- **Selecting a view.** `load` reads the manifest, then, when `FLOW_HDL` names
  a front end the design declares (or its `hdl` argument names one),
  `select_hdl` MUST return the design as that block writes it: `rtl_root`,
  `entry`, `module` and `reset` from the block, `pycircuit` and `in_reset`
  empty, `hdl` the front end, and `build` `<build>/<hdl>`. In that view
  `stage_verdict` MUST answer `n/a`, with the `derived-hdl` reason of
  [[CLI-MSG-001]], for each stage of `PYCIRCUIT_ONLY` — `impl-gate`,
  `backends` and `check-pycc` — whose `flow:` row says `run`: they exist only
  for a pyCircuit source. `FLOW_HDL` naming a front end a design does not
  declare leaves that design's view alone, so a loop over every design inside
  such a run still reads the others, and `check` reads every manifest as
  declared. `env` is the exception, and refuses ([[CLI-ENV-001]]).
- **Under `harness:`**, each `role: path` line is one entry.
- **Under `flow:`**, the first entry's indent is the block's indent. A line at
  that indent is `<stage>: <verdict> <reason>`. The value is split at its
  first space into verdict and reason, and everything after the first colon is
  the value, so a reason may contain colons. A line indented deeper continues
  the previous row's reason, joined with one space. The indent decides this, so
  a wrapped line containing a colon is still prose.
- **Unknown keys** are ignored.
- **The old two-block form**, `not-applicable:` or `unserved:` as top-level
  sections, MUST be refused by name by `check`. `read_manifest` appends
  ``"`<key>:` is the old two-block form"`` to `Design.legacy` for each such
  section it meets, and `problems()` reports the list ([[CLI-MSG-001]]).

## A `flow:` row {#DES-FLOW-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-VRD-002
     derived-from=scripts/design.py -->

Each row of `flow:` MUST be one of these:

```text ndf:normative
<stage>: run
<stage>: n/a       <reason>
<stage>: unserved  <reason>
```

A reason MAY continue onto further lines, indented deeper than the row. A skip
with no reason MUST be refused, because it is a suppression and not a claim. A
row for a stage that `stages:` does not declare MUST be refused, and so MUST a
verdict other than these three.

## The `harness:` block names roles of its class {#DES-HAR-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-BIND-001
     derived-from=harness.yaml -->

Each key of a design's `harness:` block MUST be a role under `roles:`, and a
role that the design's class requires or admits. The block records where a hand-written
part actually lives, so that a gate can find it. It does not make the role
`generated`. That role's NDF silence still shows, through its provenance.
