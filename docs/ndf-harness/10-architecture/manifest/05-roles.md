# `harness.yaml` — `roles:`

The `roles:` block, one clause per entry. Each clause below holds one chunk of `harness.yaml` verbatim:
the entry and the comments just above it. Concatenated in file and clause order,
the blocks under `10-architecture/manifest/` are the manifest, and
`scripts/ndf2manifest.py --check` holds them to it byte for byte ([[D-0006]]).

This file is written by `scripts/ndf2manifest.py --absorb`. Edit the entry here
and run `--write`, or edit `harness.yaml` and run `--absorb`; prose added outside
a block is not kept.

## The `roles:` section {#MAN-SECT-005}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=STG-MAP-001 derived-from=harness.yaml -->

```text ndf:normative

# ----------------------------------------------------------------- the roles

# One entry per part of the skeleton. `classes:` is which classes require it —
# membership lives here and not in a `requires:` list on the class, because two
# lists of the same fact disagree eventually. `optional: true` weakens that to
# admits: the role is not owed, and `report` says `n/a` while nothing binds it.
roles:
```

## Role `spec` {#MAN-ROLE-001}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  # ---- required of every design, whatever its class ----------------------

  spec:
    title: the normative description
    classes: [dataflow, compute]
    scope: design
    bound-by: [manifest:ndf]
    stages: [spec]
    generator: none
    provenance: hand
    why: |
      The input to everything else, and the one role that is hand-written by
      definition — it is the thing a person hands over. `scripts/ndf-check.sh`
      gates it against the design's own lint budget.
```

## Role `surface` {#MAN-ROLE-002}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  surface:
    title: the clause-to-code surface map
    classes: [dataflow, compute]
    scope: design
    bound-by: [manifest:surface, derived:designs/<name>/tests/data/ndf_rtl_surface.yaml]
    stages: [params]
    generator: none
    provenance: hand
    why: |
      Every fact a clause states, read out of the clause at run time and compared
      against the constant that implements it, with `designs/<name>/tests/test_ndf_surface.py`
      as the gate. It is what keeps the two sides from moving independently after
      a generator has run once.
```

## Role `impl` {#MAN-ROLE-003}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  impl:
    title: the pyCircuit implementation
    classes: [dataflow, compute]
    scope: design
    bound-by: [manifest:rtl.entry]
    stages: [impl, rtl, backends]
    generator: ndf2rtl
    provenance: agentic
    why: |
      The only role in this file that has a generator today. `fir` — 53 clauses, a
      6-tap datapath — took one round, 195 tool calls and 36 minutes to reach five
      green gates; the RTL below it is `pycc`'s and needs nothing from this file.

      Shown, not only classified: `aes` was regenerated from its tree alone on
      2026-12-14 (designs/aes/hw/regen/README.md). A run with the original source,
      tests and history out of reach took three rounds, 139 tool calls, 20 minutes
      and $8.22 to five green gates; the regenerated source then passed `rtl`,
      `lec`, `synth` and `pnr` at 660 ps, and all three conformance legs against
      the hand-written oracle once the two test files that read the original's
      source were set aside. Its gaps are the aes tree's Q-005, Q-006 and Q-007.
```

## Role `acceptance` {#MAN-ROLE-004}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  acceptance:
    title: the conformance suite — one test per VER-* clause
    classes: [dataflow, compute]
    scope: design
    bound-by: [manifest:tests, derived:designs/<name>/tests]
    stages: [unit, conform-rtl, conform-synth, conform-pnr]
    generator: none
    provenance: hand
    why: |
      A test that checks less than its clause asks for is worse than no test,
      because the gate then reports green over a hole. Which is why this is the
      role a generator would have to be most careful about, and the one where an
      agent writing both the clause and its test is least trustworthy.

      The suite also owes a TALLY of what it drove, into `stimulus.tsv` in the
      leg's own output directory — `compared` comparisons against an independent
      oracle and `matched` of them agreeing. Written by the suite and not by
      `conform.sh`, because only the suite knows. "96 passed" says how many
      clauses a leg was asked and nothing about how much of the artifact was
      exercised; for `fir` the two differ by five orders of magnitude — 96 tests,
      6 499 015 compared results — and a leg that silently drove one stream would
      still print "96 passed".
```

