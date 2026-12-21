# `harness.yaml` — `stages:`

The `stages:` block, one clause per entry. Each clause below holds one chunk of `harness.yaml` verbatim:
the entry and the comments just above it. Concatenated in file and clause order,
the blocks under `10-architecture/manifest/` are the manifest, and
`scripts/ndf2manifest.py --check` holds them to it byte for byte ([[D-0006]]).

This file is written by `scripts/ndf2manifest.py --absorb`. Edit the entry here
and run `--write`, or edit `harness.yaml` and run `--absorb`; prose added outside
a block is not kept.

## The `stages:` section {#MAN-SECT-007}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=STG-MAP-001 derived-from=harness.yaml -->

```text ndf:normative

# Everything below `rtl` in the stage list is already a function of its input by
# construction — `pycc` lowers one `.mlir` to Verilog and C++, yosys maps it, ORFS
# places and routes it, and none of them has ever been hand-edited here. That is
# why the ROLES above stop at that line: the design and the harness that judges it
# are where the hand engineering is, and they are the half a new NDF has to bring
# with it. What those stages do, and what each one writes, is the two blocks below
# — where `downstream:` used to name five of them and nothing else.

# ---------------------------------------------------------------- the stages

# The flow's own shape, and the one copy of it. `scripts/flow.sh` fixes nothing
# any more: this block is the ORDER (the key order below is the run order), the
# command each stage runs, the policy its failure gets, and — for a stage nobody
# implemented — the MISSING body it reports instead of shelling out to a path no
# script here writes. `scripts/harness.py stage-env <name>` hands the whole thing
# to the shell in one eval, the way `scripts/design.py env` already does for a
# design's paths (TODO #91).
#
# Which stages a given design RUNS is still its own manifest's business: each
# stage's `default:` below answers for a design of each class, and the `flow:`
# table in `designs/<name>/design.yaml` lists where that design differs, with
# `run`, `n/a` or `unserved`; `design.py:stage_verdict()` reads the last two
# apart. This block says what a stage IS and what a class usually needs of it;
# that table says where this design is the exception.
#
# Fields, and every one of them was a hand-written line in `flow.sh` before:
#
#   title         what the stage does — the middle column of `harness.py stages`
#   map           the right-hand column of that table: who owns the stage, in the
#                 abbreviated form a reader scans, which is not always a command
#   tier          `verification` indents it in the table, because it CHECKS the
#                 stage above it rather than producing the next artifact
#   run           bash | python | direct — how `owner` is invoked
#   owner         the command, one per line; a later line runs only if the one
#                 before it succeeded
#   needs         tool on PATH -> why this stage needs it. A missing tool is a
#                 FAIL and never a skip
#   needs-impl    what kind of source the stage needs. Without one it reports
#                 MISSING rather than failing four scripts deep.
#                 `required` — a pyCircuit source. The stage acts on what this
#                 repository emits from a DSL, so no other provenance will do
#                 `rtl` — RTL of any provenance: a pyCircuit source, or
#                 SystemVerilog the design vendors and names itself. The
#                 physical stages map RTL to cells and do not care who wrote it
#   gap           what to CALL the stage when it reports one, where the command
#                 with every flag it needs would answer a question nobody asked.
#                 Defaults to the command itself
#   requires      a path that must exist, or the stage reports `missing` below
#   missing       the MISSING body — headline first, then one reason per line.
#                 A stage with `missing` and no `owner` is one this repository
#                 does not implement, which is what puts (-) beside it
#   owed          the harness roles such a stage would consume, cross-checked by
#                 `check` against those roles' own verdicts
#   needs-stage   a stage earlier in the order whose verdict IN THIS RUN must be
#                 ok, reused, n/a or unserved; any other verdict makes this one `not-run`
#   admits-partial  `by-block` — a PARTIAL `needs-stage` admits this stage too, when
#                 the design is hardened by block (it has `hw/pnr/blocks-status.sh`):
#                 its blocks are routed and its top is not yet assembled (D-0039)
#   on-fail       soft — record FAIL, do not stop the run
#   on-exit-2     `partial` — for this stage exit 2 means "ran, answered part of
#                 its question", and lands as PARTIAL rather than as FAIL
#   on-exit-42    `missing` — the stage's command speaks the MISSING protocol, so
#                 its exit 42 means "this design is owed the stage and nothing
#                 here writes it". Without it, a 42 from the command is FAIL: any
#                 tool can exit 42, and a stray one must not read as a gap. The
#                 flow's own MISSING answers (no command, no source, a `requires`
#                 path absent) do not depend on this
#   body          shell — the logic is real and lives in `flow.sh` as
#                 `stage_<name>()`. Four stages, and each says why
#   gate-title    a sub-step worth its own row in the table, folded into this
#   gate-map      stage's own run
#   reuse         never — the stage is outside the freshness model both ways
#   reuse-why     why, and required beside `reuse`
#   why           why the stage is shaped as it is
#   default       what a design that does not list the stage in its `flow:` table
#                 answers for it: `run`, one `{verdict, why}` for every class, or one
#                 answer per class (`dataflow:`, `compute:`). `run` unless the class
#                 makes the stage pointless (`n/a`) or nothing here serves any design
#                 (`unserved`), so a default never hides a gap a run would show.
#                 A design lists only where it differs, and an inherited reason is
#                 printed marked `[inherited]` (TODO #197, `scripts/manifest.py`)
stages:
```

## Stage `deps` {#MAN-STAGE-001}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  deps:
    title: submodules + the design's pyCircuit compiler present
    map: (this script)
    default: run
    body: shell
    why: |
      Probes the pin of pyCircuit (`pycircuit` and sv2v) for a design that names an
      `rtl.module`, the ORFS submodule and the interpreter,
      then runs `design.py check`. Four different failure modes with four
      different messages, one of them a `die` and one a warning that the physical
      tail cannot run — none of it a command with an exit code.
```

## Stage `spec` {#MAN-STAGE-002}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  spec:
    title: |
      NDF lint: zero errors + coverage
    map: scripts/ndf-check.sh --strict
    default: run
    tier: verification
    run: bash
    owner: scripts/ndf-check.sh --strict --design <name>
    on-fail: soft
    on-exit-2: partial
    why: |
      The NDF gate (TODO #33). The linter landed with #8 as `scripts/ndf.py`; what was
      missing was the decision of *which* rules may gate. `scripts/ndf-check.sh` gates a
      per-rule budget: regression fails, standing debt stays visible and countable, and
      a rule below budget is reported so the number gets tightened by whoever earned it.

      `--strict` here, and NOT in the pre-commit hook. The two gates answer different
      questions. A commit must not make the specification worse — that is the budget,
      and it is a gate a person can pass today. A *flow run* is asked whether this tree
      is sound end to end, and a specification with lint errors is not: it can be within
      budget and still wrong. So the flow refuses any error at all, which is the only
      reading of "is the NDF clean" that does not depend on a number somebody chose.

      Three outcomes, not two, because the lint has three severities. An ERROR is
      something the tree says that is wrong and the stage records FAIL; an OWED finding
      is a clause nobody has written yet, and the stage records PARTIAL — the
      specification is sound as far as it goes and says how far that is. `ndf-check.sh`
      exits 2 for the second case and `on-exit-2: partial` turns it into the amber row
      and the amber `ndf-lint.txt` box.

      The split is not bookkeeping. A tree with ONE wrong reference — an `affects=`
      naming an ID that was never an anchor — and twenty-nine clauses nobody had
      written yet used to report "30 error(s)", and a red row saying thirty told a
      reader the specification was broken. It was incomplete, which is a different
      thing to go and do something about. `on-fail: soft` for the same reason: even a
      real error marks itself in the summary, in the figure and in the exit code
      without stopping the run.
```

