# NDF — XiangShan Kunminghu at MinimalConfig

This folder is the **normative microarchitecture projection** of XiangShan's
Kunminghu core as this project has it: the Chisel at pin `a355c552`, elaborated
at `CONFIG=MinimalConfig`, measured once on CoreMark. It describes how that
elaboration implements RV64GCVH; it is not a parallel ISA specification, and it
is **not** a specification of the Kunminghu core as the upstream project ships
it.

## What this tree is a projection *of*

The design of record is one configuration, and it is not the famous one:

```text
XiangShan   pin a355c552, branch kunminghu-v3, 2026-09-01
config      MinimalConfig(n = 1)        NOT the generator's default
core        8-wide decode / rename / commit over a 48-entry reorder buffer
registers   integer 64, floating-point 64, vector 160, v0 22, vl 32
queues      load 24, store 32, store buffer 4, issue queue 10 per queue
caches      L1I 16 KB, L1D 32 KB, L2 128 KB inclusive, OpenLLC 4 MB
measured    1.389 instructions per cycle, CoreMark workload, 1 iteration, rv64gc -O2
```

`DefaultConfig` — the full Kunminghu core — differs at nearly every row and has
never been elaborated in this project. Clauses that would be true of *any*
XiangShan at *any* configuration belong upstream, not here; clauses here state
what **this configuration** fixes ([[CHR-SCOPE-002]], [[CHR-SCOPE-003]]).

## Authority

1. **Architecture authority — external and normative.** The RISC-V unprivileged
   ISA, the "V" vector extension v1.0, and the privileged architecture including
   the hypervisor extension. These own programmer-visible state, instruction
   semantics, legality, faults and memory ordering. This tree does not redefine
   them; it states which of them this elaboration carries ([[ISA-BASE-001]]).
2. **Microarchitecture authority — the configuration and parameter sources**
   listed under `sources.authoritative` in [`ndf.yaml`](ndf.yaml), at pin
   `a355c552`. The Chisel is the design; the prose describing it is not.

   Those sources are **vendored here**, under [`../hw/`](../hw/README.md): the
   OpenXiangShan submodule at its pin, with the nested trees the clauses cite,
   the co-simulation harness and the prebuilt golden model. What a clause cites,
   a reader can open. [[D-0006]] is that decision and [[D-0003]] is what it
   superseded.

   Vendoring alone did **not** make the design buildable. Since [[D-0007]] the
   Mill/Scala/firtool toolchain is installed by `hdl/scripts/chisel-toolchain.sh`
   and the design is elaborated here, as the source step of `synth`. The clauses
   still state what the pinned source *configures*; three of them were settled
   by reading what the elaboration *built* ([[D-0007]]).
3. **Reference only — the measurement.** The campaign that produced every number
   in `40-constraints/` is reference and never authority: **a run cannot overrule
   the configuration that produced it** ([[D-0005]]).

**Two parameter sets answer to one name, and this is not a detail.**
`MinimalConfig` and the pin's own defaults disagree on the reorder buffer by a
factor of seven and on the load queues by a factor of five.
[[CFG-DIVERGE-001]] tabulates the spread, and since [[D-0006]] **both of its
columns are re-read out of the Chisel on every run** ([[VER-PARAM-001]]). Anyone
reading a XiangShan number without its configuration string is reading an
unidentified machine.

## Citing the source: `origin=`, not `derived-from=`

Every substantive source this tree reads is outside this repository, so
`derived-from=` — which resolves against this repository — would point at
nothing in a fresh clone. Clauses cite sources with the project-qualified
`origin=` key ([[D-0004]]):

```text
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=BE-RENAME-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L103
     origin-status=verbatim -->
```

- **`xiangshan:`** — the OpenXiangShan tree at pin `a355c552`. Authoritative, and
  since [[D-0006]] it resolves under
  [`../hw/xiangshan/`](../hw/README.md) — the qualifier is kept because it marks
  a fact as *upstream's at a pin* rather than this repository's, which is the
  distinction [[CHR-SCOPE-002]] is built on.
- **`soc-workspace:`** — the repository that ran the measurement. Reference only.
- **unqualified** — a path in this repository, such as the parameter reader
  [`../hw/xs_params.py`](../hw/xs_params.py).

`origin-status=` grades the distance: `verbatim` (the source states exactly
this), `paraphrase` (restated, same content), `interpretation` (a human concluded
it and the source does not say it — the common case when projecting a
configuration, which fixes a contract without ever declaring one).

## Layout

