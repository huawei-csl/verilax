# NDF — Minimal RV32I Core

This folder is the **complete normative description** of a minimal RV32I core:
one hart, RV32I base integer instruction set and nothing else, single-cycle,
Harvard, with no CSRs, no traps, no interrupts and no privilege modes.

## Authority — this tree *is* the design

A tree under [`../../`](../../README.md) may project a design that exists
somewhere else — [`cva6-ara/`](../../cva6-ara/ndf/README.md) projects
the SoC workspace's RTL. This tree projects nothing. There is no source design document
behind it and no RTL in front of it; the clauses are the design, and a
disagreement between a clause and any future implementation is a defect in the
implementation.

That changes what the authority order means here:

1. **The RISC-V Unprivileged ISA, RV32I base, version 2.1** — external and
   normative. It owns instruction semantics, encodings, and the register model.
   A clause here MUST NOT redefine any of it. Where this core does something the
   ISA permits an implementation to choose, the clause says which choice and
   cites the ISA licence for it; where it does something the ISA does *not*
   permit, [[ISA-DEV-001]] declares it as a deviation rather than burying it.

   That document is **copied into this repository**, at
   [`docs/rv32i_v2.1/`](../../../docs/rv32i_v2.1/README.md): the RV32I chapter,
   the Introduction chapter it depends on, and the encoding listing, pinned at
   published version `v20260120`. Every `origin=` in this tree resolves into
   that copy, so "the ISA permits this" is a checkable claim rather than a
   remembered one.
2. **This tree**, for everything else — microarchitecture, ports, timing, the
   things the ISA deliberately leaves to an implementation.

There is no third level. Nothing here is a tie-breaker against a source document
because there is no source document.

## What "minimal" means, and what it costs

The design point is the floor of a *useful* processor: it runs compiled RV32I
code, and it removes everything the base ISA does not require to do that. In
particular it has **no `Zicsr`, no counters, no trap or interrupt mechanism, and
no privilege architecture at all** ([[CHR-SCOPE-002]]). That is not free, and the
tree is required to say what it costs rather than to present it as a clean
simplification:

- there is nowhere for an exception to go, so the conditions the privileged
  architecture would turn into traps — misaligned data access, misaligned jump
  target, `ECALL`, `EBREAK` — halt the core instead ([[EXEC-HALT-001]]);
- no counters means no `rdcycle` / `rdtime` / `rdinstret`, so software cannot
  time itself ([[ISA-DEV-002]]);
- it conforms to no RISC-V *profile*, only to the RV32I base instruction set
  ([[ISA-CONF-001]]).

Saying that plainly is most of the reason this tree is interesting. A minimal
design is easy to specify and easy to over-claim.

## Self-contained: the ISA is restated here, not referred to

This tree states the RV32I base **in full** — every encoding, every immediate,
every instruction's semantics — so that an implementation can be built from
`designs/rv32i/` alone, with the manual closed. That is a deliberate change from
how a conformance claim is usually written, and it costs something: the same
facts now exist in two places, and a clause that drifts from
[`docs/rv32i_v2.1/`](../../../docs/rv32i_v2.1/README.md) is a defect in the
clause. What it buys is that no reader has to guess which of two documents is
being relied on for a given bit.

Four clauses carry the restated ISA and are where a drift would show first:

| Clause | Restates |
|---|---|
| [[ENC-FMT-001]] | instruction length, `IALIGN`, the six instruction formats |
| [[ENC-IMM-001]] | how each format's immediate is assembled and sign-extended |
| [[ENC-MAP-001]] | opcode, `funct3` and `funct7` for all 40 instructions |
| [[EXEC-INT-001]] | what each integer computational instruction computes |

## Layout

```text
ndf/
  ndf.yaml              manifest: ID prefixes, layers, sources, lint config
  NDF_changes.md        change log: one entry per landed change to this tree
  00-charter/           scope, goals, non-goals (CHR-*), glossary (DEF-*)
  10-architecture/
    core.md             ARCH-*, CORE-*   topology, ports, register file, PC
  20-behavior/
    execution.md        EXEC-*   the execution contract, halt conditions
    instructions.md     EXEC-*   what each instruction computes
    memory.md           MEM-*    the instruction and data ports
  30-interfaces/
    encoding.md         ENC-*    formats, immediates, the opcode map
    isa.md              ISA-*    RV32I conformance surface and declared deviations
  40-constraints/       CON-*, PRM-*
  50-verification/
    acceptance.md       VER-*    what MUST be checked, one criterion per contract
    model.md            VER-*    what does the checking — the golden model,
                                 the event stream, the corpus contract
  decisions/            D-* decision records (the "why")
  open/                 Q-* open questions and tracked holes
```

## Conventions

Identical to [`../../NDF.md`](../../NDF.md), with one addition of this
tree's own. A clause that restates the ISA cites it
twice: `origin=rv32i-v2.1#<target>` names the passage, and
`derived-from=docs/rv32i_v2.1/<file>#<target>` names the file, which the linter
resolves as a path. The three target shapes are tabulated in
[`docs/rv32i_v2.1/README.md`](../../../docs/rv32i_v2.1/README.md). Two chapters
are cited but deliberately not copied — `riscv-unpriv-v20260120#zicntr` and
`#rvwmo` — because the design excludes what they describe. **No groups** — the
core has no optional feature layer.

Lint this tree with:

```sh
scripts/ndf.py --design rv32i check
```

## Status

Baseline `spec-v0.1`, `status=draft` throughout. The refinement ladder is
complete: every L1 contract has either an L2 mechanism or an explicit reason not
to need one. Open design-space parameters ([[PRM-PIPE-001]] and the options
coupled to it) are the deliberate holes — the single-cycle choice is the one
decision most likely to be revisited, and the tree is written so that revisiting
it changes `CON-*` and `PRM-*` clauses rather than the execution contract.
