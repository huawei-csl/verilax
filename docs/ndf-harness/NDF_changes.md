# NDF change log — `docs/ndf-harness/`

**One entry per landed change to [this tree](.), newest first.**

The protocol is the one [`../../designs/NDF.md`](../../designs/NDF.md) sets out
under **The change log**, and that file is the authority on it. In short: write
the entry in the same change as the clause edits; never edit an earlier entry
except to append a `Correction (YYYY-MM-DD):` line; name the `open/Q-*` or
`decisions/D-*` that records any divergence from a source; and treat `since=`
and any baseline bump as needing explicit human approval.

---

### 2026-10-21 — The tree starts: charter, L1 contracts, three checks

- **Author:** andri · **Commit:** this entry's
- **Scope:** the whole tree · prefixes `CHR` `DEF` `HAR` `STG` `VER` `D` `Q` ·
  baseline `spec-v0.1`
- **Kind:** added
- **Source:** `harness.yaml` (the header, `provenance:`, `verdicts:`,
  `classes:`), the README's opening, and TODO #86, #87 and #91
- **Clauses added:** `CHR-GOAL-001` `CHR-GOAL-002` `CHR-SCOPE-001`
  `CHR-SCOPE-002`; `DEF-ROLE-001` `DEF-STAGE-001` `DEF-CLASS-001` `DEF-GEN-001`;
  `HAR-PROV-001`…`005`; `HAR-VRD-001`…`003`; `HAR-CLASS-001`…`003`;
  `STG-MAP-001`…`003`; `VER-MAN-001` `VER-DES-001` `VER-REP-001`;
  `D-0001`…`D-0004`; `Q-001`
- **Clauses modified:** none. `since=0.1` on every clause is tentative, pending
  the human approval the protocol requires.
- **Invalidates:** nothing. The tree states contracts that `harness.yaml`
  already implements. Its one new finding is [[Q-001]]. Writing
  `HAR-PROV-005` also showed that `harness.yaml` has no structured owner or pin
  field for a `vendored` role. The clause asks only for what the prose already
  gives.
