# `harness.yaml` — `verdicts:`

The `verdicts:` block, one clause per entry. Each clause below holds one chunk of `harness.yaml` verbatim:
the entry and the comments just above it. Concatenated in file and clause order,
the blocks under `10-architecture/manifest/` are the manifest, and
`scripts/ndf2manifest.py --check` holds them to it byte for byte ([[D-0006]]).

This file is written by `scripts/ndf2manifest.py --absorb`. Edit the entry here
and run `--write`, or edit `harness.yaml` and run `--absorb`; prose added outside
a block is not kept.

## The `verdicts:` section {#MAN-SECT-002}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=STG-MAP-001 derived-from=harness.yaml -->

```text ndf:normative

# What `harness.py report` prints for one role of one design. The distinction
# between the last two is the one that matters, and it is `flow.sh`'s own: MISSING
# means the repository owes this design the artifact, n/a means it does not.
verdicts:
```

## Verdict `present` {#MAN-VRD-001}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=HAR-VRD-001 derived-from=harness.yaml -->

```text ndf:normative
  present: bound to a path, and the path is on disk
```

## Verdict `MISSING` {#MAN-VRD-002}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=HAR-VRD-001 derived-from=harness.yaml -->

```text ndf:normative
  MISSING: bound to a path, and the path is not there
```

## Verdict `unbound` {#MAN-VRD-003}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=HAR-VRD-001 derived-from=harness.yaml -->

```text ndf:normative
  unbound: |
    Nothing says where it lives. Not the same as MISSING — a MISSING artifact has
    an address and has not been written; an unbound one cannot be addressed, so no
    generator could write it and no gate could find it. For the target of this
    repository this is the worse of the two verdicts, and it is the common one.
```

## Verdict `n/a` {#MAN-VRD-004}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=HAR-VRD-001 derived-from=harness.yaml -->

```text ndf:normative
  n/a: |
    Every `flow.sh` stage that consumes the role is `n/a` for this design, and the
    reason its own manifest gives is printed. Derived rather than declared, for
    `scripts/design.py:stage_verdict()`'s reason — the fact is already in
    `design.yaml` and a second copy of it would eventually disagree with the first.

    The derivation used to have a known weakness: manifests marked `cppsim`,
    `verify-sys`, `sweep` and `activity` (since renamed `rtlsim`, `check-backends`,
    `sweep` and `coverage`) `n/a` because no stage here runs a
    program against a design at all, and `rv32i` inherited an `n/a` on compute
    roles it is genuinely owed. TODO #87 closed it
    by making the design's own manifest state which of two claims a skip is: a
    stage whose `flow:` row says `n/a` means the design has no need of what the
    stage does, and its roles are `n/a`; one that says `unserved` means it is owed
    it and the repository's stage cannot provide it — the flow still skips the
    stage, but the role falls through to its bindings and reports `unbound` or
    MISSING, which is the true state. cva6-ara says `n/a` because D-0004 places
    verification of what the SoC workspace vendors with the SoC workspace; rv32i says `unserved`
    because nothing placed its verification anywhere else.
```