## Role `conform-driver` {#MAN-ROLE-005}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  conform-driver:
    title: one suite, pointed at three artifacts
    classes: [dataflow, compute]
    scope: repository
    bound-by: [repository:hdl/scripts/conform.sh]
    stages: [conform-rtl, conform-synth, conform-pnr]
    generator: none
    provenance: hand
    why: |
      `fir`'s VER-DUT-001 requires the same oracle and the same stimulus against
      the emitted Verilog, the mapped netlist and the routed netlist, and the two
      gate legs are the only comparisons in the flow that check the design AFTER
      mapping and AFTER placement against something other than a description of
      itself. One script rather than three: the legs differ by which netlist,
      which cell models and which simulator flags, and written down twice they
      drift. Never a skip — a skipped leg is a failure, not a gap in a green run.

      WHAT IS SHARED AND WHAT IS NOT. The script is `repository`-scoped because
      those three lines are, and an oracle is not: `conform.sh` resolves which
      netlist, which ASAP7 cell models and which simulator flags a leg needs, and
      dispatches on the ORACLE KIND it derives from the design — never on a
      design's name, which would be a second address for a fact the manifest
      already carries. Three kinds. `golden` is an acceptance suite against a
      golden model. `firmware` is the design's own self-checking programs run on
      the artifact. `differential` is a program replayed through the artifact
      with its event stream compared against an architecture authority outside
      the flow, and the design brings that leg at
      `designs/<name>/sim/verif/conform_gate.sh` — the same `<name>` template
      that reaches its `check-backends` harness, and design-scoped for the same
      reason that one is: the harness binds the design's own ports and the
      authority is the design's own. A design with none says 42, and 42 is a
      MISSING stage rather than a pass.

      A `differential` leg's per-cycle comparison is typically against a model
      co-generated with the design, and a design in that position must say
      `oracle=co-generated` in its `stimulus.tsv`: what such a leg establishes
      is independence from SYNTHESIS AND PLACEMENT, which is the question these
      two stages ask, and not independence from the source both descend from.
      `scripts/flow_report.py` subtotals the two kinds apart so the wider number
      cannot read as the stronger one.
```

## Role `constraints` {#MAN-ROLE-006}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  constraints:
    title: the timing constraints the physical flow is run against
    classes: [dataflow, compute]
    scope: design
    bound-by: [derived:designs/<name>/pnr/constraint.sdc]
    stages: [synth, pnr, signoff]
    generator: ndf2constraints
    provenance: generated
    why: |
      The NDF states the frequency target as a constraint clause — `fir`'s
      CON-TIME-001 — and the SDC that ORFS is actually run against was written by
      hand from it. `fir`'s clause once left the frequency
      a TBD that Q-005 owned while its SDC said 2 ns, which is the shape of drift
      this file is for: one number is normative, the other is what ran.

      `ndf2constraints` writes the SDC from the clauses, and `fir`'s and
      `h264`'s are its output. Since 2026-12-21 the role is `generated` (D-0053):
      every tree states its SDC in rows the generator reads, so VER-GEN-001
      reproduces it for every design that owes it, and `ndf2constraints.py
      --gate` reads every other bound SDC as `agrees`, equal in every timing
      constraint. Those hand SDCs stay where they are (the user, 2026-12-21):
      rewriting them would move no constraint and stale every stage that
      read them. A tree whose SDC drifts from it reads `differs`, and the
      pinned verdicts in `scripts/tests/test_ndf2constraints.py` go red.

      The SDC is the artifact and is what this role resolves to. `design.yaml`'s
      `clock-ns` is a fallback VALUE rather than a second address for it —
      `synth.sh` reads it only when a design has no SDC, and where both exist the
      SDC wins. Two clock numbers that can disagree is the thing ONE SDC exists
      to prevent, which is why the two are not two bindings of one role.
```

