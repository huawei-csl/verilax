# NDF change log — `designs/cva6-ara/ndf/`

**One entry per landed change to [this tree](.), newest first.**

The protocol is the one [`../../NDF.md`](../../NDF.md) sets out under
**The change log**, and that file is the authority on it — read it there rather
than having it restated here. In short: write the entry in the same change as
the clause edits; never edit an earlier entry except to append a
`Correction (YYYY-MM-DD):` line; name the `open/Q-*` or `decisions/D-*`
that records any divergence from a source; and treat `since=` and any baseline
bump as needing explicit human approval.

---

## 2026-12-21 — the verif clauses say how strongly they are checked: `gate=`

- **Author:** agent · **Commit:** this entry's
- **Scope:** `50-verification/acceptance.md` · prefixes `VER` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** the format's `gate=` key (`docs/ndf-harness` FMT-META-001),
  valued from the strength ladder HAR-FREE-002. Each value is the rung of the
  strongest stage that runs the clause's check today, read off
  `../design.yaml`'s `flow:` table, `harness.yaml`, `hdl/scripts/conform.sh`
  (this design's `firmware` oracle), `fw/hello_world/main.c` and
  `scripts/ndf-check.sh`.
- **Clauses added:** none
- **Clauses modified:** `VER-BOOT-001`, `VER-DIVSQRT-001` (`gate=simulation`:
  the `conform-rtl`, `conform-synth` and `conform-pnr` legs run
  `fw/hello_world` to its exit code 0 on the vendored RTL, the synthesised and
  the routed netlist; its FP32 `vfdiv`/`vfsqrt` and scalar `fdiv.s`/`fsqrt.s`
  results are compared against their exact values, which is part of
  `VER-DIVSQRT-001` — no special values, `fflags`, other formats or other
  instructions); `VER-COV-001` (`gate=unit`: the `spec` stage runs
  `scripts/ndf.py coverage`); `VER-RVV-001`, `VER-SCALAR-001`,
  `VER-DEADLOCK-001`, `VER-VFIRST-001`, `VER-COH-001`, `VER-ORD-001`,
  `VER-SYNTH-001` (`gate=none`: no reference model is wired into any stage, the
  `test-masku` and `test-vle8ff` regressions are the SoC workspace's and no
  stage runs them, no program here exercises coherence or the ordering
  interlocks, and no stage compares the simulated RTL with the synthesised
  one — `lec` is `n/a`). Metadata only; no body, `since=` or baseline change.
- **Invalidates:** nothing measured. `scripts/ndf.py coverage` now splits this
  tree's verif clauses and the L1 contracts they verify by rung.

## 2026-12-21 — CON-FREQ-001's constraint set as rows the SDC generator reads

- **Author:** agent · **Commit:** this entry's
- **Scope:** `40-constraints/constraints.md` · prefixes `CON` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** `pnr/constraint.sdc` and the SoC workspace's constraint file the clause
  already cites; no number moved.
- **Clauses modified:** `CON-FREQ-001` (its first normative block, written in the
  rows `scripts/ndf2constraints.py` reads: `clock period … on clk_i`, the 20 % I/O
  delays as 2000 ps on every input but the clock port and on every output, and the
  two false paths; the same constraints it stated, `since=` not bumped)
- **Invalidates:** nothing: `ndf2constraints.py --gate` reads the hand SDC as `agrees`

## 2026-12-09 — the power grid's IR-drop limit: CON-IR-001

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

## 2026-12-02 — the scalar CoreMark row is a measurement, not a CoreMark score

- **Author:** agent · **Commit:** this entry's
- **Scope:** `40-constraints/constraints.md`, `50-verification/acceptance.md` ·
  prefixes `CON` `VER` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** EEMBC CoreMark's run rules (a score needs at least 10 seconds and
  their report format); the open-source release review (D5)
