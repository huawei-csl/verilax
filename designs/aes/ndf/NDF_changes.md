# NDF change log — `designs/aes/ndf/`

**One entry per landed change to [this tree](.), newest first.**

The protocol is the one [`../../NDF.md`](../../NDF.md) sets out under
**The change log**, and that file is the authority on it. In short: write the
entry in the same change as the clause edits; never edit an earlier entry except
to append a `Correction (YYYY-MM-DD):` line; name the `open/Q-*` or
`decisions/D-*` that records any divergence from a source; and treat `since=`
and any baseline bump as needing explicit human approval.

---

### 2026-12-21 — the verif clauses say how strongly they are checked: `gate=`

- **Author:** agent · **Commit:** this entry's
- **Scope:** `50-verification/acceptance.md` · prefixes `VER` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** the format's `gate=` key (`docs/ndf-harness` FMT-META-001),
  valued from the strength ladder HAR-FREE-002. Each value is the rung of the
  strongest stage that runs the clause's tests today, read off
  `designs/aes/tests`, `designs/aes/design.yaml`, `harness.yaml` and
  `hdl/scripts/conform.sh`.
- **Clauses added:** none
- **Clauses modified:** `VER-GOLD-001`, `VER-STREAM-001`, `VER-RESET-001`,
  `VER-RES-001` (`gate=simulation`: their tests drive the artifact,
  `tests/test_aes_rtl.py`, in the `conform-rtl`, `conform-synth` and
  `conform-pnr` legs; the port list of `VER-RESET-001` and the register count
  of `VER-RES-001` are read off the emitted Verilog by
  `tests/test_aes_structure.py` in the `conform-rtl` leg);
  `VER-KAT-001`, `VER-SBOX-001` (`gate=unit`: the oracle's own checks,
  `tests/test_aes_model.py` and `tests/test_aes_kat.py`, need no artifact and
  run in the `unit` stage). Metadata only; no body, `since=` or baseline
  change.
- **Invalidates:** nothing measured. `scripts/ndf.py coverage` now splits this
  tree's verif clauses and the L1 contracts they verify by rung.

### 2026-12-21 — the flow's build constraints, stated as a clause

- **Author:** agent · **Commit:** this entry's
- **Scope:** `40-constraints/constraints.md`, `decisions/` · prefixes `CON`, `D` · baseline `spec-v0.1`
- **Kind:** added, decision
- **Source:** `pnr/constraint.sdc`, transcribed constraint for constraint; the user's
  decision of 2026-12-21
- **Clauses added:** `CON-BUILD-001` (the period, I/O delays and the rest of the SDC, as
  rows `scripts/ndf2constraints.py` reads), [`D-0006`](decisions/D-0006.md)
- **Invalidates:** nothing: `ndf2constraints.py --gate` reads the hand SDC as `agrees`

### 2026-12-14 — what a regeneration from the tree alone found missing

- **Author:** agent · **Commit:** this entry's
- **Scope:** `open/`, `README.md` · prefixes `Q` · baseline `spec-v0.1`
- **Kind:** questions raised
- **Source:** the clean-room regeneration of 2026-12-14: `scripts/ndf2rtl.py`
  wrote a second implementation from this tree alone, without reading
  `designs/aes/hw/` or its tests (`designs/aes/hw/regen/RECORD.md`). Each place
  it had to choose what the tree does not state became a question; no clause was
  edited to make it pass.
- **Clauses added:** [`Q-005`](open/Q-005.md) — `VER-MODEL-001` and
  `VER-KAT-001` state the oracle's independence and the corpus's home as paths,
  which a test tree under the source root cannot meet literally;
  [`Q-006`](open/Q-006.md) — the AESAVS corpus is pinned by digests the tree
  does not state; [`Q-007`](open/Q-007.md) — which eleven cycles
  `VER-RESET-001` resets in.
- **Clauses modified:** none (`README.md`'s status names the three). No
  `since=` was changed and the baseline was not bumped.
- **Invalidates:** nothing.

### 2026-12-09 — the first layouts, and the period the flow builds against

- **Author:** agent · **Commit:** this entry's
- **Scope:** `40-constraints/constraints.md`, `decisions/`, `open/Q-001.md`, `README.md` · prefixes `CON` `D` `Q` · baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** the place-and-route runs of `designs/aes/hw/` in ASAP7 at TT with
  RVT cells, on 2026-12-09 (`designs/aes/pnr/`).
- **Clauses added:** [`D-0005`](decisions/D-0005.md) — the flow's target is
  660 ps, the nearest period the implementation closes at; 380 ps does not
  close (worst path about 600 ps). `CON-TIME-001` keeps no number.
- **Clauses modified:** `CON-TIME-001` (the measured period stated beside the
  ⟨TBD⟩, as information; `level=tbd` unchanged); `Q-001` (a section with the
  measurement and what is still owed; status stays `open`). No `since=` was
  changed and the baseline was not bumped.
- **Invalidates:** the 380 ps probe in the design manifest and the SDC, both
  now 660 ps. Nothing published rests on 380 ps.

### 2026-12-09 — the power grid's IR-drop limit: CON-IR-001

- **Author:** andri · **Commit:** this entry's
- **Scope:** `40-constraints/constraints.md` · prefixes `CON` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** the user's limits of 2026-12-09 (static IR drop below 5 % and
  dynamic below 10 % of VDD), recorded as D-0038 in the harness tree
  (`docs/ndf-harness/`).