## Role `oracle` {#MAN-ROLE-007}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  # ---- dataflow ---------------------------------------------------------

  oracle:
    title: the golden model
    classes: [dataflow]
    scope: design
    bound-by: [ndf-meta:model, manifest:harness.oracle]
    stages: [unit, conform-rtl, conform-synth, conform-pnr]
    generator: ndf2harness
    provenance: agentic
    why: |
      The most consequential object in the verification flow, and the one an
      unspecified harness leaves undefined. Four properties make it an oracle
      rather than a second copy of the design (`fir` VER-MODEL-001): unbounded
      arithmetic, independence from the implementation, no special case for the
      start-up, and short enough to be checked by reading. An oracle elaborate
      enough to need tests of its own has become a second design.
```

## Role `cycle-reference` {#MAN-ROLE-008}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  cycle-reference:
    title: the per-cycle reference
    classes: [dataflow]
    scope: design
    bound-by: [ndf-meta:model, manifest:harness.cycle-reference]
    stages: [conform-rtl, conform-synth, conform-pnr]
    generator: ndf2harness
    provenance: agentic
    why: |
      The oracle is indexed by accepted sample and so cannot express a trace that
      resets mid-stream, loads coefficients mid-stream, or idles. A second model
      predicts the interface per clock cycle for those, and is SUBORDINATE to the
      oracle: its agreement must be established before any test uses it, or a test
      comparing the block against the reference compares two transcriptions of one
      misreading (`fir` VER-MODEL-003).
```

## Role `stimulus-vocabulary` {#MAN-ROLE-009}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  stimulus-vocabulary:
    title: the named stimulus patterns
    classes: [dataflow]
    scope: design
    bound-by: [ndf-meta:model, manifest:harness.stimulus-vocabulary]
    stages: [conform-rtl, conform-synth, conform-pnr]
    generator: ndf2harness
    provenance: agentic
    why: |
      One record per clock cycle carrying exactly the interface's input signals,
      with the patterns defined once and named for what they mean — `reset`,
      `load`, `samples`, `idle`, `drain`. Two of `fir`'s carry a rule the
      vocabulary enforces rather than leaves to its caller, and the second is the
      single most likely way for a test in that tree to check nothing at all: a
      drain is five ACCEPTED zero samples and is not five idle cycles.
```

## Role `stimulus-generator` {#MAN-ROLE-010}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  stimulus-generator:
    title: the seeded generator
    classes: [dataflow]
    scope: design
    bound-by: [ndf-meta:model, manifest:harness.stimulus-generator]
    stages: [conform-rtl, conform-synth, conform-pnr]
    generator: ndf2harness
    provenance: agentic
    why: |
      Reproducible from the test source alone: one named algorithm, a seed fixed
      in the source, a stated draw order. The draw order is as normative as the
      arithmetic — two implementations that compute the same sequence and consume
      it differently produce different streams from one seed. Stated counts are
      floors: a run configured below its clause's count must fail rather than
      report a reduced pass.
```

## Role `sim-harness` {#MAN-ROLE-011}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  sim-harness:
    title: the simulator harness the stimulus is driven through
    classes: [dataflow]
    scope: design
    bound-by: [manifest:harness.sim-harness]
    stages: [conform-rtl, conform-synth, conform-pnr]
    generator: ndf2harness
    provenance: agentic
    why: |
      Builds the design under simulation once and drives cycle vectors at it. The
      one place the three legs of VER-DUT-001 differ, and therefore the one place
      a gate-level leg can quietly become weaker than the RTL leg. If the
      simulator a leg needs is unavailable the run must FAIL: a conformance test
      that skips reports green over a hole, one that errors reports a missing
      tool, and only the second is true.
