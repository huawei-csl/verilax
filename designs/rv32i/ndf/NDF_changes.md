# NDF change log — `designs/rv32i/ndf/`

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
- **Scope:** `50-verification/acceptance.md`, `50-verification/model.md` ·
  prefixes `VER` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** the format's `gate=` key (`docs/ndf-harness` FMT-META-001),
  valued from the strength ladder HAR-FREE-002. Each value is the rung of the
  strongest stage that runs the clause's tests today, read off
  `designs/rv32i/tests`, `designs/rv32i/sim/verif`, `designs/rv32i/design.yaml`'s
  `flow:` table (`check-backends` and `sweep` unserved), `harness.yaml` and
  `hdl/scripts/conform.sh`.
- **Clauses added:** none
- **Clauses modified:** `VER-CONF-001`, `VER-ENC-001`, `VER-CPI-001`,
  `VER-HALT-001`, `VER-ALIGN-001`, `VER-MEM-001`, `VER-STATE-001`,
  `VER-RESET-001`, `VER-FENCE-001` (`gate=simulation`: the corpus runs on the
  core, every port every cycle against the cycle reference, in
  `tests/test_rv32i_conform.py` — the `conform-rtl`, `conform-synth` and
  `conform-pnr` legs — and the `isa` stage compares the architectural streams
  read off the ports; for `VER-ENC-001`, `VER-HALT-001`, `VER-STATE-001` and
  `VER-RESET-001` what runs on the core is the corpus's directed cases, not
  every sweep or run the clause asks for: the exhaustive field sweep and the
  immediate bit map run on the model only, and the halted hold is checked
  over fewer than the 1000 cycles the clause asks for);
  `VER-SELF-001` (`gate=unit`: the model's self-check,
  `tests/test_rv32i_model.py` and `tests/test_rv32i_cycle.py`, needs no
  artifact and runs in the `unit` stage). Metadata only; no body, `since=` or
  baseline change.
- **Invalidates:** nothing measured. `scripts/ndf.py coverage` now splits this
  tree's verif clauses and the L1 contracts they verify by rung.

## 2026-12-21 — the corpus floor as a table: VER-CORPUS-001, D-0010

- **Author:** agent · **Commit:** this entry's
- **Scope:** `50-verification/model.md`, `decisions/D-0010.md` (new) ·
  prefixes `VER` `D` · baseline `spec-v0.1`
- **Kind:** modified, decision
- **Source:** [[VER-CONF-001]]'s coverage paragraph and [[VER-CORPUS-001]]'s
  restatement of it, read as [[D-0010]] says. The table form is the harness
  tree's D-0052 (`docs/ndf-harness/`), chosen by the user on 2026-12-21.
- **Clauses added:** `D-0010`
- **Clauses modified:** `VER-CORPUS-001` gains a normative table, the floor a
  corpus is measured against (13 groups, 15 rows, 296 obligations), with a
  paragraph before it and one after saying how it is read. The prose it restates is unchanged. No
  `since=` or baseline change.
- **Invalidates:** the corpus's count. The hand-written corpus met 284 of the
  296 obligations, and twelve programs appended to `tests/rv32i_corpus.py`
  (594 → 606) close the gap. The `conform-*` legs and the `isa` stage last ran
  over 594 and are re-run over 606 after this lands. Every earlier entry keeps
  its registers.

## 2026-12-21 — the flow's build constraints, stated as a clause

- **Author:** agent · **Commit:** this entry's
- **Scope:** `40-constraints/constraints.md`, `decisions/` · prefixes `CON`, `D` · baseline `spec-v0.1`
- **Kind:** added, decision
- **Source:** `pnr/constraint.sdc`, transcribed constraint for constraint; the user's
  decision of 2026-12-21
- **Clauses added:** `CON-BUILD-001` (the period, I/O delays and the rest of the SDC, as
  rows `scripts/ndf2constraints.py` reads), [`D-0009`](decisions/D-0009.md)
- **Invalidates:** nothing: `ndf2constraints.py --gate` reads the hand SDC as `agrees`

## 2026-12-15 — the reset vector moves to 0x80000000: D-0008

