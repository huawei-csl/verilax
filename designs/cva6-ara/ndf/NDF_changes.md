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
- **Author:** andri. New clauses carry a tentative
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