```

## Role `bulk-engine` {#MAN-ROLE-012}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  bulk-engine:
    title: a second-language transcription for throughput
    classes: [dataflow]
    scope: design
    optional: true
    bound-by: [manifest:harness.bulk-engine]
    stages: [conform-rtl, conform-synth, conform-pnr]
    generator: ndf2harness
    provenance: agentic
    why: |
      Admissible when the clause counts are large enough to need it — `fir`'s bulk
      is ~14.5 million simulated cycles — and INADMISSIBLE until pinned: both the
      generator and the oracle are compared against the reference implementation,
      in the same run, before the bulk verdict is read. Without the pin the bulk
      result is one implementation checking itself over stimulus it also chose,
      which establishes that it is self-consistent and nothing about the block.
```

## Role `model-selfcheck` {#MAN-ROLE-013}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  model-selfcheck:
    title: the test over the verification model itself
    classes: [dataflow]
    scope: design
    bound-by: [derived:designs/<name>/tests/test_model.py, manifest:harness.model-selfcheck]
    stages: [unit]
    generator: ndf2harness
    provenance: agentic
    why: |
      Every other VER-* clause compares the block against the model, so a model
      derived from the block would make all of them pass; no test of the block can
      catch that, and only a test of the model can. `fir`'s VER-SELF-001 checks
      independence structurally, on the module itself.
```

## Role `arch-model` {#MAN-ROLE-014}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  # ---- compute ----------------------------------------------------------

  arch-model:
    title: the executable architecture model
    classes: [compute]
    scope: design
    bound-by: [ndf-meta:model, manifest:harness.arch-model]
    stages: [isa]
    generator: none
    provenance: vendored
    why: |
      The authority a compute design is differential-tested against, and it is
      normally not this repository's to write: `rv32i`'s and `cva6-ara`'s is the
      RISC-V unprivileged specification, of which `rv32i`'s TEXT is in the tree
      (D-0007). `vendored` is the right provenance for it; what a spec-only tree
      still needs is an
      EXECUTABLE transcription, and TODO #87 wrote rv32i's by hand —
      `designs/rv32i/tests/rv32i_model.py`, transcribed clause by clause from
      the design's own NDF, the gate a future `ndf2rtl` run will be measured
      against exactly as fir's golden model gated its generation. cva6-ara's is
      not owed here (D-0004: the SoC workspace owns the verification of what it vendors).
```

## Role `program-corpus` {#MAN-ROLE-015}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  program-corpus:
    title: the code the model hands over, and the stream it must produce
    classes: [compute]
    scope: design
    bound-by: [manifest:harness.program-corpus]
    stages: [check-backends, sweep, isa]
    generator: ndf2programs
    provenance: hand
    why: |
      THE role that distinguishes this class. A dataflow harness generates
      stimulus and computes the answer; a compute harness must produce PROGRAMS
      and the ordered architectural events running them entails — per instruction,
      with the boundary operands the semantics turn on (`rv32i` VER-CONF-001).
      A corpus of captured traces does not qualify however large it is: where
      operand values, shapes and dtypes are discarded on the way in, what is left
      is stimulus with no expected response, and no differential test can be
      built on it. rv32i's is `designs/rv32i/tests/rv32i_corpus.py` (TODO #87): 606 programs
      — every instruction at its boundary operands, x0 as source and
      destination, every halt path — each handed over WITH the stream its golden
      model requires of it, which is the shape this role's sentence asks for.

      `ndf2programs` measures a corpus against the floor its tree states, and
      the role stays `hand`: rv32i's corpus is hand-written and meets its floor,
      and no other tree that owes the role states one yet.
