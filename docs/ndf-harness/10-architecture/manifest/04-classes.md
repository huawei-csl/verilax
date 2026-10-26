# `harness.yaml` — `classes:`

The `classes:` block, one clause per entry. Each clause below holds one chunk of `harness.yaml` verbatim:
the entry and the comments just above it. Concatenated in file and clause order,
the blocks under `10-architecture/manifest/` are the manifest, and
`scripts/ndf2manifest.py --check` holds them to it byte for byte ([[D-0006]]).

This file is written by `scripts/ndf2manifest.py --absorb`. Edit the entry here
and run `--write`, or edit `harness.yaml` and run `--absorb`; prose added outside
a block is not kept.

## The `classes:` section {#MAN-SECT-004}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=STG-MAP-001 derived-from=harness.yaml -->

```text ndf:normative

# --------------------------------------------------------------- the classes

# A design's class decides which roles it needs, and the two classes differ in
# what an oracle even is. `design.yaml` declares it — `class: dataflow` — because
# it is a per-design fact and belongs beside that design's other per-design facts.
classes:
```

## Class `dataflow` {#MAN-CLASS-001}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=HAR-CLASS-001 derived-from=harness.yaml -->

```text ndf:normative
  dataflow:
    title: a block with no programmer-visible architecture
    example: fir
    what: |
      Samples in, results out, no instruction stream. Nothing executes a program,
      so there is no architectural state to compare and no ISA to conform to; the
      block's whole contract is a function of its input history.
    conformance: |
      An equality against a GOLDEN MODEL — an executable transcription of the
      behavior clause, computed in arithmetic that cannot overflow, importing
      nothing from the implementation. The harness generates stimulus and the
      expected response comes out of the model, so a conforming run needs no
      recorded vectors and no human in the loop: `fir`'s CHR-SCOPE-002 rests
      conformance on "a golden model of six lines", and VER-MODEL-001 states the
      four properties that stop such a model being a second copy of the design.
    ndf-must-specify: |
      The oracle, the cycle reference beside it, and the stimulus vocabulary — all
      three, in the NDF, before any test is written. `fir`'s
      `50-verification/model.md` is the class's worked example, and its opening
      says why every tree now carries one (TODO #87): an unspecified oracle lets
      every VER-* clause report green over nothing, and no test of the block can
      catch it (VER-SELF-001).

      And the LATENCY, in cycles from an accepted input to the result it
      produces. A dataflow block's contract is a function of its input history,
      so throughput and latency are separable and both are part of what the block
      IS: `fir` states one cycle in FIR-LAT-001 and full rate in FIR-RATE-001,
      and a consumer needs both to use it. A tree that states a rate and leaves
      latency to be inferred from a pipeline diagram has not specified the
      interface.

      The flow MEASURES it rather than reading it back out of the clause — one
      accepted sample into an idle block, counting cycles to the result — and
      reports it beside area, timing and power. That is deliberate and it is
      about a change nobody has made: latency is the first thing a pipeline stage
      moves, and an asserted latency turns that into a failing test with no
      number in it. `fir`'s D-0009 rejected pipelining its multiplier precisely
      because of FIR-LAT-001 and left the route open, so this class's designs are
      exactly the ones where the figure is expected to move.
```

## Class `compute` {#MAN-CLASS-002}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=HAR-CLASS-001 derived-from=harness.yaml -->

```text ndf:normative
  compute:
    title: a design that executes a program
    example: rv32i
    what: |
      An instruction stream drives it and architectural state is what it means to
      be correct. The authority is an ISA outside the microarchitecture — the
      RISC-V unprivileged specification for `rv32i`, and that plus the vector
      extension for `cva6-ara`.
    conformance: |
      A DIFFERENTIAL test. The golden model is an executable architecture model,
      and what it hands over is CODE plus the ordered stream of architectural
      events that running the code must produce; the design runs the same code and
      the two streams are compared event for event. `rv32i` already states it in
      exactly this shape — VER-CONF-001 ("after every retired instruction, all 32
      general registers and `pc`").
      Per event, never at the end: a test that compares final state cannot tell a
      correct core from one whose `pc` sequence differs.
    ndf-must-specify: |
      Which architecture model is the authority and how it is invoked; how the
      program corpus is produced and what bounds its coverage; and what the
      comparable event stream IS at the design's interface. The third is the one
      neither compute tree here can answer against hardware yet, and it is the
      one that decides how wide a conformance claim is: a retire stream carrying
      (cycle, unit, tag) and no architectural values puts state updates, memory
      events, legality and faults out of reach whatever the clause asks for.
      `rv32i` states what the stream must contain and its golden model produces
      it; what is missing is the other side of the comparison.
```