## Stage `params` {#MAN-STAGE-003}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  params:
    title: parameters.py vs the NDF clauses
    map: the design's surface map
    default: run
    tier: verification
    run: python
    owner: |
      scripts/ndf_surface.py --coverage --map <repo>/<surface> --ndf <repo>/<ndf> --tsv <build>/params/surface.tsv
      -m pytest <surface-test> -q -rN
    why: |
      The map first — it prints what the whole surface looks like in four lines, and its
      exit status is non-zero when the recorded verdicts have gone stale. Then the test,
      which is where a divergence actually fails a run, and only if the first succeeded.

      The design's own test, not a sibling's: fir's map measures fir's clauses against
      its own parameters, and running one design's assertions over another's code is the
      mistake the whole multi-design layout exists to prevent (TODO #66). Its path is
      derived from the test root the design's manifest already names, so there is one
      declaration and not two.

      `-rN`: every open gap is an xfail with a reason, and `pyproject`'s `-ra` would
      print all eighty-odd of them here. The coverage line is the summary;
      `pytest <the design's surface test> -rx` is the list.
```

## Stage `unit` {#MAN-STAGE-004}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  unit:
    title: Python unit + integration tests
    map: pytest <the design's tests>
    default: run
    tier: verification
    run: python
    requires: <repo>/<tests>
    missing: |
      pytest <tests>
      <name>'s manifest declares this test root and it does not exist
      scripts/ndf2rtl.py writes the golden-model tests beside the RTL it generates
    owner: scripts/pytest_or_gap.py <tests> -q -rN -m "not needs_sim and not needs_rtl"
    on-exit-2: partial
    why: |
      `scripts/pytest_or_gap.py` is pytest with two differences: a run in which every
      collected test skipped (or xfailed) exits 2, PARTIAL, instead of 0; and pytest's
      own exit 2 (interrupted) becomes 1, so an interrupted suite is FAIL, never
      PARTIAL. Every other exit code is pytest's. A suite whose
      tests skip because verilator, a C compiler or the cross toolchain is absent on
      this host has checked nothing, and must not read as a green row. The tools a
      design's suite reaches for differ per design, so they are not a `needs:` here.

      The design's own test root, and only that one: a sibling design's tests have
      nothing to say about this design's, and running both under one stage would report
      one number for two designs.

      `-m` selects the tests that need nothing this flow builds. Everything that drives
      an artifact or reads the emitted Verilog belongs to a `conform-*` stage, after the
      stage that writes what it reads — this one runs fourth, before `rtl`, so a suite
      that needed the emitted Verilog here would be asking for a file no stage has
      written yet. A design whose tests carry neither marker selects all of them, which
      is the answer for every design but `fir` today.

      It is also the right order on its own terms: what runs here for `fir` is
      VER-SELF-001, the criterion that establishes the oracle IS an oracle, and the
      three legs that use it come after.
```

## Stage `impl` {#MAN-STAGE-005}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  impl:
    title: a pyCircuit implementation of the NDF
    map: scripts/ndf2rtl.py
    default: run
    body: shell
    reuse: never
    reuse-why: |
      it counts hand-written source and runs no tool, so there is nothing of its
      own to reuse and nothing it will rewrite
    why: |
      Counts the source it found and names the top module, or reports the gap with
      the manifest as the evidence. It runs no tool at all, which is why it is not
      an `owner` line.

      `reuse: never` for that same reason, and it is the only stage in the flow
      that needs to say so. Its `src` artifact is an INPUT to the flow wearing a
      `by:` -- the pyCircuit source a person wrote -- so the freshness check
      cannot treat it as this stage's product in either direction: `current`
      would be a claim about the author rather than about a run, and `stale`
      would dirty every stage below it over a file `impl` is never going to
      write. What the clauses moving under that source actually means is a
      question for `impl-gate`, which is the stage that holds the two together,
      and it goes stale on its own.
```

## Stage `impl-gate` {#MAN-STAGE-006}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  impl-gate:
    title: the implementation against the NDF's own gate
    map: scripts/ndf2rtl.py --gate-only
    default: run
    tier: verification
    run: python
    needs-impl: required
    owner: scripts/ndf2rtl.py --design <name> --gate-only
    gap: scripts/ndf2rtl.py --design <name>
    on-fail: soft
    why: |
      `impl` counts the source it found and names the top module. Nothing asked
      whether that source still implements the clauses it was written from --
      which is the one question the generator itself answers, and then only on
      the day it ran. This stage is `scripts/ndf2rtl.py`'s own gate with no agent
      spawned: source, ir, verilog, elab, golden, each blocked rather than
      failed when the one before it failed. `generators: ndf2rtl` names the same
      five, and the `agentic` provenance says why the VERDICT is the part that
      reproduces.

      The NDF reaches it through the last gate rather than by being parsed here:
      `golden` runs the design's whole test root, and it is those tests --
      `test_ndf_surface.py`, `test_params.py` -- that hold a clause against the
      code. So a divergence between a clause and the implementation fails this
      stage without this stage owning an opinion about either.

      `on-fail: soft`, and that is the interesting choice. Its five gates re-run
      what `rtl` and `conform-rtl` do, so a hard stop here would replace a
      specific downstream verdict -- which module has two drivers, how many of
      six million comparisons disagreed -- with the general one. Letting the run
      continue means a failure is reported twice, once as "the implementation no
      longer satisfies the gate it was accepted by" and once by the stage that
      can say what broke.
```

## Stage `rtl` {#MAN-STAGE-007}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  rtl:
    title: Python -> IR -> Verilog
    map: hdl/scripts/gen-rtl.sh
    default: run
    gate-title: single-driver check + yosys elaboration
    gate-map: hdl/scripts/gen-rtl.sh --check
    needs-impl: required
    owner: hdl/scripts/gen-rtl.sh --design <name> --check
    why: |
      `impl` is before this stage, and this stage is before `conform-rtl`, because that
      order is the one question each answers. `--check` is the verification half of this
      one: the per-module single-driver gate, then `yosys hierarchy -check` on the
      result, which is why it has a row of its own in the stage map.
```

## Stage `diff-equiv` {#MAN-STAGE-038}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  diff-equiv:
    title: a transformed module's RTL == its RTL at a base commit, at declared cut-points
    map: scripts/diff_equiv.py
    default:
      verdict: n/a
      why: >-
        the design declares no transformation held to an earlier commit's RTL (no
        diff-equiv.yaml), so there is no pair for a differential gate to compare
    tier: verification
    needs-impl: required
    run: python
    owner: scripts/diff_equiv.py --design <name> --out <build>/diff-equiv
    requires: <repo>/designs/<name>/diff-equiv.yaml
    missing: |
      the design's diff-equiv.yaml, which declares the checks this stage runs
      a design answers `run` for this stage only once it declares, per check, the module, its source, the base commit and the cut-points
    on-fail: soft
    on-exit-2: partial
    why: |
      The differential gate (TODO #211, the proposal's bridgehead): a design that
      transformed part of its implementation and claims the function is unchanged
      names, in `designs/<name>/diff-equiv.yaml`, the module, the commit whose RTL is
      the reference, and the cut-points. Both sides are built by the pinned pyCircuit
      from source, read by yosys's slang front end as emitted (no sv2v), and compared
      by eqy, which proves each partition between cut-points by temporal induction;
      a partition with no register inside that `sat` cannot close within the declared
      `sat-timeout` goes to ABC's `iprove` (D-0055), which only ever adds a proof.

      It is `lec` across time rather than across a synthesis step: `lec` holds a
      netlist to the RTL it was mapped from, this holds the RTL to the RTL it was
      before a change. The cut-points are declared, never guessed: pyCircuit numbers
      its internal nets, so a name both sides share says nothing about what drives it,
      and only the ports and the registers pyCircuit names may be paired.

      `on-fail: soft` and `on-exit-2: partial` for `lec`'s reason. FAIL is a
      counterexample (the change is refused); PARTIAL is a partition neither engine
      closed within its bounds, which neither accepts nor refuses it. A
      re-encoding of state is the usual PARTIAL: its unreachable states break plain
      induction until an invariant is declared. `n/a` by default for every class: a
      design opts in with a `flow:` row once it has a check to declare.
```

## Stage `cdc` {#MAN-STAGE-028}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  cdc:
    title: clock- and reset-domain crossings checked in the RTL
    map: no CDC/RDC check here
    default:
      verdict: unserved
      why: >-
        the tree states no clock-domain clause, so a crossing check is owed until it
        does, and nothing here runs one
    tier: verification
    missing: |
      a clock- and reset-domain crossing check of the RTL (F12)
      nothing here finds the signals that cross from one clock or reset domain to another, or checks their synchronisers, handshakes and asynchronous FIFOs
      an open structural CDC check would elaborate the RTL with yosys or slang, take the clocks and resets from the SDC, and report every unsynchronised crossing
    why: |
      THE INDUSTRIAL FLOW'S F12, and one of the tasks it lists that had no row here
      (TODO #172). A design in one clock domain with one reset has no crossing to
      check and answers `n/a` with the clause that says so; a design with a second
      clock (a forwarded clock, a JTAG or RTC clock) is owed the check and answers
      `unserved` until a stage runs it. `docs/industrial-tasks.md` maps every task of
      the industrial front-end and back-end breakdown onto this flow's stages.
```

## Stage `upf` {#MAN-STAGE-029}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  upf:
    title: power intent (UPF) against the RTL
    map: no power-intent check here
    default:
      verdict: n/a
      why: >-
        one supply and no power intent: the tree declares no power domain, isolation,
        level shifting, retention or power switch, so there is no UPF to write or check
    tier: verification
    missing: |
      a power-intent file and its checks (F04, F09, F14, F21, B22)
      nothing here reads or writes UPF, so no power domain, isolation cell, level shifter, retention register or power switch is declared or checked
      it would take a UPF the NDF generates, a UPF lint, power-aware simulation, and a check that the netlist and layout implement what the UPF declares
    why: |
      THE INDUSTRIAL FLOW'S LOW-POWER THREAD in one row (TODO #172): the UPF draft
      (F04), low-power RTL (F09), UPF lint (F14), power-aware simulation (F21) and
      the UPF consistency signoff (B22). They are one row because they check one
      artifact, which no design here has. A design with one supply and no power
      intent answers `n/a`; one whose NDF declares a second power domain or power
      gating would be owed it.
```

## Stage `backends` {#MAN-STAGE-008}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  backends:
    title: one IR -> C++ and Verilog
    map: hdl/scripts/gen-backends.sh
    default: run
    gap: hdl/scripts/gen-backends.sh --design <name>
    needs-impl: required
    owner: hdl/scripts/gen-backends.sh --design <name> --out <gen>
    why: |
      One linked design, both emitters — the invariant every equivalence check below
      rests on. A run that compiled the source twice, once per backend, could not give it.
```

## Stage `check-pycc` {#MAN-STAGE-009}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  check-pycc:
    title: pyCircuit against a Python reference, on a fixed repro circuit
    map: hdl/verif/verify_rtl.py
    default: run
    tier: verification
    needs:
      verilator: it verilates the emitted netlist to run it
      g++: it compiles both generated backends
    run: python
    owner: hdl/verif/verify_rtl.py --tally <build>/check-pycc/stimulus.tsv
    why: |
      A check on the TOOLCHAIN, not on the design, and the name says so since it
      stopped being `verify-rtl`. `verify_rtl.py` lowers one fixed circuit —
      `repro_multiwrite`, the multiple-guarded-write pattern behind finding F13 —
      through pycc to C++ and to Verilog, and compares both against a Python
      reference on every cycle of an exhaustive stimulus. It does not read this
      design's sources at all; it asks whether the pycc this run is about to trust
      still lowers the one pattern it is known to have got wrong.

      Indented under `backends` because that is the stage whose output it vouches
      for: every equivalence check below compares two lowerings pycc produced, and
      a pycc that mis-lowers this pattern would make them agree on the wrong
      answer. `--tally` puts its comparison count in the summary beside the word
      PASS — sixteen cycles and six million are the same word and not the same
      claim, and this stage is the small one. Its `subject` names the repro, so
      the report never attributes these comparisons to the design.
```

## Stage `soc` {#MAN-STAGE-010}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative
  soc:
    title: the SoC's register blocks and memory map, generated
    map: designs/<name>/hw/tools/gen-soc.sh
    default:
      dataflow:
        verdict: n/a
        why: >-
          no SoC and no register map are generated for this design
      compute: run
    on-exit-42: missing
    run: bash
    owner: designs/<name>/hw/tools/gen-soc.sh
    gap: designs/<name>/hw/tools/gen-soc.sh
    requires: <repo>/designs/<name>/hw/spec
    missing: |
      designs/<name>/hw/tools/gen-soc.sh
      <name> has no designs/<name>/hw/spec, and its manifest says it runs this stage
      the spec is the hand-written source the register blocks and the memory map are generated FROM
    why: |
      The one place a design's memory map is written down is its
      `hw/spec/variants/<variant>.hjson`, and three artifacts are generated from
      it: the SystemVerilog package the SoC compiles against, the C header its
      firmware compiles against, and the documentation. They went into
      `<build>/` rather than beside the source because a file a script writes
      from a spec is not source — which is the same rule `designs/<name>/hw/`
      states from the other side.

      It runs before `fw` and before `rtlsim` because both consume it: the
      firmware includes the generated header, the model compiles the generated
      package. Until this stage existed, running either meant remembering to run
      a script by hand, and forgetting it produced a compiler error about a
      missing include rather than a flow that said which stage had not run.
```

## Stage `lint` {#MAN-STAGE-039}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  lint:
    title: static findings on the RTL, read by slang, held to a budget
    map: scripts/lint.py
    default: run
    gap: scripts/lint.py --design <name> --out <build>/lint
    tier: verification
    needs-impl: rtl
    run: python
    owner: scripts/lint.py --design <name> --out <build>/lint
    on-fail: soft
    on-exit-2: partial
    on-exit-42: missing
    why: |
      THE INDUSTRIAL FLOW'S F11 (lint: widths, latches, FSMs, combinational loops),
      and the proposal's Stage 0: static findings on RTL nobody has annotated.
      `scripts/lint.py` reads the RTL the way `synth` reads it — a design's own
      SystemVerilog with the files, defines, include directories and slang
      arguments ORFS resolves for its synthesis, a generated design from
      `<top>.f` — through yosys's slang front end, and counts per rule: slang's
      warnings with `-Wconversion` on (widths, signs), latches after `proc`,
      combinational loops, multiple and missing drivers from `check`. The FSMs
      `fsm_detect` recognises are listed beside them, as an inventory.

      It also reads back every `vlx_` attribute, the contract layer's carrier:
      legal SystemVerilog every other tool ignores, which yosys-slang keeps on
      the module, wire or instance it was written on. A word outside the
      vocabulary is a finding, and so is a `vlx_anchor` that names a signal the
      elaborated module does not have; the rest are listed, unchecked.

      Held to a budget, `designs/<name>/lint-budget.tsv`, for the reason the spec
      is: RTL that is not this repository's carries findings it will never fix, so
      the stage holds the count where it is and fails on a new one. `on-fail:
      soft`: a finding does not stop synthesis. Exit 2 is a design with no budget
      yet (counted, not held), exit 42 a source set that cannot be assembled, and
      an elaboration error is FAIL, because nothing was checked. After `soc`, not
      under `rtl`: a SoC's generated register blocks and memory-map package are
      part of the RTL it reads.
```

## Stage `fw` {#MAN-STAGE-011}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  fw:
    title: the design's test programs, compiled
    map: scripts/fw.sh
    default:
      dataflow:
        verdict: n/a
        why: >-
          this block executes no programs, so there are none to build
      compute: run
    run: bash
    owner: scripts/fw.sh --design <name>
    gap: scripts/fw.sh --design <name>
    requires: <repo>/designs/<name>/fw
    missing: |
      scripts/fw.sh --design <name>
      <name> has no designs/<name>/fw tree, and its manifest says it runs this stage
      one directory per program, each with its own Makefile — designs/cva6-ara/fw is the worked example
    why: |
      A `compute` design is judged by what the hardware does when it executes a
      program, and until there is a program there is nothing to execute. This
      stage builds them: one directory per program under `designs/<name>/fw/`,
      hand-crafted source, output under `<build>/fw/` like everything a stage
      writes.

      It is placed immediately before the program-driven group because that is
      what consumes it, and it is deliberately NOT one of them. Compiling a
      program establishes that it compiles. `rtlsim` and the `conform-*` legs are
      where "and the hardware does what it says" lands -- so this stage's honest
      claim is that the programs those stages run now exist, and no more than that.

      The cross compiler is a host prerequisite, like verilator and pycc, and
      the stage names it rather than letting each program's Makefile fail in its
      own way.
```

## Stage `rtlsim` {#MAN-STAGE-012}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  rtlsim:
    title: an RTL simulator of the design (Verilator)
    map: hdl/scripts/rtlsim.sh
    default: run
    on-exit-42: missing
    run: bash
    owner: hdl/scripts/rtlsim.sh --design <name> --build
    gap: hdl/scripts/rtlsim.sh --design <name> --build
    needs:
      verilator: the model is Verilator's, and it is a host prerequisite
    why: |
      THE RTL LEVEL OF THE MODEL LADDER (README § "Models and oracle levels"): a
      bare simulation of the RTL itself, compiled by Verilator. Named `cppsim` until
      2026-10-19, which read as though it were the C++ that pycc generates. It is
      not, and the two must not be mixed: pycc's C++ is a cycle-accurate model
      GENERATED from the same MLIR as the Verilog (`backends`), while this is the
      Verilog -- vendored, elaborated or emitted -- simulated as written. The script
      followed the stage on 2026-10-26 (TODO #131e): `hdl/scripts/cppsim.sh` is
      now `hdl/scripts/rtlsim.sh`.

      ANY DESIGN WITH VERILOG, NOT ONLY AN SOC (TODO #131c, 2026-10-27). Until then
      this stage knew one layout, `hw/soc`, and every other design built its own
      Verilator model inside its suite. A design without `hw/soc` is now handed to
      `hdl/scripts/rtlsim.py`, which builds the `model()` the design's simulator
      module declares — the module `design.yaml` binds as `sim-harness` or
      `program-runner` — with one rebuild rule, one host check, one port list and
      `--trace` on every model, so `coverage` has a common dump to read. The same
      builder is what that module's conform legs call, so the stage and the suite
      build one model. A design that brings neither exits 42, MISSING; `bender` is
      checked by the SoC path that needs it rather than demanded of every design.

      **This stage used to be MISSING, and what it says about a design changed when
      it stopped being.** It builds the thing the other program-driven stages need:
      a cycle-accurate model of the SoC, from three file lists in the one order that
      elaborates — the OpenTitan subset and generated register blocks first, so
      OpenTitan's `prim_assert.sv` wins the include guard it shares with pulp's; the
      Bender flist next, which declares `ara_pkg`; the design's own RTL last, because
      it wildcard-imports that package.

      It binds `program-runner` for a design that has an SoC here, and for no other:
      the role is about being able to RUN a program, and a design whose RTL this
      repository only projects still cannot.

      LEASE-CLASS, and the manifest should say so where somebody reads it before
      starting one: 3.5 GiB peak RSS and 15 minutes at -j 16, measured from
      `sacct` rather than recalled. The SoC workspace's ~9 GiB for their own configuration
      was the only figure available until this flow ran somewhere that records
      MaxRSS. The script caps parallelism at half the host's cores.
```

## Stage `conform-rtl` {#MAN-STAGE-013}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  conform-rtl:
    title: the design's oracle vs the emitted Verilog
    map: hdl/scripts/conform.sh
    default: run
    on-exit-42: missing
    gap: hdl/scripts/conform.sh --design <name> --against rtl
    tier: verification
    needs-impl: rtl        # vendored or emitted, the leg reads the design's own RTL
    needs:
      verilator: the artifact is simulated against the design's own oracle
    run: bash
    owner: hdl/scripts/conform.sh --design <name> --against rtl --variant <variant>
    why: |
      One suite, three artifacts, one script. The stage passes the leg and nothing else:
      which netlist, which cell models and which verilator flags each leg needs are
      `hdl/scripts/conform.sh`'s to know, and writing them down a second time here is how
      a gate run drifts from the RTL run it is supposed to be identical to.

      ONE STAGE PER ARTIFACT, AND THE ORACLE LEVELS INSIDE IT (README § "Models and
      oracle levels"). Which reference a design's suite compares against is the
      design's: `fir`'s is `func` and `ca` (the golden model and the per-cycle
      reference), `rv32i`'s is `func`, and `cva6-ara`'s is `self` -- its own
      self-checking programs. That last one used to be a separate stage, `fwsim`,
      which ran the same programs on the same RTL model this leg runs them on; it
      was folded in on 2026-10-19 because two stages giving one verdict about one
      run is two addresses for one fact. What a `self` pass is NOT is unchanged: the
      programs check themselves, so a defect the vector and scalar paths share
      passes, and the leg writes no `compared`/`matched` tally.

      It runs after `rtlsim`, not after `rtl`, because a design whose oracle is its
      firmware (cva6-ara) answers this leg by building and running the RTL model of
      its vendored RTL, and that needs `soc`'s generated package and `fw`'s programs.
      Placed after `rtl` it passed only on a build tree an earlier run had left behind,
      and failed on a fresh one (TODO #113, 2026-09-28). A design whose leg reads the
      emitted Verilog loses nothing by the move: `rtl` still runs first.

      Exit codes come back unchanged, which is why the three read as one line: 0 pass,
      1 the artifact disagrees with the oracle (or is not there), 2 the harness could not
      run, 42 this design has no oracle to point at an artifact. Never a skip — `fir`'s
      VER-DUT-001 makes an unavailable simulator a failure, because a conformance stage
      that skips reports green over a hole.
```

## Stage `check-backends` {#MAN-STAGE-014}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  check-backends:
    title: pyCircuit's C++ vs the emitted Verilog, per cycle, on a program
    map: designs/<name>/sim/verif/verify_system.sh
    default:
      dataflow:
        verdict: n/a
        why: >-
          system verification replays program traces against an interface this block
          does not have
      compute: run
    on-exit-42: missing
    tier: verification
    needs:
      verilator: the Verilog side of the comparison is verilated
      g++: the C++ side is one large translation unit
    run: bash
    needs-impl: required
    owner: designs/<name>/sim/verif/verify_system.sh --design <name>
    requires: <repo>/designs/<name>/sim/verif/verify_system.sh
    gap: designs/<name>/sim/verif/verify_system.sh --design <name>
    missing: |
      designs/<name>/sim/verif/verify_system.sh
      <name> carries no program-driven harness, and its manifest says it runs this stage
      the harness is the design's: one driver bound to its ports, and the script that replays a program against both backends of its own MLIR

    why: |
      Named `verify-sys` until 2026-10-19; renamed because it does not verify the
      SYSTEM against anything independent. Both sides descend from one `.mlir`: the
      generated cycle-accurate C++ model and the Verilog simulated as RTL. The name
      now says what it is, a check that the two lowerings agree, and it is the one
      comparison in the flow whose reference is allowed to be GENERATED -- every
      `conform-*` oracle must be written independently of the design.

      Replays one program from the design's corpus through BOTH pycc backends of
      the same `.mlir` and diffs every top-level output every cycle. What it
      establishes is BACKEND EQUIVALENCE, not correctness — two lowerings of one
      `.mlir` are identically whatever the design is, so a design wrong in both
      passes cleanly. The stage is here anyway because that is a real question
      and nothing else in the flow asks it of a whole design.

      Its second verdict is the one that is about the design: LIVENESS. Two
      backends agree perfectly on a machine that has stopped dead, so the driver
      reports the cycle progress stopped at and this stage fails on it BEFORE it
      looks at the dumps. A deadlock has crossed every gate of a program-driven
      leg that way.

      The script is the repository's and the driver it builds is the design's —
      `program-runner`, named in the design's own manifest. Nothing in
      `designs/<name>/sim/verif/` knows a port name: the compared list is extracted from the
      emitted module header per run, so an output added to a design cannot leave
      the comparison quietly.
```

## Stage `sweep` {#MAN-STAGE-015}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  sweep:
    title: the same across a program corpus
    map: designs/<name>/sim/verif/sweep_traces.sh
    default:
      dataflow:
        verdict: n/a
        why: >-
          there is no program corpus to sweep
      compute: run
    on-exit-42: missing
    tier: verification
    run: bash
    needs-impl: required
    owner: designs/<name>/sim/verif/sweep_traces.sh --design <name> --max-cycles 60000
    requires: <repo>/designs/<name>/sim/verif/sweep_traces.sh
    gap: designs/<name>/sim/verif/sweep_traces.sh --design <name>
    missing: |
      designs/<name>/sim/verif/sweep_traces.sh
      <name> carries no program-driven harness, and its manifest says it runs this stage
      the harness is the design's: one driver bound to its ports, and the script that sweeps that comparison across a program corpus

    on-exit-2: partial
    why: |
      `check-backends` for every program in the design's corpus rather than one, with
      a per-trace row and a summary. Coverage is bounded by a cycle cap, and a
      capped row is reported as capped rather than as a pass — which is why exit
      2 lands as PARTIAL here: a sweep that drained some traces and capped others
      answered part of its question and says which part.

      THE CAP IS THE FLOW'S POLICY AND IS WRITTEN HERE, not left to the script's
      own default. A full drain is a measured several hours; 60000 cycles is the
      number a run of this stage is actually worth, and putting it in the command
      means a reader of this table can see what the green row cost. `SWEEP_TRACES`
      trims the corpus for a faster answer; the script's own higher default is
      for a deliberate long sweep by hand.

      It reuses the two binaries `check-backends` built rather than rebuilding them,
      so the two stages measure the same pair.
```

## Stage `coverage` {#MAN-STAGE-016}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  coverage:
    title: how much of the interface that exercised
    map: hdl/scripts/port_coverage.py
    default: run
    on-exit-42: missing
    tier: verification
    run: python
    needs-impl: rtl        # vendored or emitted, the dump is of the design's own RTL
    owner: hdl/scripts/port_coverage.py --design <name>
    gap: hdl/scripts/port_coverage.py --design <name>
    on-fail: soft
    why: |
      Named `activity` until 2026-10-19 -- a word `power` also uses, for switching
      activity, which is a different measurement. This one is interface coverage.

      OVER ANY RTL RUN, NOT ONLY THE BACKEND PAIR (TODO #131d, 2026-10-27). It was
      `designs/<name>/sim/verif/port_activity.sh`, one design's script reading its
      own driver's dump. Every model `rtlsim` builds now carries `--trace`, and
      `hdl/scripts/port_coverage.py` replays the design's own stimulus
      (`coverage_dumps()` in its simulator module) with the dump on: a VCD of the
      ports of the module header verilator elaborates, never a list kept here. A
      design that brings its own measurement is handed to it unchanged.

      A pass over an interface that never toggled is a pass over nothing, and the
      two stages above cannot tell the difference — a port stuck at its reset
      value agrees with itself in both backends forever. This replays one program
      and reports which of the compared outputs ever moved.

      `on-fail: soft` deliberately: low coverage is a fact about the corpus and
      the design, not a broken gate, and a run that stops at it would hide the
      stages after it. The number is the finding.
```

## Stage `isa` {#MAN-STAGE-017}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  isa:
    title: retire stream vs an architecture model
    map: designs/<name>/sim/verif/verify_isa.sh
    default:
      dataflow:
        verdict: n/a
        why: >-
          this block has no programmer-visible architecture, so there is nothing to
          conform to
      compute: run
    on-exit-42: missing
    tier: verification
    run: bash
    needs-impl: required
    owner: designs/<name>/sim/verif/verify_isa.sh --design <name> --max-cycles 60000
    requires: <repo>/designs/<name>/sim/verif/verify_isa.sh
    gap: designs/<name>/sim/verif/verify_isa.sh --design <name>
    on-fail: soft
    on-exit-2: partial
    missing: |
      compare the design's event stream against its architecture model
      the comparator that joins its stream to that model is the design's, and there is none here
      so is the model: a design that needs one documents how its tree gets checked out
    why: |
      THE `func` LEVEL, against the GENERATED model. The subject is `sys_cpp`, the
      C++ that pycc lowers from the design's MLIR, not the Verilog: it reaches the
      RTL only through `check-backends`, which ties that model to the Verilog
      cycle for cycle. That is why it is its own stage and not a level inside
      `conform-rtl`, whose subject is the RTL itself. A design with no driver
      over its backends judges what its `program-runner` drives instead, and its
      script says so: `rv32i`'s runner is the Verilator harness over the
      emitted Verilog, and its stream is read off the core's ports.

      The only check in the flow whose authority is outside the emitted pair.
      Everything else here compares the design against another description of
      itself; this joins its retire stream to a pinned architecture model — the
      `PTO-INSTRUCTION` contract headers under the `isa/` submodule — and checks
      catalog acceptance, completion conservation and engine binding.

      `on-exit-2: partial` is load-bearing, and the honest verdict for most of
      what this can reach today. A retire event of (cycle, unit, physical tag)
      with no architectural values leaves completion accounting checkable and
      state updates, memory events, legality and faults NOT; the comparator says
      so in its own report rather than returning green over obligations its
      interface cannot see. A design whose corpus is captured traces is in that
      position by construction — the trace is stimulus with no expected
      response — so PARTIAL is the true answer and not a degraded one.

      IT SWEEPS THE CORPUS, and the cap is in the command for the same reason
      `sweep`'s is. This stage used to replay whichever trace sorted first and
      judge that one, so a design whose corpus is dozens of programs recorded a
      verdict about one of them and wore the same `run` as the stage beside it
      that drives them all. A stage that answers one trace of a corpus is not a
      paler green than one that answers all of them, it is a different
      question. The cap is `sweep`'s, and matching it buys more than the clock:
      the two stages then drive the SAME stimulus, so a disagreement between
      what they report is about what each judges and not about how far each was
      let run.

      A SHORTFALL IS ONLY A FINDING ON A RUN THAT DRAINED, which is why the cap
      being visible matters. Fewer completions than the program has records
      means either the design dropped them or the budget ended the run first,
      and the second is a fact about this row's own `--max-cycles`. The
      comparator is told whether the program was fully delivered and whether
      the machine had gone quiet, and reports an undrained shortfall as
      undetermined — counted, named, and landing here as PARTIAL — rather than
      as a nonconformity. Raising the cap turns undetermined rows into answers,
      at a cost the table can then see.
```

## Stage `synth` {#MAN-STAGE-018}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  synth:
    title: Verilog -> ASAP7 gate netlist + area
    map: hdl/scripts/synth.sh
    default: run
    gap: hdl/scripts/synth.sh --design <name>
    needs-impl: rtl
    needs:
      yosys: this stage maps the design to ASAP7 cells; install it with 'mamba install yosys'
    run: bash
    owner: hdl/scripts/synth.sh --design <name>
    why: |
      Map to ASAP7 cells and report area (TODO #24, closing report F25). The gate is the
      FIRST check pass, before any optimisation — `synth.sh`'s header says why the second
      one is worthless for this purpose.

      The slack it reports comes with what the slack is MADE OF (TODO #94). Nothing here
      buffers, so a broadcast net is one cell driving its whole cone and the whole cone's
      delay lands on a single hop — one design's `WNS -509.39 ns, fmax 2.0 MHz` was
      489.40 ns of one INVx1 with 8265 loads, and P&R came back 250x better. `area.txt`
      names the critical path's dominant hop with its load count, the netlist's worst
      fanout, and the pin furthest past the drive its own liberty cell declares; when one
      hop is at least half the arrival AND drives past the yardstick, `timing_limited_by`
      says `fanout` and the stage says so on the console. The area figures are untouched
      by any of this and remain what they were.

      `needs-impl: rtl` and not `required`, corrected when the first design arrived
      whose RTL this repository does not generate (TODO #97). What this stage needs is
      RTL to map, and it does not care who wrote it — `synth.sh` already branches on
      exactly that, taking the yosys path for a pyCircuit `<top>.v` and delegating to
      ORFS's slang front-end for a design whose `pnr/config.mk` names its own
      SystemVerilog. The strict gate asked the narrower question and answered MISSING
      over a design carrying hundreds of source files, which is the one verdict that was
      never true of it. `lec`, `conform-synth` and `conform-pnr` keep `required`, because
      each of them compares the mapped netlist against something only pyCircuit emits.
```

## Stage `lec` {#MAN-STAGE-019}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  lec:
    title: netlist == RTL, module by module
    map: hdl/scripts/lec.sh
    default: run
    gap: hdl/scripts/lec.sh --design <name>
    tier: verification
    needs-impl: required
    needs:
      yosys: this stage proves RTL-vs-netlist equivalence under yosys
    run: bash
    owner: hdl/scripts/lec.sh --design <name>
    on-fail: soft
    on-exit-2: partial
    why: |
      Prove the mapped netlist still implements the RTL, module by module (TODO #25),
      each module's children taken from the RTL so no parent re-derives them (#65).
      `on-fail: soft` for `spec`'s reason: an unconverged proof is an unanswered
      question, not a finding, so halting here would discard everything downstream to
      report a SAT budget. Exit 2 is that case and lands as PARTIAL, and so is a top
      not proven across its whole subtree (not checked, skipped, left out of a module
      list, or a child never run); exit 1 means a module was disproven and lands as
      FAIL. `lec.tsv` names each module's verdict,
      which rows stand alone and which are conditional on a child's; nothing is
      averaged.
```

## Stage `conform-synth` {#MAN-STAGE-020}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  conform-synth:
    title: the same oracle vs the MAPPED netlist
    map: hdl/scripts/conform.sh
    default: run
    on-exit-42: missing
    gap: hdl/scripts/conform.sh --design <name> --against synth
    tier: verification
    needs-impl: rtl        # the leg reads a NETLIST, whoever wrote the RTL
    needs:
      verilator: the artifact is simulated against the design's own oracle
    run: bash
    owner: hdl/scripts/conform.sh --design <name> --against synth --variant <variant>
```

## Stage `dft` {#MAN-STAGE-030}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  dft:
    title: scan insertion and test patterns (ATPG)
    map: no DFT here
    default:
      verdict: unserved
      why: >-
        no stage here checks DFT rules, inserts scan or memory BIST, or generates test
        patterns, and a manufactured part is owed all of it (docs/industrial-tasks.md)
    missing: |
      scan insertion and automatic test-pattern generation (F05, F13, F25, F28)
      nothing here checks DFT rules, stitches scan chains, inserts compression, memory BIST or boundary scan, or generates and grades stuck-at and transition patterns
      a manufacturing test needs all of it, and the pnr stage would then place and route the scan-inserted netlist, not the functional one
    why: |
      THE INDUSTRIAL FLOW'S DFT THREAD (TODO #172), and a stage that carries the
      design forward: scan insertion rewrites the netlist the physical stages
      take, which is why it sits between `synth` and `pnr`. ATPG and its coverage
      figure are folded into it because both read the scan-inserted netlist.
      Every design that is placed and routed here is owed it and none gets it.
```

## Stage `pnr` {#MAN-STAGE-021}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  pnr:
    title: RTL -> ORFS synth, placed, routed, GDS
    map: hdl/scripts/pnr.sh + ORFS
    default: run
    body: shell
    needs-impl: rtl
    on-exit-2: partial
    why: |
      Two bodies in one stage. `--relax-clock` is a search — up to four ORFS runs,
      each one's period computed from the last one's slack, the winner written to
      a TSV because every stage runs in a subshell — and the diagnosis path probes
      five things on disk and prints what is present beside what is not. Neither
      is a command.

      Its `needs-impl: rtl` is declared here although `run_stage` never reads it for a
      `body: shell` stage — `stage_pnr` asks for it by name, so the gate this stage
      applies is in the table with every other stage's rather than only in the function
      (TODO #97). `rtl` for `synth`'s reason, and `pnr.sh` already draws the same line
      itself: a design with no pyCircuit source and no `VERILOG_FILES` in its
      `pnr/config.mk` is the one it refuses.

      A design hardened by block answers through its own reporter instead: when
      `designs/<name>/hw/pnr/blocks-status.sh` exists, `stage_pnr` runs it and not
      `pnr.sh`. xiangshan's XSTop does not place and route flat on any host here
      (D-0011); its blocks are hardened on the cluster and its top is assembled over
      their abstracts, outside this flow. The reporter runs no tool: it lists each
      block's LEF, LIB and GDS with the file it read, exits 0 when every block and the
      assembled top have a GDS and 2 (PARTIAL) otherwise, so the board says what those
      runs produced instead of keeping a pre-elaboration `n/a` (TODO #120q).
```

## Stage `drift` {#MAN-STAGE-037}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  drift:
    title: synthesis's area and fmax vs the routed result, as an error with a limit
    map: scripts/drift.py
    default: run
    tier: verification
    run: python
    owner: scripts/drift.py --build <build> --variant <variant> --top <top>
    gap: scripts/drift.py --build <build> --variant <variant> --top <top>
    on-exit-2: partial
    on-exit-42: missing
    on-fail: soft
    why: |
      AN EARLY ESTIMATE HELD TO THE FIGURE THAT REPLACED IT (D-0041; the harness tree's
      HAR-DRIFT-*). `synth` states an area and an fmax before anything is placed, and
      `pnr` measures both again; nothing joined the two, so a synthesis that was off by
      a factor of seven read as exactly as good as one that was off by ten percent.
      `scripts/drift.py` takes routed over synthesised per figure and holds each ratio
      to its clause's band: area within [0.5, 1.5], fmax within [0.5, 10]. The fmax band
      is wide because `synth.sh` inserts no buffers, so its fmax sits below the routed
      one by however much fanout the design has. A design whose `synth` is ORFS's own
      front end is read from `synth_stat.txt` and has no pre-layout fmax, so that pair
      is `n/a`; power is `n/a` everywhere until a stage before `pnr` writes one.

      A STAGE OF ITS OWN UNDER `pnr`, AND REPORT-ONLY (the choice D-0041 records). A pair
      outside its band exits 2 — PARTIAL, never FAIL — and so does a pair with one end
      missing, because no evidence is never a pass; exit 42 is no routed record at all.
      Promoting a band to FAIL is a later decision, once the noise floor (HAR-NOISE-*)
      is measured on more designs than one. Not gated on `pnr` returning `ok`: a layout
      that routed and did not close still has an area and an fmax to hold synthesis to.
```

## Stage `conform-pnr` {#MAN-STAGE-022}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  conform-pnr:
    title: the same oracle vs the ROUTED netlist
    map: hdl/scripts/conform.sh
    default: run
    on-exit-42: missing
    gap: hdl/scripts/conform.sh --design <name> --against pnr
    tier: verification
    needs-impl: rtl        # the leg reads a NETLIST, whoever wrote the RTL
    needs:
      verilator: the artifact is simulated against the design's own oracle
    run: bash
    owner: hdl/scripts/conform.sh --design <name> --against pnr --variant <variant>
```

## Stage `signoff` {#MAN-STAGE-023}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  signoff:
    title: DRC + LVS + gate-level sim of the GDS
    map: hdl/scripts/signoff.sh
    default: run
    tier: verification
    body: shell
    needs-impl: rtl
    needs-stage: pnr
    on-exit-2: partial
    why: |
      `needs-impl: rtl` for `pnr`'s reason, and read by `stage_signoff` by name the
      same way: every leg checks a layout, and a design that vendors its RTL has one
      as much as a design this repository emits. It was `required` in effect until
      `cva6-ara` asked for this stage (#121), and reported MISSING over a routed,
      closed GDS for want of a pyCircuit source no leg reads.

      `needs-stage: pnr` because every one of its three legs is a check ON a layout
      that P&R stands behind, and a P&R that did not close is not one. The GDS being
      on disk is not the same claim: `pnr` records PARTIAL for a design it ROUTED and
      did not close, and that design has a 450 MB GDS whose timing nothing vouches
      for. Signing that off spends hours to answer a question nobody can act on until
      the design closes -- on 2026-09-17 it spent 3h31m of KLayout DRC on one design's
      non-closing layout before the host killed the run, and the run lost its report.
      So the gate is `pnr` returned ok, not `6_final.gds` exists.

      It is the RUN's verdict and not a file, which is why it is a `needs-stage` and
      not a `requires`. A run that does not include `pnr` at all -- `--from signoff`,
      or `flow.sh --design d signoff` -- has no verdict to gate on and is an explicit
      request for this stage, so it proceeds to the artifact test below. That is the
      same rule `--exclude` follows: an invocation's own claim is the invocation's to
      make.

      Its predicate is an artifact and not a tool — the variant-qualified GDS this
      run is about — and the reasons it prints when there is no layout name the
      path it looked for. A `requires` line could express the test but not the
      four-line answer.

      ON ASAP7 THE THREE LEGS NEVER ALL PASS (TODO #75). One of them cannot be
      made by anything: the platform as vendored in ORFS ships no LVS deck and no
      cell CDL, and this repository accepts that gap rather than writing one —
      `hdl/README.md` argues it once and says what it costs. Until 2026-12-14
      that made PARTIAL this stage's ceiling. Since then the user's bar
      (`hdl/README.md`, "The signoff bar") is what signs a design off here:
      zero KLayout DRC violations in its own cells, the vendored ones listed,
      LVS stated n/a, the routed netlist passing, and `pnr` closing outside its
      noise floor. A layout that meets it exits 0 and reads `SIGNED OFF (own
      cells; bar 2026-12-14)`; one that does not exits 2, `on-exit-2: partial`,
      with what it lacks named in `signoff.txt`'s `verdict_said` row.
```

## Stage `power` {#MAN-STAGE-024}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  power:
    title: post-layout power from simulated activity
    map: hdl/scripts/power.sh
    default: run
    on-exit-42: missing
    tier: verification
    needs-stage: pnr
    run: bash
    owner: hdl/scripts/power.sh --design <name> --variant <variant>
    gap: hdl/scripts/power.sh --design <name>
    why: |
      NO `needs:` LINE, for signoff's reason: OpenROAD reaches this repository
      through `OPENROAD_EXE` in hdl/scripts/local.env and is not expected on PATH,
      so a PATH probe would fail every run on a host that is correctly configured.
      `power.sh` resolves the binary the way `pnr.sh` and `signoff.sh` do and says
      so itself when it cannot.

      A power number already exists without this stage and it is a guess. OpenROAD
      reports power at the end of P&R from its DEFAULT switching assumption — a flat
      toggle rate over every net, which is an assumption about the design that nobody
      made and nobody checked. On `fir` that default reads 5.29 mW where the annotated
      answer is 2.42 mW, so it is not a conservative bound either: it is a different
      number, and which way it errs depends on the design.

      So this stage drives the ROUTED netlist through the design's own stimulus,
      records a VCD and annotates it with `read_vcd` before `report_power`. The
      stimulus is not invented for power — it is the same vocabulary, the same PRNG
      and the same per-stream trace the design's oracle checks that netlist against,
      so the power figure and the `conform-pnr` verdict describe one run of one
      design rather than two workloads.

      `needs-stage: pnr` for signoff's reason exactly: this measures a layout, and a
      P&R that did not close is not one. Measuring the power of a netlist whose
      timing nothing vouches for answers a question nobody can act on.

      THE TIME BASE IS THE TRAP, and it is why this stage gates rather than warns. A
      VCD carries no notion of the SDC's clock, so the tool infers the period from
      the trace's own edges; a driver dumping one tick per half cycle writes a 2-tick
      period and every toggle RATE is computed against it. Measured on `fir`: at
      10 ps/tick against a 500 ps clock OpenSTA warned `vcd period 20.000 differs
      from SDC clock period 500.000` and reported 60.6 mW, sixteen times the right
      answer — as a WARNING, with a perfectly presentable number beside it.
      `power.sh` reads the period out of the design's own SDC, hands it to the
      driver, and treats that warning as a failure. It also fails on an annotation
      count of zero, which is what a mismatched VCD scope looks like: `read_vcd`
      exits 0 having annotated nothing, and the report silently becomes the default.

      HOW MUCH OF THE NETLIST THE TRACE REACHED is the other thing that used to be
      invisible, and it is recorded rather than gated. `read_vcd` seeds the pins
      whose scoped names it matches and OpenSTA propagates activity to the rest, so
      a figure seeded at 12 % of the pins and one seeded at 100 % print identically
      — on `fir`, 3.81 mW against 2.42 mW, with nothing between them a reader could
      see. The cause was one verilator flag: yosys names every cell `_1234_` and
      verilator traces no underscore-prefixed name unless asked, so
      `--trace-underscore` took the annotation from 1 162 of 9 556 pins to all of
      them (TODO #108, D-0011 in the `fir` tree). `power.sh` now reads
      `report_activity_annotation` and writes `activity_pins`,
      `activity_pins_total` and `activity_coverage_pct` into power.txt; the report
      prints the fraction beside the watts and marks a figure seeded below 95 %.
      A warning and not a gate, because a partly seeded figure is a qualified
      measurement where a wrong time base is a different design's measurement.

      The driver is per design, like signoff's `glsim` leg and for the same reason —
      activity needs stimulus and stimulus is the design's own. A design this
      repository has no driver for reports MISSING rather than a number from a
      default, which is the guess this stage exists to replace.

      `--variant <variant>` for `conform-pnr`'s reason, added with TODO #106. A
      `--clock-ns` run routes into a variant directory and this stage read `base`,
      so an exploration's power described whatever layout happened to be sitting
      at the target's path — a stale one, or none. It is `base` on an ordinary run,
      which is what it always measured. What the flag also buys is the clock:
      `power.sh` now takes the period from the variant's own derived SDC rather
      than from the committed one, so the trace, the constraints and the layout
      are three descriptions of one design instead of two and a half.
```

## Stage `sta-si` {#MAN-STAGE-031}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  sta-si:
    title: signoff STA on extracted parasitics, with signal integrity
    map: no signoff STA here
    default:
      verdict: unserved
      why: >-
        pnr times the final layout on its extracted SPEF across ASAP7's corners, in one
        functional mode; nothing here analyses crosstalk or times a test mode
    tier: verification
    missing: |
      signoff timing with signal integrity, in every mode (B13, B15)
      pnr already times the final layout on the SPEF ORFS extracts (OpenRCX) across ASAP7's corners, in the one functional mode the SDC constrains
      nothing here computes crosstalk delta delay, noise or glitches, and no test or scan mode is constrained or timed
    why: |
      THE INDUSTRIAL FLOW'S STA SIGNOFF (TODO #172). `pnr` already answers most of
      the extraction and corner half (B12, B13): ORFS extracts `6_final.spef` with
      OpenRCX and its final report times the layout on it, and `pnr.sh` resolves
      the corners ORFS times and reports which corner bounds setup and which bounds
      hold. What is missing is signal integrity, which OpenSTA does not compute,
      and every mode beyond the functional one. That is why this is a row of its
      own and not a claim on `pnr`'s.
```

## Stage `ir-em` {#MAN-STAGE-032}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  ir-em:
    title: IR drop of the power grid, held to the NDF's limit
    map: hdl/scripts/orfs_checks.py ir-em
    default: run
    tier: verification
    needs-stage: pnr
    admits-partial: by-block
    needs-impl: rtl        # it reads a layout, whoever wrote the RTL
    run: python
    owner: hdl/scripts/orfs_checks.py ir-em --design <name> --variant <variant>
    gap: hdl/scripts/orfs_checks.py ir-em --design <name>
    on-exit-2: partial
    on-exit-42: missing
    on-fail: soft
    why: |
      THE INDUSTRIAL FLOW'S POWER-INTEGRITY SIGNOFF (B14; TODO #172 made it a row,
      TODO #178 gave it an owner). ORFS's final report already runs OpenROAD's
      power-grid analysis (PSM) on every pnr: a static, vectorless IR drop per
      supply net at one corner, printed in `6_report.log` (fir's base layout: 8.93 mV
      worst case on VDD, 1.28 % of 0.70 V). This stage reads it. It runs no tool.

      THE LIMIT IS THE DESIGN'S, AND IT IS STATED ONCE. The design's NDF states it
      as a constraint clause with two `ndf:normative` rows, `static IR drop` and
      `dynamic IR drop`, each a percentage of the supply (5 % and 10 % as the user
      set them on 2026-12-09, harness D-0038). `design.yaml`'s `ir-limit:` names
      that clause and carries no number. A tree that holds deltas only names
      the clause it inherits unchanged as `<project>:<ID>`, and its `ndf.yaml`
      must list that tree as a source (mempool-pulp: `mempool:CON-IR-001`).
      `orfs_checks.py` reads the percentage out of the clause when it runs, and
      `design.py check` refuses a `run` row without a clause that has the row.
      Each net's worst drop is held to the
      static limit as a fraction of VDD, the highest supply PSM reports. VSS is
      reported at 0 V, and its rise is held to the same fraction.

      PARTIAL IS ITS CEILING TODAY, as it was `signoff`'s on ASAP7. A layout within
      the static limit exits 2: nothing here analyses dynamic IR drop (it needs
      the activity `power` records, and a vector-driven PSM run) or
      electromigration. The clause's dynamic row is recorded as stated and not
      measured. A net over the static limit FAILs. `on-fail: soft`, because the
      stages after this one check other things about the same layout, and a
      FAIL still costs the run its exit 0. No `6_report.log`, or one with no IR
      report, is MISSING and writes no record, never a zero.

      `needs-stage: pnr` for `signoff`'s reason: a layout whose timing nothing
      vouches for is not one to hold to a power-integrity budget.

      A DESIGN HARDENED BY BLOCK (xiangshan, its `hw/pnr/blocks-status.sh`) has
      no flat layout. The stage reads every block at the variant its top's
      assembly takes it from (`pnr/<top>/config.mk`), then the assembled top's
      report once it has one. A block over the limit FAILs; a block with no
      report is MISSING unless another FAILs; an unassembled top is recorded and
      does not gate. Such a design's `pnr` is PARTIAL until the top has a GDS,
      though each block was routed on its own, so `admits-partial: by-block` lets
      that PARTIAL through for this stage and for `antenna` (harness D-0039).
```

## Stage `antenna` {#MAN-STAGE-033}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  antenna:
    title: antenna check of the routed layout
    map: hdl/scripts/orfs_checks.py antenna
    default: run
    tier: verification
    needs-stage: pnr
    admits-partial: by-block
    needs-impl: rtl        # it reads a layout, whoever wrote the RTL
    run: python
    owner: hdl/scripts/orfs_checks.py antenna --design <name> --variant <variant>
    gap: hdl/scripts/orfs_checks.py antenna --design <name>
    on-exit-42: missing
    on-fail: soft
    why: |
      THE INDUSTRIAL FLOW'S ANTENNA LEG OF PHYSICAL VERIFICATION (B18; TODO #172
      made it a row, TODO #178 gave it an owner). `signoff` runs DRC and LVS. ORFS
      runs `check_antennas` inside its route steps, after each antenna repair,
      and prints the violating net and pin counts (`ANT-0002`, `ANT-0001`). This
      stage reads the LAST check in `5_2_route.log`, the one after detailed
      routing's final repair. It runs no tool.

      Any violation FAILs. There is no limit to state: the antenna rules are the
      platform's (the ratios in ASAP7's LEF), and a clean layout has none. ASAP7
      as vendored has no antenna diode cell (`GRT-0246`), so ORFS repairs a
      violation only by re-routing, and the record says so. The global-route
      check is recorded beside the final one and not judged.

      ERC and ESD, the rest of B18, are not run, and `docs/industrial-tasks.md`
      counts B18 as partly covered. A log with no complete check is MISSING,
      never a zero. `needs-stage: pnr`, `admits-partial: by-block` and `on-fail:
      soft` for `ir-em`'s reasons, and a design hardened by block is read block by
      block as `ir-em` reads it.
```

## Stage `eco` {#MAN-STAGE-034}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  eco:
    title: an engineering change order applied to the routed layout
    map: no ECO here
    default:
      verdict: unserved
      why: >-
        a change here re-runs the flow from its first stale stage, a re-implementation;
        nothing applies a verified change to the routed layout
    missing: |
      an incremental, verified change to a finished layout (functional, timing or metal-only ECO)
      a change here re-runs the flow from its first stale stage (--reuse), which is a re-implementation and not an ECO
      an ECO would apply the change to the routed database, then re-run lec, the timing check and physical verification on the result
    why: |
      THE INDUSTRIAL FLOW'S CHANGE CONTROL (TODO #172). It carries the design
      forward: the layout it writes replaces the one the stages above it checked.
      That is also why it sits after them. Timing closure itself is not a row
      here: it is the loop inside `pnr` (repair, resizing, `--relax-clock`), and
      `docs/industrial-tasks.md` says so.
```

## Stage `dfm-fill` {#MAN-STAGE-035}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  dfm-fill:
    title: metal fill, density and DFM rules
    map: no fill/DFM here
    default:
      verdict: unserved
      why: >-
        ASAP7 as vendored in ORFS defines no fill, so the fill step copies the routed
        database; nothing here checks density, CMP or lithography rules
    missing: |
      metal, poly and diffusion fill and the DFM checks (B19, B20)
      ASAP7 as vendored in ORFS defines no fill, so ORFS's fill step copies the routed database unchanged
      nothing here checks density, CMP, lithography or via-doubling rules
    why: |
      THE INDUSTRIAL FLOW'S FILL AND DFM (TODO #172). Fill adds shapes to the GDS,
      so this carries the design forward. The timing the stages above it measured
      would then be re-checked against the filled layout's parasitics.
```

## Stage `tapeout` {#MAN-STAGE-036}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  tapeout:
    title: chip finishing and the tapeout package
    map: no tapeout here
    default:
      verdict: unserved
      why: >-
        ASAP7 is a predictive PDK with no foundry behind it: no seal ring, scribe, PCM,
        layer map or job deck exists to finish a die against
    missing: |
      chip finishing and the tapeout package (B21, B24)
      ASAP7 is a predictive PDK with no foundry behind it, so there is no seal ring, scribe line, PCM, layer map or job deck to finish a die or write a tapeout package against
      the GDS pnr writes is the last artifact this flow makes
    why: |
      THE INDUSTRIAL FLOW'S LAST STEP (TODO #172), and owed by every design that is
      routed here, which is why its rows say `unserved` and not `n/a`. A design
      gets it only on a platform with a foundry.
```

## Stage `esl` {#MAN-STAGE-025}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  esl:
    title: an ESL performance model (side path)
    map: designs/<name>/model/scripts/cycle_model.py
    default:
      verdict: n/a
      why: >-
        no performance model in this repository models this design
    on-exit-42: missing
    run: python
    needs:
      cmake: the stage builds the design's cycle-model binary before replaying anything at it
    requires: <repo>/designs/<name>/model/scripts/cycle_model.py
    owner: designs/<name>/model/scripts/cycle_model.py cycle-model corpus --out-dir <build>/esl
    gap: designs/<name>/model/scripts/cycle_model.py cycle-model corpus
    on-fail: soft
    missing: |
      run this design's cycle model
      <name> brings no model/scripts/cycle_model.py, and its manifest says it runs this stage
      the model is the design's — a cycle count is a claim about a microarchitecture, and this repository holds none of its own
    why: |
      THE ESL LEVEL OF THE MODEL LADDER, and named `cycle` until 2026-10-19 -- a name
      that invited reading it as cycle-ACCURATE. It is a performance model: written
      independently of the RTL from the microarchitecture, trace-driven, and it says
      roughly when things happen. It is the `perf` oracle the ladder names, and the
      comparison that makes it one -- its cycle counts against the RTL's -- is the
      `perf` stage below (TODO #131b), report-only until a band is chosen.

      A side path: a performance model is a description of a design that exists BESIDE the
      flow rather than in it, so its role, `perf-model`, is optional — a design can be complete
      without one and `fir`, `rv32i`, `cva6-ara` and `xiangshan` mark it and `model`
      `n/a`. The command is a function of `<name>` and nothing else, and a design
      without the script reports `missing`. (There was a second side path, `area`, a
      floorplan projected from a design's area workbook; it was removed because no
      design this repository carries brings a workbook, and a picture of a budget is
      not a measurement -- `synth/area.txt` is the area this flow measures.)

      The cycle model's own answer about this design, over the whole committed corpus
      rather than a sample of it. `cycle-model corpus` builds the model's simulator,
      replays every captured trace in the design's fixtures through it, and writes one
      summary each plus a `corpus.tsv` that totals them. Measured on the one compute
      design here that brings a model: 35 traces, 273 123 records, 2 663 390 simulated
      cycles, about 12 s.

      WHY A SUBCOMMAND AND NOT A TRACE NAMED HERE. A stage command is templated on
      `<name>`, `<build>` and ten other keys, and a trace file name is none of them.
      Writing `examples_intermediate_softmax.pto.trace` into this file would put one
      design's fixture in the manifest every design reads, and the next design with a
      cycle model would inherit a path that does not exist in its tree. WHICH traces the
      corpus holds is the design's business; THAT the stage replays all of them is this
      file's, and the design's entry point is the seam between the two.

      IT IS NOT THE SAME RUN AS `model`, deliberately. The test suite below replays a
      bounded subset — three traces — because a test run should not pay for 69 MB of
      fixture to learn the simulator still behaves. This stage asks the other question,
      what the model SAYS about the design, and an answer over three kernels of
      thirty-five is not one.

      Non-zero if any trace fails to replay, and that is the whole of its verdict: this
      stage has no oracle and records no tally, because a cycle count is a measurement
      and not a comparison. A total over a corpus the run did not finish is a smaller
      number reported as the whole, which is the one way it could lie.
```

## Stage `model` {#MAN-STAGE-026}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  model:
    title: the performance model's own tests
    map: pytest designs/<name>/model/tests
    default:
      verdict: n/a
      why: >-
        no performance model in this repository models this design, so model/tests
        has none to exercise
    on-exit-42: missing
    tier: verification
    run: python
    needs:
      cmake: the suite builds the cycle-model binary it tests
    requires: <repo>/designs/<name>/model/tests
    owner: |
      designs/<name>/model/scripts/cycle_model.py cycle-model config --out <build>/model/params.json --build-dir <build>/esl/gfsim-build
      scripts/ndf_surface.py --coverage --map <repo>/designs/<name>/model/tests/data/ndf_model_surface.yaml --ndf <repo>/<ndf> --code-json <build>/model/params.json --tsv <build>/model/surface.tsv
      -m pytest designs/<name>/model/tests -q -rN
    gap: pytest designs/<name>/model/tests
    missing: |
      run the cycle model's own tests
      <name> brings no model/tests, and its manifest says it runs this stage
      there is no performance model here for them to be tests of — see the esl stage
    why: |
      `tier: verification` for `model-selfcheck`'s reason, one tier up. Everything the
      stage above reports is a claim the model makes, and a model that is wrong reports a
      confident cycle count that, until `perf` below, nothing else in this flow could
      contradict. Its own tests check the model against itself; `perf` checks it against
      the RTL, and only reports, since no band is agreed (TODO #131a).

      THE MODEL'S PARAMETERS AGAINST THE CLAUSES COME FIRST (TODO #150), `params`'s
      check pointed at the second description of the design. The model is asked for
      the parameters it runs with — the built binary prints them, defaults and all,
      since those are what `esl` replays the corpus under — and `ndf_surface.py`
      holds each against the clause that states it, through a map the design keeps
      at `model/tests/data/ndf_model_surface.yaml` in `params`'s own format. Its
      `triage: symbols` makes the inventory run the other way from `params`': a
      model touches a dozen clauses of a tree of hundreds, so what it owes a bucket
      for is every parameter it has, and an untriaged one fails the stage. A
      recorded `diverges` is a known gap, listed in `<build>/model/surface.tsv`,
      and does not fail it, as an xfail does not fail `params`; a verdict that
      moved does. A design that brings a model and no map fails here too: an
      unchecked model is the gap this line exists to close. The binary is built
      in `esl`'s build directory, so a run that has done `esl` does not build it
      twice.

      The whole suite, with no `-m` selection — unlike `unit`, whose markers hold back the
      tests that need an artifact the flow has not built at that point. Nothing under
      `model/tests/` reads emitted Verilog or a netlist; what it needs, it builds. That is
      also why it is not `on-fail: soft` while the two stages above it are: those two
      describe a design beside the flow and a failure in either says nothing about the
      other, but this one is the last word on whether the description is worth reading.
```

## Stage `perf` {#MAN-STAGE-027}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-STAGE-001 derived-from=harness.yaml -->

```text ndf:normative

  perf:
    title: the ESL model's cycle counts vs the RTL's
    map: hdl/scripts/perf_compare.py
    default:
      verdict: n/a
      why: >-
        there is no performance model here to compare against the RTL
    on-exit-42: missing
    tier: verification
    run: python
    requires: <repo>/designs/<name>/model/scripts/cycle_model.py
    owner: hdl/scripts/perf_compare.py --build <build>
    gap: hdl/scripts/perf_compare.py --build <build>
    on-fail: soft
    on-exit-2: partial
    missing: |
      compare this design's cycle model against its RTL
      <name> brings no model/scripts/cycle_model.py, and its manifest says it runs this stage
      there is no ESL model here to compare — see the esl stage
    why: |
      THE `perf` RUNG OF THE MODEL LADDER (TODO #131b), and the comparison the `esl`
      stage's own note says is owed: its cycle count per trace against the RTL's, over
      the corpus `sweep` has just replayed on the Verilog. `hdl/scripts/perf_compare.py`
      joins `<build>/esl/corpus.tsv` to `sweep`'s summary by trace name and records the
      ratio per trace in `<build>/perf/perf.tsv`.

      The RTL's count is the cycle of its LAST RETIRE, read from the Verilog's own retire
      log, and not the summary's `cycles` column, which is the budget the trace was run
      for and the same whatever the design did. A trace is compared only when the RTL
      drained: not capped, and quiet for the driver's stall window before the budget ran
      out. A capped trace's count is a lower bound and an undrained one never finished;
      both are listed with their state and never counted. At a 60 000-cycle cap that is
      14 of 35 traces on the one design that brings a model.

      A STAGE OF ITS OWN, AND NOT A LEVEL INSIDE `conform-rtl` (the choice #131b left to
      the item, made with the user on 2026-10-29). The subject is the ESL model — whether
      it says roughly when the RTL finishes — and the RTL is the reference, the reverse of
      every `conform-*` leg. It also reads `sweep`'s output, which `conform-rtl` runs
      before, and the one design with a model marks `conform-rtl` `n/a`. So it sits
      under `esl` beside `model`, last in the flow, and a design without a model answers
      it `n/a` with the same reason it gives `esl`.

      A BAND PER TRACE, REPORT-ONLY (D-0041, revisiting #131a's decision of 2026-10-29
      to record ratios with no band). Every drained trace's ratio must lie in [0.25, 4],
      the harness clause HAR-DRIFT-004, read from `scripts/drift.py` so the band has one
      home; capped and undrained traces are listed and never scored. Per trace and not
      on the geomean, because a model four times slow on one kernel and four times fast
      on another averages to exact. The tally's oracle is `banded` and `matched` is the
      traces inside. A trace outside exits 2 and the stage is PARTIAL, not FAIL, until a
      decision promotes the band; exit 1 still means nothing could be compared at all.
```
