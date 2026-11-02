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
    script: none
    provenance: hand
    reads: [designs/<name>/ndf/10-architecture, designs/<name>/ndf/20-behavior]
    writes: [perf-model]
    gate: none
    evidence: none
    note: |
      Would write the performance model from the L2 mechanism clauses — the widths,
      depths and latencies a microarchitecture states — gated, like `ndf2harness`,
      on a model that imports nothing from the RTL. The one model a design here
      brings is hand-written beside its tree, and the `model` stage holds its
      parameters against the clauses (TODO #150); the `unowned` parameters in that
      map are the numbers the NDF would have to state for this to write them.
```
