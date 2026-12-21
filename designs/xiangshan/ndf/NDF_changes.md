# NDF change log — `designs/xiangshan/ndf/`

**One entry per landed change to [this tree](.), newest first.**

The protocol is the one [`../../NDF.md`](../../NDF.md) sets out under
**The change log**, and that file is the authority on it — read it there rather
than having it restated here. In short: write the entry in the same change as the
clause edits; never edit an earlier entry except to append a
`Correction (YYYY-MM-DD):` line; name the `open/Q-*` or `decisions/D-*` that
records any divergence from a source; and treat `since=` and any baseline bump as
needing explicit human approval.

One rule of this tree's own, from [[CFG-PIN-001]]: **a XiangShan pin move is a
change to this tree's inputs** and gets an entry, even when no clause moves —
because a clause that did not move may have stopped being true.

---

## 2026-12-21 — the verif clauses say how strongly they are checked: `gate=`

- **Author:** agent · **Commit:** this entry's
- **Scope:** `50-verification/acceptance.md` · prefixes `VER` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** the format's `gate=` key (`docs/ndf-harness` FMT-META-001),
  valued from the strength ladder HAR-FREE-002. Each value is the rung of the
  strongest stage that runs the clause's check today, read off
  `../design.yaml`'s `flow:` table, `harness.yaml` and `../tests`.
- **Clauses added:** none
- **Clauses modified:** `VER-PARAM-001` (`gate=unit`:
  `tests/test_ndf_surface.py` runs in the `params` and `unit` stages);
  `VER-SAME-001` (`gate=unit`: its static half, `tests/test_fw_stream.py` over
  the `fw` stage's CoreMark objects, runs in the `unit` stage; the runtime half
  is elsewhere); `VER-BOOT-001`, `VER-DIFF-001`, `VER-CM-001`,
  `VER-WINDOW-001` (`gate=none`: they are met elsewhere, and `rtlsim`, `isa`
  and `conform-rtl` are `unserved` here, so no stage runs the emu or DiffTest).
  Metadata only; no body, `since=` or baseline change.
- **Invalidates:** nothing measured. `scripts/ndf.py coverage` now splits this
  tree's verif clauses and the L1 contracts they verify by rung.

## 2026-12-21 — the flow's build constraints, stated as a clause

- **Author:** agent · **Commit:** this entry's
- **Scope:** `40-constraints/constraints.md`, `decisions/` · prefixes `CON`, `D` · baseline `spec-v0.1`
- **Kind:** added, decision
- **Source:** `pnr/constraint.sdc`, transcribed constraint for constraint; the user's
  decision of 2026-12-21
- **Clauses added:** `CON-BUILD-001` (the period, I/O delays and the rest of the SDC, as
  rows `scripts/ndf2constraints.py` reads), [`D-0015`](decisions/D-0015.md)
- **Clauses modified:** `CON-NOSIGNOFF-001` (a sentence: the build constraints are an input to the flow, not a frequency of the design; `since=` not bumped)
- **Invalidates:** nothing: `ndf2constraints.py --gate` reads the hand SDC as `agrees`

## 2026-12-09 — D-0014: the power grid's IR-drop limit, held block by block

- **Author:** agent · **Commit:** this entry's
- **Scope:** `40-constraints/constraints.md`, `decisions/D-0014.md`, `../design.yaml`
  (`ir-limit:`, the `ir-em` and `antenna` rows) · baseline `spec-v0.1`
- **Kind:** added, decision
- **Source:** the owner's limits and choice of 2026-12-09 (harness D-0038).
- **Clauses added:** [[CON-IR-001]], [[D-0014]]
- **Invalidates:** nothing measured; the `ir-em` and `antenna` rows turn from
  `unserved` to `run`, and `ir-em` FAILs on the blocks over 5 %.

## 2026-12-09 — D-0013: hold is read at FF beside setup at TT

