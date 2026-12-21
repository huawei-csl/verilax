# NDF — fir10ghz: the 6-Tap Fixed-Point Systolic FIR, driven to 10 GHz

**This tree is a fork.** It was copied from [`../../fir/ndf/`](../../fir/ndf/README.md)
at commit `605c58a` on 2026-10-20 to carry the user's goal of a 100 ps period
with latency up to 25 cycles ([[D-0016]], TODO #130); on 2026-10-20 the user
moved the target to **181.8 ps (5.5 GHz)**, the name kept as history ([[D-0018]]), and on
2026-10-21 to **166.7 ps (6 GHz)** ([[D-0020]], [[D-0025]]), and on 2026-10-23 to
**153.8 ps (6.5 GHz)** ([[D-0026]], [[D-0027]]), and on 2026-10-26 to **140 ps
(7.14 GHz)** ([[D-0028]], [[D-0029]]), and on 2026-10-27 to **137 ps (7.30 GHz)**,
the fastest it met then ([[D-0030]]), and on 2026-10-28 to **113 ps (8.85 GHz)**,
the fastest the chain retimed one cycle a cell met, latency sixteen
([[D-0031]]). Judged since 2026-12-15 against its measured noise floor
([`../noise.yaml`](../noise.yaml)), 113 ps's slack is inside it and is not a
closure; 118 ps is the period that closes outside it ([`../ITERATIONS.md`](../ITERATIONS.md), I15g). At the fork it states
exactly what `fir` states — 250 ps, latency three — and it moves only by
measured steps, each recorded in [`../ITERATIONS.md`](../ITERATIONS.md).
[[D-0001]]…[[D-0015]] and the change log before its first entry are `fir`'s
history, kept as this tree's.

This folder is the **complete normative description** of a fixed-point FIR filter
implemented as a 1-D systolic multiply-accumulate chain: six taps, `int8` samples,
`int8` coefficients, an `int32` result, one sample in per clock, forever.

```text
y[n] = SUM over k = 0..5 of c[k] * x[n-k]
```

There is no processor here, no memory, no bus, and no instruction set. It is the
smallest tree under [`../../`](../../README.md) and it is meant to be read first:
the whole refinement ladder from intent to mechanism fits in a few files, so the
NDF conventions are visible without a microarchitecture wrapped around them.

## Authority — this tree *is* the design

As with [`../../rv32i/`](../../rv32i/ndf/README.md), there is no source design
document and no RTL: the clauses are the design. Unlike that tree there is also
no external architecture authority, because a dataflow block has no
programmer-visible architecture to conform to ([[CHR-SCOPE-002]]). Nothing
outside this tree is normative for it.

What replaces an ISA as the thing to be correct against is **arithmetic**. The
transfer function above is exact integer arithmetic, and the tree's central
contract is that the hardware computes exactly it — no rounding, no truncation,
no saturation, and provably no overflow ([[FIR-EXACT-001]], [[FIR-RANGE-001]]).
Where a filter of this shape is usually specified with an error bound, this one
is specified with an equality, and the range clause proves the equality is
representable.

## Layout

```text
ndf/
  ndf.yaml              manifest: ID prefixes, layers, sources, lint config
  NDF_changes.md        change log: one entry per landed change to this tree
  00-charter/           scope, goals, non-goals (CHR-*), glossary (DEF-*)
  10-architecture/
    chain.md            ARCH-*, MAC-*   the chain and the cell it repeats
  20-behavior/
    filter.md           FIR-*    transfer function, latency, exactness, reset
  30-interfaces/
    streaming.md        IO-*     the sample stream and the coefficient load
  40-constraints/       CON-*, PRM-*
  50-verification/
    acceptance.md       VER-*    what MUST be checked, one criterion per contract
    model.md            VER-*    what does the checking — the golden model,
                                 the cycle reference, the stimulus vocabulary
  decisions/            D-* decision records (the "why")
  open/                 Q-* open questions and tracked holes
```

## Conventions

Identical to [`../../NDF.md`](../../NDF.md). `derived-from=` and `origin=`
are both unused: there is no source to point them at. **No groups.**

Lint this tree with:

```sh
scripts/ndf.py --design fir10ghz check
```

## Status

Baseline `spec-v0.1`, `status=draft` throughout, and no `level=tbd` clause since
2026-09-18.

The contract that is genuinely unsettled is what happens to the sample stream
across a coefficient change ([[IO-COEF-002]], [[Q-001]]): the transposed structure
holds partial sums computed with the old coefficients, so a mid-stream load
produces a defined window of mixed outputs rather than a clean switch. The tree
states the window precisely instead of forbidding the case.

The tree also states a clock period now — 500 ps, [[CON-TIME-001]], against the
technology [[CON-TECH-001]] names — where it stated ⟨TBD⟩ before. That closed
[[Q-005]] and opened [[Q-010]], which is a question about a *measurement* rather
than about the filter: the closure has a 3 % margin, one corner and no power
figure. Nothing behavioural moved to reach the period, which is the property
[[D-0009]] chose it for.
