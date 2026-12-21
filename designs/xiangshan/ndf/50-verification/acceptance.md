# Acceptance Criteria

What would have to be shown for this tree's clauses to be believed, which of it
has been shown, and — for each criterion — **where**. The last column is the one
that matters here: most of this design's evidence was produced in another
repository and cannot be re-run in this one ([[CHR-EVID-001]]).

## The reference model a conformance criterion may use {#VER-REF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=ISA-CONF-001
     origin=soc-workspace:models/xiangshan/RESULTS.md#L408
     origin-status=interpretation -->

A criterion in this area that claims architectural conformance MUST name a
reference model meeting all four of:

1. **External.** Not derived from the design under test, and not a second
   description written by the same hand.
2. **Independent.** Not sharing a decoder, an execution model or a parameter file
   with the design under test.
3. **Pinned.** Fixed at a revision recorded beside the result, so a later
   disagreement can be attributed to one side.
4. **Configured to the design point.** Agreeing with the design on architectural
   state — register widths, implemented extensions, translation modes — because a
   differential test between differently-configured models produces divergences
   that mean nothing ([[ISA-BASE-001]]).

[[VER-MODEL-001]] is the one model that meets these today, and
[[VER-MODEL-002]] is the one that looks like it does and does not.

## A workload runs to completion {#VER-BOOT-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none verifies=ARCH-CORE-001
     origin=soc-workspace:models/xiangshan/RESULTS.md#L400
     origin-status=verbatim -->

An elaboration of the configuration of record MUST execute a bare-metal program
to its terminating trap, in a simulator built from that elaboration.

```text ndf:normative
status      MET, elsewhere
where       the SoC workspace, XiangShan pin a355c552
workload    coremark-2-iteration.bin, upstream's own image
outcome     HIT GOOD TRAP at pc 0x80001ca0
counters    663689 instructions, 506741 cycles
```

This is the criterion that establishes the design described by
[[ARCH-CORE-001]], [[FE-DEC-001]] and [[BE-ROB-001]] is a machine that runs, as
opposed to a parameter set that elaborates. Nothing in **this** repository can
re-run it: the Chisel is vendored and elaborated here ([[D-0006]], [[D-0007]]),
but nothing here builds the simulator ([[Q-006]]).

## Every committed instruction agrees with a golden model {#VER-DIFF-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none verifies=ISA-CONF-001
     depends-on=VER-REF-001,VER-MODEL-001
     origin=soc-workspace:models/xiangshan/RESULTS.md#L408
     origin-status=paraphrase -->

The retired instruction stream MUST be compared, instruction by instruction,
against a reference model meeting [[VER-REF-001]], with any architectural state
divergence failing the run.

```text ndf:normative
status      MET for one workload, elsewhere
mechanism   DiffTest, co-simulating at every committed instruction
model       NEMU, prebuilt, pinned with the tree
covered     663689 scalar-integer instructions, no divergence
uncovered   vector, hypervisor, Sv48, supervisor-mode transitions
```

What it covers and what it does not is [[ISA-CONF-002]], and the difference is
large. This criterion is `level=must` and **met only for the workload it names**;
that is a narrower statement than [[ISA-CONF-001]] makes, and the two clauses are
separate so the gap has somewhere to live ([[Q-006]]).

## The throughput figure {#VER-CM-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none verifies=CON-IPC-001
     depends-on=VER-SAME-001
     origin=soc-workspace:models/xiangshan/RESULTS.md#L30
     origin-status=verbatim -->

A per-clock throughput figure for this design MUST be produced from a run that
states its configuration, its window and its workload, and MUST be accompanied by
the retired-instruction count it was computed from.

```text ndf:normative
status      MET, elsewhere
figure      1.389 instructions per cycle, 4.18 iterations per million cycles
from        239295 cycles and 333603 instructions
window      the program's own, around the timed region
```

The instruction count travels with the figure because it is the witness
[[VER-SAME-001]] needs, and because an IPC quoted without it cannot be checked
against anything.

## The compared cores ran the same instructions {#VER-SAME-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=CON-SAME-001
     origin=soc-workspace:models/xiangshan/RESULTS.md#L317
     origin-status=paraphrase -->

Before a per-clock ratio between this design and another core is stated, the two
runs MUST be shown to have executed the same instructions, and the check MUST
fail loudly rather than silently pass.

```text ndf:normative
status         static half MET HERE, runtime half elsewhere
runtime witness  retired-instruction counts agree
static check     benchmark objects byte-identical, 2819 instructions
failure mode     the ratio is suppressed and both counts are named
```

