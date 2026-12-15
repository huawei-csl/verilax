# NDF change log — `designs/ringnoc/ndf/`

**One entry per landed change to [this tree](.), newest first.**

The protocol is the one [`../../NDF.md`](../../NDF.md) sets out under
**The change log**, and that file is the authority on it — read it there rather
than having it restated here. In short: write the entry in the same change as
the clause edits; never edit an earlier entry except to append a
`Correction (YYYY-MM-DD):` line; name the `open/Q-*` or `decisions/D-*`
that records any divergence from a source; and treat `since=` and any baseline
bump as needing explicit human approval.

---

### 2026-12-15 — Q-004 and Q-010 get the model's evidence

- **Author:** agent · **Commit:** this entry's
- **Scope:** `open/Q-004.md`, `open/Q-010.md`, `README.md` (Status) · prefixes
  `Q` · baseline `spec-v0.1`
- **Kind:** question
- **Source:** the cycle-level model `designs/ringnoc/model/` at `c1b411a9` and
  its campaign's records (`designs/ringnoc/model/results/`).
- **Clauses added:** none.
- **Clauses modified:** none. `Q-004` and `Q-010` each gain a dated evidence
  note and stay open; the README's Status bullet on deadlock inside a die says
  what the model found. `since=` not changed.
- **Invalidates:** nothing measured before; this is the tree's first evidence.

---

### 2026-12-15 — Q-003 and Q-009 closed by the user; Q-010 opened

- **Author:** andri · **Commit:** this entry's
- **Scope:** `10-architecture/topology.md`, `20-behavior/tags.md`,
  `20-behavior/routing.md`, `40-constraints/constraints.md`,
  `50-verification/acceptance.md`, `decisions/`, `open/`, `README.md` · prefixes
  `ARCH` `TAG` `RTE` `PRM` `VER` `D` `Q` · baseline `spec-v0.1`
- **Kind:** decision, question, refined
- **Source:** the user's review of 2026-12-15.
- **Clauses added:** `D-0004` (one E-tag reservation, an unmarked fallback,
  one lap a `should`: Q-003's option 1), `D-0005` (responders that talk share a
  horizontal ring: Q-009's option 1), `Q-010` (can a flit deflected unmarked
  circle for ever?).
- **Clauses modified:** `ARCH-PLACE-001` (a MUST placing responders that address
  one another on one horizontal ring, and a MUST NOT on the rest);
  `ARCH-REF-001` (each responder addresses only its own ring); `RTE-TURN-001`
  (the two-change case is excluded, not open); `VER-DELIV-001` and
  `VER-ROUTE-001` (drive only pairs that may address one another);
  `TAG-LIVE-001`, `TAG-LAP-001`, `TAG-E-001`, `PRM-QD-001`, `VER-STARVE-001`,
  `VER-LAP-001` (citations moved from Q-003 to D-0004 and Q-010; no level or
  number changed). `Q-003` and `Q-009` closed in place; `Q-004` notes that the
  user asks for VER-DLK-001's evidence before choosing, and stays open.
  `since=` not changed on any clause.
- **Invalidates:** nothing measured; there is no model or implementation yet.

### 2026-12-07 — The tree, from the paper

- **Author:** agent · **Commit:** this entry's
- **Scope:** the whole tree · prefixes `CHR` `DEF` `ARCH` `XS` `TAG` `RTE` `FLT`
  `RBR` `DLK` `IO` `CON` `PRM` `VER` `D` `Q` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** Wang et al., "Application Defined On-chip Networks for
  Heterogeneous Chiplets: An Implementation Perspective", HPCA 2022,
  doi:10.1109/HPCA53966.2022.00091, §§ 2–5, Tables 4, 5, 7, Figs. 6–9; this tree
  for every rule and number the paper does not give ([[D-0001]]).
- **Clauses added:** every clause in the tree; decisions `D-0001` (the source,
  cited and not copied), `D-0002` (the reference instance), `D-0003` (node
  interface and die link); questions `Q-001` to `Q-009`. `since=0.1` on all of
  them, as for a new tree.
- **Invalidates:** nothing; there is no implementation, model or measurement of
  this design.
