# NDF — ringnoc

This folder is the **normative description** of a bufferless multi-ring
network-on-chip: rings of cross stations with no buffer on the ring path, joined
inside a die by first-level ring bridges and between dies by second-level ones,
kept free of starvation and livelock by two reservation tags and of cross-ring
deadlock by a swap.

```text
agent ─ NI ─┐            ┌─ NI ─ agent
          [XS]══ring══[XS]══ring══[XS]
             ║                     ║
          [RBRG-L1]            [RBRG-L2] ── die link ── other die
             ║
          [XS]══another ring══ …
```

It is derived from one paper and is the repository's first network
([[CHR-SRC-001]], [[D-0001]]). [[ARCH-REF-001]]'s one-die instance is
implemented in pyCircuit 6 under [`../hw/`](../hw/README.md), written from this
tree and held to the cycle-level model cycle for cycle ([[D-0007]]);
`../design.yaml` takes it through the flow.

## Authority

1. **The paper**, for every contract and mechanism it states — T. Wang, F. Feng,
   S. Xiang, Q. Li, J. Xia, "Application Defined On-chip Networks for
   Heterogeneous Chiplets: An Implementation Perspective", HPCA 2022,
   doi:10.1109/HPCA53966.2022.00091, cited as `hpca22`. It is not copied into
   this repository ([[D-0001]]).
2. **This tree**, for everything the paper does not state: every width, depth,
   threshold and tie rule, the node interface and the die link ([[D-0003]]),
   and the reference instance ([[D-0002]]). Each such fact is marked where it
   stands — "this tree's" in the clause, `origin-status=interpretation` where a
   whole clause is — or is held open under `open/`.

There is no architecture authority: a network has no programmer-visible
architecture, and the protocol it carries is outside its boundary
([[IO-PROT-001]]). The paper's measurements are reference, never contracts
([[CON-KPI-001]]).

## Layout

```text
ndf/
  ndf.yaml              manifest: ID prefixes, layers, sources, lint config
  NDF_changes.md        change log: one entry per landed change to this tree
  00-charter/           intent, boundary, source, goals, non-goals (CHR-*); glossary (DEF-*)
  10-architecture/
    topology.md         ARCH-*   rings, hops, stations, the mesh, dies, the reference instance
  20-behavior/
    cross-station.md    XS-*     bufferless path, queues, priority, ejection, swap support
    tags.md             TAG-*    starvation and livelock: the I-tag and the E-tag
    routing.md          RTE-*    delivery, ring direction, ring changes
    transactions.md     FLT-*    one flit per transaction, no order, no state
    bridges.md          RBR-*    RBRG-L1, RBRG-L2, the Tx reserve
    deadlock.md         DLK-*    deadlock freedom: detection, SWAP, exit
  30-interfaces/
    node.md             IO-*     node interface, flit fields, carried protocol, die link
  40-constraints/       CON-*, PRM-*
  50-verification/
    acceptance.md       VER-*    the oracle and what MUST be checked
  decisions/            D-* decision records (the "why")
  open/                 Q-* open questions
```

## Conventions

Identical to [`../../NDF.md`](../../NDF.md), in the 0.1 spelling. Deltas:

- **`origin=hpca22#<target>`** names where in the paper a fact comes from:
  `hpca22#4.1.2` for a section, `hpca22#fig9` for a figure, `hpca22#table4` for a
  table. `origin-status=verbatim` is used only where the clause restates the
  paper's own sentence or numbers.
- **"This tree's"** inside a clause marks one rule the tree added to a mechanism
  the paper describes, so a reader can separate the two without a second clause.
- `derived-from=` is unused: there is no file to point it at. **No groups.**

Lint this tree with:

```sh
scripts/ndf.py --design ringnoc check
```

## Status

Baseline `spec-v0.1`, `status=draft` throughout, written in one pass on
2026-12-07.

What is genuinely unsettled, in the order it matters:

- **Deadlock inside a die** ([[DLK-L1-001]], [[D-0006]]). The paper resolves
  cross-ring deadlock only at RBRG-L2, and a cycle-level model of the reference
  instance ([`../model/`](../model/README.md)) deadlocks at one RBRG-L1. The user
  chose a limit on outstanding requests per requester ([[IO-OUT-001]], `Kout = 5`
  at the defaults) over SWAP at every RBRG-L1; the argument for it is a count, and
  [[VER-FORMAL-001]]'s proof under the limit is still owed.
- **The tags' missing rules** ([[Q-002]], [[Q-010]]). Their contracts are stated
  ([[TAG-LIVE-001]]), but not their bounds. The paper's one-lap claim is a
  `should`, by the user's choice of one reservation per queue ([[D-0004]]), and
  whether its unmarked fallback can starve a flit is open.
- **Numbers.** Flit width ([[Q-001]]), every depth and threshold ([[Q-006]]) and
  the clock target ([[Q-007]], [[CON-TIME-001]] at `level=tbd`) are defaults or
  holes.
- **What the traffic is** ([[Q-005]]): message classes. Flows between
  responders stay on one horizontal ring ([[D-0005]]).
