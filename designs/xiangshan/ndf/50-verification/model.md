# Reference Models

The models the criteria in [`acceptance.md`](acceptance.md) name, what each one
is, and — for one of them — why a thing that looks like a reference model is not
one.

## NEMU {#VER-MODEL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=VER-REF-001
     model=designs/xiangshan/hw/xiangshan/ready-to-run/riscv64-nemu-interpreter-so
     origin=soc-workspace:hw/vendor/AGENTS.md#L62,soc-workspace:models/xiangshan/RESULTS.md#L408
     origin-status=paraphrase -->

The reference model for [[VER-DIFF-001]] MUST be NEMU, consumed as the upstream
project ships it:

```text ndf:normative
form        a prebuilt shared object, dlopened by the co-simulation harness
pinned      with the design's own tree, in the ready-to-run dependency
vendored    designs/xiangshan/hw/xiangshan/ready-to-run/, at e884041b
built here  no — nothing in this project builds it from source
```

This clause carries the `model=` key, which is what binds `harness.yaml`'s
`arch-model` role for a `compute` design — the executable architecture model a
differential test is run against. Since [[D-0006]] that object is **in this
repository**, at the pin the measurement used, which is why the binding can be a
path rather than a gap.

It meets [[VER-REF-001]]'s four conditions: it is a separate emulator from the
same project rather than a second description of the same RTL; it shares no
decoder or datapath with the design; it is pinned with the tree so a divergence is
attributable; and it is the model the harness configures to the elaborated design
point.

It meets them, and since [[D-0006]] it is **here**: vendored with the design, at
`e884041b`. What is still not here is the other half of the comparison — the
simulator, which only an elaboration produces — so [[VER-DIFF-001]] remains met
*elsewhere* and cannot be re-established in this repository
([[CHR-EVID-001]], [[Q-003]], [[Q-006]]). Having the golden model and not the
model under test is a narrower gap than having neither, and it is the gap
[[Q-003]] prices.

## The pyCircuit reimplementation is not a reference model {#VER-MODEL-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=VER-REF-001
     conflicts-with=VER-MODEL-001
     origin=toolchains/pycircuit/designs/XiangShan-pyc/README.md#L1,toolchains/pycircuit/tools/build_all.py#L179
     origin-status=interpretation -->

The pyCircuit reimplementation ([[DEF-PYC-001]]) MUST NOT be used as the reference
model for any criterion in [`acceptance.md`](acceptance.md), and a run comparing
it against this design MUST NOT be reported as a conformance result.

It fails [[VER-REF-001]] on three of four conditions, and the third is the one
that matters:

1. **External** — it passes. It is an independent description, written from
   upstream's documents rather than translated from its Chisel.
2. **Independent** — it passes.
3. **Configured to the design point** — it **fails**. Its parameter set matches
   neither the configuration of record nor the pin's defaults
   ([[CFG-DIVERGE-001]]), so a differential run against it would produce
   divergences that are configuration differences wearing the costume of
   conformance failures ([[Q-002]]).
4. **Pinned** — it passes, through the pyCircuit submodule revision.

There is a fourth problem, and it is disqualifying on its own: the Verilog this
implementation has emitted was built at reduced widths — a 16-bit datapath, a
16-entry reorder buffer, two-wide decode — as a build-time convenience. Those
artifacts describe no RISC-V hart at all ([[Q-003]]).

This clause is kept although nothing in this tree depends on the
reimplementation any more ([[D-0006]] took it out of the sources and out of the
surface map, and [[DEF-PYC-001]] is deprecated with it). It is kept because the
reimplementation is still *there*, in the pinned toolchain, and it is the most
plausible thing for a future reader to reach for when they want an independent
model — so the reason it is not one is worth leaving written down.

[[VER-PARAM-001]] now compares this tree against the vendored Chisel itself,
which is a comparison between the tree and the source it projects rather than
between two descriptions of the architecture.