- **Author:** agent · **Commit:** this entry's
- **Scope:** `decisions/D-0013.md` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the pnr configs as of commit 26196d68, which set `CORNER = TC` and
  no `CORNERS`; fir's and cva6-ara's `pnr/config.mk`; cva6-ara's `D-0010`
- **Clauses added:** [[D-0013]]
- **Clauses modified:** none. [[D-0008]]'s "characterised at one TT corner only"
  stays true of the generated views; [[D-0013]] adds a derived FF view beside them.
  No `since=` changes.
- **Invalidates:** every place-and-route result of this design as a hold figure:
  the eight hardened blocks and their `_typ.lib` abstracts were built and
  hold-repaired at TT alone. The assembly over them stays single-corner, and says
  so, until each block is re-hardened under its config's `CORNERS`. The surface
  map gains `D-0013: meta`.

## 2026-12-02 — the prose catches up with D-0007: elaborated here, not simulated here

- **Author:** agent · **Commit:** this entry's
- **Scope:** `00-charter/charter.md`, `50-verification/acceptance.md`, `README.md` ·
  prefixes `CHR` `VER` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** [[D-0007]]; the open-source release review (F22, F29), which found the
  README contradicting the repository README's design table
- **Clauses modified:** [[CHR-GOAL-001]] goal 3 now says no *simulator* here (so no
  run to re-check, [[Q-006]]) instead of no elaboration. [[CHR-SCOPE-002]] grounds
  its ban on invented mechanisms in the missing simulator. [[VER-GAP-001]] item 3
  becomes "the elaborated structure, beyond three clauses". The charter's
  introduction, [[VER-BOOT-001]]'s and [[VER-PARAM-001]]'s prose and the README's
  sources and Status sections said nothing here elaborates the design; since
  [[D-0007]] (2026-10-05) it is elaborated here and [[Q-003]] is closed. No
  level, number or `since=` changes.
- **Invalidates:** nothing.

## 2026-12-02 — D-0011 names no cluster host or partition

- **Author:** agent · **Commit:** this entry's
- **Scope:** `decisions/D-0011.md`, this log's 2026-10-13 entry · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the open-source release review (F9, F10)
- **Clauses modified:** none. [[D-0011]] now calls the cluster's nodes by
  their size (a ~1 TB node, a 1.5 TB node) instead of by host or partition
  name; the 2026-10-13 entry below is redacted the same way and drops a
  private list id. Every number, date and job id is unchanged.
- **Invalidates:** nothing.

## 2026-12-02 — the CoreMark figures are a measurement, not a CoreMark score

- **Author:** agent · **Commit:** this entry's
- **Scope:** `00-charter/charter.md`, `40-constraints/constraints.md`,
  `50-verification/acceptance.md`, `README.md` · prefixes `CHR` `CON` `VER` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** EEMBC CoreMark's run rules (`../fw/coremark/coremark/README.md`,
  *Run Rules*: a score needs at least 10 seconds and their report format);
  the open-source release review (D5)
- **Clauses modified:** [[CON-IPC-001]] gains a paragraph under its rows: they
  are one iteration of the CoreMark workload in simulation, not a CoreMark score,
  and SHOULD NOT be quoted as one. The rows stay verbatim. [[CHR-EVID-001]]'s
  `measured` row and [[VER-CM-001]]'s `figure` row name the workload instead of
  "CoreMark 1.0" and "CoreMark per MHz". No number changes; `since=` unchanged.
- **Invalidates:** nothing measured. Any figure quoted elsewhere as a CoreMark score.

## 2026-10-21 — `cppsim` is `rtlsim` in D-0007 and Q-003

