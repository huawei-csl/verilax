# NDF change log — `docs/ndf-harness/`

**One entry per landed change to [this tree](.), newest first.**

The protocol is the one [`../../designs/NDF.md`](../../designs/NDF.md) sets out
under **The change log**, and that file is the authority on it. In short: write
the entry in the same change as the clause edits; never edit an earlier entry
except to append a `Correction (YYYY-MM-DD):` line; name the `open/Q-*` or
`decisions/D-*` that records any divergence from a source; and treat `since=`
and any baseline bump as needing explicit human approval.

---

### 2026-10-21 — The L2 shape of every manifest entry, after a clean-room rebuild

- **Author:** andri · **Commit:** this entry's
- **Scope:** `30-interfaces/` (new), `00-charter/charter.md`, `20-behavior/provenance.md`,
  `50-verification/acceptance.md`, `decisions/D-0005.md`, `open/Q-002.md`, `ndf.yaml` ·
  prefixes `HAR` `STG` `DES` `VER` `D` `Q` · baseline `spec-v0.1`
- **Kind:** added, refined, decision, question, manifest
- **Source:** a clean-room rebuild of the harness from this tree alone. It found 38
  facts reproduced, 52 underdetermined and 45 dangling, which [[D-0005]] records.
  Also the field legends in `harness.yaml` (`stages:` and `artifacts:` headers),
  `bindings:`, `scripts/harness.py` (`SHELL_VARS`, `RUNNERS`, `KINDS`, `WHENS`, `check`),
  and `scripts/design.py` (`problems`).
- **Clauses added:** `HAR-ROLE-001` `HAR-BIND-001`…`003` `HAR-GEN-001`;
  `STG-STAGE-001`…`004` `STG-ART-001` `STG-ART-002`; `DES-MAN-001` `DES-FLOW-001`
  `DES-HAR-001`; `VER-SCHEMA-001`; `D-0005`; `Q-002` `Q-003`
- **Clauses modified:** `CHR-GOAL-001` (the body now says it is an unmet L0 intent and
  points to the measure; still `level=must`, per [[D-0005]]); `HAR-PROV-005` (it named
  ASAP7 as an example of a vendored role and `arch-model` as the only one; ASAP7 is now
  named as vendored but not a role). Neither `since=` moved.
- **Second rebuild:** run again over this change, the clean-room test found 52
  facts reproduced (up from 38), 71 decisions underdetermined (up from 52: more
  shape surfaced more choices) and 40 references dangling (down from 45). It
  also listed 11 contradictions. Fixed in this change: `STG-MAP-003`'s "skips
  silently" against `CHR-GOAL-002`; "exactly these fields" over tables with
  `optional` rows (`HAR-ROLE-001` `HAR-GEN-001` `STG-STAGE-001` `STG-ART-001`);
  `HAR-BIND-001`'s "first wins" next to `HAR-BIND-002`; a TODO number;
  "all three" over four criteria; and whether naming an entry counts as
  listing it (`CHR-SCOPE-002`). Recorded as questions: `classes:` against
  `optional:` (folded into [[Q-002]]), and `report` counting a vendored role as
  a gap ([[Q-003]]), which is a real disagreement between `HAR-PROV-005` and
  `scripts/harness.py`.
- **Manifest:** prefix `DES` registered.
- **Invalidates:** nothing published. The new test
  `scripts/tests/test_harness_ndf_schema.py` now fails on a `harness.yaml` key that no
  clause names, so adding a field means adding its row to a table here.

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