**The static half is re-established in this repository.** The benchmark is
vendored under `designs/xiangshan/fw/coremark/` and built by the `fw` stage, and
`designs/xiangshan/tests/test_fw_stream.py` counts the instruction encodings in
the five translation units and holds them against the figure this clause states.
That is the same 2819 the campaign recorded, reproduced from source rather than
cited — which is what makes the precondition of [[CON-IPC-001]] checkable here
instead of merely referenced.

The failure mode is part of the criterion. A same-binary check that simply
reports agreement is worth nothing unless something watches it disagree — the
repository that owns the measurement holds a test that perturbs a count by one
and asserts the ratio disappears.

## The measurement window is the same on both sides {#VER-WINDOW-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none verifies=CON-WINDOW-001
     origin=soc-workspace:models/xiangshan/RESULTS.md#L296
     origin-status=paraphrase -->

A comparison MUST establish that both sides' counters cover the same interval,
and MUST NOT correct for a difference by subtraction where the interval can be
made identical instead.

```text ndf:normative
status    MET, by construction
how       the program reads its own counters around the timed region
so        boot is excluded on every compared core, with no warm-up parameter
also      the simulator's whole-run counters are kept in the log, never mixed in
```

This is met the strong way — the two windows are the same interval rather than
two intervals reconciled — which is why [[CON-WINDOW-001]] states a prohibition
on mixing rather than a correction factor.

## Every parameter clause is re-read out of the source {#VER-PARAM-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=CHR-SCOPE-003
     depends-on=CFG-PIN-001,CFG-DIVERGE-001
     origin=designs/xiangshan/hw/xs_params.py#L1
     origin-status=interpretation -->

Every parameter this tree states MUST be re-read out of the vendored Chisel at
the pin on every flow run and compared against the clause that states it, and
each comparison MUST carry a recorded verdict.

```text ndf:normative
status     RUNS HERE — the only criterion in this area that does
source     designs/xiangshan/hw/xiangshan, submodule at the pin CFG-PIN-001 names
reader     designs/xiangshan/hw/xs_params.py, which parses and holds no values
map        designs/xiangshan/tests/data/ndf_rtl_surface.yaml
runner     designs/xiangshan/tests/test_ndf_surface.py, the flow's params stage
value      read out of the clause at run time; the map holds no numbers
verdicts   agrees | diverges | no-implementation | spec-tbd
```

**Neither side of this comparison is written down twice.** The clause value is
extracted from the clause when the test runs; the source value is parsed from the
Chisel when the reader imports. So the criterion is not "do two transcriptions
agree" — which would agree forever, including after a pin move — but "does this
tree still say what its source says".

It is a check on **configuration**, not on elaboration, and the difference is
[[Q-001]]'s and [[Q-003]]'s. A row agreeing establishes that a clause states what
the pinned Chisel configures; it establishes nothing about what an elaboration
of that Chisel built, which this check does not read ([[D-0007]] read three
clauses off the elaboration by other means).

Both columns of [[CFG-DIVERGE-001]] are covered — the configuration of record and
the defaults it overrides — so the spread that clause tabulates is measured
rather than asserted. A `diverges` row means this tree and its source have come
apart, which is a defect in one of them and not a finding to record.

## What no criterion here covers {#VER-GAP-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-EVID-001
     origin=soc-workspace:models/xiangshan/RESULTS.md#L96
     origin-status=interpretation -->

A reader MUST take the following as unestablished, in this project, by any
criterion above:

1. **Anything physical.** No timing, area, power or energy claim has any
   evidence, and by [[CON-NOSIGNOFF-001]] none may be stated ([[Q-004]]).
2. **The vector, hypervisor and Sv48 paths.** Implemented per
   [[ISA-BASE-001]], exercised by nothing ([[ISA-CONF-002]]).
3. **The elaborated structure, beyond three clauses.** The design is elaborated
   here, and [[MEM-DC-002]], [[BE-EXU-001]] and [[BE-SNAP-001]] were read off
   that elaboration ([[D-0007]]); no criterion compares the rest of this tree
   against the elaborated hardware.
4. **Which structure bounds the measured throughput.** The 24-entry load queue,
   the 48-entry reorder buffer and the 4-entry store buffer are all plausible
   binding constraints and none has been isolated ([[MEM-LQ-001]], [[Q-005]]).
5. **Re-runnability.** Every criterion above except [[VER-PARAM-001]] is marked
   *elsewhere*. That is the honest state of this design in this repository, and
   `designs/xiangshan/design.yaml`'s `flow:` table is the machine-readable form
   of it.
