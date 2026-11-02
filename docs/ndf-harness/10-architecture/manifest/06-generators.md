# `harness.yaml` — `generators:`

The `generators:` block, one clause per entry. Each clause below holds one chunk of `harness.yaml` verbatim:
the entry and the comments just above it. Concatenated in file and clause order,
the blocks under `10-architecture/manifest/` are the manifest, and
`scripts/ndf2manifest.py --check` holds them to it byte for byte ([[D-0006]]).

This file is written by `scripts/ndf2manifest.py --absorb`. Edit the entry here
and run `--write`, or edit `harness.yaml` and run `--absorb`; prose added outside
a block is not kept.

## The `generators:` section {#MAN-SECT-006}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=STG-MAP-001 derived-from=harness.yaml -->

```text ndf:normative

# ------------------------------------------------------------- the generators

# What turns a normative input into a repository artifact. A generator named here
# with `script: none` DOES NOT EXIST — that is the finding, not an oversight, and
# `harness.py report` counts the roles each one would own. A generator that writes
# a `generated` role also carries `reproduce:`, the command that writes its roles
# under `<out>` for design `<name>`, or `exempt by D-NNNN`. A test runs it twice
# and compares the bytes; none needs it yet.
generators:
```

## Generator `ndf2rtl` {#MAN-GEN-001}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-GEN-001 derived-from=harness.yaml -->

```text ndf:normative
  ndf2rtl:
    script: scripts/ndf2rtl.py
    provenance: agentic
    reads: [designs/<name>/ndf, designs/<name>/design.yaml]
    writes: [impl]
    gate: source → mlir → verilog → elab → golden
    evidence: designs/<name>/build/ndf2rtl/gates.tsv
    note: |
      A loop around a gate, not a code generator. "The agent said it was done" is
      not a result; `gen-rtl.sh --check` elaborating under yosys and the golden
      model matching bit for bit is a result, and it is the only thing that ends
      the loop.
```

## Generator `ndf2harness` {#MAN-GEN-002}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-GEN-001 derived-from=harness.yaml -->

```text ndf:normative
  ndf2harness:
    script: scripts/ndf2harness.py
    provenance: agentic
    reads: [designs/<name>/ndf/50-verification, designs/<name>/design.yaml]
    writes: [oracle, cycle-reference, stimulus-vocabulary, stimulus-generator, sim-harness, bulk-engine, model-selfcheck]
    gate: bound → model → independent → selfcheck → dut
    evidence: designs/<name>/build/ndf2harness/gates.tsv
    note: |
      Was the hole this manifest existed to name; TODO #88 wrote it. `ndf2rtl.py`
      closes the `impl` stage by writing the design and measuring it against an
      oracle; nothing wrote the ORACLE, so the gate that decides `ndf2rtl` was
      itself hand-made per design — the load-bearing gap in "hand me an NDF and
      the flow runs". For a dataflow design the golden model is exactly as
      specified as the block is — `fir`'s `50-verification/model.md` carries it
      in 10 clauses, normative enough to re-implement from — and this loop
      writes the model, its satellites and its self-check from those clauses.

      Who gates the gate-writer: the `independent` verdict is measured by the
      wrapper on the model module's own AST (an oracle that reads the
      implementation cannot disagree with it), and `selfcheck` is the VER-SELF
      criteria, established without the DUT. The gate calibrates green over
      fir's hand-written harness — the worked example passes its own gate.

      The proof run (2026-09-08, TODO #88): in a throwaway worktree with fir's
      four harness files deleted, one round — 117 tool calls, 26:17, $15.56 —
      took the gate from `model: fail` to 5/5 green. The regenerated oracle had
      to satisfy the UNTOUCHED hand-written acceptance suite against the real
      implementation, not tests the same round wrote; the round had no path to
      the deleted originals (no git in the allowlist, every denial benign); and
      it surfaced a real gap — fir's Q-009, VER-REF-001 needing two facts its
      cited clauses state but its own block does not — through `open/` and the
      change log rather than guessing. That evidence is why the seven roles
      above say `agentic`; fir's on-disk harness itself remains the hand-written
      original, which is also the gate's calibration: the worked example passes
      its own gate.
```

