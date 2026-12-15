# `design.yaml` — what a design brings to the harness

The design's own manifest, `designs/<name>/design.yaml`, as far as the harness
reads it. It is YAML, and `scripts/manifest.py` is its one reader, used by
`scripts/design.py` and `scripts/harness.py` alike ([[D-0046]]). The fields a design's own flow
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
class        required   dataflow | compute (HAR-CLASS-001); it chooses the stage defaults (DES-FLOW-002)
build        required   its build root; no two designs may share one
flow         optional   a row for each stage where the design differs from its class's default (DES-FLOW-001)
harness      optional   role -> path, for a role bound by manifest:harness.<role>
tests        optional   its test root
surface      optional   its NDF-to-code surface map
rtl          optional   its RTL entry: source root, top module, root @ac.module, pyCircuit version and ports held in reset (DES-SYN-001)
rtl-<hdl>    optional   the same design in another front end (spire): source root, entry, root class and reset style (DES-SYN-001)
```

A design MUST write under its `build:` root and nowhere else. A run of a
`rtl-<hdl>:` view writes under `<build>/<hdl>`, which lies inside it.

Two stages are decided by a field this manifest already has, so a row the
design writes for them is checked against it rather than trusted. `params` MUST
NOT say `run` while `surface:` is empty, and MUST NOT say `n/a` while
`surface:` names a map. The same two rules hold between `unit` and `tests:`. A
`run` the design inherits is not its claim: with the field empty,
`stage_verdict` derives `n/a` ([[CLI-MSG-001]]).

Unlike the `harness.yaml` tables, this table is not a closed list. A design's
own stages read further keys, such as `clock-ns:` and `signoff-drc:`. The schema
test therefore checks only the `required` rows here.

## How `design.yaml` is read {#DES-SYN-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=DES-MAN-001
     derived-from=scripts/design.py -->

`design.yaml` MUST be YAML that `yaml.safe_load` accepts. `scripts/manifest.py`
reads it, and `scripts/design.py` builds the design from what it returns, by
these rules:

- **Every scalar is a string**, the text as written: the reader resolves no
  implicit type, so `0.25`, `6` and `true` arrive as `"0.25"`, `"6"` and
  `"true"`. Comments are YAML's. A key written twice in one mapping MUST be
  refused, where PyYAML alone would keep the second.
- **A top-level key** with a scalar value sets that field. `signoff-drc:` is
  whitespace-folded. `rtl`, `rtl-<hdl>`, `harness` and `flow` are mappings; a
  mapping where a value belongs, or a value where a mapping belongs, is a
  problem `check` reports (the `_scalar` and `_block` rows of
  [[CLI-MSG-001]]).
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
- **Under `harness:`**, each `role: path` key is one entry.
- **Under `flow:`**, each key is a stage and its value a row ([[DES-FLOW-001]]).
  A reason's runs of whitespace fold to one space, so a folded `>-` scalar
  wrapped over several lines reads as one sentence, colons and all.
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
<stage>:
  verdict: n/a | unserved | run
  why: <reason>
```

`why` MAY be a folded block scalar (`why: >-`) wrapped over several lines. A
skip with no `why` MUST be refused, because it is a suppression and not a
claim; `run` takes one optionally. A row for a stage that `stages:` does not
declare MUST be refused, and so MUST a verdict other than these three, a key
other than `verdict` and `why`, and the one-line form this table had before
[[D-0046]], a verdict followed by prose in one scalar, which is refused by name.

A design lists only where it differs from its class ([[DES-FLOW-002]]). A row
whose verdict and `why` both equal its class's default MUST be refused: it
states one fact twice, and the copies would drift.

## Each stage has a default per class {#DES-FLOW-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=DES-FLOW-001
     derived-from=harness.yaml -->

Each entry under `stages:` MUST carry `default:` ([[STG-STAGE-001]]): `run`, a
`{verdict, why}` row for every class, or one such answer per class, keyed by
the class names of [[HAR-CLASS-001]], naming every class. A stage a design's
`flow:` does not list MUST take its class's default, so a stage added to
`harness.yaml` is answered for every design without an edit to any of them.

A default MUST be `run` unless the class makes the stage pointless (`n/a`) or
nothing here serves any design (`unserved`), so a default never hides a gap that
running the stage would show. `harness.py check` MUST refuse a stage with no
default and a default that leaves a class unanswered ([[CLI-MSG-002]]).

Every design still visibly answers for every stage. Wherever a reason is
printed, an inherited one MUST be marked by leading it with `[inherited] `: the
status board, `design.py stages` (which marks an inherited `run` too) and
`harness.py report`.

## The `harness:` block names roles of its class {#DES-HAR-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-BIND-001
     derived-from=harness.yaml -->

Each key of a design's `harness:` block MUST be a role under `roles:`, and a
role that the design's class requires or admits. A key MUST match
`[a-z][a-z0-9-]*`, because `env` makes it part of a shell variable's name that
`flow.sh` evaluates ([[CLI-ENV-001]]). `design.py check` MUST report a malformed
key and one that names no role ([[CLI-MSG-001]]), and `design.py env` MUST
refuse such a design, printing nothing to standard output and `design:
<name>: refusing to emit env — <problems>` to standard error. The block records where a hand-written
part actually lives, so that a gate can find it. It does not make the role
`generated`. That role's NDF silence still shows, through its provenance.
