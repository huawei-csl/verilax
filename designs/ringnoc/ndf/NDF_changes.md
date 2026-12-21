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

### 2026-12-21 — the verif clauses say how strongly they are checked: `gate=`

- **Author:** agent · **Commit:** this entry's
- **Scope:** `50-verification/acceptance.md` · prefixes `VER` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** the format's `gate=` key (`docs/ndf-harness` FMT-META-001),
  valued from the strength ladder HAR-FREE-002. Each value is the rung of the
  strongest stage that runs the clause's tests today, read off
  `designs/ringnoc/tests` (its README's table of what discharges each
  criterion), `designs/ringnoc/design.yaml`, `harness.yaml` and
  `hdl/scripts/conform.sh`.
- **Clauses added:** none
- **Clauses modified:** `VER-MODEL-001`, `VER-DELIV-001`, `VER-NOSTALL-001`,
  `VER-PRI-001`, `VER-STARVE-001`, `VER-LAP-001`, `VER-ROUTE-001`,
  `VER-DLK-001`, `VER-OUT-001` (`gate=simulation`: the network is replayed
  against the model cycle for cycle, every node interface, in
  `tests/test_rtl_lockstep.py`, and `tests/test_ver_out.py` runs the
  closed-loop campaign's short runs, both in the `conform-rtl`,
  `conform-synth` and `conform-pnr` legs; for `VER-NOSTALL-001`,
  `VER-PRI-001`, `VER-STARVE-001` and `VER-LAP-001` the clause's own
  assertion, directed test, bound or histogram is the model's, in the `unit`
  stage, and the implementation is held to it only through the replays;
  `VER-DELIV-001` runs without its 10⁶ flits per load and `VER-DLK-001`
  without its two-die half);
  `VER-FORMAL-001` (`gate=none`: no model check of the network exists and no
  stage would run one). Metadata only; no body, `since=` or baseline change.
- **Invalidates:** nothing measured. `scripts/ndf.py coverage` now splits this
  tree's verif clauses and the L1 contracts they verify by rung.

### 2026-12-21 — the flow's build constraints, stated as a clause

- **Author:** agent · **Commit:** this entry's
- **Scope:** `40-constraints/constraints.md`, `decisions/` · prefixes `CON`, `D` · baseline `spec-v0.1`
- **Kind:** added, decision
- **Source:** `pnr/constraint.sdc`, transcribed constraint for constraint; the user's
  decision of 2026-12-21
- **Clauses added:** `CON-BUILD-001` (the period, I/O delays and the rest of the SDC, as
  rows `scripts/ndf2constraints.py` reads), [`D-0010`](decisions/D-0010.md)
- **Invalidates:** nothing: `ndf2constraints.py --gate` reads the hand SDC as `agrees`

### 2026-12-18 — The reference instance laid out hierarchically (D-0009)

- **Author:** andri, with an agent · **Commit:** this entry's
- **Scope:** `decisions/D-0009.md` · prefix `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the flat run at `95bbbca` (record `status_ringnoc_95bbbca`), which
  stopped in clock-tree synthesis with 128 016 endpoints violating hold over a tree
  24 buffers deep; the user's instruction of 2026-12-18.
- **Clauses added:** `D-0009`. The layout is two hardened blocks, `ac_rings_VRing`
  placed four times and `ac_rings_HRing` placed twice, and a top that holds the
  eight bridges and reads the blocks' abstracts. The floorplan follows
  `ARCH-MESH-001`: horizontal rings as strips at the top and bottom, the vertical
  rings between them. Each block's node interfaces sit on the edge that faces
  their neighbour. `ring` stays a port, and D-0008's 1.0 ns holds for the first
  hardening.
- **Clauses modified:** none. `since=` not changed.
- **Invalidates:** nothing measured. The flat run left no layout.

---

### 2026-12-15 — The reference instance implemented, held to the model (D-0007, D-0008)

- **Author:** agent · **Commit:** this entry's
- **Scope:** `decisions/D-0007.md`, `40-constraints/constraints.md`, `README.md`
  (opening), `50-verification/acceptance.md` (opening) · prefixes `D` `CON` ·
  baseline `spec-v0.1`
- **Kind:** decision, added
- **Source:** this tree and the model at `c1b411a9` (its README's readings); the
  pyCircuit 6 source under `designs/ringnoc/hw/` and its tests.
- **Clauses added:** `D-0007` (the route: pyCircuit 6 written from the clauses;
  the oracle: the cycle-level model, cycle for cycle; the seven readings the RTL
  shares with the model — bridge placement, one head per inject queue, the
  I-tag's and E-tag's open rules, the turn's move order, the node interface's
  timing, the flit's fields and widths); `CON-IR-001` (the power grid's static
  and dynamic IR-drop budget, the repository's usual figures, which the `ir-em`
  stage holds a routed layout to; `since=0.1` tentative); `D-0008` (the flow
  builds against 1.0 ns until a layout measures the implementation;
  `CON-TIME-001` stays `level=tbd`).
- **Clauses modified:** `VER-MODEL-001` gains `model=` naming the cycle-level
  model as the executable oracle (its text unchanged); the README and the
  acceptance file's openings no longer say that no implementation exists. `since=` not changed.
- **Invalidates:** nothing measured before. From here an edit to a reading in
  either the model or the RTL is a lockstep mismatch until both move.

---

### 2026-12-15 — Q-004 closed by the user: a limit on outstanding requests

- **Author:** andri · **Commit:** this entry's
- **Scope:** `20-behavior/deadlock.md`, `20-behavior/bridges.md`,
  `30-interfaces/node.md`, `50-verification/acceptance.md`, `decisions/`,
  `open/Q-004.md`, `README.md` (Status) · prefixes `DLK` `RBR` `IO` `VER` `D` `Q`
  · baseline `spec-v0.1`
- **Kind:** decision, refined, added
- **Source:** the user's choice of 2026-12-15 among `Q-004`'s readings, from the
  model at `c1b411a9` (`designs/ringnoc/model/`).
- **Clauses added:** `D-0006` (reading 1′: no SWAP at RBRG-L1; requesters keep at
  most `Kout` requests outstanding); `IO-OUT-001` (the limit: `Kout = 5` on the
  reference instance, an inequality on any other); `VER-OUT-001` (the
  closed-loop campaign at `Kout`, with a control at 12).
- **Clauses modified:** `DLK-L1-001` (`level=tbd` → `must`, the counting argument;
  `origin-status=interpretation`); `DLK-FREE-001` (its proviso adds
  `IO-OUT-001`; `depends-on=` too); `RBR-L1-001` (no reserve, detection or SWAP);
  `VER-DLK-001` (the one-die traffic deadlocks, no longer an open test);
  `VER-FORMAL-001` (assumes the limit); `Q-004` closed. `since=` not changed.
- **Invalidates:** nothing measured; no implementation exists. Any agent model or
  traffic generator for this tree must now keep `Kout` (the model's closed-loop
  runs above 5 are outside the contract and stay as the evidence for it).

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