## Generator `ndf2programs` {#MAN-GEN-003}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-GEN-001 derived-from=harness.yaml -->

```text ndf:normative
  ndf2programs:
    script: none
    provenance: hand
    reads: [designs/<name>/ndf/50-verification]
    writes: [program-corpus]
    gate: none
    evidence: none
    note: |
      The compute-class counterpart: emit the programs a conformance criterion
      names, run them on the architecture model, and keep the resulting event
      stream as the expected response. `rv32i`'s corpus now exists and has exactly
      this
      shape — `rv32i_corpus.py` emits VER-CONF-001's 40 × boundary-operand
      programs and its golden model supplies each one's stream (TODO #87) — but
      it is HAND-written against one tree; this generator is what would read the
      corpus description out of any NDF, and it still does not exist.
```

## Generator `ndf2constraints` {#MAN-GEN-004}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-GEN-001 derived-from=harness.yaml -->

```text ndf:normative
  ndf2constraints:
    script: none
    provenance: hand
    reads: [designs/<name>/ndf/40-constraints]
    writes: [constraints]
    gate: none
    evidence: none
    note: |
      An SDC is a transcription of the constraint clauses and is currently typed
      out beside them. Small, and the first of these three that could be closed.
```

## Generator `ndf2model` {#MAN-GEN-005}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-GEN-001 derived-from=harness.yaml -->

```text ndf:normative
  ndf2model:
    script: scripts/ndf2model.py
    provenance: generated
    reads: [designs/<name>/ndf/10-architecture, designs/<name>/ndf/20-behavior, designs/<name>/model/tests/data/ndf_model_surface.yaml, <build>/model/params.json]
    writes: [perf-params]
    gate: extract → consistent → known → accepted → agrees
    evidence: designs/<name>/build/ndf2model/gates.tsv
    reproduce: <python> scripts/ndf2model.py --design <name> --out <out> --write-only
    note: |
      Writes the performance model's parameters from the L2 clauses that state them
      (TODO #151, D-0017): `<build>/ndf2model/perf-model.toml`, in the sections and
      keys of the model's own parameter dump. Which clause states which parameter,
      and how to read it out, is the design's model surface map — the one the
      `model` stage checks the defaults with (TODO #150) — so the two read every
      clause through the same extraction. Deterministic, hence `generated`; the
      gates are not the generator's success but the configuration's:

        extract     every mapped row reads a number out of its clause
        consistent  no parameter is asked for two values by two rows
        known       every parameter written is one the model has
        accepted    the model loads the file (its own config command, exit 0)
        agrees      what the model then reports it runs with agrees with every row

      The first run (2026-11-02, the one model a design here brings): 9 parameters
      written, 28 `unowned` left at the model's defaults, `consistent` red — the
      model has one issue-queue depth where IQ-001 states 32 for INT and 64 for
      VEC and CUBE. Without those rows `accepted` is red in the model's words, "rob.entries
      must be a power of two", against ROB-001's 384; without that one too, the
      other 9 rows agree. Both are model changes, not generator ones. Once the
      model took a depth per issue-queue class and a ROB of any depth (TODO #153):
      12 parameters written, 29 `unowned`, every gate green, 13/13 rows agree.

      `reproduce:` stops before the model runs: the file it writes is a function of
      the clauses, the map and the dump, and the last two gates measure the model.
```

## Generator `ndf2perfsim` {#MAN-GEN-006}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-GEN-001 derived-from=harness.yaml -->

```text ndf:normative
  ndf2perfsim:
    script: none
    provenance: hand
    reads: [designs/<name>/ndf/10-architecture, designs/<name>/ndf/20-behavior]
    writes: [perf-model]
    gate: none
    evidence: none
    note: |
      Would write the performance model's CODE from the L2 mechanism clauses —
      the pipeline, the rename, the queues and the engines as the tree describes
      them — gated, like `ndf2harness`, on a model that imports nothing from the
      RTL, and on `ndf2model`'s parameters loading into it with every row agreeing.
      The numbers half is `ndf2model`; the user chose to generate those first
      (TODO #151, D-0017).
```
