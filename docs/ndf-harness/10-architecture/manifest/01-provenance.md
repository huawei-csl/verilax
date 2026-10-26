# `harness.yaml` — `provenance:`

The `provenance:` block, one clause per entry. Each clause below holds one chunk of `harness.yaml` verbatim:
the entry and the comments just above it. Concatenated in file and clause order,
the blocks under `10-architecture/manifest/` are the manifest, and
`scripts/ndf2manifest.py --check` holds them to it byte for byte ([[D-0006]]).

This file is written by `scripts/ndf2manifest.py --absorb`. Edit the entry here
and run `--write`, or edit `harness.yaml` and run `--absorb`; prose added outside
a block is not kept.

## The `provenance:` section {#MAN-SECT-001}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=STG-MAP-001 derived-from=harness.yaml -->

```text ndf:normative

# --------------------------------------------------------------- vocabulary

# How an artifact came to exist. This is the whole point of the file: "the design
# has an oracle" and "the repository can produce an oracle for a design it has
# never seen" are different claims, and only the second one is the target.
provenance:
```

## Provenance `generated` {#MAN-PROV-001}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=HAR-PROV-001 derived-from=harness.yaml -->

```text ndf:normative
  generated: |
    A script in this repository writes it from the NDF, and re-running that script
    over an unchanged tree reproduces it. This is the only value that makes a role
    a function of the specification.
```

## Provenance `agentic` {#MAN-PROV-002}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=HAR-PROV-001 derived-from=harness.yaml -->

```text ndf:normative
  agentic: |
    An agent writes it and a FIXED GATE in this repository decides whether it is
    done — `scripts/ndf2rtl.py`'s five gates, not the agent's own report. Not
    byte-reproducible, and deliberately not called `generated` for that reason;
    what reproduces is the VERDICT, which is the property the flow actually needs.
```

## Provenance `hand` {#MAN-PROV-003}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=HAR-PROV-001 derived-from=harness.yaml -->

```text ndf:normative
  hand: |
    Nothing regenerates it. A new NDF gets a human, and the sentence at the top of
    this repository's README stops being true for that design. Every `hand` row in
    `harness.py report` is an item of work, not a state of affairs.
```

## Provenance `vendored` {#MAN-PROV-004}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=HAR-PROV-001 derived-from=harness.yaml -->

```text ndf:normative
  vendored: |
    Another repository owns it and this one pins it — the RISC-V unprivileged
    specification a compute design conforms to, ASAP7 through the ORFS
    submodule. Not a gap: a thing this repository is right not to generate.
```
