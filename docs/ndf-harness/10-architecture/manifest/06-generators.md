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
    gate: source → ir → verilog → elab → golden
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
    script: scripts/ndf2programs.py
    provenance: agentic
    reads: [designs/<name>/ndf, designs/<name>/design.yaml]
    writes: [program-corpus]
    gate: bound → corpus → independent → attached → floor → undefined → reproduce → suite
    evidence: designs/<name>/build/ndf2programs/gates.tsv
    note: |
      The compute-class counterpart of `ndf2harness` (D-0052): a loop around a
      gate that writes the programs a conformance criterion names, each with its
      full initial state and the stream the tree's architecture model produces
      over it. An agent writes the corpus, because directed programs chosen
      against an ISA's semantics are not a table any script expands; the gate
      that ends the loop is deterministic, and it measures, rather than asks.
      The tree states the floor as an `ndf:normative` table opening with a
      `corpus` row — `group` rows naming instructions, `floor` rows naming an
      operand and the values every instruction of a group must be run with —
      and the gate reads each event's operands with the MODEL's decode, never
      the corpus's. `attached` runs the model itself over every entry; a
      corpus whose streams are not the model's is stimulus.

      The first run (2026-12-21): `rv32i` states its floor in VER-CORPUS-001,
      296 obligations. Its hand-written corpus met 284: x0 as the base or
      shifted register of the shift-immediates, the loads, the stores and
      `JALR` was never run, though VER-CONF-001 asks for x0 as the source of
      every instruction that can name it. Twelve programs appended close it;
      every gate is green over 606 entries. `cv32e40p`, `ibex`, `xiangshan`,
      `mempool` and `mempool-pulp` are `unstated` (no floor table; the first
      two run a vendored compliance suite, the third upstream's image);
      `cva6-ara`'s VER-CORPUS-001 binds nothing here (its D-0004).
```

## Generator `ndf2comparator` {#MAN-GEN-007}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-GEN-001 derived-from=harness.yaml -->

```text ndf:normative
  ndf2comparator:
    script: scripts/ndf2comparator.py
    provenance: generated
    reads: [designs/<name>/ndf, ndf-meta:model]
    writes: [stream-comparator]
    gate: current | unwritten | hand | unstated | unread
    evidence: designs/<name>/build/ndf2comparator/gates.tsv
    reproduce: <python> scripts/ndf2comparator.py --design <name> --out <out>
    note: |
      Writes a compute design's stream comparator from three things its tree
      states (D-0044): the observation table, one `ndf:normative` block opening
      with a `join` row and holding one row per obligation, with where the
      design's stream carries it or why it cannot; the stream clause that row
      names, whose `<shape>  (<field>, ...)` rows are the obligations; and the
      event types (`NamedTuple`s) of the model a clause names with `model=`.
      The three are held to each other, so a field no row covers is an error
      and not a narrower comparator. The output is a table over
      `scripts/stream_join.py`, which owns the join, the report and the exit
      status, and reports every unreachable field as not established.
      Deterministic, hence `generated`. It writes the `ordered` join; a tree
      asking for another is `unread`.

      The first run (2026-12-14): `rv32i` is `current`, and its `isa` stage
      joins all 594 corpus programs, 59 319 events, PARTIAL over the register
      field its ports do not carry. `cv32e40p`, `ibex`, `mempool`,
      `mempool-pulp` and `xiangshan` are `unstated`: none states an
      observation table. Of them only the two `mempool` designs bind a
      runner, and neither binds a model yet.
```

## Generator `ndf2constraints` {#MAN-GEN-004}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-GEN-001 derived-from=harness.yaml -->

```text ndf:normative
  ndf2constraints:
    script: scripts/ndf2constraints.py
    provenance: generated
    reads: [designs/<name>/ndf/40-constraints, designs/<name>/ndf/30-interfaces, designs/<name>/design.yaml,
            designs/<name>/ndf/ndf.yaml]
    writes: [constraints]
    gate: current | agrees | differs | unstated | unread
    evidence: designs/<name>/build/ndf2constraints/gates.tsv
    reproduce: <python> scripts/ndf2constraints.py --design <name> --out <out>
    note: |
      Writes a design's SDC from the rows of its constraint clauses (TODO #186,
      D-0043): the clock period, the I/O delays and the share of the period they
      are, the source latency of the clock they are measured from, and every
      port the interface makes an N-cycle path. The clock port comes from the
      interface, the top from `design.yaml`. Deterministic, hence `generated`.
      A tree at `level=tbd`, or with no `clock period` row, states no SDC, and
      the script says so rather than falling back to `clock-ns` or the hand file.

      `--gate` evaluates the generated SDC and the one the role binds in a Tcl
      interpreter whose SDC commands only record their words, and compares
      constraints, not text; a design rule (`set_max_fanout`) is listed and
      not counted as timing. One verdict per design: `current` (the bound SDC is
      the generator's output), `stale` and `error` (both fail), `agrees`,
      `differs`, `unstated` and `unread` (findings). The first run (2026-12-14):
      `fir` agrees and its SDC is now the generator's output: routed once with
      each SDC from one netlist, the two DEFs are byte-identical (+11.55 ps
      setup at 250 ps, 453 um^2); `jpegdec` agrees; `fir10ghz` differs by one line, the 70 ps
      pre-CTS latency on its own clock (its Q-014); `aes` and `rv32i` are
      unstated, each held by its Q-001; five PULP-suite and cva6-ara trees state
      their clock in a form the generator does not read. The role stays `hand`
      until those do (D-0043).

      Since 2026-12-21 it also reads the rest of what the hand SDCs state: a
      port on the `clock period` row, inputs but the clock port, a reference
      pin, a pre-CTS latency, other clocks and their asynchronous groups, false
      paths and a transition limit. A tree that quotes the PULP suite's SDC
      verbatim is written BY REFERENCE: the SDC states the period ORFS scrapes
      and sources the suite's file, and `--gate` checks each row of the clause
      against that file. A deltas-only tree reads the clauses it inherits where
      they are stated, through the source trees its `ndf.yaml` lists.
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
    script: scripts/ndf2perfsim.py
    provenance: agentic
    reads: [designs/<name>/ndf/10-architecture, designs/<name>/ndf/20-behavior, designs/<name>/model/tests/data/ndf_model_surface.yaml, designs/<name>/model/scripts/cycle_model.py]
    writes: [perf-model]
    gate: bound → independent → build → params → replay
    evidence: designs/<name>/build/ndf2perfsim/gates.tsv
    note: |
      Writes the performance model's CODE from the L2 mechanism clauses — the
      pipeline, the rename, the queues and the engines as the tree describes them
      (TODO #154). `ndf2harness`'s shape: a loop around a gate, each round one
      `agent -p` turn, and this script's verdict, not the agent's, ends it. The
      numbers half is `ndf2model` (TODO #151, D-0017), and the two meet at `params`:

        bound        `perf-model` and the corpus it replays (`program-corpus`) resolve
        independent  no source file at the model's address reaches the RTL root or
                     the RTL's outputs in the build tree, outside a comment or
                     docstring — measured by the wrapper, not by a test the agent wrote
        build        the model's own CLI builds it (`cycle-model build-shim`), into
                     the generator's tree rather than `esl`'s
        params       the built model's parameter dump, then `ndf2model` over it: every
                     parameter the surface map names is there, the generated TOML
                     loads, and every clause row agrees with what the model runs with
        replay       the model's corpus command over `program-corpus`, every trace

      The contract the model keeps with the flow is not the agent's to choose: the
      CLI the `esl` and `model` stages call, the parameter dump's sections and keys
      (the design's model surface map), and the trace format of the corpus. The
      round's file tools are denied the RTL root and, when it runs in a worktree, the
      main checkout's copy of the design.

      The proof run (2026-11-02, TODO #154), on the one model a design here brings,
      in its own clone: in a throwaway worktree with every C++ file of the model
      deleted (its build, headers, sources and design notes; the CLI, its Python
      orchestration, the tests and the surface map kept), one round — 95 tool
      calls, 15:44, $6.27 — took the gate from `build: fail` to 5/5 green. It wrote
      ~2 000 lines of C++ citing 68 clause IDs and four open questions (tile tags
      against the free list, VEC depths and the SFU, INT8 into CUBE, load/store and
      fabric latency, modelled as 0). Every trace in the corpus replays; the cycle
      counts are a different model's, a median 4.1× the hand-written one's (0.97 to
      8.2×). It extended the surface map from 13 rows to 21 without changing an
      existing one, so `params` held it to more clauses, not fewer. 8 denials, all
      benign (one was `git` reaching for the deleted files); no file tool reached
      the RTL. The model's own suite: 32 passed, 11 failed — six need the
      toolchains only the main checkout has, five pin the hand model's defaults
      against what the clauses state (ROB 64 vs ROB-001's 384, VEC IQ 8 vs IQ-001's
      64, issue latency 1 vs PIPE-ISS-001's 2). The design keeps its hand-written
      model: adopting the generated one moves every published cycle count, and is
      the user's call.
```