- **Author:** andri · **Commit:** this entry's
- **Scope:** `40-constraints/constraints.md`, `decisions/D-0008.md` (new) ·
  prefixes `PRM` `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user's choice of 2026-12-15, recorded as [[D-0008]].
- **Clauses added:** `D-0008`
- **Clauses modified:** `PRM-RESET-001` (`default=0x00000000` →
  `default=0x80000000`, the third value of its unchanged explore set; the MUST
  sentence names the new value). No `since=` or baseline change.
- **Invalidates:** the code that holds the vector (`hw/rv32i_params.py`, the
  golden model's `RESET_VECTOR`) and the boot composite the `conform-*` legs
  drive, which now places the program at the vector and boots in 69 cycles, not
  67. The area, timing and power figures in `designs/rv32i/RESULTS.tsv` were
  measured at the old vector and are not re-measured here. The commit carries
  `Uses: rv32i:PRM-RESET-001=0x80000000` and `Cleared-by: conform-rtl, unit`.

## 2026-12-14 — what the ports carry of the stream: VER-OBS-001

- **Author:** agent · **Commit:** this entry's
- **Scope:** `50-verification/model.md` · prefixes `VER` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** this tree's [[ARCH-PORT-001]], [[EXEC-CPI-001]] and
  [[EXEC-HALT-002]], read against [[VER-STREAM-001]]'s two event shapes; the
  table form is the harness tree's D-0044 (`docs/ndf-harness/`).
- **Clauses added:** `VER-OBS-001`: for each field [[VER-STREAM-001]] obliges,
  where the core's ports carry it, or why they cannot. Four of five are
  carried; the registers after write-back are out of reach.
- **Clauses modified:** none. `since=0.1` on the new clause; no baseline change.
- **Invalidates:** nothing measured. `scripts/ndf2comparator.py` writes
  `designs/rv32i/sim/verif/verify_isa.py` from it, and the `isa` stage runs:
  all 594 corpus programs, 59 319 events, agree with the model wherever the
  ports reach, PARTIAL over the registers.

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

## 2026-11-13 — the implementation on pyCircuit 6; Q-009 restated for it (TODO #159a)

**What changed.** No clause. [`open/Q-009.md`](open/Q-009.md) is restated for
the port of `designs/rv32i/hw/` to pyCircuit 6, which cannot read its reset in
source: the outputs [[EXEC-RESET-001]] constrains while reset is asserted are
now held by the flow's generated wrapper (`rtl.in-reset` in `design.yaml`; the
core reads a NOP and `halt_o` / `fault_o` read `0` / `000`), and `x1`–`x31` are
registers without a reset rather than registers that reset to themselves. The
gap Q-009 records, its cost and its three ways out are unchanged.

## 2026-10-23 — the first implementation, and the one port gap it opens (TODO #135)

**What changed.** No clause. One open question,
[`open/Q-009.md`](open/Q-009.md): the pinned pyCircuit names its reset `rst`,
active high and synchronous, where [[ARCH-PORT-001]] and [[CORE-PC-002]] ask for
`clk_i` / `rst_ni`, active low with asynchronous assertion. The implementation
(`designs/rv32i/hw/`) presents the toolchain's ports and gates the outputs
[[EXEC-RESET-001]] constrains by reset combinationally; Q-009 records what that
costs and the three ways to close it.

- **Artifacts beside the tree.** `designs/rv32i/hw/rv32i_core.py` and
  `rv32i_params.py`, written from these clauses against
  `scripts/ndf2rtl.py`'s acceptance gate; `designs/rv32i/tests/` gains the
  simulation harness (`rv32i_sim.py`, `sim/rv32i_sim.cpp`), the boot image
  builder (`rv32i_boot.py`) and `test_rv32i_conform.py`, which compares every
  output port in every cycle against the cycle reference over the whole corpus.
- **Author:** andri · **Commit:** 41540028. `since=0.1` on the new question matches
  the tree's baseline.

## 2026-09-07 — the verification model is specified, not just named (TODO #87)

**What changed.** [[VER-CONF-001]] asked for "an independent golden RV32I
model" and nothing in the tree said what that is — the gap
[`harness.yaml`](../../../harness.yaml) reports as an oracle every criterion
can silently do without.

- **New file.** [`50-verification/model.md`](50-verification/model.md) —
  `VER-MODEL-001` (the golden model is this tree, executable; carries
  `model=designs/rv32i/tests/rv32i_model.py`, which binds the `arch-model`
  harness role from the NDF alone), `VER-STREAM-001` (the comparable event
  stream: retire and halt records, compared per event, never re-aligned),
  `VER-CORPUS-001` (programs arrive with their expected stream attached; the
  directed floor, the no-read-before-write discipline, reproducibility),
  `VER-SELF-001` (the L3 criterion over the three — the model checks itself,
  because no test of the core can).
- **Amended.** `50-verification/acceptance.md` — intro points at `model.md`;
  `VER-COV-001`'s closing count now says where the three new contracts'
  criterion lives. `README.md` — the file map names both files under
  `50-verification/`.
- **Artifacts beside the tree.** `designs/rv32i/tests/` now holds
  `rv32i_model.py`, `rv32i_corpus.py` and `test_rv32i_model.py`, written against
  these clauses in the same change set.
- **Author:** andri · **Commit:** 33bd2774. New clauses carry a tentative
  `since=0.1` matching the tree's baseline — pending explicit human approval,
  per rule 5 of the protocol this log follows.

## 2026-09-02 — the ISA is copied in, and this tree restates it

**What changed.** The tree stopped deferring to a document that was not here.

- **New files.** [`30-interfaces/encoding.md`](30-interfaces/encoding.md) —
  `ENC-FMT-001` (instruction length, `IALIGN`, the six formats), `ENC-IMM-001`
  (every immediate's bit map and sign extension), `ENC-MAP-001` (opcode,
  `funct3`, `funct7` for all 40 instructions), `ENC-FENCE-001` (the `FENCE`
  field layout). [`20-behavior/instructions.md`](20-behavior/instructions.md) —
  `EXEC-U-001` (`LUI`, `AUIPC`), `EXEC-INT-001` (the integer computational
  instructions), `EXEC-NOP-001` (the canonical `NOP`). `ENC` is registered as an
  ID prefix in [`ndf.yaml`](ndf.yaml).
- **Amended.** `ISA-CONF-001` no longer says the semantics "are not restated
  here", because they now are. `ISA-SET-001` points at the encodings.
  `ISA-HINT-001` was rewritten around the ISA's actual `HINT` code-point table
  and its `origin-status` went from `interpretation` to `verbatim`.
  `ISA-EEI-001` names byte order and the misaligned-access answer as the EEI
  choices they are. `EXEC-DEC-001`, `EXEC-ILL-001`, `EXEC-BR-001`,
  `MEM-LS-001`, `CORE-ALU-001` and `CON-FMAX-001` were amended where the new
  clauses made them more specific.
- **Two behavioral gaps closed, not just documentation gaps.** `EXEC-BR-001`
  now states that a *not-taken* conditional branch never halts, whatever its
  offset encodes — the ISA is explicit about this and the clause had been
  silent. `EXEC-ILL-001` now names the two encodings the base itself fixes as
  illegal (bits `[15:0]` all zero, and `0xFFFFFFFF`).
- **New criterion.** `VER-ENC-001` tests the encoding exhaustively over every
  field the tree fixes, and tests immediate assembly one instruction bit at a
  time. `VER-COV-001`'s count moved from 22 verified contracts to 25.
- **Citations re-pointed.** Every `origin=riscv-unpriv-2.1#secN.M` became
  `origin=rv32i-v2.1#<section>` against the copy at
  [`docs/rv32i_v2.1/`](../../../docs/rv32i_v2.1/README.md). One was wrong:
  `CORE-PC-001` cited the introduction's §1.5, *Base Instruction-Length
  Encoding*, for the program counter; the `pc` is defined in §1.1.1. Two
  chapters are cited and deliberately not copied — `zicntr` and `rvwmo` — and
  keep the longer `riscv-unpriv-v20260120#` form to say so.

**Where the substance came from.** [`docs/rv32i_v2.1/`](../../../docs/rv32i_v2.1/README.md):
the RISC-V Unprivileged ISA at published version `v20260120`, RV32I base
version 2.1 (ratified) — chapter 1.1, the Introduction chapter, and the RV32I
rows of the chapter 35.1 encoding listing, with the scripts that fetched and
converted them.

**Decisions and questions.** [[D-0007]] records the copy and the restatement.
[[Q-007]] — "the ISA citations have never been checked against the document" —
is **resolved** by it; all three permissions it flagged as unverified were
confirmed, and its worry about `ISA-HINT-001` turned out to be unfounded, the
load-with-`rd`-`x0` rule being normative rather than a reading. [[Q-008]] is
opened by it: the restated tables are now duplicated facts and nothing
mechanically compares them with the copy.

**`since=`.** Unchanged at `0.1` throughout, and the baseline is not bumped. The
new clauses state what `spec-v0.1` already claimed to conform to; nothing here
changes the design, so nothing here is a new version of it.

**What it invalidates.** Any reading of `ISA-SET-001` as the complete statement
of the instruction set — it was never more than a list of mnemonics, and
`ENC-MAP-001` is now the encoding it implied.

---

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
