# NDF change log — `designs/aes/ndf/`

**One entry per landed change to [this tree](.), newest first.**

The protocol is the one [`../../NDF.md`](../../NDF.md) sets out under
**The change log**, and that file is the authority on it. In short: write the
entry in the same change as the clause edits; never edit an earlier entry except
to append a `Correction (YYYY-MM-DD):` line; name the `open/Q-*` or
`decisions/D-*` that records any divergence from a source; and treat `since=`
and any baseline bump as needing explicit human approval.

---

### 2026-12-07 — tree created at `spec-v0.1`

- **Author:** agent · **Commit:** this entry's
- **Scope:** the whole tree · prefixes `CHR` `DEF` `ARCH` `AES` `KEY` `IO` `CON` `VER` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** FIPS 197 §3.1, §3.4, §4, §5.1, §5.2 and Appendices A.1, B and C.1
  for the cipher clauses (`origin=` on each); this tree for the rest
  ([`D-0001`](decisions/D-0001.md), [`D-0002`](decisions/D-0002.md),
  [`D-0003`](decisions/D-0003.md)).
- **Clauses added:** all of them — manifest, README, charter and glossary,
  architecture, behaviour, interface, constraints, verification, three decision
  records and three open questions ([`Q-001`](open/Q-001.md),
  [`Q-002`](open/Q-002.md), [`Q-003`](open/Q-003.md)).
- **Clauses modified:** none. Every clause carries `since=0.1` and
  `status=draft`; the baseline is the tree's first, not a bump, so no approval
  to bump was needed.
- **Invalidates:** nothing — there was no prior state.
