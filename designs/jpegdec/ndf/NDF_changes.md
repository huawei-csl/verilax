# NDF change log — `designs/jpegdec/ndf/`

**One entry per landed change to [this tree](.), newest first.** The protocol is
the one [`../../NDF.md`](../../NDF.md) sets out under **The change log**.

---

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