```

## Role `program-runner` {#MAN-ROLE-016}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  program-runner:
    title: run a program on the design and emit its observable stream
    classes: [compute]
    scope: design
    bound-by: [manifest:harness.program-runner]
    stages: [rtlsim, check-backends, sweep]
    generator: none
    provenance: hand
    why: |
      One driver source compiled against either backend, run over the corpus and
      emitting the stream the comparator joins.

      `scope: design`, corrected from `repository` when the first design to bind
      this role arrived carrying one. The driver binds the design's top-level
      ports BY NAME — 86 of them in that first case — so no version of it could
      be shared, and calling it the repository's would have been a claim the
      file itself refutes. The scripts that build and run it are the design's
      too, at `designs/<name>/sim/`: they are written against the trace format
      and the dump that design emits, and a second compute design would start
      from them rather than inherit them. What the REPOSITORY owns is the stage
      — its place in the order, its failure policy, and the `<name>` template
      that reaches any design carrying one, exactly as `soc` reaches
      `designs/<name>/hw/tools/gen-soc.sh`. `rv32i`'s `rtlsim: unserved` row is
      the same fact seen from a design that has no driver yet.

      What a driver of this shape establishes on its own, pointed at two
      lowerings of one `.mlir`, is BACKEND EQUIVALENCE — a real question and not
      the conformance one: a design that is wrong in both backends passes
      cleanly.
```

## Role `stream-comparator` {#MAN-ROLE-017}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  stream-comparator:
    title: join the design's stream to the architecture model's
    classes: [compute]
    scope: design
    bound-by: [derived:designs/<name>/sim/verif/verify_isa.py]
    stages: [isa]
    generator: ndf2comparator
    provenance: hand
    why: |
      Where the differential test is actually made, and where a compute design's
      conformance claim is only as wide as its interface. A retire event of
      (cycle, unit, physical tag) with no architectural values leaves completion
      accounting checkable and state updates, memory events, legality and faults
      not; what the comparator owes in that case is a report that says so, rather
      than a green verdict over the obligations its interface cannot reach.
      A design that is differential-tested against an architecture model brings
      one, at `designs/<name>/sim/verif/verify_isa.py`: it reads the contract
      headers of the model its own NDF names as the authority and joins them to
      its retire stream, checking catalog acceptance, completion conservation
      and engine binding — and stating in its own report which obligations a
      retire-only interface cannot reach, which is what the paragraph above asks
      of it. The comparator is the design's because the model is: `rv32i`'s
      authority is a different ISA entirely, so no design's comparator can serve
      another's.

      `ndf2comparator` now writes it from the tree (D-0044): the design's
      observation table says, field by field, where its stream carries each
      field the stream clause obliges or that it cannot, and the generated file
      is that table over `scripts/stream_join.py`. `rv32i`'s is its output, and
      its `isa` row runs: PARTIAL, because its ports carry `pc`, the next `pc`
      and the halt and no register. The role stays `hand` while the other
      designs that owe it state no table, the same rule as `constraints`
      (D-0043).
```

## Role `liveness` {#MAN-ROLE-018}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  liveness:
    title: the independent verdict that the design is still running
    classes: [compute]
    scope: design
    bound-by: [manifest:harness.liveness]
    stages: [check-backends, sweep]
    generator: none
    provenance: hand
    why: |
      Backend equivalence has a blind spot with a sharp edge: two lowerings of one
      `.mlir` agree perfectly on a machine that has stopped dead, so a deadlocked
      design produces two byte-identical dumps and every diff says PASS. A
      deadlock has crossed every gate of a program-driven leg that way. The stall
      flag is
      a property of the DESIGN rather than of the pair, and it is a separate
      verdict for a reason — a machine that never retired anything has
      `stalled_at=0`, which `!= 0` would read as healthy.

      `scope: design` for the same reason as `program-runner`: the flag is
      emitted by the driver, from inside the design's own port bindings, so a
      design binds this role to that same file. What the repository owns is the
      POLICY — `verify_system.sh` fails on a nonzero `stalled_at` before it
      looks at the dumps, so the loud failure is the true one, and
      `sweep_traces.sh` counts a stalled trace as a failure and not a pass.
```

