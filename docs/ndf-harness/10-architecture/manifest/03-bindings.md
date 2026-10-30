# `harness.yaml` — `bindings:`

The `bindings:` block, one clause per entry. Each clause below holds one chunk of `harness.yaml` verbatim:
the entry and the comments just above it. Concatenated in file and clause order,
the blocks under `10-architecture/manifest/` are the manifest, and
`scripts/ndf2manifest.py --check` holds them to it byte for byte ([[D-0006]]).

This file is written by `scripts/ndf2manifest.py --absorb`. Edit the entry here
and run `--write`, or edit `harness.yaml` and run `--absorb`; prose added outside
a block is not kept.

## The `bindings:` section {#MAN-SECT-003}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=STG-MAP-001 derived-from=harness.yaml -->

```text ndf:normative

# How `harness.py` resolves a role to a path, in the order the role lists them.
# First hit wins; `check` fails when two of them resolve and disagree, because two
# addresses for one artifact is how a gate comes to test the file nobody edits.
bindings:
```

## Binding kind `ndf-meta` {#MAN-BIND-001}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-BIND-001 derived-from=harness.yaml -->

```text ndf:normative
  ndf-meta: |
    `ndf-meta:<key>` — the metadata key on the NDF clause that owns the role names
    the file, e.g. `model=designs/fir/tests/fir6_model.py` on VER-MODEL-001.
    NORMATIVE, and the only binding that makes a role generatable from the NDF
    alone: it is the specification naming its own artifact. `model` is already in
    `scripts/ndf.py`'s META_KEYS and is used exactly once in the repository today.

    What it cannot do yet is say WHICH role it names. `model=` names a file, so a
    tree whose verification model is one module — `fir`'s is — binds every model
    role correctly and a tree that splits them across files cannot be told apart
    by this key. That is a limitation of the key and not of the scheme: the fix is
    a role-tagged metadata key, and it is an NDF schema change, which is a clause
    edit and needs the approval `NDF_changes.md` requires.

    The first such key is `perf-model=` (TODO #147, the harness tree's D-0014): it
    names the performance model and nothing else, so it cannot be read as the
    golden model's address, nor `model=` as its.
```

## Binding kind `manifest` {#MAN-BIND-002}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-BIND-001 derived-from=harness.yaml -->

```text ndf:normative
  manifest: |
    `manifest:<field>` — a field of the design's `design.yaml`, either one that
    already exists (`tests`, `surface`, `rtl.entry`) or an entry of its `harness:`
    block. A fallback, and an honest one: it records where a hand-written harness
    actually is so a gate can find it, while leaving the NDF's silence visible as
    the `unbound` it is.
```

## Binding kind `derived` {#MAN-BIND-003}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-BIND-001 derived-from=harness.yaml -->

```text ndf:normative
  derived: |
    `derived:<template>` — a function of the design's name or top module and
    nothing else, `scripts/design-consistency.py`'s rule. Needs no declaration and
    cannot disagree with one.
```

## Binding kind `repository` {#MAN-BIND-004}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-BIND-001 derived-from=harness.yaml -->

```text ndf:normative
  repository: |
    `repository:<path>` — one fixed path shared by every design. The conformance
    driver and the system harness are single scripts on purpose; a per-design copy
    is how the gate-level leg drifts from the RTL leg it is supposed to mirror.

    Shared THROUGH the stage that runs it: the binding resolves only for a design
    at least one of whose consuming stages actually runs. A design whose consuming
    stages are all `unserved` is not served by the script either — a shared
    driver existing does not give rv32i a program runner, and before this rule
    the report would have said it did.
```
