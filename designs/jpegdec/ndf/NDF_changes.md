# NDF change log — `designs/jpegdec/ndf/`

**One entry per landed change to [this tree](.), newest first.** The protocol is
the one [`../../NDF.md`](../../NDF.md) sets out under **The change log**.

---

### 2026-12-21 — the verif clauses say how strongly they are checked: `gate=`

- **Author:** agent · **Commit:** this entry's
- **Scope:** `50-verification/acceptance.md` · prefixes `VER` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** the format's `gate=` key (`docs/ndf-harness` FMT-META-001),
  valued from the strength ladder HAR-FREE-002. Each value is the rung of the
  strongest stage that runs the clause's tests today, read off
  `designs/jpegdec/tests` (its `conftest.py` markers), the surface map
  `tests/data/ndf_rtl_surface.yaml`, `hdl/scripts/conform.sh` and
  `harness.yaml`'s `unit`, `params` and `conform-*` stages.
- **Clauses added:** none
- **Clauses modified:** `VER-GOLD-001`, `VER-ERR-001`, `VER-RATE-001`,
  `VER-SIG-001` (`gate=simulation`: `test_rtl_golden.py` and
  `test_rtl_errors.py` drive the artifact through `jpegdec_sim.py` and run in
  the `conform-rtl`, `conform-synth` and `conform-pnr` legs;
  `test_rtl_ports.py` is `needs_rtl`, the `conform-rtl` leg);
  `VER-IDCT-001`, `VER-XDEC-001`, `VER-STREAM-001` (`gate=unit`: their tests
  in `test_model.py` need no artifact and run in the `unit` stage);
  `VER-TIME-001` (`gate=unit`: of the clause, only the SDC's period equal to
  `CON-TIME-001` is checked by a stage on the ladder, `test_params.py` in the
  `unit` stage and the surface row in `params`; the routed layout's slack is
  `pnr`'s, which the ladder does not rank). Metadata only; no body, `since=`
  or baseline change.
- **Invalidates:** nothing measured. `scripts/ndf.py coverage` now splits this
  tree's verif clauses and the L1 contracts they verify by rung.

### 2026-12-15 — the user confirms the hardware decisions D-0006 to D-0012

- **Author:** andri · **Commit:** this entry's
- **Scope:** `decisions/`, `open/Q-001.md`, `README.md` · prefixes `D` `Q` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user's review of 2026-12-15.
- **Clauses added:** none.
- **Clauses modified:** `D-0006`, `D-0007`, `D-0008`, `D-0010`, `D-0011`,
  `D-0012` (the "awaiting the user's review" note becomes "confirmed by the
  user"; the substance is unchanged); `D-0009` (its supersession by `D-0012`
  confirmed); `Q-001` (a correction line). `status=` stays `draft`, as on every
  record in the tree; `since=` not changed.
- **Invalidates:** nothing. No clause, number or implementation moves.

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

### 2026-12-09 — the clock moves to 2500 ps, where place and route measured the structure

- **Author:** agent · **Commit:** this entry's
- **Scope:** `40-constraints/constraints.md`, `decisions/`, `open/Q-001.md` · prefixes `CON` `D` `Q` · baseline `spec-v0.1`
- **Kind:** decision, superseded, refined
- **Source:** the place-and-route run at 1000 ps: worst slack -933 ps after
  global routing, every failing endpoint in the pass unit's first stage.
- **Clauses added:** `D-0012`.
- **Clauses superseded:** `D-0009` by `D-0012` — an agent's decision replaced by
  another, both awaiting the user's review; the supersession is the agent's,
  not confirmed.
- **Clauses modified:** `CON-TIME-001` (1000 ps -> 2500 ps, I/O delays 200 ->
  500 ps; the note on the longest path is the measurement now). `since=` not
  changed. `Q-001` gains a correction line.
- **Invalidates:** every synthesis and place-and-route result at 1000 ps,
  `pnr/constraint.sdc` and `design.yaml`'s `clock-ns`, which move with it.
  `CON-RATE-001`'s cycle bound does not move.

### 2026-12-09 — the hardware: interfaces, refusal, sizes, rate and clock, structure, the transform's width

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/`, `20-behavior/decoding.md`, `30-interfaces/`, `40-constraints/`, `50-verification/acceptance.md`, `decisions/`, `open/`, `README.md` · prefixes `ARCH` `DEC` `IO` `CON` `VER` `D` `Q` · baseline `spec-v0.1`
- **Kind:** decision, added, refined, question
- **Source:** this tree. Six decisions made by an agent so that the design could
  be taken to GDS, each marked as awaiting the user's review:
  [`D-0006`](decisions/D-0006.md) interfaces, [`D-0007`](decisions/D-0007.md)
  refused streams, [`D-0008`](decisions/D-0008.md) image and table sizes,
  [`D-0009`](decisions/D-0009.md) rate and clock, [`D-0010`](decisions/D-0010.md)
  structure, [`D-0011`](decisions/D-0011.md) the coefficient range. T.81
  Tables F.1 and F.2 for the two symbol alphabets.
- **Clauses added:** `DEF-MARK-001`, `DEF-JPEG-001`; `ARCH-FE-001`, `ARCH-XF-001`, `ARCH-RESET-001`;
  `IO-IN-001`, `IO-OUT-001`, `IO-STAT-001`; `CON-TECH-001`, `CON-RATE-001`,
  `CON-SIZE-001`; `DEC-RANGE-001`, `DEC-ERR-001`; `VER-ERR-001`,
  `VER-RATE-001`, `VER-SIG-001`, `VER-TIME-001`; `D-0006` to `D-0011`.
- **Clauses modified:** the four placeholders written — `ARCH-TOP-001`,
  `IO-SIG-001`, `CON-TIME-001` and `VER-GOLD-001` go from `level=tbd` to
  `must`. `DEC-SCOPE-001` (table sizes and the coefficient range join the
  boundary; what happens to a stream outside it is now `DEC-ERR-001`'s);
  `DEC-IDCT-001` (its note on width points at the range);
  `VER-STREAM-001` (refuses the new out-of-boundary cases, and accepts the
  bound itself). `since=` not changed; no baseline bumped.
- **Questions:** [`Q-001`](open/Q-001.md) closed, item by item.
- **Invalidates:** the golden model's boundary: it now refuses a DC table of
  more than 12 symbols, an AC table of more than 162, and a dequantised
  coefficient outside -2048..2047, and its tests say so. No implementation
  existed.

### 2026-12-08 — the user's review: the inverse DCT becomes the one a common decoder computes

- **Author:** agent · **Commit:** this entry's
- **Scope:** `20-behavior/decoding.md`, `50-verification/`, `00-charter/charter.md`, `decisions/`, `open/` · prefixes `DEC` `VER` `CHR` · baseline `spec-v0.1`
- **Kind:** decision, superseded, refined, added, question
- **Source:** the user's review of 2026-12-08. [`D-0001`](decisions/D-0001.md)
  and [`D-0003`](decisions/D-0003.md) confirmed as written;
  [`D-0002`](decisions/D-0002.md) not confirmed and superseded by
  [`D-0004`](decisions/D-0004.md); [`D-0005`](decisions/D-0005.md) answers
  item 6 of [`Q-001`](open/Q-001.md). The transform: Loeffler, Ligtenberg and
  Moschytz, ICASSP 1989, with the scaling and rounding of the Independent JPEG
  Group's slow integer inverse DCT (`origin=ijg-jpeg#jidctint`, paraphrase).
- **Clauses added:** `VER-XDEC-001`, `D-0004`, `D-0005`.
- **Clauses superseded:** `D-0002` by `D-0004`, by the user's choice.
- **Clauses modified:** `DEC-IDCT-001` — the whole arithmetic: a factored pass
  with twelve multipliers and shifts of 11 and 18, in place of a matrix with
  shifts of 11 and 15. The same anchor, because it is the same obligation with
  a different answer; `since=` not changed, and no baseline was bumped —
  nothing had been built on the old answer. `CHR-SCOPE-002` (agreement with
  that decoder is now an equality); `VER-IDCT-001` (twelve constants; mean
  difference below 0.27); `VER-MODEL-001` (what another decoder is).
- **Questions:** [`Q-001`](open/Q-001.md) stays open; item 6 struck, item 7
  added — how wide the transform's arithmetic must be.
- **Invalidates:** every sample the model produced before this change that had
  a non-zero AC coefficient, and the "within one level, 2 to 6 % differing"
  comparison recorded on 2026-12-07, which described the old transform. The
  model's transform and three of its tests were rewritten in this change. No
  implementation existed.

### 2026-12-07 — tree opened at `spec-v0.1`: the decoding process, and placeholders for the hardware

- **Author:** agent · **Commit:** this entry's
- **Scope:** the whole tree · prefixes `CHR` `DEF` `ARCH` `DEC` `IO` `CON` `VER` `D` `Q` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** ITU-T T.81 Annexes A, B, C and F for the stream and the decoding
  process (`origin=` on each restating clause); this tree for the boundary, the
  integer inverse DCT ([`D-0002`](decisions/D-0002.md)) and the output
  ([`D-0003`](decisions/D-0003.md)).
- **Clauses added:** `CHR-INTENT-001`, `CHR-SCOPE-001`, `CHR-SCOPE-002`, `DEF-DCT-001`;
  `DEC-SCOPE-001`, `DEC-PROC-001`, `DEC-HUFF-001`, `DEC-COEF-001`, `DEC-DC-001`,
  `DEC-ZZ-001`, `DEC-IDCT-001`, `DEC-OUT-001`; `VER-MODEL-001`, `VER-IDCT-001`,
  `VER-STREAM-001`; four `level=tbd` placeholders, `ARCH-TOP-001`, `IO-SIG-001`,
  `CON-TIME-001`, `VER-GOLD-001`; `D-0001` to `D-0003`; `Q-001`.
- **Clauses modified:** none. Every clause carries `since=0.1` and `status=draft`.
- **Invalidates:** nothing — there was no prior state.
