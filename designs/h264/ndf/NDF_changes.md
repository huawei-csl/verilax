# NDF change log — `designs/h264/ndf/`

**One entry per landed change to [this tree](.), newest first.** The protocol is
the one [`../../NDF.md`](../../NDF.md) sets out under **The change log**.

---

### 2026-12-08 — the user's review: the projection and the oracle confirmed

- **Author:** agent · **Commit:** this entry's
- **Scope:** `decisions/D-0001.md`, `README.md` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user's review of 2026-12-08.
- **Clauses added:** none.
- **Clauses modified:** `D-0001` — a confirmation note; no substance changed.
  `VER-MODEL-001` is confirmed as written: any conforming decoder, bound to the
  `ffmpeg` driver. The reference decoder the authors tested against stays
  outside the repository.
- **Invalidates:** nothing. [`Q-001`](open/Q-001.md) is untouched and open: no
  Bluespec compiler, no oracle run, no redistributable stream, no memory plan.

### 2026-12-07 — tree opened at `spec-v0.1`, projecting the sources vendored with it

- **Author:** agent · **Commit:** this entry's
- **Scope:** the whole tree · prefixes `CHR` `ARCH` `DEC` `IO` `CON` `VER` `D` `Q` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** `hw/upstream/release/mkH264.bsv`, `mkTH.bsv`, `IH264.bsv`,
  `H264Types.bsv` and `hw/upstream/readme.txt` at the pin `hw/README.md` names
  (`origin=` on each projected clause); this tree for the rule that it projects
  ([`D-0001`](decisions/D-0001.md)).
- **Clauses added:** `CHR-INTENT-001`, `CHR-SCOPE-001`, `CHR-SCOPE-002`;
  `ARCH-TOP-001`, `ARCH-MEM-001`; `DEC-PROC-001`; `IO-SIG-001`; `VER-MODEL-001`,
  `VER-PIN-001`; two `level=tbd` placeholders, `CON-TIME-001` and
  `VER-GOLD-001`; `D-0001`; `Q-001`.
- **Clauses modified:** none. Every clause carries `since=0.1` and `status=draft`.
- **Invalidates:** nothing — there was no prior state.
