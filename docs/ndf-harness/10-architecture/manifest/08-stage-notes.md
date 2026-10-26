# `harness.yaml` — `stage-notes:`

The `stage-notes:` block, one clause per entry. Each clause below holds one chunk of `harness.yaml` verbatim:
the entry and the comments just above it. Concatenated in file and clause order,
the blocks under `10-architecture/manifest/` are the manifest, and
`scripts/ndf2manifest.py --check` holds them to it byte for byte ([[D-0006]]).

This file is written by `scripts/ndf2manifest.py --absorb`. Edit the entry here
and run `--write`, or edit `harness.yaml` and run `--absorb`; prose added outside
a block is not kept.

## The `stage-notes:` section {#MAN-SECT-008}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=STG-MAP-001 derived-from=harness.yaml -->

```text ndf:normative

# What `harness.py stages` prints under the table. Here rather than in `flow.sh`'s
# comment header, where `--list` used to awk it back out of the file's own source.
stage-notes:
```

## Stage note `tally` {#MAN-NOTE-001}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=STG-MAP-001 derived-from=harness.yaml -->

```text ndf:normative
  tally: |
    Every stage above that has an INDEPENDENT ORACLE also records how much it drove,
    in a `stimulus.tsv` beside its verdict — `compared` comparisons against that
    oracle, `matched` of them agreeing, plus its own context. The summary prints it
    under the stage's status and totals it over the run, because `ok` is the same
    word for a check that compared sixteen cycles and one that compared six and a
    half million, and the difference is the whole question a verification stage is
    asked. `hdl/scripts/conform.sh` documents the shape; a stage that records no
    tally prints nothing, since that is not the same claim as driving nothing.
```

## Stage note `conformance` {#MAN-NOTE-002}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=STG-MAP-001 derived-from=harness.yaml -->

```text ndf:normative
  conformance: |
    The three `conform-*` stages are one suite pointed at three artifacts, which is
    what `fir`'s VER-DUT-001 asks for: the oracle is compared against the generated
    hardware, and the two gate legs are the only comparisons in the flow that check
    the design after mapping and after placement against something other than a
    description of itself. `signoff`'s glsim leg reuses `conform-pnr`'s verdict
    rather than paying for the same run twice.
```