```text
ndf/
  ndf.yaml              manifest: ID prefixes, layers, sources, lint config
  NDF_changes.md        change log: one entry per landed change to this tree
  00-charter/
    charter.md          CHR-*    intent, scope, the two boundaries, what was measured
    glossary.md         DEF-*    terms of art, including the ones a reader will assume
  10-architecture/
    topology.md         ARCH-*   SoC, tile, core, clock, hart, the outward bus
    configuration.md    CFG-*    the pin, how a configuration is selected, cde's
                                 precedence rule, and the three-way parameter spread
  20-behavior/
    frontend.md         FE-*     prediction, fetch, buffering, decode
    backend.md          BE-*     rename, RAB, ROB, register files, issue, execution
    memory.md           MEM-*    load/store pipelines, queues, D-cache, TLB, L2, LLC
  30-interfaces/
    isa.md              ISA-*    RV64GCVH surface, and what the evidence covers
    soc.md              SOC-*    the simulation SoC the measurement ran on
  40-constraints/       CON-*, PRM-*
  50-verification/
    acceptance.md       VER-*    the criteria, and WHERE each one was met
    model.md            VER-*    the reference model, and the one that looks like one
  decisions/            D-* decision records (the "why")
  open/                 Q-* open questions and tracked holes
```

`10-architecture/configuration.md` is the one area with no counterpart in the
other trees here. It exists because for this design the configuration *is* a
first-class fact: the same sources elaborate two very different machines, and
which one a number belongs to is the question this tree is most often asked.

## Conventions

Identical to [`../../NDF.md`](../../NDF.md): clause = heading + `{#ID}` anchor +
`<!-- ndf: ... -->` metadata + body; `[[ID]]` cross-references; RFC-2119 keywords
only in `req`/`constraint`/`verif` clauses; `L0` intent → `L1` contract → `L2`
mechanism → `L3` executable, linked by `refines=`. Three deltas:

1. **`origin=` instead of `derived-from=`**, with two project qualifiers — stated
   above and decided in [[D-0004]].
2. **No groups.** The hypervisor extension, the vector unit and the CHI issue
   level look like optional feature layers and are not: they are selected by a
   configuration that also moves the reorder buffer, the queues and the caches,
   so there is no filtered view of this tree a reader could choose. What varies
   across configurations is stated as `PRM-*` options instead
   ([[PRM-CONFIG-001]]).
3. **`CON-*` constrains claims, not silicon.** There is no physical
   implementation of this design in this project, so this tree's constraints area
   holds no period, area or power budget. It holds the rules for reporting the one
   measurement that exists — its window, its precondition, and what may not be
   derived from it at all ([[CON-WINDOW-001]], [[CON-SAME-001]],
   [[CON-NOSIGNOFF-001]]).

Lint this tree with:

```sh
scripts/ndf.py --design xiangshan check
```

## Status

Baseline `spec-v0.1`, `status=draft` throughout. Scope is **L0/L1 across the tile
and L2 wherever the configuration pins a number**; upstream mechanisms this
configuration merely inherits are not projected, and where a contract needs one
the gap is an `open/Q-*` rather than an invented mechanism ([[CHR-SCOPE-002]],
[[D-0002]]).

Two things are genuinely unsettled, and neither is the usual kind — each is a
gap in *evidence* rather than in intent:

- **Nothing here simulates this design** ([[Q-006]]). Since [[D-0007]] it is
  elaborated here, and that elaboration settled the three clauses that were
  `level=tbd` for want of one: the D-cache's geometry ([[MEM-DC-002]], closing
  [[Q-001]]), the execution-unit mix ([[BE-EXU-001]]) and the redirect recovery
  path ([[BE-SNAP-001]]). The simulator top (`SimTop`, Verilator, DiffTest) is
  not built, so every run-based criterion is still met only elsewhere.
- **This design has no operating point** ([[Q-004]]), so seconds, energy, area
  and power are undefined for it rather than unmeasured, and
  [[CON-NOSIGNOFF-001]] forbids stating one.

Two criteria in `50-verification/` run in this repository, and both arrived with
[[D-0006]]. [[VER-PARAM-001]] re-reads all 41 parameter facts out of the vendored
Chisel and holds them against the clauses that state them — the flow's `params`
stage. And [[VER-SAME-001]]'s static half is now met here: the benchmark
[[CON-IPC-001]] measures is built from its own sources by the `fw` stage and its
instruction count checked against [[CON-SAME-001]].

Everything else is marked *elsewhere*, and that word is doing real work: it means
met, with evidence, somewhere a reader of this repository cannot re-run it.