- **Clauses added:** `CON-IR-001`
- **Clauses modified:** none. `since=0.1` on the new clause; no baseline change.
- **Invalidates:** nothing measured. The `ir-em` stage now holds ORFS's static
  IR drop to this clause.

### 2026-12-09 — an implementation exists

- **Author:** agent · **Commit:** this entry's
- **Scope:** `README.md` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** `designs/aes/hw/`, written from this tree, and its suite under
  `designs/aes/tests/`.
- **Clauses added:** none.
- **Clauses modified:** none. The README's Status no longer says nothing
  implements the tree. No clause needed an edit to be implemented: the
  hardware takes every number from its clause, and the surface map
  (`designs/aes/tests/data/ndf_rtl_surface.yaml`) holds `aes_params.py` to
  them. Two choices the tree leaves open were made in the implementation and
  are recorded in `designs/aes/hw/README.md`: the S-box is a table, and the key
  step's word XORs are written as prefixes.
- **Invalidates:** nothing measured.

### 2026-12-09 — the known-answer corpus and the stimulus; a question on reset

- **Author:** agent · **Commit:** this entry's
- **Scope:** `50-verification/acceptance.md`, `open/` · prefixes `VER` `Q` · baseline `spec-v0.1`
- **Kind:** refined, question
- **Source:** NIST CAVP's AESAVS archive `KAT_AES.zip` (the four AES-128 ECB
  known-answer files, encryption sections), transcribed with its digests into
  `designs/aes/tests/data/aesavs_ecb128.tsv`; this tree for the rest.
- **Clauses added:** [`Q-004`](open/Q-004.md) — a request offered, or a result
  taken, in a reset cycle: [`IO-IN-001`](30-interfaces/block.md)'s acceptance
  condition does not read `rst`, and [`ARCH-RESET-001`](10-architecture/datapath.md)
  discards what a reset cycle would accept. Open; the harness assumes reset wins
  and asks neither case.
- **Clauses modified:** `VER-KAT-001` (item 4 is no longer owed: the corpus is
  in the repository; the sentence saying it was owed is replaced by where it is).
  No `since=` was changed and the baseline was not bumped.
- **Invalidates:** nothing measured. The oracle reproduces all 284 AESAVS
  vectors and both worked examples.

### 2026-12-08 — the user's review: a handshake on the result, two questions closed

- **Author:** agent · **Commit:** this entry's
- **Scope:** `30-interfaces/`, `10-architecture/`, `20-behavior/`, `40-constraints/`, `50-verification/`, `decisions/`, `open/` · prefixes `IO` `ARCH` `AES` `CON` `VER` · baseline `spec-v0.1`
- **Kind:** decision, superseded, refined, question
- **Source:** the user's review of the tree's three decisions and three
  questions on 2026-12-08. [`D-0001`](decisions/D-0001.md) and
  [`D-0002`](decisions/D-0002.md) confirmed as written;
  [`D-0003`](decisions/D-0003.md) not confirmed and superseded by
  [`D-0004`](decisions/D-0004.md).
- **Clauses added:** `IO-BP-001`, `D-0004`.
- **Clauses superseded:** `IO-NOBP-001` by `IO-BP-001`; `D-0003` by `D-0004`.
  Both by the user's choice; the superseded texts are kept as they stood.
- **Clauses modified:** `IO-SIG-001` (ninth signal `out_ready`, 389 bits);
  `IO-IN-001` (`in_ready` also depends on `out_valid` and `out_ready`);
  `IO-OUT-001` (`out_valid` and `ct` held until taken); `ARCH-BLOCK-001`,
  `ARCH-CTRL-001` (when `out_valid` is set and cleared); `AES-LAT-001` (first
  presented at `t + L`); `CON-RATE-001` (states `out_ready` high);
  `VER-STREAM-001` (fifth check, stalls; `verifies=` moves to `IO-BP-001`);
  `VER-RESET-001`. No `since=` was changed and the baseline was not bumped.
- **Questions closed:** [`Q-002`](open/Q-002.md) — `ct` is not gated between
  results; [`Q-003`](open/Q-003.md) — FIPS 197 stays cited. Both on the reading
  already written, so neither moves a clause beyond a sentence in `IO-OUT-001`.
  [`Q-001`](open/Q-001.md), the clock, stays open: it needs a synthesis run.
- **Invalidates:** nothing measured — no implementation exists. `CON-RES-001`
  is unchanged at 261 register bits. The golden model is unaffected: it
  computes the function, not the handshake.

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
