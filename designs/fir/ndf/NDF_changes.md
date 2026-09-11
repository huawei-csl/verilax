# NDF change log — `designs/fir/ndf/`

**One entry per landed change to [this tree](.), newest first.**

The protocol is the one [`../../NDF.md`](../../NDF.md) sets out under
**The change log**, and that file is the authority on it — read it there rather
than having it restated here. In short: write the entry in the same change as
the clause edits; never edit an earlier entry except to append a
`Correction (YYYY-MM-DD):` line; name the `open/Q-*` or `decisions/D-*`
that records any divergence from a source; and treat `since=` and any baseline
bump as needing explicit human approval.

---

## 2026-09-11 — the implementation this tree specifies moved to `hw/`

**What changed.** Paths, in one clause file and three `open/Q-*` files, and no
substance. This design's pyCircuit source is `designs/fir/hw/` and no longer
`designs/fir/rtl/`. Hand-crafted source sits under a design's own `hw/` (with
`sw/` and `fw/` beside it where a design has them) and `build/` holds what a
flow stage generates — a distinction the old name blurred, because nothing in
the flow regenerates this source. `scripts/ndf2rtl.py` wrote these four files
and they now say so in their own headers: an agent wrote them against a fixed
gate, once, and they are read and edited as though a person had.

[[VER-MODEL-001]] and [[VER-SELF-001]] name that directory in their criteria —
"no import that resolves under it" is what makes the oracle independent of the
block — so both now name `hw/`. The criterion is the one it was, against the
same directory under a new name, and `designs/fir/tests/test_model.py` asserts
it unchanged. [`Q-005`](open/Q-005.md), [`Q-006`](open/Q-006.md) and
[`Q-007`](open/Q-007.md) cite the implementation as their source and follow it.

No clause's substance, `since=` or status changed, and this tree's baseline is
where it was.

---

## 2026-09-10 — the SDC this tree cites moved into the design

**What changed.** One path, in one `open/Q-*` file, and no clause.
[`Q-005`](open/Q-005.md) cited `hdl/pnr/fir6_top/constraint.sdc` as the file
carrying the 2.0 ns probe it is about; the flow's generated and per-design
artifacts now live under the design that owns them, so that file is
`designs/fir/pnr/constraint.sdc`. The clause the question blocks
([[CON-TIME-001]]), the ⟨TBD⟩ in it, and everything the question says about the
number are unchanged — 2.0 ns is still a probe and still not a target.

**Where the substance came from.** Nowhere: this is a path correction, made in
the same change that moved the file. It is recorded because a question that
names a file nobody can open is a question a reader cannot check.

**`since=`.** Unchanged. No clause was edited and no baseline was bumped.

---

## 2026-09-08 — one question opened by regenerating the harness from the tree

**What changed.** One `open/Q-*` file, and no clause. `scripts/ndf2harness.py`
re-wrote this design's verification harness — the oracle, the cycle reference,
the stimulus vocabulary, the generator, the Verilator harness, the bulk engine
and the model self-check — from [`50-verification/`](50-verification/) alone,
against a fixed gate, in a throwaway worktree (TODO #88's proof run; the
hand-written harness in this tree is unchanged). That is this tree's first
evidence about whether its verification clauses are re-implementable from,
rather than merely agreeable with, and one clause needed a fact it does not
state:

- [`Q-009`](open/Q-009.md) blocks [[VER-REF-001]]. Its normative block says the
  cycle reference implements "exactly these five rules … and no others", and two
  of the rules are short of what a reference needs. The accumulator update `r[k]
  <- c[k]*x_data + r[k+1] for k = 5..0` is a simultaneous assignment and is
  wrong read as an in-place walk — while the coefficient shift two lines below
  enumerates the other way and *is* an in-place walk. And the reset rule clears
  twelve of the block's thirteen registers, leaving the `y_valid` stage to
  [[ARCH-RESET-001]], which does state it. Both readings are forced by clauses
  the block already cites, so no behaviour is in doubt; the hand-written model
  now cites the question at both lines rather than resolving either silently.

**Where the substance came from.** This tree. The regenerated harness that hit
the ambiguity is the proof run's throwaway artifact; the question, the two
citations in `designs/fir/tests/fir6_model.py`, and this entry are what it
leaves behind. No source design document exists ([[CHR-SCOPE-002]]).

**`since=`.** The question carries `since=0.1`, the tree's existing baseline.
Nothing was bumped and no clause was edited, so no approval was needed; closing
it *is* a clause edit and needs one.

**What it invalidates.** Nothing. Both facts are already stated by
[[MAC-REC-001]] and [[ARCH-RESET-001]], so this is editorial precision in a
clause whose substance the harness follows — and the model in this tree already
took the same reading.