The flow renamed its `cppsim` stage `rtlsim` on 2026-10-19 (TODO #129), and two
prose mentions here still used the old name: [[D-0007]]'s rejected alternative
(c) and [[Q-003]]'s reading 2. Both now say `rtlsim` (TODO #131g). The stage is
the same one, so neither record's substance moves; no clause changes.

## 2026-10-21 — D-0011: OpenLLC's global-route congestion is its top-edge pin row

OpenLLC's global route failed on 2026-10-19 with 697 tracks of overflow. All
but one overflowing track lies at the 236 µm of top edge that holds 1111 of its
2393 pins, none at the LLC banks. [[D-0011]] records the measurement and the
fix: 11 % of each layer reserved in global route instead of 25 %, resumed from
CTS (TODO #120n). No clause changes; [[Q-004]] stays open.

## 2026-10-16 — D-0011: MemBlock routed; the whole block chain moves to the cluster

MemBlock's cluster route finished with 0 violations in 4 h at a 114 GB peak, or
~67 GB per million cells (TODO #120n). Under [[D-0012]]'s 500 ps every block is
re-hardened from synth, and the chain to global route no longer fits this host
for the larger blocks. So `offload-route.sh FROM=synth` runs the whole block
chain on the cluster, and Backend gets a block config of its own. [[D-0011]]
records both, with the five job ids. No clause changes; [[Q-004]] stays open.

## 2026-10-16 — D-0012: the clock target is 500 ps (2 GHz), superseding D-0009

The user chose 2 GHz "for now" (commit debb459d). [[D-0012]] records the choice and
what it costs. [[D-0009]]'s unconfirmed 1000 ps is `superseded-by=D-0012`, and
the top's and the four blocks' `constraint.sdc` move to 500 ps together.
[[Q-004]] stays open: this is a target, not an operating point. No clause
changes. **Invalidates:** Frontend's hardened abstract
(`Frontend.lef` / `Frontend_typ.lib`, built at 1000 ps), and D-0011's
per-block route-memory sizing becomes a lower bound until a block is
re-synthesised at 500 ps. The surface map gains `D-0012: meta`.

## 2026-10-13 — D-0011: Frontend finished on the host; the first routed period

The fetched ODB was taken through fill, final report, abstract and GDS by
ORFS `do-` targets under a 64 GiB cap (TODO #120n). [[D-0011]] records the
first routed timing on this design: 1930 ps minimum period inside the block
(518 MHz), 2092 ps with the placeholder boundary paths, the worst internal
paths ending at the ICache fakeram chip enables with up to 950 ps of clock
skew to the macros. [[Q-004]] stays open: one block, an unconfirmed period,
a placeholder budget; the entry is the evidence it will be closed against.
No clause changes.

## 2026-10-13 — D-0011: Frontend's detailed route measured on the cluster

The first block route under the 2026-10-12 decision finished: 0 violations in
2 h 38 min at 32 threads, peak 95.5 GB under a 256 GB cap, from the global
route the host had made (SLURM job 5409698). [[D-0011]] records
the number that sizes the remaining blocks, about 100 GB per million cells:
MemBlock and L2+LLC fit the ~1 TB node's cap, Backend (~3.3 M cells, ~330 GB)
does not and goes to the 1.5 TB node or to its own int / fp / vec split. No
clause changes; [[Q-004]] still waits for a routed period, which Frontend's
local finish (fill, final report) is about to give for one block.

## 2026-10-12 — D-0011: the block routes move to the cluster

Frontend, the first block, measured what D-0011 said it would: every stage
to global route fits this host in 24 GiB, and its detailed route does not,
killed at a 40 GiB cap and again at 64 GiB in its first iteration at 0.95 M
cells (TODO #120n). Route memory follows the cell count at roughly 70 GB per
million cells, as on cva6-ara, so a block that routes under 40 GiB is at most
~0.4 M cells and XSTop would be ~25 blocks, not five. Put to the user with the
alternatives (split finer locally, a denser-floorplan measure first, the
cluster for the routes, stop at synthesis), the user chose the cluster for the
block routes. [[D-0011]] records the decision and the mechanism; the
2026-10-05 instruction that kept the heavy stages local is lifted for `pnr`
only. No clause changes: the shape of the physical implementation is a
decision record, not a normative clause, and [[Q-004]] stays open until a
block has a routed period.

## 2026-10-08 — D-0011 confirmed: XSTop is hardened by unit through ORFS BLOCKS

- **Author:** andri · **Commit:** 340500aa
- **Scope:** `decisions/D-0011.md` · prefix `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user's answers of 2026-10-08 (commit 340500aa): alternative (a), ORFS's
  native `BLOCKS` flow, Frontend first under a 40 GiB cap.
- **Clauses added:** none.
- **Clauses modified:** [[D-0011]], from proposed to decided; it now records the mechanism.
- **Invalidates:** nothing. [[Q-004]] stays open until a block has a layout.


## 2026-10-06 — a flat layout of XSTop does not fit; D-0011 proposes hardening by unit

- **Author:** andri · **Commit:** 0bbd801f
- **Scope:** `decisions/D-0011.md` · prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** synthesis run `status_xiangshan_31cda5e` (9.38 M cells, 2.43 mm², 6.4 h,
  24.2 GiB) and the floorplan probe of the same evening (16.3 GiB, 2.4 h, stopped).
- **Clauses added:** [[D-0011]], **proposed, awaiting the user** (TODO #120n).
- **Clauses modified:** none. [[Q-004]] stays open, because a synthesis area gives no period.
- **Invalidates:** nothing.


## 2026-10-06 — D-0010 confirmed: the stub stands, upstream's switches do not elaborate

- **Author:** andri · **Commit:** 67e22ff0
- **Scope:** `decisions/{D-0010,D-0008}.md` · prefix `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user's answers (commit 67e22ff0); two elaborations of `XSTop`
  at pin `a355c552` on 2026-10-06, one with `--imsic-bus-type NONE`
  `--disable-always-basic-diff` and one with the second switch alone. Both
  failed, and the logs were not kept.
- **Clauses added:** none.
- **Clauses modified:** [[D-0010]] — from proposed to confirmed. Alternative
  (b) now records both upstream failures, with source lines. [[D-0008]]
  prose: "proposes" → "stubs". `since=` unchanged; no baseline bump.
- **Invalidates:** nothing. The flow already ran on the stub, so the netlist
  synth reads changes only in the stub modules' header comment.

The user first chose upstream's own scope switches, which are cleaner than a
stub. Neither works at this pin. With bus type NONE or TL, the APLIC's AXI path
to the IMSIC has no sink. With basic difftest off, the backend reads the vector
length out of a difftest bundle. Fixing either would fork the vendored sources,
so the user confirmed the stub.

## 2026-10-06 — the design elaborates here: Q-003 and Q-001 close, three holes fill

- **Author:** andri · **Commit:** 99f64b17
- **Scope:** `decisions/{D-0007,D-0008,D-0009,D-0010}.md`, `open/{Q-001,Q-003}.md`,
  `00-charter/charter.md`, `20-behavior/{memory,backend}.md`,
  `40-constraints/constraints.md` · prefixes `D` `Q` `CHR` `MEM` `BE` `PRM` ·
  baseline `spec-v0.1`
- **Kind:** decision · question · refined
- **Source:** the user's decision (commit 99f64b17; Q-003 reading 2, local host);
  the first elaboration of `XSTop` at `MinimalConfig`, pin `a355c552`, run here
  on 2026-10-05 — `designs/xiangshan/build/rtl/elaborate.tsv` and its log.
- **Clauses added:** [[D-0007]] (the toolchain and the elaboration),
  [[D-0008]] (which memories become ASAP7 macros), [[D-0009]] (a first-cut
  1000 ps target, **proposed, awaiting the user's confirmation**), [[D-0010]]
  (side-band storage stubbed out of the synthesised top, **proposed, awaiting
  the user's confirmation** — a scope choice).
- **Clauses modified:** [[MEM-DC-002]] `level=tbd` → `must` (128 sets, 4 ways,
  16 / 8 / 18 / 6). [[BE-EXU-001]] `tbd` → `must` (26 execution units, the
  generator's own dump). [[BE-SNAP-001]] `tbd` → `must` (4 snapshots, a 96-entry
  walk). [[Q-001]] and [[Q-003]] → `status=closed`, each with its closing
  section. [[CHR-EVID-001]] and [[CHR-NG-001]] item 4 re-worded: the design is
  elaborated here, not simulated here. [[PRM-L1D-001]] prose. `since=`
  unchanged throughout; no baseline bump, so no approval was needed or sought.
- **Invalidates:** nothing published. The surface map's two `hole` buckets
  (`BE-EXU-001`, `BE-SNAP-001`) move to `behavioral` — their values are read
  off the elaboration, which the map's code side (`xs_params.py`, a source
  parser) does not see.

**Why the three holes could only be filled this way.** Each was `tbd` because
its answer is produced by elaborating, not by parsing: a composition that
sets a parameter twice ([[MEM-DC-002]]), a unit mix assembled from per-unit
configurations ([[BE-EXU-001]]), and an inherited default ([[BE-SNAP-001]]).
The elaboration printed all three and the netlist's instance counts agree
with the print. [[CFG-PREC-001]]'s reading of cde's precedence rule, which
this tree had refused to treat as evidence, turned out to be right.


## 2026-09-23 — the design is vendored, and the tree is gated against it

- **Author:** ndf-projection · **Commit:** 915fbda2
- **Scope:** `ndf.yaml`, `00-charter/`, `10-architecture/configuration.md`,
  `20-behavior/{frontend,backend,memory}.md`, `50-verification/`,
  `decisions/{D-0002,D-0003,D-0004,D-0006}.md`, `open/{Q-002,Q-003}.md` ·
  prefixes `CHR` `CFG` `FE` `BE` `MEM` `VER` `D` `Q` · baseline `spec-v0.1`
- **Kind:** refined · superseded · decision · question · manifest
- **Source:** the vendored tree itself —
  `designs/xiangshan/hw/xiangshan` at `a355c552`, with `rocket-chip`
  (`a2df1a42`), its `cde` (`52768c97`), `XSCache` (`e491e177`), `difftest`
  (`45638f51`) and `ready-to-run` (`e884041b`).
- **Clauses added:** [[D-0006]]
- **Clauses modified:** [[CFG-DIVERGE-001]] — the third column, which tabulated
  the pyCircuit reimplementation's parameter set, is **withdrawn**; the clause now
  states two readings of one pinned source and both are machine-checked.
  [[VER-PARAM-001]] rewritten: its code side is the Chisel rather than a second
  description, and its `verifies=` moves from [[CFG-DIVERGE-001]] to
  [[CHR-SCOPE-003]]. [[VER-SAME-001]] gains a `model=` and its static half moves
  from *elsewhere* to **here**. [[CHR-000]], [[CHR-GOAL-001]], [[CHR-NG-001]],
  [[CHR-EVID-001]], [[FE-WIDTH-001]], [[FE-BPU-002]], [[MEM-SQ-001]],
  [[BE-EXU-001]], [[BE-SNAP-001]], [[VER-MODEL-002]], [[D-0002]], [[D-0004]]
  (amended) — all re-worded off the withdrawn comparison and onto the vendored
  source. [[DEF-PYC-001]] → `status=deprecated`. [[D-0003]] →
  `status=superseded-by=D-0006`, kept in full. `since=` unchanged throughout; no
  baseline bump, so no approval was needed or sought.
- **Invalidates:** the previous surface map in its entirety — 30 rows against
  `XiangShan-pyc/top/parameters.py`, 14 of them recorded `diverges`. Replaced by
  41 rows against the vendored Chisel, all agreeing. Nothing published rested on
  the old rows; what they recorded was the distance to a description this tree no
  longer references.

**What changed, and why it is a reversal rather than an extension.** [[D-0003]],
eight days old, decided *not* to vendor and to check this tree against the
pyCircuit reimplementation the toolchain already carried. [[D-0006]] supersedes
it. One leg of the old reasoning survived intact and is still the live
constraint — vendoring a Chisel tree does not make it buildable, and the
toolchain is still absent ([[Q-003]]). The leg that did not survive is the
conclusion drawn from it: *because* it is unbuildable, do not carry it, and check
against something else instead.

Checking against something else was the real defect. The old map compared this
tree with an independent reimplementation at a third parameter point, so every
row measured the distance between two descriptions and none of them said anything
about whether **this tree states what its source states**. That is what the new
map asks, of all 41 parameter facts, on every run.

**The gate has a property the old one could not have.** Neither side is written
down twice: `designs/xiangshan/hw/xs_params.py` *parses* the Chisel at import
rather than tabulating it, and the map holds extractions rather than values. A
map of transcriptions agrees forever, including after a pin move that changed the
design. `test_the_reader_transcribes_no_parameter_value` enforces that
structurally, because it is exactly the shortcut a tired edit would take.

**Two findings landed while wiring it up**, both from the reader disagreeing with
a hand reading:

1. **An unscoped parse read the wrong class.** `coupledL2/L2Param.scala` declares
   `L1Param` thirty lines above `L2Param`, with its own `sets`/`ways`, so the
   first reader made the L2 default 16 KiB instead of 32. It failed loudly
   because the value was wrong; a collision whose two values happened to agree
   would have failed never. Every default lookup is now scoped to its owning
   case class.
2. **`CFG-DIVERGE-001`'s second column was wrong in two rows**, and the gate is
   what would now catch it. The L1 data cache and L2 entries had been written
   from `DefaultConfig`'s composition rather than from the case-class defaults
   the column is about — 128 and 512 where the source says 64 and 32. Corrected
   in the same change, with the clause now saying explicitly that those two rows
   are weaker than the other thirteen and what `DefaultConfig` itself composes.

**A role that was a gap is now a path.** `harness.yaml`'s `arch-model` role — the
executable architecture model a `compute` design is differential-tested against —
is bound by a clause's `model=` key, and this tree had nothing to bind it to.
[[VER-MODEL-001]] now carries it, pointing at the prebuilt NEMU object vendored
with the design. The harness gate found this the hard way: two gates had been
given `model=` keys, `harness.py check` refused *"two addresses for one
artifact"*, and it was right to — neither a surface map nor an instruction
counter is an architecture model. Both keys are gone; the criteria name their
runners in their own normative blocks instead.

**Q-002 is closed without being answered**, which the closure says in its first
line: the pyCircuit parameter set still matches no XiangShan this project holds,
and that is no longer a question this tree is blocked on.

**What the `fw` half added.** `designs/xiangshan/fw/coremark/` carries the
benchmark [[CON-IPC-001]] was measured on, and building it here reproduced the
campaign's static witness exactly — **2,819 instruction encodings across the five
translation units**, from source rather than cited. [[VER-SAME-001]] is the
criterion that now holds it, and `tests/test_fw_stream.py` is what runs it,
including the per-unit non-zero assertion that the campaign's own first attempt
at this check would have failed.

## 2026-09-22 — the tree, from the campaign in the neighbouring repository

- **Author:** ndf-projection · **Commit:** 915fbda2
- **Scope:** the whole tree · prefixes `CHR` `DEF` `ARCH` `CFG` `FE` `BE` `MEM`
  `ISA` `SOC` `CON` `PRM` `VER` `D` `Q` · baseline `spec-v0.1`
- **Kind:** added · decision · question · manifest
- **Source:** `xiangshan:src/main/scala/top/Configs.scala`,
  `xiangshan:src/main/scala/xiangshan/Parameters.scala`,
  `xiangshan:src/main/scala/xiangshan/frontend/**`,
  `xiangshan:rocket-chip/cde/cde/src/chipsalliance/rocketchip/config.scala` and
  `xiangshan:Makefile`, all at pin `a355c552`; the measurement of record in
  `soc-workspace:models/xiangshan/RESULTS.md`; and, for the comparison only,
  `toolchains/pycircuit/designs/XiangShan-pyc/`.
- **Clauses added:** the initial tree — `CHR-000`, `CHR-GOAL-001`,
  `CHR-SCOPE-001`…`003`, `CHR-NG-001`, `CHR-EVID-001`; the `DEF-*` glossary;
  `ARCH-TOP-001`, `ARCH-TILE-001`, `ARCH-CORE-001`, `ARCH-CLK-001`,
  `ARCH-HART-001`, `ARCH-NOC-001`; `CFG-PIN-001`, `CFG-SEL-001`, `CFG-PREC-001`,
  `CFG-DIVERGE-001`; `FE-*`; `BE-*`; `MEM-*`; `ISA-*`; `SOC-*`; `CON-*`, `PRM-*`;
  `VER-*`; `D-0001`…`D-0005`; `Q-001`…`Q-007`.
- **Clauses modified:** none — first baseline. `since=0.1` throughout is
  tentative and was not approved by a human; `baseline: spec-v0.1` in
  [`ndf.yaml`](ndf.yaml) is likewise the initial value rather than a bump.
- **Invalidates:** nothing existing. It **establishes** one comparison that did
  not exist before: `../tests/data/ndf_rtl_surface.yaml` compares this tree's
  parameter clauses against `XiangShan-pyc/top/parameters.py` on every flow run
  ([[VER-PARAM-001]]), and several of its rows record `diverges` from the first
  run onward. Those are findings, not regressions — [[Q-002]] owns them.

**What this change is, and what it is not.** It is a projection of XiangShan at
the one configuration this project has evidence for, written from the Chisel at
its pin rather than from prose about it. It is **not** a port of the design into
this repository: no Chisel is vendored, no toolchain is added, and
`designs/xiangshan/hw/` holds a README and nothing else ([[D-0003]]).

**Three findings landed with it**, all made while reading the sources rather than
the documents describing them, and all recorded as questions rather than
asserted:

1. **`MinimalConfig` sets the L1 data cache twice**, in two terms of one
   composition, to geometries differing in associativity and in miss-entry count
   by a factor of four. cde's precedence rule says the leftmost wins, so the
   block carrying the explanatory comment is the dead one — which is the reverse
   of how it reads. [[Q-001]], and [[MEM-DC-002]] stays `level=tbd` because a
   rule read out of a library is not a structure read out of a netlist.
2. **The pyCircuit reimplementation's parameter set matches no XiangShan this
   project holds.** Over the fifteen parameters [[CFG-DIVERGE-001]] tabulates it
   matches the pin's defaults on ten and contradicts them on five, and outside
   that table it also contradicts the store-buffer threshold, two more load
   queues, the TAGE geometry, and a micro-BTB that no longer exists at this pin.
   Its own docstring says it was extracted from the file it disagrees with.
   [[Q-002]], and [[CFG-DIVERGE-001]] states the spread without attributing it.
3. **The vector register file is larger at `MinimalConfig` than at the
   default** — 160 entries against 128 — in the same `alter` block that cuts the
   integer file from 224 to 64. Any reading of this configuration as "the
   default, scaled down" is falsified by that one row ([[BE-PRF-001]]).

**What was deliberately not written.** The execution-unit mix
([[BE-EXU-001]]) and the redirect recovery path ([[BE-SNAP-001]]) are
`level=tbd`. The pyCircuit set states both confidently and adopting either would
have promoted a value of unknown provenance ([[Q-002]]) into a clause of this
tree, which is what [[D-0002]]'s boundary forbids. [[Q-003]] is what would close
them, and it is the same thing that would close [[Q-001]].