## Role `coverage` {#MAN-ROLE-019}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  coverage:
    title: how much of the interface a run exercised
    classes: [compute]
    scope: design
    bound-by: [repository:hdl/scripts/port_coverage.py]
    stages: [coverage]
    generator: none
    provenance: hand
    why: |
      A pass over an interface that never toggled is a pass over nothing. The
      compared interface must be enumerated from the emitted netlist's own module
      header rather than listed in the harness, so an output added to the design
      cannot leave the comparison silently.

      `repository:` since TODO #131d (2026-10-27): one measurement over the common
      per-cycle dump every `rtlsim` model can write, reached through the stage, so
      a design that does not run `coverage` is not served by it. It was
      `derived:designs/<name>/sim/verif/port_activity.py`, the harness of the one
      design that had a dump, written against its own trace format and driver; that
      design's script still runs, behind this one. What stays each design's is the
      stimulus, `coverage_dumps()` in the simulator module its `design.yaml` binds.
```

## Role `perf-model` {#MAN-ROLE-020}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  # ---- admissible in either class -----------------------------------------

  perf-model:
    title: the performance model — when things happen, beside what they compute
    classes: [dataflow, compute]
    scope: design
    optional: true
    bound-by: [ndf-meta:perf-model, manifest:harness.perf-model, derived:designs/<name>/model]
    stages: [esl, model]
    generator: ndf2perfsim
    provenance: hand
    why: |
      The ESL rung of the model ladder: a trace-driven model written from the
      microarchitecture and independently of the RTL, which says roughly when
      things happen. Optional, because a design is complete without one — every
      design this repository carries marks `esl` and `model` `n/a` — and when a
      design brings one, it is the design's, not this repository's.

      It was owed to no role until TODO #147 (D-0014 in `docs/ndf-harness/`), and
      so the stage map listed `esl` and `model` among the stages nothing in the NDF
      feeds: a new NDF brought no performance model, and nothing tied the model's
      widths, depths and latencies to the clauses that state them. The role is the
      first half of that tie. `perf-model=` is the NDF naming its own model, and the
      first ROLE-TAGGED metadata key — `model=` already names the golden model, and
      a tree with both would bind this role to the wrong file. The second half is
      the `model` stage's first check (TODO #150): the model's parameters read back
      out of the L2 clauses the way `params` reads the RTL's. The third is the
      model written from those clauses, and it came in two parts (TODO #151, D-0017):
      the NUMBERS it runs with are `perf-params` below, which `ndf2model` writes;
      the CODE that simulates is this role, still the design's, and its generator is
      `ndf2perfsim` (TODO #154), an agentic loop whose proof run regenerated the one
      model a design here brings; the design still runs its hand-written one.
```

## Role `perf-params` {#MAN-ROLE-021}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=HAR-ROLE-001 derived-from=harness.yaml -->

```text ndf:normative

  perf-params:
    title: the performance model's parameters — the widths, depths and latencies it runs with
    classes: [dataflow, compute]
    scope: design
    optional: true
    bound-by: [manifest:harness.perf-params]
    stages: [esl, model]
    generator: ndf2model
    provenance: generated
    why: |
      The numbers half of the performance model, split from `perf-model` when the
      user chose to generate them first and the simulator's code later (TODO #151,
      D-0017 in `docs/ndf-harness/`). `ndf2model` reads each parameter out of the
      clause that states it, through the extraction the design's model surface map
      already names for the `model` stage's check, and writes it as the model's own
      configuration file. A parameter no clause states is not written: the model's
      default stands, and the record counts it.

      Bound by the design's manifest only, `harness.perf-params`: a design adopts
      the generated configuration by naming it, once `ndf2model`'s gates are green
      for it. A design that has not named it resolves it `n/a` rather than a gap,
      being optional. The one design with a performance model, which this
      repository does not carry, names it since TODO #153, when its model took a
      depth per issue-queue class and a ROB of any depth and the gates went green.
      Naming it does not change what `esl` replays: the corpus still runs on the
      model's defaults, and moving it to this file is the user's call, because the
      published cycle numbers move.
```