## 2026-09-04 — what the bulk golden comparison actually simulates

**What changed.** One new acceptance criterion, [[VER-BULK-001]], and one
decision record amended to agree with it. [[VER-GOLD-001]] has always stated a
count of streams — 10⁶, of length 1 to 12 — and never what a stream costs to
simulate. The new clause fixes the trace: one `reset` cycle, a six-cycle `load`
of the whole coefficient set, `len` accepted samples, and one `tail` cycle in
which `y[len-1]` is presented — `8 + len` cycles, of which exactly `len` carry
`y_valid`. At the clause's own floor that is ~14.5 million simulated cycles for
~6.5 million compared results, and 8 of those 14.5 million (55 %) are reset and
coefficient load rather than filtering. Each of the three fixed cycles is
attributed to the clause that requires it ([[ARCH-RESET-001]], [[IO-COEF-001]],
[[FIR-LAT-001]]), and the clause states what is lost if any of them is dropped
to shorten the trace. This file's [`acceptance.md`](50-verification/acceptance.md)
preamble names it as the one criterion that looks at [[VER-GOLD-001]] rather
than past it.

[[D-0006]]'s context now carries the same two figures. It had reasoned from the
6.5 million convolutions alone, and its rejected alternative (c) already turned
on "the simulated cycles dominate" without ever saying how many there are — the
one claim in that record a reader could not check is now the one a clause
states. Its `affects=` gained [[VER-BULK-001]].

**`since=`.** [[VER-BULK-001]] enters at `since=0.1`, the baseline every other
clause in this tree carries, on the reading that it states what
[[VER-GOLD-001]] has meant since that baseline rather than imposing a new
obligation. **This needs confirmation by the user**; `baseline: spec-v0.1` is
unchanged either way.

**Where the substance came from.** This tree, and the harness that already
implements it. `designs/fir/tests/sim/fir6_sim.cpp`'s `mode_golden` drives
exactly this trace, and `designs/fir/tests/fir6_drive.py`'s `stream_cycles`
builds the same one for the per-cycle path — which is what makes
[[VER-PIN-001]]'s 400 driven streams a pin on the other 10⁶ rather than on a
differently shaped stimulus. The clause transcribes no number out of either:
`8 + len` is derived from the three clauses the fixed cycles belong to, and
14.5 million from [[VER-GOLD-001]]'s floor with [[VER-PRNG-001]]'s uniform
length draw.

**What it invalidates.** Nothing that was passing, and no coverage claim. The
trace was already the one the harness drove, so this is a statement the tree had
never made rather than a change of behaviour, and the gap stays at 5 of 28 L1
contracts unverified because each of the four contracts [[VER-BULK-001]] carries
already had a criterion. What it does forbid is a cheaper bulk: an
implementation that reset once and concatenated its streams, that trimmed the
load to the taps a short stream can reach, or that ended a stream on its last
accepted sample is now non-conforming, and the first of those would have left
[[FIR-RESET-001]]'s start-up unchecked in all 10⁶. The clause-to-code surface
map gained a `corroborates` entry on its `ver-gold-001` row rather than a row of
its own, on the reading its `ver-self-001` row already uses for the nine model
clauses; two stale "all 66 clause ids" counts beside it were corrected to 70,
which they had not been since before this entry's change.

## 2026-09-03 — the oracle is required against all three artifacts

**What changed.** One clause, and it is a strengthening rather than an addition.
[[VER-DUT-001]] said the oracle MUST be compared against generated hardware and
MAY additionally be pointed at a post-synthesis or post-route netlist. It now
MUST be run against all three — the emitted Verilog, the technology-mapped
netlist and the placed-and-routed netlist — with the same oracle, the same
stimulus vocabulary and the same counts, and states the two asymmetries that
keep a gate leg from quietly checking less than the RTL leg. [[VER-SELF-001]]'s
criterion 7 grew the matching obligation. [[D-0008]] records why, including why
`lec`'s equivalence proof is not a substitute for the mapped leg.

**`since=`.** [[VER-DUT-001]] keeps `since=0.1`. The MAY it replaced entered at
the same baseline earlier the same day and had never been released or relied on,
so this is the first published form of the clause rather than a revision of one
— **approved by the user on 2026-09-03**, in the same exchange that asked the
flow to run the three legs. `baseline: spec-v0.1` is unchanged.

**Where the substance came from.** This tree, and `scripts/flow.sh`'s stage
list. The flow now carries `conform-rtl`, `conform-synth` and `conform-pnr`,
each calling `hdl/scripts/conform.sh`, and `signoff`'s gate-level leg calls the
same script rather than repeating it.

