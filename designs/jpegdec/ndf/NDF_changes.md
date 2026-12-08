# NDF change log — `designs/jpegdec/ndf/`

**One entry per landed change to [this tree](.), newest first.** The protocol is
the one [`../../NDF.md`](../../NDF.md) sets out under **The change log**.

---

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
