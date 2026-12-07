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