**What it invalidates.** A run that checked the emitted Verilog alone no longer
satisfies [[VER-DUT-001]] — which is the point. Two measurements landed with the
change and neither had been made before: the mapped netlist and the routed
netlist each satisfy the whole `needs_sim` suite, 96 tests including
[[VER-GOLD-001]]'s 10⁶ streams, at about 100 s per leg. It also sets the bar
for what a `conform-synth` row has to mean elsewhere: a design whose mapped
netlist nothing drives against an oracle leaves the stage `MISSING` rather than
claiming `n/a`.

## 2026-09-03 — the verification model, specified

**What changed.** A new file, [`50-verification/model.md`](50-verification/model.md),
and the clauses in it: seven L1 contracts over the verification apparatus
([[VER-MODEL-001]], [[VER-MODEL-002]], [[VER-MODEL-003]], [[VER-STIM-001]],
[[VER-STIM-002]], [[VER-PIN-001]], [[VER-DUT-001]]), two L2 mechanisms
([[VER-REF-001]], [[VER-PRNG-001]]) and one L3 acceptance criterion over the
seven ([[VER-SELF-001]]). All ten refine [[CHR-SCOPE-002]], which is where this
tree already said conformance is "checkable by a golden model of six lines" and
then never said what that model is.

Two decisions and one question came with it. [[D-0006]] records why the bulk of
[[VER-GOLD-001]] runs in a second language and what makes its verdict
admissible; [[D-0007]] records why a cycle-accurate reference model is admitted
at all and the three rules that keep it subordinate to the oracle;
[`Q-008`](open/Q-008.md) records that [[VER-PRNG-001]] pins a specific PRNG into
the tree, which is a mechanism in a normative clause, and states the three
readings and why the written one was taken.

**Clauses modified.** Three, all cross-references, no substance:
[[VER-GOLD-001]] now names [[VER-MODEL-001]] as the golden model it compares
against rather than describing one inline; [[VER-COEF-002]] now names
[[VER-MODEL-002]] and says why bracketing is not a check; and the file preamble
of [`acceptance.md`](50-verification/acceptance.md) points at the new file.
[`README.md`](README.md)'s layout block gained the two `50-verification/` files.

**Where the substance came from.** This tree, and the test bench under
`designs/fir/tests/`, which had the model in it and no clause behind it. No
source design document exists ([[CHR-SCOPE-002]]).

**`since=`.** Every new clause carries `since=0.1`, the tree's existing
baseline, **approved by the user on 2026-09-03** in the session that wrote them.
Nothing was bumped; `baseline: spec-v0.1` in [`ndf.yaml`](ndf.yaml) is unchanged.

**What it invalidates.** The coverage denominator, deliberately: `ndf coverage`
counted 21 L1 must-level contracts and now counts 28, of which the seven new
ones are verified by [[VER-SELF-001]]. The five glossary clauses
[[VER-COV-001]] names are still the whole of the reported gap, so that clause
needed no edit. It also invalidates any test that drove the block outside
[[VER-STIM-001]]'s vocabulary or compared against a model that fails
[[VER-MODEL-001]]'s independence property — `designs/fir/tests/fir6_model.py`
was re-derived from these clauses in the same change.

## 2026-08-28 — two questions opened while implementing the tree

**What changed.** Two `open/Q-*` files, and no clause. `designs/fir/rtl/` — the
first implementation written *from* this tree rather than projected onto one —
needed two facts stated more precisely than they are, and neither could be
settled by reading further:

- [`Q-006`](open/Q-006.md) blocks [[VER-GOLD-001]]. Its corner coefficient sets
  include "alternating `±128`", and `+128` is not a representable coefficient
  under [[PRM-WIDTH-001]]'s `Wc = 8`. The implementation reads it as the two
  extremes of the alphabet alternating, `-128` and `+127`, in both phases.
- [`Q-007`](open/Q-007.md) blocks [[IO-SIG-001]]. Its "Eight signals, 51 bits"
  summarises a table that sums to 53; 51 is the six functional signals without
  the `clk`/`rst` pair. The test asserts the port list itself, which is the
  normative part, and both totals.

**Where the substance came from.** This tree and the implementation under
`designs/fir/rtl/`. No source document exists ([[CHR-SCOPE-002]]).

**`since=`.** Both questions carry `since=0.1`, the tree's existing baseline.
Nothing was bumped and no clause was edited, so no approval was needed; closing
either question *is* a clause edit and needs one.

**What it invalidates.** Nothing. Both are editorial precision in clauses whose
substance the implementation follows; each names the reading it took and where
that reading is asserted, so neither can drift while the question is open.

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