- **Clauses modified:** [[CON-VPERF-001]]'s scalar reference reads `2.18
  iter/Mcycle` where it said `2.18 CoreMark/MHz`, with a sentence under the table
  that one iteration is not a CoreMark score; [[VER-SCALAR-001]]'s prose says the
  same. No number changes; `since=` unchanged.
- **Invalidates:** nothing measured.

## 2026-10-05 — hold is read at FF, and the macros' FF view is derived

- **Author:** agent · **Commit:** c3f79056
- **Scope:** `decisions/D-0010.md`, `40-constraints/constraints.md` · prefixes `D`, `CON` · baseline `spec-v0.1`
- **Kind:** decision · refined
- **Source:** the user's answers of 2026-10-05 (commit c3f79056); ASAP7's TT and FF
  standard-cell liberty; `hw/syn/derate-fakeram-ff.py`
- **Clauses added:** [[D-0010]]
- **Clauses modified:** [[CON-PDK-001]] (the memories line: one TT `.lib` per
  geometry plus a derived FF view, where it said no variants). `since=` unchanged.
- **Invalidates:** every hold figure of a single-corner (TT) run of this design,
  including the 2026-10-02 route's 23 violations. They were read at the wrong corner.

## 2026-09-18 — the synthesised memories model the byte enable, and the netlist runs firmware

- **Author:** ndf-projection · **Commit:** 27ffd98a
- **Scope:** `30-interfaces/soc.md`, `decisions/D-0009.md` · prefixes `SOC`, `D` · baseline `spec-v0.1`
- **Kind:** refined · decision
- **Source:** the `conform-synth` run of 2026-09-18 against
  `build/pnr/results/asap7/cva6ara_soc/base/1_2_yosys.v` — first DISAGREES, then
  pass — and `hw/syn/{gen-srams.sh,tc_sram.sv,fakeram_bb.sv}`
- **Clauses added:** [[D-0009]]
- **Clauses modified:** [[SOC-PERIPH-001]] — the FakeRAM2.0 macros no longer
  "drop the byte-enable input", and the consequence the clause drew from that
  drop ("**not** byte-accurate, so no functional claim MAY rest on the
  synthesized memory model") is replaced by what now holds: a `be_i`-driven byte
  write mask is required of the macros, and a functional claim about the
  synthesised memories is admissible on [[VER-BOOT-001]]'s program run against
  the netlist, as narrowly as [[VER-SYNTH-001]] allows. `since=` unchanged; no
  baseline bump, so no approval was needed or sought.
- **Invalidates:** every physical number that descends from the old netlist.
  `fakeram7_64x256` grew 25.200 → 28.000 um for its 32 mask pins (four
  instances), so [[CON-AREA-001]]'s figure moves; the P&R results tree under
  `build/pnr/`, `6_final.gds` included, is a leftover of the netlist before this
  change and the run that measured it said so. No surface-map row: this tree has
  no `ndf_rtl_surface.yaml`.

**What the clause was wrong about, and why it took a simulation to find.** The
dropped byte enable was recorded as a modelling simplification with a stated
consequence, and the consequence was correct — it just had never been paid.
Nothing simulated the synthesised netlist until `conform-synth` did, and when it
did, the netlist disagreed with the same firmware the `rtl` leg passes: exactly
half the FP elements wrong, each even-indexed one overwritten by the 4-byte store
to the odd one beside it. The fix is [[D-0009]]; what is worth keeping is the
shape. A caveat that nothing exercises reads like a boundary on the model and is
in fact a defect waiting for its first reader.


## 2026-09-11 — the design of record became readable from this tree

**What changed.** Paths, in `ndf.yaml` and in this tree's Authority section, and
no clause. Every `sources: authoritative:` entry was a `soc-workspace:`-prefixed path
in a repository this one cannot read; the RTL those clauses project is now
vendored under [`../hw/`](../hw/README.md) — upstream Ara pinned as a submodule
with the patch set that reproduces the SoC workspace's simulation RTL, and the SoC workspace's SoC
top, system and memory-map spec beside it — so the entries name files in this
repository and the prefix is gone.

**What did not change is the authority.** The SoC workspace integrates this complex and
what gets taped out is theirs, so its integrated tree stays the design of record
([[D-0004]] draws the boundary at configuration and integration, and this changes
neither side of it). The vendored tree is measured against it rather than assumed
equal: `../hw/README.md` records the delta — the synthesis-compatibility
rewrites the SoC workspace's synth flow applies, which this repository does not.

Two entries in that list are conditional now and say so: CVA6 reaches the tree
through Ara's Bender lock, so its two paths exist after a `bender checkout` and
not before. The revision is pinned either way, by `ara/Bender.lock`.

One entry was **added to `reference:`** rather than to `authoritative:` —
`build/soc/variants/baseline_cva6/cva6ara_soc_pkg.sv`, the memory-map package the
SoC top compiles against. It is generated from the hjson spec that is already an
authoritative entry, so it cannot disagree with its own input, and citing it
would move the authority for the memory map off the file that owns it.

No clause's substance, `since=` or status changed, and this tree's baseline is
where it was.

---

## 2026-09-07 — the reference models get a specification (TODO #87)

**What changed.** Three acceptance criteria named their oracle as "an
independent reference model" and stopped; nothing said what a reference must
be, so the criteria could one day be "satisfied" by anything —
[[ISA-CONF-002]]'s cross-compilation evidence included.

- **New file.** [`50-verification/model.md`](50-verification/model.md) —
  `VER-REF-001` (the references are vendored authorities, never house-written:
  independence from the vendored RTL, a pin of record, and no substitute
  evidence while none is bound), `VER-CFG-001` (the reference is configured to
  the design point, and the per-instruction comparison it is held to),
  `VER-CORPUS-001` (programs come from the specification's surface, not from a
  compiler's choices). All three refine [[CHR-SCOPE-002]] and stay inside
  [[D-0004]]'s boundary: this tree fixes the contract; building or wiring a
  reference is upstream's work.
- **Amended.** `50-verification/acceptance.md` — intro points at `model.md`.
  [[Q-006]] — `blocks=` gains `VER-REF-001`, and the body now says closing the
  question means binding a model that meets these clauses. `README.md` — the
  file map names both files under `50-verification/`.
- **Author:** andri · **Commit:** 33bd2774. New clauses carry a tentative
  `since=0.1` matching the tree's baseline — pending explicit human approval.

## 2026-08-25 — tree created at `spec-v0.1`

**What changed.** This tree, in full: manifest, README, charter and glossary,
architecture, behavior, interfaces, constraints, verification, decision records
and open questions. Nothing existed before it.

**Where the substance came from.** See `sources` in [`ndf.yaml`](ndf.yaml) and
the Authority section of [`README.md`](README.md).

**`since=`.** Every clause carries `since=0.1` and `status=draft`. The
baseline `spec-v0.1` in `ndf.yaml` is the tree's first, not a bump of an
existing one, so no approval to bump was needed; promoting any clause to
`status=stable` still does.

**What it invalidates.** Nothing — there was no prior state.
