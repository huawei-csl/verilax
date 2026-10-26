# `harness.yaml` — the top-level scalars

The schema version and title, with the header comment that says what the manifest is for. Each clause below holds one chunk of `harness.yaml` verbatim:
the entry and the comments just above it. Concatenated in file and clause order,
the blocks under `10-architecture/manifest/` are the manifest, and
`scripts/ndf2manifest.py --check` holds them to it byte for byte ([[D-0006]]).

This file is written by `scripts/ndf2manifest.py --absorb`. Edit the entry here
and run `--write`, or edit `harness.yaml` and run `--absorb`; prose added outside
a block is not kept.

## Top-level `schema:` {#MAN-TOP-001}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=STG-MAP-001 derived-from=harness.yaml -->

```text ndf:normative
# The harness manifest — what a design's skeleton is, and what produces each part of it.
#
# Two manifests already exist and neither answers this file's question.
# `designs/<name>/ndf/ndf.yaml` says what a design IS. `designs/<name>/design.yaml`
# says where its implementation, build tree and tests LIVE. Nothing said what has
# to EXIST for "generate this design from its NDF" to be a finished sentence, and
# — the half that decides whether the target is reachable — nothing said which of
# those things a script in this repository PRODUCES and which a person wrote by
# hand. Both halves of `fir` are called "the fir harness" today: its pyCircuit
# source came out of `scripts/ndf2rtl.py` against a fixed gate, and its oracle,
# its stimulus vocabulary, its cycle reference and its Verilator harness came out
# of nothing at all. Only one of them regenerates, and no file said so (TODO #86).
#
# Read it with `scripts/harness.py`, never by parsing it a second time:
#
#     scripts/harness.py classes            # the two classes and what conformance means in each
#     scripts/harness.py roles              # every role, its binding and its generator
#     scripts/harness.py show fir           # one design, every role resolved to a path
#     scripts/harness.py report             # the gap list — what is missing to regenerate
#     scripts/harness.py stages             # the stage map, and what each stage owns
#     scripts/harness.py check              # exit non-zero if a manifest lies
#
# EVERY CHUNK OF THIS FILE IS ALSO A CLAUSE of the harness's own NDF tree, verbatim:
# `docs/ndf-harness/10-architecture/manifest/`, from which this file is rebuilt byte
# for byte (that tree's D-0006, TODO #132g). After editing it here, run
# `scripts/ndf2manifest.py --absorb`; `scripts/tests/test_ndf2manifest.py` fails
# until the two agree.
#
# IT IS ALSO THE STAGE MAP, since TODO #91. It did not use to be: `scripts/flow.sh`
# fixed the order of the twenty-three stages in an array, `scripts/design.py` kept
# a second copy of the list, and the shape of the flow was written out by hand in
# nine places that nothing checked against each other. `stages:` and `artifacts:`
# at the foot of this file are that shape, once — the order, each stage's command
# and fail policy, and for every file the flow writes, what it was made FROM and
# the stage that wrote it BY. `design.py` reads the list from here; `flow.sh` reads
# the rest of it through `harness.py stage-env`.
#
# The two halves stay distinct, and the distinction is worth keeping in view.
# `roles:` is what a design of each class is OWED and where each part comes from —
# the half a new NDF must bring with it. `stages:` is what this repository DOES
# with what it was given. A role names a stage, and `check` fails on a stage name
# `stages:` does not declare, so the two cannot drift apart.
#
# WHAT THIS FILE IS NOT. It is not a layout contract. `scripts/design-consistency.py` asks whether
# the three designs keep their files in the same PLACES; this asks whether a design
# has the PARTS its class requires and where each part came from. A design can be
# perfectly conformant to the layout and have no oracle whatsoever, which is two
# of the three today.
schema: 1
```

## Top-level `title:` {#MAN-TOP-002}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=STG-MAP-001 derived-from=harness.yaml -->

```text ndf:normative
title: NDF → GDS generation harness — the skeleton, per design class
```
