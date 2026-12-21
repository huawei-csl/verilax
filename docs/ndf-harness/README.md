# NDF — the NDF → GDS harness

This folder is the **normative description of the harness**: what this repository
owes every design it is handed, and what the flow that carries a design from its
NDF tree to a GDS has to guarantee. It is the one NDF tree that is not a design,
and that is why it lives under `docs/` and not `designs/` ([[D-0004]]).

The target, in one clause: hand over a new NDF tree and its `design.yaml`, and the
flow reaches a routed GDS with a verification harness the NDF specifies, with no
part written by hand for that design ([[CHR-GOAL-001]]).

## Authority — this tree *is* the specification, `harness.yaml` the mechanism

There is no architecture authority, because a harness has no programmer-visible
state for an external specification to own ([[CHR-SCOPE-001]]).

The microarchitecture authority is **this tree**, and since [[D-0006]] that
includes the catalogue: [`harness.yaml`](../../harness.yaml) is rebuilt from
`10-architecture/manifest/` byte for byte. The file and the scripts that read it (`scripts/harness.py`, `scripts/design.py`,
`scripts/flow.sh`) implement it. When the two disagree, the disagreement is
recorded as a `Q-*` and resolved in one direction or the other, and never
silently. At `spec-v0.1` every clause was lifted from prose that already
existed: `harness.yaml`'s comments, the README, and closed TODO items. Each
clause's `derived-from=` names that source.

Reference: [`designs/NDF.md`](../../designs/NDF.md), the format this tree follows.

## Layout

```text
docs/ndf-harness/
  ndf.yaml              manifest: ID prefixes, layers, sources, lint config
  NDF_changes.md        change log: one entry per landed change to this tree
  00-charter/
    charter.md          CHR-*    the target, the gap rule, scope, the three manifests
    glossary.md         DEF-*    role, stage, class, generator
  10-architecture/
    stage-map.md        STG-*    the flow's shape, declared once
    manifest/           MAN-*    the catalogue: every harness.yaml chunk, verbatim,
                                 one clause each; harness.yaml is rebuilt from it
  20-behavior/
    provenance.md       HAR-PROV-*   how a role came to exist
    verdicts.md         HAR-VRD-*    what the report says about a role and a skip
    classes.md          HAR-CLASS-*  dataflow vs compute conformance
    bounds.md           HAR-BND/MEAS-*  the physical bound on every quoted figure;
                                     no branch measures less without a decision
    noise.md            HAR-NOISE-*  each design's measured noise floor; a delta
                                     within it is reported as noise
    freedoms.md         HAR-FREE-*   each freedom a change used (`Uses:` trailers), the
                                     strength ladder, the gate on a moved option value,
                                     an agent's proposal predicted before the change
    drift.md            HAR-DRIFT-*  each early estimate held to the figure that
                                     replaced it, as a ratio with a limit
    objective.md        HAR-OBJ-*    one score per run on the tree's exchange rates;
                                     an A/B judged on it
    freshness.md        STG-FRESH-*  what --reuse skips: inputs, the 11 rules, digest, stamp
    flow-stages.md      STG-BODY/TALLY-*  the four shell-body stages, the relax search,
                                     the stimulus tally; ndf-meta lookup; repo root
  30-interfaces/
    roles.md            HAR-ROLE/BIND/GEN-*  role and generator entries, bindings
    stages.md           STG-STAGE/ART-*      stage and artifact entries, failure, freshness
    design-manifest.md  DES-*    what a design.yaml brings: fields, flow: rows, harness:
    cli.md              CLI-*    harness.py, design.py, flow.sh: subcommands, variables, flags, exits
    outputs.md          CLI-OUT-*  what each reporting command prints
    python-api.md       CLI-API-*  every module-level name the test suite reads, and return shapes
    ndf-format.md       FMT-*    the NDF format every tree is written in (D-0010)
    source-anchors.md   CLI-SRC-*  the literals and regexes the suite lifts flow.sh code by
    lifted-spans.md     CLI-SPAN-*  what each lifted span is given and must do on its own
    messages.md         CLI-MSG-*  every message design.py and harness.py check emit, as templates
  50-verification/
    acceptance.md       VER-*    which script checks which contract
  decisions/            D-* decision records (the "why")
  open/                 Q-* open questions and tracked holes
```

## Conventions

The same as [`designs/NDF.md`](../../designs/NDF.md), in the short spelling,
with three deltas:

- **Lint it by path.** `known_designs()` reads only `designs/*/ndf/`, so the
  tree is named by its path:

  ```sh
  scripts/ndf.py --design docs/ndf-harness check
  scripts/ndf.py --design docs/ndf-harness coverage
  ```

  `scripts/wt.sh verify` runs `check` whenever a diff touches this tree.
  `scripts/ndf-check.sh` does not, so the tree has **no lint budget**. It is
  kept at zero errors and zero owed instead.
- **The `verif` clauses bind to the harness's own checks.** `model=` names
  `scripts/harness.py`, `scripts/design.py` or a test under `scripts/tests/`.
  The catalogue under `10-architecture/manifest/` holds `harness.yaml`
  verbatim, and is the only place in the tree that does. The contract clauses
  cite entries by name and never restate them.
- **The catalogue is written by a script.** `10-architecture/manifest/` is
  rewritten whole by `scripts/ndf2manifest.py --absorb` from `harness.yaml`.
  `--write` goes the other way, and `--check` holds the two equal byte for byte
  ([[D-0006]]). Prose added outside a block there is not kept.
- **No groups.** Every clause is baseline.

## Status

Baseline `spec-v0.1`, `status=draft` throughout. The tree holds the charter,
the L1 contracts, and the L2 shape of every manifest entry
([[D-0005]]). Its field tables are tested against `harness.yaml` and each
`design.yaml` ([[VER-SCHEMA-001]]), so a key the manifest gains without a
clause fails a test.

What is genuinely unsettled:

- One of twenty L1 must-level contracts has no acceptance criterion
  (`coverage --list`). It is [[HAR-CLASS-003]], the differential test of a
  compute design. A criterion would fail today: no compute design binds a
  `stream-comparator`, and most bind no `arch-model` or `program-corpus`
  (`harness.py report`). [[VER-CONTRACT-001]] covers [[HAR-PROV-003]] and
  [[HAR-CLASS-002]] in their manifest halves only. [[HAR-PROV-005]] is checked
  only in its count half: the `why:` it asks for is prose, which no check can
  read.
- **What a rebuild from this tree cannot pass.** The eleventh clean-room
  rebuild (2026-10-28) passed 677 of the 799 tests the real scripts pass. Two
  groups of failures are deliberate: the governance functions that
  [[CHR-SCOPE-001]] leaves out (18 tests), and `flow_report.py`'s rendering
  (about 70: each stage's headline and figure note, the input formats it
  parses), which [[CLI-REP-001]] calls presentation. The user decided on
  2026-10-29 that the board's words stay out ([[D-0012]]), so a rebuild is
  complete without them.
- The NDF format is now in clause form (`FMT-*`, [[D-0010]]), but
  `designs/NDF.md` still explains it in prose. The test holds the vocabulary and
  the manifest shape, and not the prose rules, so the two can still drift.
- The meaning of each field is stated twice, in the clause and in the legend in
  `harness.yaml`. The test catches a field that one of them lacks, but not a
  difference in what the two say it means.
