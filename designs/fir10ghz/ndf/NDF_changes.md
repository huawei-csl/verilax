# NDF change log — `designs/fir10ghz/ndf/`

**One entry per landed change to [this tree](.), newest first.**

The protocol is the one [`../../NDF.md`](../../NDF.md) sets out under
**The change log**, and that file is the authority on it — read it there rather
than having it restated here. In short: write the entry in the same change as
the clause edits; never edit an earlier entry except to append a
`Correction (YYYY-MM-DD):` line; name the `open/Q-*` or `decisions/D-*`
that records any divergence from a source; and treat `since=` and any baseline
bump as needing explicit human approval.

Every entry after the first one below is `designs/fir/ndf/`'s, carried unchanged when the
tree was forked ([[D-0016]]); the paths they name are `fir`'s, which still exist.

---

### 2026-12-21 — the pre-CTS latency as a row of CON-TIME-001: Q-014 closed

- **Author:** agent · **Commit:** this entry's
- **Scope:** `40-constraints/constraints.md`, `open/Q-014.md`, `decisions/D-0036.md` ·
  prefixes `CON`, `Q`, `D` · baseline `spec-v0.1`
- **Kind:** refined, decision, question closed
- **Source:** the user's choice of reading 1 of `Q-014`, 2026-12-21
- **Clauses added:** [`D-0036`](decisions/D-0036.md)
- **Clauses modified:** `CON-TIME-001` (a `pre-CTS latency  70 ps` row; `since=` not
  bumped), `Q-014` (closed)
- **Invalidates:** nothing: the SDC already carried the line; `ndf2constraints.py
  --gate` now reads it as `agrees`

### 2026-12-15 — The power grid's straps at a 3.6 µm pitch (D-0035)

- **Author:** agent · **Commit:** this entry's
- **Scope:** `decisions/D-0035.md` · prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user, 2026-12-15, choosing from `../experiments/pdn-straps/`
  (the static IR drop over [[CON-IR-001]], problem P-0023)
- **Clauses added:** none · **Decisions:** [[D-0035]]
- **Clauses modified:** none. [[CON-IR-001]] is unchanged; the layout now meets
  it. `pnr/pdn.tcl` and `pnr/config.mk`'s `PDN_TCL` carry the decision.
  `since=` not bumped.

### 2026-12-15 — PRM-ACCW-001 closed by a sweep: 18 bits, `stable`

- **Author:** agent · **Commit:** this entry's
- **Scope:** `40-constraints/constraints.md`, `decisions/D-0034.md` · prefixes
  `PRM`, `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the proposal's N5 (r2); the sweep
  `../experiments/acc-width/`, both points routed at 113 ps on 2026-12-15 and
  scored with `scripts/noise.py objective` on [[CON-OBJ-001]].
- **Clauses added:** none · **Decisions:** [[D-0034]]
- **Clauses modified:** [[PRM-ACCW-001]] (`level=should` → `must`,
  `status=draft` → `stable`, `default=18 explore=32` unchanged; a paragraph
  saying what the sweep measured and what it did not. `since=` not bumped.)
- **What it invalidates:** nothing the tree states as a number; no option value
  moves, so no `Uses:` trailer is owed. `W = 32` broke [[CON-TIME-001]] by
  30 ps and is not scored; `W = 18` reproduced the objective's reference.

### 2026-12-15 — every commit the tree cites is one `main` has

- **Author:** agent · **Commit:** this entry's
- **Scope:** `40-constraints/constraints.md`, `decisions/D-0027.md`,
  `decisions/D-0028.md`, `decisions/D-0032.md` · prefixes `CON`, `D` · baseline
  `spec-v0.1`
- **Kind:** refined
- **Source:** `../ITERATIONS.md`'s rows I10a/I10b, I10 and I15, which already
  cite these runs by the commit their change landed as, "measured on its branch"
  (the convention its preamble states). The tree cited four branch commits that
  no history on `main` holds (the run ids still carry them); each is now the
  commit its change landed as: `d57ee14` for the probes and the pre-route
  checks, `03f37f93` for the 153.8 ps run (`--reuse` at `d295db2c` found that
  layout current), `b1c6e7b0` for the clock sweep, `0c8a99ac` for the 113 ps
  pyCircuit 6 run, which the run at `1b8ad364` reproduces (`../RESULTS.tsv`).
  `D-0028`'s two toolchain ids are pyCircuit's own commits and are now named as
  such on their line.
- **Clauses added:** none
- **Clauses modified:** `CON-TIME-001` (the measured paragraph's commit), `D-0027`,
  `D-0028`, `D-0032` (provenance only). No figure, level or `since=` changes.
- **Invalidates:** nothing; every figure is the one the same run recorded.

### 2026-12-15 — the verif clauses say how strongly they are checked: `gate=`

- **Author:** agent · **Commit:** this entry's
- **Scope:** `50-verification/acceptance.md`, `50-verification/model.md` ·
  prefixes `VER` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** the format's new `gate=` key (`docs/ndf-harness` FMT-META-001,
  decision D-0047 there), valued from the strength ladder HAR-FREE-002. Each
  value is the rung of the strongest stage that runs the clause's tests today,
  read off `designs/fir10ghz/tests` and `hdl/scripts/conform.sh`.
- **Clauses added:** none
- **Clauses modified:** `VER-GOLD-001`, `VER-BULK-001`, `VER-RANGE-001`,
  `VER-STREAM-001`, `VER-IDLE-001`, `VER-RESET-001`, `VER-COEF-001`,
  `VER-COEF-002` (`gate=simulation`: their tests need a simulated artifact and
  run in the `conform-rtl`, `conform-synth` and `conform-pnr` legs);
  `VER-SELF-001` (`gate=unit`: the oracle's self-check needs no artifact and
  runs in the `unit` stage). Metadata only; no body, `since=` or baseline
  change.
- **Invalidates:** nothing measured. `scripts/ndf.py coverage` now splits this
  tree's verif clauses and the L1 contracts they verify by rung.

### 2026-12-14 — Q-014: the SDC's pre-CTS latency is not in CON-TIME-001

- **Author:** agent · **Commit:** this entry's
- **Scope:** `open/Q-014.md` · prefixes `Q` · baseline `spec-v0.1`
- **Kind:** question
- **Source:** `scripts/ndf2constraints.py --gate`, which writes the SDC from the
  clauses and compares it with `../pnr/constraint.sdc`: equal in every timing
  constraint but `set_clock_latency 70 [get_clocks core_clock]`.
- **Clauses added:** `Q-014`
- **Clauses modified:** none.
- **Invalidates:** nothing. The SDC stays hand-written until Q-014 closes.

### 2026-12-10 — what a figure is worth in another: CON-OBJ-001, the exchange rate

- **Author:** andri · **Commit:** this entry's
- **Scope:** `40-constraints/constraints.md`, `decisions/D-0033.md` · prefixes `CON` `D` · baseline `spec-v0.1`
- **Kind:** added, decision
- **Source:** the user's rates of 2026-12-10 ([[D-0033]]), in the `kind=objective`
  clause the NDF format gained the same day (the harness tree's D-0042).
- **Clauses added:** `CON-OBJ-001`, `D-0033`
- **Clauses modified:** none. `since=0.1` on the new clause; no baseline change.
- **Invalidates:** nothing measured. The report now scores each run on
  CON-OBJ-001 (the board at the reference scores +0.00 by construction).

### 2026-12-09 — the power grid's IR-drop limit: CON-IR-001; Q-013, the base layout over it

- **Author:** andri · **Commit:** this entry's
- **Scope:** `40-constraints/constraints.md`, `open/Q-013.md` · prefixes `CON` `Q` · baseline `spec-v0.1`
- **Kind:** added, question
- **Source:** the user's limits of 2026-12-09 (static IR drop below 5 % and
  dynamic below 10 % of VDD), recorded as D-0038 in the harness tree
  (`docs/ndf-harness/`).
- **Clauses added:** `CON-IR-001`, `Q-013`
- **Clauses modified:** none. `since=0.1` on the new clause; no baseline change.
- **Invalidates:** nothing measured. The `ir-em` stage now holds ORFS's static
  IR drop to this clause — the base layout's 5.11 % on VDD FAILs it ([[Q-013]]).

### 2026-11-13 — D-0032: `c_in` and `c_shift` registered at the boundary, `c_shift` once a cell

- **Author:** andri · **Commit:** 0c8a99ac
- **Scope:** `decisions/D-0032.md`, `10-architecture/chain.md`,
  `30-interfaces/streaming.md`, `40-constraints/constraints.md`,
  `50-verification/model.md` · prefixes `D` `ARCH` `MAC` `IO` `CON` `VER` · baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** the user, 2026-11-13, choosing this change over a repair margin of 15, more
  placement settings, or leaving #160 open; commit 0c8a99ac's probes (the pyCircuit 6
  netlist at 113 ps, −2.72 ps on `c_shift` → coefficient enable; 25 settings at margin 10).
- **Clauses added:** `D-0032`.
- **Clauses modified:** `IO-COEF-001` (the shift lands at the edge ending the cycle after
  the `c_shift` cycle, with that cycle's `c_in`; why no result can tell); `MAC-CELL-001`
  (the coefficient register's enable is the cell's own registered copy of `c_shift`, its
  D the registered `c_in`; the six copies stay separate); `ARCH-BLOCK-001` (the
  coefficient port's registers, a normative row); `CON-RES-001` (a row of 14
  coefficient-port flip-flops; 2341 → 2355 at `W = 18`, 4011 → 4025 at `W = 32`);
  `VER-REF-001` (the reference shifts one edge earlier than the block, as it takes the
  sample); `CON-TIME-001` (met by +0.86 ps at 113 ps on pyCircuit 6, density 0.85; the
  pyCircuit 4 figure kept as history); `CON-RES-001`'s area (861 µm²). No `since=` bumped.
- **Invalidates:** every figure measured on the 2341-flip-flop netlist (area, power,
  routed flip-flops, the met-by figures of `CON-TIME-001`, which move with the run that
  measures this one); the surface map's `flip-flops-total` rows (a new
  `COEF_PORT_FLIP_FLOPS` term and row); `tests/test_params.py`'s count and structure tests.

### 2026-10-28 — D-0031: the chain retimed one cycle a cell, one level of arithmetic a stage; 113 ps (8.85 GHz) at L = 16

- **Author:** andri · **Commit:** b4524256
- **Scope:** `decisions/D-0031.md`, `README.md`, `00-charter/charter.md`,
  `00-charter/glossary.md`, `10-architecture/chain.md`, `20-behavior/filter.md`,
  `30-interfaces/streaming.md`, `40-constraints/constraints.md`,
  `50-verification/model.md` · prefixes `D` `ARCH` `MAC` `DEF` `FIR` `IO` `VER` `CON` `CHR` ·
  baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** the user, 2026-10-28 (quoted in D-0031: *"let's try the various options"*,
  *"okay, let's do it"*, and the five-cycle load gap chosen over hardware);
  `../ITERATIONS.md` I13 *register to register*, I14a–e, I14.
- **Clauses added:** `D-0031`.
- **Clauses modified:** `ARCH-CHAIN-001` (retimed one cycle a cell: no broadcast, the
  sample and the enable travel down the chain, two registers a partial-sum hop; heading
  extended); `ARCH-BLOCK-001` (the sample path to cell 5, the valid pipeline through the
  cells, `L = 16`, the output adder in six chunks over four stages, the sign's three
  copies); `MAC-CELL-001` (the element list: sample from upstream, the Booth rows
  registered, three one-layer product stages, accumulate stages A and B, four enable
  copies, the pair in halves; the cuts; the coefficient's read cycle); `MAC-REC-001`
  (read as hardware, with the retimed argument for `r[k+1][n-1]`); `DEF-TRANSPOSED-001`
  (the retimed form named); `FIR-LAT-001` (6 → 16 cycles, heading); `FIR-ADV-001` (cell
  `k`'s pair loads `11 - k` cycles after acceptance); `IO-COEF-003` (`c_shift` low five
  cycles after an accepted sample; a load costs eleven slots); `VER-STIM-001` (`load` and
  `partial` carry the five quiet cycles); `CON-TIME-001` (the paths, the target 137 →
  113 ps, I/O delays 22.6 ps, met-by figures); `CON-RES-001` (2341 / 4011 flip-flops;
  area); `CON-PWR-001` (power at 113 ps); `CHR-GOAL-001` (latency, the local datapath).
  The README's and the charter's target history. No `since=` bumped.
- **Invalidates:** every published figure of the `L = 6` design is now history; the
  surface map's flip-flop, enable, stage, adder and valid-pipeline rows (re-pointed at
  `fir_params`' new shape constants); `tests/test_params.py`'s structure tests (rewritten
  for the retimed chain); `fir6_model.LATENCY` and the bulk engine's (16), and
  `fir6_model.load_cycles` (the gap). The 137 ps design is the git tag `fir10ghz-137ps`.

### 2026-10-27 — D-0030: 137 ps (7.30 GHz), the fastest period the current RTL closes at

- **Author:** andri · **Commit:** 824375c5
- **Scope:** `decisions/D-0030.md`, `README.md`, `00-charter/charter.md`,
  `40-constraints/constraints.md` · prefixes `D` `CON` · baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** the user, 2026-10-27 (quoted in D-0030); `../ITERATIONS.md` I13; run
  `status_fir10ghz_b0301f1_dirty1242bc6454bb`.
- **Clauses added:** `D-0030`.
- **Clauses modified:** `CON-TIME-001` (the target 140 → 137 ps, I/O delays 27.4 ps, met by
  +1.93 ps; the 140 ps figures kept as history); `CON-RES-001` (569 µm² at 50 %);
  `CON-PWR-001` (16.8 mW = 2.30 pJ at 137 ps; the 140 ps figures kept). The README's and the
  charter's target history. No `since=` bumped.
- **Invalidates:** every figure measured at 140 ps as *current*; `report/REPORT.md` rebuilt
  through I13 (the private rendering in `docs/reports-internal/` not remade). The SDC and `design.yaml`'s `clock-ns` move with the clause; the surface map gains
  `D-0030: meta`.

### 2026-10-26 — D-0029: 140 ps (7.14 GHz) closes; the coefficient registers lose their reset, every stimulus loads a set after one

- **Author:** andri · **Commit:** e2ee59a7
- **Scope:** `decisions/D-0029.md`, `decisions/D-0005.md`, `README.md`,
  `00-charter/charter.md`, `00-charter/glossary.md`, `10-architecture/chain.md`,
  `20-behavior/filter.md`, `30-interfaces/streaming.md`, `40-constraints/constraints.md`,
  `50-verification/acceptance.md`, `50-verification/model.md` · prefixes `D` `CHR` `DEF`
  `ARCH` `FIR` `IO` `CON` `VER` · baseline `spec-v0.1`
- **Kind:** decision, refined, superseded
- **Source:** the user, 2026-10-26 (quoted in D-0029); `../ITERATIONS.md` I12; run
  `status_fir10ghz_7ba89ed_moved_313b4a0d0a68_756c74611879` and its `--reuse` at the commit.
- **Clauses added:** `D-0029`.
- **Clauses modified:** `CON-TIME-001` (the target 153.8 → 140 ps, I/O delays 28 ps, met by
  +5.84 ps; the 153.8 ps figures kept as history); `CON-RES-001` (564 µm², 773 routed);
  `CON-PWR-001` (16.7 mW = 2.34 pJ at 140 ps); `ARCH-RESET-001` (reset clears the valid
  pipeline and the enable copies only; the reset state is unique there alone);
  `FIR-RESET-001` (every result before the first whole load after a reset undefined, then
  the first `TAPS - 1`; the drain follows that load); `DEF-DRAIN-001` (a drain needs loaded
  coefficients); `IO-RST-001`; `CHR-SCOPE-001`, `CHR-GOAL-001` and the charter's preamble
  (the coefficients persist across reset until a load — an L0 change, the user's);
  `VER-RESET-001` (a zero load after the reset; samples before a load undefined but
  presented; every comparing stimulus loads after each reset); `VER-REF-001` (`c`
  undefined at the start and at reset). No `since=` bumped.
- **Superseded:** `D-0005` → `D-0029` (both halves of what it cleared are unreset; kept as
  history). Confirmed by the user's decision quoted in D-0029.
- **Invalidates:** the 153.8 ps slack, area and power figures as the current build's (kept
  as history); any test or stimulus that reads a result after a reset without a load.

### 2026-10-26 — D-0028: the accumulators and the data registers lose their reset; the first `TAPS - 1` results after a reset are undefined

- **Author:** andri · **Commit:** 1492d380
- **Scope:** `decisions/D-0028.md`, `00-charter/charter.md`, `00-charter/glossary.md`,
  `10-architecture/chain.md`, `20-behavior/filter.md`, `30-interfaces/streaming.md`,
  `40-constraints/constraints.md`, `50-verification/acceptance.md`,
  `50-verification/model.md` · prefixes `D` `CHR` `DEF` `ARCH` `MAC` `FIR` `IO` `CON` `VER` ·
  baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** the user, 2026-10-26 (quoted in D-0028); `../ITERATIONS.md` I11a–I11e, I11;
  pyCircuit `1afc298a` (`no_reset`).
- **Clauses modified:** `ARCH-RESET-001` (reset clears the coefficients and the valid
  pipeline only; the pairs and every data register have none); `FIR-RESET-001` (retitled;
  the first `TAPS - 1` results after a reset undefined, every later one exact, the drain for
  a zero-padded start); `MAC-REC-001` (line 3 is the drained chain, `k = 1..5`);
  `MAC-EQV-001` (base case from the drain; *Without a drain*, the sixth result exact from
  any state); `DEF-DRAIN-001` (a reset does not drain); `IO-RST-001` (the registers that
  have a reset); `CHR-SCOPE-001`, `CHR-GOAL-001` and the charter's preamble (the `TAPS - 1`
  exception — an L0 change, the user's); `VER-GOLD-001`, `VER-BULK-001` (the drain in every
  stream, `21 + len` cycles), `VER-RESET-001` (rewritten around the undefined results;
  random power-on contents), `VER-REF-001` (`r` undefined at the start and at reset);
  `CON-TIME-001`, `CON-RES-001`, `CON-PWR-001` (re-measured at 153.8 ps). No `since=` bumped.
- **Invalidates:** every result count derived from `16 + len` cycles per bulk stream
  (now `21 + len`; the compared results unchanged); the area, slack and power figures
  measured with reset gates on the data registers; `D-0005`'s "unique reset state" for the
  accumulators (kept as history).

### 2026-10-23 — D-0027: 153.8 ps (6.5 GHz) closes; CON-TIME-001 moves to it

- **Author:** andri · **Commit:** 6cea22ea
- **Scope:** `decisions/D-0027.md`, `10-architecture/chain.md`,
  `40-constraints/constraints.md`, `00-charter/charter.md`, `README.md` ·
  prefixes `D` `MAC` `CON` · baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** `../ITERATIONS.md` I10a, I10b, I10; runs `status_fir10ghz_clk153ps_6ec49f1`,
  `…_clk154ps_6ec49f1`, `…_5660b45`; the clock sweep of `experiments/clock-sweep`.
- **Clauses modified:** `MAC-CELL-001` (the coefficient register holds three sign
  parities beside the digits, 15 bits; the first 3:2 layer's sum takes them);
  `CON-RES-001` (coefficient flip-flops 6 × 15 = 90, total 1068 / 1779; area 612 µm²,
  777 routed); `CON-TIME-001` (the target 166.7 → 153.8 ps, I/O delays 30.76 ps, met
  by +9.52 ps; the 166.7 ps figures kept as history); `CON-PWR-001` (16.7 mW =
  2.57 pJ at 153.8 ps); `CHR-GOAL-001`'s preamble and the README (the retarget).
  No `since=` bumped.
- **Invalidates:** `tests/data/ndf_rtl_surface.yaml` (the flip-flop expressions,
  `D-0027`'s bucket); `tests/test_params.py`'s counts (1050 → 1068, 1761 → 1779);
  every figure in the report measured at 166.7 ps as the target's.

### 2026-10-23 — D-0026: the `rst` port is a two-cycle path under a reset protocol (IO-RST-001)

- **Author:** andri · **Commit:** b3a6738c
- **Scope:** `decisions/D-0026.md`, `30-interfaces/streaming.md`,
  `10-architecture/chain.md`, `20-behavior/filter.md`, `40-constraints/constraints.md`,
  `50-verification/model.md`, `50-verification/acceptance.md` · prefixes `D` `IO`
  `ARCH` `FIR` `CON` `VER` · baseline `spec-v0.1`
- **Kind:** decision, added, refined
- **Source:** the user, 2026-10-23 (commit b3a6738c): *"wait, the rst should not be used
  for timing optimization? rst times can be longer."*; I8's routed layout read per
  reset endpoint; `../ITERATIONS.md` I9a.
- **Clauses added:** `IO-RST-001` (the protocol: `rst` held N = 2 cycles, `x_valid`
  and `c_shift` low for N after it, the outputs undefined in the N − 1 cycles after a
  reset's first; `since=0.1` tentative, as every clause here).
- **Clauses modified:** `IO-SIG-001` (`rst`: "held at least N cycles" in place of
  "one cycle is sufficient"); `ARCH-RESET-001` (registers MAY take `rst` up to
  N − 1 cycles apart; why the protocol makes that safe); `FIR-RESET-001` ("after
  reset" is after the protocol; the undefined cycles); `CON-TIME-001` (the reset
  path, an N-cycle path); `VER-STIM-001` (`reset` is the protocol, window
  included); `VER-BULK-001` (the trace `2N + 6 + L + len` = `16 + len` cycles);
  `VER-RESET-001` (the reset-skew test and its control; `verifies=` gains
  `IO-RST-001`); `VER-DUT-001` (the gate legs' reset is the protocol). No
  `since=` bumped.
- **Invalidates:** VER-BULK-001's cycle figures (~19.5 → ~22.5 million at the
  floor) and every `stimulus.tsv` cycle count; `tests/data/ndf_rtl_surface.yaml`
  row `ver-reset-001` (regex and symbols), buckets for `IO-RST-001` and `D-0026`;
  the power stage's VCD (its trace starts every stream with the protocol's reset).

### 2026-10-21 — D-0025: 166.7 ps closes at latency six; CON-TIME-001 moves to it

- **Author:** andri · **Commit:** 6a306425
- **Scope:** `decisions/D-0025.md`, `40-constraints/constraints.md`,
  `00-charter/charter.md`, `README.md` · prefixes `D` `CON` · baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** `../ITERATIONS.md` I8a–I8g, I8; runs `status_fir10ghz_a864385`,
  `…_6c1b4ff`.
- **Clauses added:** `D-0025` — `SETUP_SLACK_MARGIN 10`, `set_max_fanout 32`
  (D-0024's 16 flagged the clock tree's leaves), no full-adder cells; the target
  166.7 ps; met by +2.58 ps.
- **Clauses modified:** `CON-TIME-001` (**target 181.8 → 166.7 ps**, I/O
  36.36 → 33.34 ps; met by 2.58 ps, the 181.8 ps figures kept as history),
  `CON-RES-001` (597 µm², 759 routed), `CON-PWR-001` (15.3 mW = 2.55 pJ at
  166.7 ps). The charter's and README's target sentence. `since=` not bumped.
- **Invalidates:** `../pnr/constraint.sdc` (`clk_period 166.7`,
  `set_max_fanout 32`), `../pnr/config.mk` (`SETUP_SLACK_MARGIN`,
  `ADDER_MAP_FILE`), `../design.yaml` (`clock-ns: 0.1667`),
  `../../../hdl/scripts/power.sh` (10 fs ticks); every I3 figure as a statement
  of the current build.

---

### 2026-10-21 — D-0024: a design-wide fan-out limit for the reset tree

- **Author:** andri · **Commit:** 0799a162
- **Scope:** `decisions/D-0024.md` · prefix `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** `../ITERATIONS.md` I7, I7a, I7b.
- **Clauses added:** `D-0024` — `set_max_fanout 16 [current_design]` in the SDC.
- **Clauses modified:** none: a design rule the layout is built with, not a
  requirement on the block. `since=` not bumped.
- **Invalidates:** `../pnr/constraint.sdc`.

---

### 2026-10-21 — D-0023: radix-4 Booth over a coefficient held encoded

- **Author:** andri · **Commit:** cef58fc9
- **Scope:** `decisions/D-0023.md`, `10-architecture/chain.md`,
  `30-interfaces/streaming.md`, `40-constraints/constraints.md` · prefixes `D`
  `MAC` `ARCH` `IO` `CON` · baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** `../ITERATIONS.md` I6; runs `status_fir10ghz_clk167ps_cfe82e9`,
  `…_clk166ps_cfe82e9`; an exhaustive check of the Booth rows over all int8 pairs.
- **Clauses added:** `D-0023` — the coefficient held as four Booth digits,
  encoded at `c_in`; five product rows; one layer in the first stage.
- **Clauses modified:** `MAC-CELL-001` (the coefficient register 12 bits, the
  product stage's rows, the cut positions), `IO-COEF-001` (`c[k]` is the value
  of the digits), `ARCH-RESET-001` (six valid-pipeline registers),
  `CON-TIME-001` (the product path; the first stage one layer), `CON-RES-001`
  (coefficient flip-flops 48 → 72, totals 1050 / 1761). `since=` not bumped.
- **Invalidates:** the surface map's coefficient and total rows;
  `../tests/test_params.py`'s coefficient-register width and `c_in` sources.

---

### 2026-10-21 — D-0022: the output adder in four chunks

- **Author:** andri · **Commit:** 380da377
- **Scope:** `decisions/D-0022.md`, `10-architecture/chain.md`,
  `40-constraints/constraints.md` · prefixes `D` `ARCH` `CON` · baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** `../ITERATIONS.md` I5; runs `status_fir10ghz_clk167ps_4d1423d`,
  `…_clk166ps_4d1423d`.
- **Clauses added:** `D-0022` — four chunks, 5 / 4 / 4 / 5 at `W = 18`.
- **Clauses modified:** `ARCH-BLOCK-001` (the adder's normative block, four
  chunks, three mux levels), `CON-TIME-001` (the adder path; the control path
  starts at `v0`; the broadcast ends at the sample registers), `CON-RES-001`
  (output adder flip-flops 33 → 36, totals 1026 / 1737). `since=` not bumped.
- **Invalidates:** the surface map's output-adder rows (expression and `nth`);
  `../tests/test_params.py`'s adder widths.

---

### 2026-10-21 — D-0021: latency six, every cell registers the sample

- **Author:** andri · **Commit:** a7d61bf7
- **Scope:** `decisions/D-0021.md`, `10-architecture/chain.md`,
  `20-behavior/filter.md`, `30-interfaces/streaming.md`,
  `40-constraints/constraints.md`, `50-verification/acceptance.md` · prefixes
  `D` `ARCH` `MAC` `FIR` `IO` `PRM` `CON` `VER` · baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** `../ITERATIONS.md` I4a, I4b, I4; runs `status_fir10ghz_91112d2`,
  `…_clk167ps_91112d2`, `…_clk166ps_91112d2`, `…_clk167ps_122c890`.
- **Clauses added:** `D-0021` — a `sample_reg` in every cell (hierarchy kept),
  `x_valid` registered at the boundary as the valid pipeline's `v0`; `L = 6`.
- **Clauses modified:** `FIR-LAT-001` (**L 5 → 6**, the six cycles, history),
  `IO-RES-001` (`L = 6`), `IO-COEF-002` (the coefficient is read in the cycle
  after acceptance), `ARCH-BLOCK-001` (six valid bits, `v0`; the broadcast ends
  at the cells' sample registers), `MAC-CELL-001` (eight elements: the sample
  register; `e[k]` is `x_valid` three cycles late), `PRM-TAPS-001` (six cycles),
  `CON-TIME-001` (the sample and product paths; NOT met by 4.01 ps on `rst`),
  `CON-RES-001` (sample flip-flops 48, valid 6, totals 1023 / 1733; 569 µm²,
  768 routed), `VER-BULK-001` (13 + len cycles). `since=` not bumped.
- **Invalidates:** the surface map's flip-flop totals; `../tests/test_params.py`'s
  structural counts; `../pnr/config.mk` (`SYNTH_KEEP_MODULES` gains
  `sample_reg`); `../tests/fir6_model.py`, `../tests/sim/fir6_sim.cpp`
  (`LATENCY = 6`); every I3 figure as a statement of the current build.

---

### 2026-10-21 — D-0020: the I/O delays against a clock carrying the block's insertion (Q-012's option 2)

- **Author:** andri · **Commit:** 842ade61
- **Scope:** `decisions/D-0020.md`, `open/Q-012.md`,
  `40-constraints/constraints.md` · prefixes `D` `Q` `CON` · baseline
  `spec-v0.1`
- **Kind:** decision, refined
- **Source:** the user, 2026-10-21 (commit 842ade61, 6 GHz on option 2 as the
  recommendation); runs `status_fir10ghz_0a1a882`, `…_3ded30d`, `…_49a1fab`
  (`../ITERATIONS.md` I4a); a per-pin read of I3's `6_final.odb`.
- **Clauses added:** `D-0020` — a virtual reference clock with source latency
  50 ps early / 77 ps late; 20 % kept; an ideal 70 ps on `core_clock` before
  CTS.
- **Clauses modified:** `CON-TIME-001` (a `reference clock` line in the target
  block; the assumption on the environment stated; the current build now NOT
  met at 181.8 ps, −15.39 ps on `x_data`, the ideal-edge figures kept as
  history). `Q-012` (a section: option 2 taken; status stays `closed`).
  `since=` not bumped.
- **Invalidates:** `../pnr/constraint.sdc` (the virtual clock); every port-path
  figure measured against the ideal edge (I0–I3) as a statement of the rule.

---

### 2026-10-20 — D-0019: 181.8 ps closes at latency five; CON-TIME-001 moves to it

- **Author:** andri · **Commit:** 239fd857
- **Scope:** `decisions/D-0019.md`, `10-architecture/chain.md`,
  `40-constraints/constraints.md` · prefixes `D` `ARCH` `MAC` `CON` · baseline
  `spec-v0.1`
- **Kind:** decision, refined
- **Source:** `../experiments/deep-routes/README.md` (I3 probes, 2026-10-20 at
  `c85e1bd` / `9365cac`); `scripts/flow.sh --design fir10ghz` explorations at
  `99abef0`, `f694e24`, `067c51b`, `1d36d03` and the base run at `040e4a9`
  (`../ITERATIONS.md` I3); `../experiments/clock-sweep` at `1a129a4`.
- **Clauses added:** `D-0019` — each cell registers its own accumulator enable
  (`acc_en_reg`, hierarchy kept through synthesis), the output adder's carry as
  carry-in, and the adder a conditional-sum adder in three chunks cut between
  its levels; `L = 5` unchanged; 181.8 ps met by +3.68 ps.
- **Clauses modified:** `CON-TIME-001` (**target 250 → 181.8 ps**, I/O delays
  50 → 36.36 ps at the same 20 %; the enable and output adder paths; the
  measured block at 181.8 ps, D-0017's 250 ps figures kept as history),
  `CON-RES-001` (an `enable flip-flops` row, 6; output adder flip-flops 28 → 33;
  totals 963 → 974 and 1670 → 1684; 551 µm², 719 routed), `CON-PWR-001`
  (12.6 mW = 2.29 pJ at 181.8 ps), `ARCH-BLOCK-001` (the enable from `v1`, the
  conditional-sum adder), `MAC-CELL-001` (seven elements: the enable register).
  `since=` not bumped.
- **Invalidates:** the surface map's flip-flop totals and output-adder rows
  (expressions moved, `nth` moved) and a new `enable-flip-flops` row and
  `D-0019` bucket; `../tests/test_params.py`'s structural counts;
  `../pnr/constraint.sdc` (`clk_period 181.8`), `../design.yaml`
  (`clock-ns: 0.1818`), `../pnr/config.mk` (`SYNTH_KEEP_MODULES`); every I2
  figure as a statement of the current build.

---

### 2026-10-20 — D-0018: the target moves from 100 ps to 181.8 ps (5.5 GHz), closing Q-012

- **Author:** andri · **Commit:** 7a0545c6
- **Scope:** `decisions/D-0018.md`, `open/Q-012.md`, `40-constraints/constraints.md`,
  `00-charter/charter.md`, `README.md`, `ndf.yaml` (comment) · prefixes `D` `Q`
  `CON` · baseline `spec-v0.1`
- **Kind:** decision, question
- **Source:** the user, 2026-10-20, answering Q-012: *"okay, let's change to a
  target frequency of 5.5 GHz"*; evidence `../ITERATIONS.md` I1 (ports fail
  before any logic at 100 ps) and I2 (190 ps closes every path, ports included).
- **Clauses added:** `D-0018` — target 181.8 ps, latency ceiling 25 kept,
  CON-TIME-001's 20 % I/O rule kept, name `fir10ghz` kept as history.
- **Clauses modified:** `Q-012` (`status=open` → `closed`, a closing section;
  `blocks=` kept), `CON-TIME-001` (prose only: the goal it waits for is now
  181.8 ps, and Q-012 is closed; **target, I/O delays and SDC unchanged at
  250 ps** until a step closes 181.8 ps, TODO #130f). The charter's and README's
  introductions name the new goal. `since=` not bumped.
- **Invalidates:** the surface map's `Q-012` comment (now closed) and a new
  `D-0018` row; every "toward 100 ps" in `../ITERATIONS.md`, `../hw/` comments
  and D-0016/D-0017 as a statement of the current goal (they stay as history).

---

### 2026-10-20 — D-0017: a second cut in every cell's tree and the output adder in two stages, latency five

- **Author:** andri · **Commit:** bfed692c
- **Scope:** `decisions/D-0017.md`, `10-architecture/chain.md`,
  `20-behavior/filter.md`, `30-interfaces/streaming.md`,
  `40-constraints/constraints.md`, `50-verification/acceptance.md`,
  `00-charter/glossary.md` · prefixes `D` `FIR` `IO` `ARCH` `MAC` `DEF` `PRM`
  `CON` `VER` · baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** `../experiments/deep-routes/README.md` (ten probes at 100 ps,
  2026-10-20 at `677e427`), and `scripts/flow.sh --design fir10ghz` at
  `98298e3` with `--clock-ns` 0.1 / 0.15 / 0.175 / 0.19 explorations
  (`../ITERATIONS.md` `I2`).
- **Clauses added:** `D-0017` — route `s3o_a2`, `L = 5`; the probes, why the
  adder alone and the deeper routes were rejected, what was spent, the period
  reached (190 ps closed, ~175 ps reg → reg wall).
- **Clauses modified:** `FIR-LAT-001` (3 → 5 cycles, the five cycles named),
  `FIR-ADV-001` (the pair loads two cycles after acceptance), `IO-RES-001`
  (`L = 5`), `ARCH-BLOCK-001` (valid pipeline five deep, `v2` the enable, the
  output adder in two stages), `ARCH-CHAIN-001` (cut twice), `ARCH-RESET-001`
  (five valid bits; the adder's stage registers MAY be unreset), `MAC-CELL-001`
  (six elements: a second stage register; a 4:2 accumulate; enable `v2`),
  `MAC-REC-001` (two cycles late), `DEF-CELL-001`, `PRM-TAPS-001` (five
  cycles), `CON-TIME-001` (path list; the measured block now +39 ps at 250 ps,
  the D-0015 figures kept as history; target, I/O delays and SDC unchanged),
  `CON-RES-001` (963 / 1670 flip-flops, a new `output adder flip-flops` row,
  529 µm²), `CON-PWR-001` (8.84 mW = 2.21 pJ), `VER-BULK-001` (12 + len
  cycles). `since=` not bumped.
- **Invalidates:** the surface map's flip-flop rows (expressions moved; new
  `output-adder-flip-flops*` rows; `D-0017` and `Q-012` bucketed), the
  structural counts in `../tests/test_params.py`, `LATENCY` in
  `../hw/fir_params.py`, `../tests/fir6_model.py` and
  `../tests/sim/fir6_sim.cpp`; every I0/I1 figure as a statement of the current
  build.

---

### 2026-10-20 — Q-012: at 100 ps no output path closes against an ideal-referenced I/O delay

- **Author:** andri · **Commit:** 51a58bfa
- **Scope:** `open/Q-012.md` · prefixes `Q` · baseline `spec-v0.1`
- **Kind:** question
- **Source:** `scripts/flow.sh --design fir10ghz --clock-ns 0.1` at `31905e9`,
  2026-10-20 (run `status_fir10ghz_clk100ps_ea276b3`, `../ITERATIONS.md` `I1`),
  and a per-endpoint timing read of its `6_final.odb`.
- **Clauses added:** `Q-012` (blocks `CON-TIME-001`): with propagated clocks
  and the 20 % I/O delays referenced to the ideal edge, launch insertion
  (72-76 ps) plus clk-to-q (33-42 ps) already exceeds the 80 ps an output path
  is left; `y_valid` -42.31 ps and `y_data` -63.09 ps from registered outputs,
  and still -22 / -43 ps at 0 %. Four readings with their latency cost; option 3
  (a stated insertion budget, 20 % kept, every input registered, L + 1)
  recommended, put to the user.
- **Clauses modified:** none. `CON-TIME-001` and the SDC are unchanged (250 ps,
  20 %): the reading is the user's decision. `since=` not bumped.
- **Invalidates:** nothing.

---

### 2026-10-20 — forked from `designs/fir/ndf/` as the fir10ghz tree

- **Author:** andri · **Commit:** 4c7666b1
- **Scope:** the whole tree, copied from `designs/fir/ndf/` at `605c58a`;
  `ndf.yaml`, `README.md`, `00-charter/charter.md` (prose only),
  `50-verification/model.md` (paths), `decisions/D-0016.md`, and outside the
  tree `../tests/data/ndf_rtl_surface.yaml` (`D-0016: meta`) · prefixes `D` ·
  baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user, 2026-10-20 (commit 4c7666b1): a new design `fir10ghz`, based
  on `fir`, targeting 10 GHz with output latency up to 25 cycles.
- **Clauses added:** `D-0016`.
- **Clauses modified:** `VER-MODEL-001` (`model=` repointed from
  `designs/fir/tests/fir6_model.py` to this design's copy) and the two
  `designs/fir/hw/` paths in `50-verification/model.md` (`VER-MODEL-001`'s
  independence property, `VER-SELF-001`), now this design's `hw/`: the same
  rule about the same files, in this tree. No clause moves in substance:
  `CON-TIME-001` stays at 250 ps and `FIR-LAT-001` at three cycles until a
  measured step moves them. `since=` not bumped. `D-0001`…`D-0015`,
  `Q-001`…`Q-011` and every entry below are `fir`'s, kept as this tree's
  history.
- **Invalidates:** nothing in `fir`. Every measured figure in this tree is
  `fir`'s until this design's own flow run restates it (`../ITERATIONS.md`,
  `I0`).

---

### 2026-10-14 — 250 ps measured: met by 10 ps, and what the pipeline costs

- **Author:** andri · **Commit:** 9faf54d6
- **Scope:** `40-constraints/constraints.md`, `decisions/D-0015.md`,
  `open/Q-010.md` · prefixes `CON` `D` `Q` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** `scripts/flow.sh --design fir` at `c97df7d` on 2026-10-14 (every
  stage ok but `signoff`, PARTIAL as on every ASAP7 run — no LVS deck), and the
  clock sweep at `91c7d82`, thirteen targets 1000–200 ps.
- **Clauses modified:**
  `CON-TIME-001` (measured block at 250 ps: **+10 ps** at TT, hold met at FF,
  Fmax 4160.69 MHz, 454 µm² at 48 %, 0 router DRC; the worst path and why it is
  17 ps below the probe; wall ~208 ps; signoff DRC 27, 13 in this routing);
  `CON-RES-001` (area 454 µm², 510 routed flip-flops of the 717, flat across
  the sweep); `CON-PWR-001` (7.03 mW, **1.76 pJ per cycle**, 100 % of 11 309 pins
  seeded; the one-cycle block's 1.18 pJ kept as prose, and where the half again
  went); `CON-TECH-001` (leakage 23.5 → 34.6 µW, 0.8 → 0.5 %);
  `D-0015` (the measured implementation and the energy cost, under What was
  spent); `Q-010` (a head note: +10 ps at 250 ps, what is still unmodelled and
  why it weighs more at 4 GHz — **still `status=open`**). `since=` not bumped.
- **Invalidates:** the clock sweep's 2026-10-05 table as a statement about the
  design (kept, labelled as the one-cycle structure's).

---

### 2026-10-14 — the target period moves to 250 ps

- **Author:** andri · **Commit:** c97df7dd
- **Scope:** `40-constraints/constraints.md`, and outside this tree
  `designs/fir/pnr/constraint.sdc` and `designs/fir/design.yaml` · prefixes
  `CON` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** the user's 4 GHz goal of 2026-10-13 and [[D-0015]], which put the
  structure in place first (the previous entry).
- **Clauses modified:** `CON-TIME-001` (target 400 → **250 ps**, I/O delays 80 →
  50 ps; the measured block at 400 ps kept and labelled as the one-cycle
  structure's, the 250 ps figures to be restated from the implementation's run
  in a following change). `since=` not bumped.
- **Invalidates:** every timing figure read against 400 ps; the clock sweep's
  wall is re-measured below 300 ps (TODO #124e).

---

### 2026-10-14 — latency three: one cut in every cell's tree and an output register, for 250 ps

- **Author:** andri · **Commit:** 1d7e6dae
- **Scope:** `20-behavior/filter.md`, `10-architecture/chain.md`,
  `30-interfaces/streaming.md`, `00-charter/glossary.md`,
  `00-charter/charter.md`, `40-constraints/constraints.md`,
  `50-verification/acceptance.md`, `50-verification/model.md`,
  `decisions/D-0015.md`, `decisions/D-0001.md`, `decisions/D-0009.md`,
  `open/Q-004.md`, and outside this tree `designs/fir/hw/`,
  `designs/fir/tests/` and the surface map · prefixes `FIR` `ARCH` `MAC` `IO`
  `DEF` `CHR` `CON` `PRM` `VER` `D` `Q` · baseline `spec-v0.1`
- **Kind:** decision + refined
- **Source:** the user's instruction of 2026-10-13 — *"as a next goal, we want
  to make it run at 4 GHz … in-out latency is allowed to be up to 20 cycles"* —
  and their choice of route `s2o` on 2026-10-14 from the five that close 250 ps
  in the pipeline-routes experiment of 2026-10-13.
- **Clauses added:** `D-0015`
- **Clauses modified:**
  `FIR-LAT-001` (one cycle → **`L = 3`**, a normative row; counted in clock
  cycles, the pipeline free-runs; retitled "Fixed latency of three cycles");
  `FIR-ADV-001` (the chain's state — coefficients and accumulator pairs —
  advances once per accepted sample, the pairs in the cycle after acceptance;
  the in-flight registers free-run and are not state);
  `FIR-RESET-001` (a sample accepted in the `L - 1` cycles before a reset is
  discarded);
  `ARCH-BLOCK-001` (four things → five: the valid pipeline `v1 → v2 → y_valid`,
  whose `v1` enables the accumulators, and the `W`-bit output register;
  a normative block);
  `ARCH-CHAIN-001` (the diagram's output and the uniform cut);
  `ARCH-RESET-001` (reset clears the valid pipeline too; the stage and output
  registers MAY be left without reset);
  `MAC-CELL-001` (four elements → five: product stage, stage register of four
  `W`-bit rows, accumulate stage; accumulator enable `v1`; the cut is the same in
  every cell and is a requirement);
  `MAC-REC-001` (read as hardware over two cycles; why the upstream pair still
  holds `r[k+1][n-1]` — the equation unchanged);
  `MAC-EQV-001` (a paragraph: the proof is over the equation, re-read against the
  cut on 2026-10-14, and stands);
  `IO-SAMP-001`, `IO-RES-001` (the cycles `L` after an accepted sample),
  `IO-NOBP-001` (the output register is a pipeline stage, not a buffer),
  `IO-COEF-002` (samples in flight do not change the window or `n0`),
  `IO-COEF-003` (a shift MAY overlap a sample in flight);
  `DEF-SAMPLE-001`, `DEF-TRANSPOSED-001`, `DEF-DRAIN-001`, `DEF-CELL-001` (the
  idle-cycle and stage-register readings);
  `CHR-GOAL-001` (goal 2: minimum latency → a small fixed latency);
  `CON-TIME-001` (the path list rewritten for the cut and the output register;
  the rejected-routes paragraph says (a) was taken — **the 400 ps target and
  its measured block are unchanged here** and move with the SDC in TODO #124e);
  `CON-RES-001` (717 flip-flops at `W = 18`, 1235 at `W = 32`; stage, output
  and valid rows; synthesis measured 717; area deferred to the implementation's
  run, the previous table kept as prose);
  `PRM-TAPS-001` (latency three at any `N`; no longer "the transposed form's
  distinguishing property");
  `VER-STREAM-001` (`t+1` → `t+L`; retitled), `VER-BULK-001` (`8 + len` →
  `7 + L + len`, ~16.5 million cycles at the floor), `VER-IDLE-001` (gaps
  shorter than `L`, with each result's timing), `VER-REF-001` (a line of `L`
  entries in place of the previous cycle's `x_valid`; reset clears it);
  `D-0001` and `D-0009` (a head admonition each — latency given up in part;
  alternative (a) taken); `Q-004` (a paragraph on the enable and output
  register — **still `status=open`**).
  `since=` not bumped on any clause (not asked of the user).
- **Invalidates:** every latency figure stated as 1 (the flow report's
  `latency_cycles` now reads 3); `CON-RES-001`'s 265 and 433; the surface map's
  flip-flop rows (rewritten, three added, plus `latency` and
  `output-register-width`); `CON-TIME-001`'s and `CON-PWR-001`'s measured blocks
  and the area figure, which describe the one-cycle structure until TODO #124e
  restates them.

---

### 2026-10-05 — carry-save accumulators, and the target period moves to 400 ps

- **Author:** andri · **Commit:** 2b5ff533
- **Scope:** `10-architecture/chain.md`, `20-behavior/filter.md`,
  `00-charter/glossary.md`, `40-constraints/constraints.md`,
  `decisions/D-0014.md`, `open/Q-010.md`, and outside this tree
  `designs/fir/pnr/constraint.sdc`, `designs/fir/design.yaml`, `designs/fir/hw/`
  and the surface map · prefixes `ARCH` `MAC` `DEF` `FIR` `PRM` `CON` `D` `Q` ·
  baseline `spec-v0.1`
- **Kind:** decision + refined
- **Source:** the user's choice of 2026-10-05, asked to make the filter faster —
  *carry-save, at a 400 ps target* (commit 2b5ff533; not the fused multiply-accumulate) — on the evidence of the
  arithmetic-routes experiment of 2026-09-28 (TODO #117), whose `cs@400` probe
  routed with +18 ps at 323 µm².
- **Clauses added:** `D-0014`
- **Clauses modified:**
  `MAC-CELL-001` (the multiplier and the adder become one multiply-add tree of
  3:2 compressors over Baugh-Wooley partial products and the upstream pair; the
  accumulator register becomes a (sum, carry) pair; one width for every cell);
  `ARCH-BLOCK-001` (three things → four: the output adder `s[0] + k[0]`; the
  cells are identical in structure again);
  `ARCH-CHAIN-001` (the diagram carries pairs and the output adder);
  `ARCH-RESET-001` (reset clears both halves of each pair);
  `MAC-REC-001` (read as hardware over the pair's value; the recurrence itself
  unchanged, so `MAC-EQV-001`'s proof stands);
  `DEF-CELL-001` (the cell's elements renamed);
  `FIR-EXACT-001` (exactness is of values: redundant form and arithmetic modulo
  `2^W` are admitted where `FIR-RANGE-001` bounds the value — the old wording
  "sign extension and never a discarded bit" would have forbidden the
  compressors' dropped carries, which carry no value);
  `FIR-RANGE-001` (one sentence: the per-cell bounds size the width, not "the
  tapered widths");
  `PRM-ACCW-001` (`default=tapered explore=32` → **`default=18 explore=32`**; the
  per-cell table stays as the bound, and tapering is no longer admitted);
  `CON-TIME-001` (target 600 → **400 ps**, I/O delays 120 → 80 ps; path list
  rewritten with the output path, and corrected — the dominant path starts at
  the `x_data` port, not a register; measured block restated from the
  implementation's run);
  `CON-RES-001` (six trees and one adder; 265 flip-flops at W = 18, 433 at
  W = 32; area restated; the previous table kept as prose);
  `Q-010` (a head admonition with the 400 ps margin, retitled — **still
  `status=open`**);
  `CON-PWR-001` (the measured block restated from this structure's `power`
  run at 400 ps — 2.94 mW, 1.18 pJ per cycle, 100 % of pins seeded; the
  default-toggle comparison kept and marked as the previous structure's);
  `CON-TECH-001` (the leakage figure it quotes, 28.3 µW → 23.5 µW).
  `since=` **not** bumped on any clause; no approval sought for one.
- **Invalidates:** every figure denominated in this block's clock — 1.667 GHz
  becomes 2.5 GHz and 1.667 GS/s becomes 2.5 GS/s. The 153-flip-flop count, the
  tapered width table as a build, the five `mac_cell_w*` module shapes and the
  five-proof `lec` comment in `design.yaml`. `CON-PWR-001`'s 2.42 mW, now a
  statement about the previous structure only. Surface-map rows
  `acc-width-default`, `product-width`, `flip-flops-total`,
  `accumulator-flip-flops`, `multiplier-count`, `adder-count` (now `adder-width`)
  and `adder-width-total` (now `adder-width-uniform`) re-pointed; three rows added.

### 2026-09-28 — the target period moves to 600 ps, and the block meets it

- **Author:** andri · **Commit:** b7d7fccb
- **Scope:** `40-constraints/constraints.md`, `decisions/D-0013.md`,
  `open/Q-010.md`, and outside this tree `designs/fir/pnr/constraint.sdc` and
  `designs/fir/design.yaml` · prefixes `CON` `D` `Q` · baseline `spec-v0.1`
- **Kind:** decision + refined
- **Source:** the user's instruction of 2026-09-28 — *"let's first set it to
  600ps. later, we might want to apply architectural changes to reach higher
  frequency."* — acting on the nine-point clock sweep of the same day (TODO
  #114) and on the base place-and-route run at the new target.
- **Clauses added:** `D-0013`
- **Clauses modified:**
  `CON-TIME-001` (target period 500 → **600 ps**, I/O delays 100 → 120 ps at the
  same 20 %; the measured block restated from the 2026-09-28 base run — +15 ps
  setup at TT, TNS 0, 0 violating endpoints, 0 hold violations, Fmax
  1710.53 MHz, 358 µm², 0 DRC — and the clause now reads MET where it read FAIL;
  `since=` **not** bumped, no approval sought for one);
  `CON-RES-001` (area 379 → **358 µm²**, utilisation 55 → 52 %, same netlist at a
  period it meets);
  `Q-010` (title, a head admonition, reading 2 marked TAKEN, the closing criteria
  struck where [[D-0013]] settled them — **still `status=open`**, because the
  2.5 % margin, the missing OCV and derate, the single RC corner and the bulk DRC
  attribution are all untouched by the decision).
- **Invalidates:** every figure denominated in this block's clock. 2 GHz becomes
  1.667 GHz and one sample per cycle becomes 1.667 GS/s, so any statement of this
  design's throughput outside this tree is stale. The −63 ps / 379 µm² / 55 %
  figures remain true of a 500 ps target and are no longer true of the clause.
  `designs/fir/experiments/clock-sweep/` is unaffected in substance — it measured
  nine targets, of which 600 ps is one — but its prose refers to 500 ps as "the
  design's own period" and is restated in the same change.

**A note on the two `+15 ps`.** This clause has now read +15 ps twice, at two
different corners against two different periods: 2026-09-18 at FF against 500 ps,
which [[D-0012]] retired, and 2026-09-28 at TT against 600 ps, which is this
entry. They are unrelated measurements that happen to share a digit, and both are
in the clause with their corners named for that reason.

### 2026-09-28 — the clock sweep re-measured at TT, and what it tells Q-010

**What changed.** Nothing in the design or in any clause. The nine-point clock
sweep was re-run at TT with hold at FF (TODO #114). Before this it had only been
measured at the FF corner [[D-0012]] retired. [[Q-010]] now carries what the new
curve says about the −63 ps miss. No target closes at 500 ps. The achieved period
stops moving at about 551 ps. The fastest period that closes is about 585 ps (the
600 ps target, +15 ps). The FF-era "10 % margin costs 5.5 % area" is withdrawn.

**Clauses modified.** None. *(Superseded within the day by the entry above, which
moved `CON-TIME-001` on the evidence this entry describes. Kept rather than
rewritten: the sweep and the decision are two changes, and the log says so.)*

**Open questions / decisions.** [[Q-010]] gains a sweep section and a line under
readings 2 and 3. It stays open and still holds the choice between them.
**[[CON-TIME-001]] is untouched at 500 ps.** Whether to relax it is a product
decision for a human, and this change does not take it.

---

## 2026-09-28 — the TT figures reproduced from a committed tree

**What changed.** Nothing in the design or the requirement. The figures the
2026-09-23 entry below put into [[CON-TIME-001]] and [[CON-RES-001]] came from a run
on a working tree that was never committed, so no one could reproduce them. A full
`scripts/flow.sh --design fir` from committed `f21a93b`, in a detached worktree
nothing moved during the run, produced report `status_fir_45812fb` (clean, not
`_moved_`). Its `pnr.txt` carries `corner TT` and `hold_corner FF`, and the finish
report reads max paths at `tc` and min paths at `bc`. Every figure matches: setup
−63 ps, TNS −1203 ps, 33 violating endpoints, Fmax 1775.89 MHz, 379 µm² at 55 %,
0 DRC, 0 hold violations. `pnr` returns PARTIAL on the setup miss, so `signoff`
and `power` are `not-run` in that report.

**Clauses modified.**

- **[[CON-TIME-001]]** — the paragraph before the measured block names the
  committed run as the one the figures rest on, and the hold row gains its worst
  slack at FF, +33 ps. No number changed.
- **[[CON-RES-001]]** — the area line names the same reproducing run. The figure
  is unchanged.

**Open questions / decisions.** None raised. [[D-0012]] still holds why TT is the
corner. [[Q-010]] still holds the −63 ps miss and whether to relax the target.

---

## 2026-09-23 — place-and-route had never run at the corner this tree names

**What changed.** Not the design. [[CON-TECH-001]] states `corner TT, nominal
voltage and temperature` as a MUST and says every timing and area figure here is
read against it. Synthesis and power honoured that; place-and-route did not. The
vendored OpenROAD flow's ASAP7 platform defaults to `CORNER ?= BC`, which is the
**FF** liberty — the fast corner — and nothing in this repository overrode it, so
every post-route number this tree published described a corner it does not name.
Run at TT, the block **misses its 500 ps period by 63 ps** and [[CON-TIME-001]]'s
own wording makes that non-conforming. [[D-0012]] holds the finding, the evidence
and the cost.

**Clauses modified.**

- **[[CON-TIME-001]]** — the measured-closure paragraph is replaced by an
  `ndf:normative` block at the 2026-09-23 run: setup −63 ps at TT, TNS −1203 ps,
  33 violating endpoints, FAIL; hold 0 endpoints at FF, MET; Fmax 1775.89 MHz;
  379 µm² at 55 %; 0 DRC. It states plainly that the build is non-conforming, and
  keeps the superseded +15 ps on the page with the reason it was wrong. The
  **requirement itself is untouched at 500 ps**.
- **[[CON-RES-001]]** — area moves from **348 µm² at 50 %** to **379 µm² at 55 %**.
  The 9 % is what the same netlist costs when the resizer meets the period against
  the typical-case library instead of the fast one; the structural counts the
  clause states did not move.
- **[[Q-010]]** — rewritten around what is now true. Its "margin is 15 ps"
  section is struck: there is no margin, the block misses the period, and the
  question it asked is moot. Its corner gap is half closed — TT and FF are both
  declared now — and what remains is named: no SS corner, no derate, no on-chip
  variation, and one RC corner under both timing corners. Its three readings are
  rewritten around the miss, and relaxing the period is listed as the product
  decision it is rather than taken here.

**Decisions added.** [[D-0012]], *Every place-and-route number this tree stated
was measured at the fast corner*. It records the evidence (950 `_FF_` liberty
reads and `Supply voltage 7.70e-01 V` in the 2026-09-18 run), the fix, and the
four things it cost — the period, 9 % of area, 288 MHz of Fmax, and 7 ps of setup
spent to make the hold result mean anything.

**What is NOT changed, deliberately.** [[D-0009]] keeps its numbers and gains only
a correction note pointing at [[D-0012]]: what it decided and why are unchanged,
and only the evidence it cited was taken at the wrong corner. [[CON-TIME-001]]'s
500 ps is **not** relaxed to the period the block reaches — that is a change to
what the design is for, it needs its own decision, and it must not be made in the
change that discovered the miss. [[Q-010]] holds it.

**Also changed, outside this tree.** `designs/fir/pnr/config.mk` sets
`CORNER = TC` and declares `CORNERS = tc bc` so setup is read at TT and hold at
FF, each at the corner that bounds it. `hdl/scripts/pnr.sh` resolves the corners
out of make, reports which bounds what on every run, warns when one corner is
being asked to answer both, and records `corner` and `hold_corner` in `pnr.txt`
— so no future figure can be quoted without the corner that produced it.
`designs/cva6-ara/pnr/config.mk` takes the same `CORNER = TC` and records why it
cannot yet take the second corner: its SRAM macro views exist at TT only.

**Invalidates.** Every post-route number published for this block before
2026-09-23, all of which are FF figures: +15 ps setup slack, TNS 0, 348 µm² at
50 % utilisation, and 2063.25 MHz Fmax. Specifically — the comment in
`designs/fir/design.yaml` beside `clock-ns`, which is corrected in this change;
`designs/fir/experiments/clock-sweep/README.md`, whose whole sweep is measured at
FF and which is **not** corrected here because it is another session's in-flight
work; the nine `designs/fir/build/pnr/pnr-clk*.txt` variant records that sweep
rests on, every one of which predates the corner row and is an FF figure — read
a missing `corner` row as "FF", not as "unknown". The sweep wants **re-running,
not discarding**: all nine ran at one corner, so comparison between its points is
still like-for-like, and it is the absolute figures and every period-stated
conclusion that are FF claims; and every `designs/fir/reports/status/archive/` report quoting 348 µm² or
2063.25 MHz, which are run records and stand as what was measured then.

## 2026-09-21 — the power figure was 12 % measured, and now it is 100 %

**What changed.** One number this tree publishes, and one thing the clause that
publishes it now has to say. [[CON-PWR-001]]'s recorded measurement moves from
**3.81 mW to 2.42 mW** — not because the block changed, but because the trace
the figure is annotated from was reaching 12 % of the netlist and is now
reaching all of it. [[D-0011]] holds the finding, the cause and the cost.

**Clauses modified.**

- **[[CON-PWR-001]]** — the `ndf:normative` block is restated at the 2026-09-21
  measurement: 1.64 mW internal, 751 µW switching, 28.3 µW leakage, 2.42 mW
  total, and a `seeded` row saying 9 556 of 9 556 pins. The clause also gains a
  `SHOULD`: a reported figure states what fraction of the netlist's pins the
  trace seeded, measured rather than assumed. And it now names a third thing
  the measurement does not settle — the trace is zero-delay, so it carries no
  glitch power.
- **[[Q-011]]** — the leakage figure it is written around is restated, 28.7 µW
  and 0.8 % of total becoming 28.3 µW and 1.2 %. Its argument is untouched:
  a small share of this design's power at this activity still says nothing
  about the price of the threshold choice, and 1.2 % is the same shape of fact
  that gets quoted as if it did.
- **[[Q-010]]** — its already-answered power paragraph is restated at the new
  figure and points at [[D-0011]] for why it moved. The question's live part is
  unaffected.
- **[[CON-TECH-001]]** — the leakage figure it quotes from [[CON-PWR-001]]
  follows the same restatement.

**Decisions added.** [[D-0011]], *The trace [[D-0010]] annotates from reached
12 % of the netlist*. `read_vcd` seeds a pin activity by matching the VCD's
scoped names against the routed database and seeds nothing where the match
fails; OpenSTA then propagates activity to the rest, so a figure seeded at 12 %
and one seeded at 100 % print identically and neither is flagged. Yosys names
every cell `_1234_`, verilator traces no underscore-prefixed name unless asked,
and `--trace-underscore` was the whole fix. `hdl/scripts/power.sh` now reads
`report_activity_annotation` and records the coverage beside the watts.

**What is NOT changed, deliberately.** [[D-0010]] keeps its numbers. It is the
record of what was decided on 2026-09-18 with what was known then, and its
argument — that a default-activity figure is a different number of the same
name — does not depend on the annotated value. Read against today's
measurement the gap it cites is wider, not narrower: 5.29 mW against 2.42 mW is
119 % high where the record says 39 %. [[D-0011]] says so rather than
rewriting it.

**Invalidates.** Every published 3.81 mW for this block: the `power` stage's
own `power.txt`, the flow report's power block and summary row, and
`designs/fir/experiments/clock-sweep/`'s energy-per-sample curve, which was
drawn from annotated figures whose coverage moved with the x-axis (that is how
the defect was found — TODO #107, raised as #108). The experiment's nine points
are re-measured in the same change. No surface-map row moves: `CON-PWR-001` is
`behavioral` in `designs/fir/tests/data/ndf_rtl_surface.yaml`, so no extraction
reads the block.

**`since=`.** Unchanged, and no baseline bump. [[CON-PWR-001]] stays at
`since=0.1`: the clause's substance is the *obligation*, which is the same
obligation it has carried since it entered — the recorded measurement under it
is provenance, and [[D-0011]] is where the restatement is accounted for.

**Author:** agent · **Commit:** 4c4e8189 · **Source:** this tree, TODO #108, and the runs of
2026-09-21 at OpenROAD `26Q1-2938-g0e2d771c5e`.

## 2026-09-18 — latency, measured rather than predicted

**What changed.** No clause acquired a new obligation on the block and no number
about it moved. What changed is where the flow gets the latency from: it is now
read out of the hardware and reported, where before it was only asserted against.

**Clauses modified.** Two, both adding a measurement requirement to a clause
whose substance is unchanged.

- **[[VER-STREAM-001]]** — its existing check holds [[FIR-LAT-001]] by
  *predicting* where `y_valid` lands across a whole trace. That is the stronger
  check and it produces no number: a block whose latency changed fails the
  prediction without stating what the latency became. The clause now also
  requires the direct measurement — one accepted sample into an idle block,
  counting cycles to the result — reported and asserted against the one.
- **[[FIR-LAT-001]]** — records that latency is a reported figure and not only a
  requirement, and that the flow states the measured count rather than reading
  this clause back.

**Why now, and it is not about this design as it stands.** The two agree at 1 and
cost nothing while they do. The reason to separate them is a change nobody has
made: latency is the first thing a pipeline stage moves, and [[D-0009]] rejected
pipelining the multiplier *because* of [[FIR-LAT-001]] while leaving the route
open. With latency asserted only, taking that route produces a red test. With it
measured, it produces a number in the report and a clause to reconcile against —
which is the difference between a specification that notices a change and one
that merely refuses it.

**Where the substance came from.** This tree, and the measurement itself. The
figure is 1 cycle on the emitted Verilog, the mapped netlist and the routed
netlist alike — the measurement runs against every artifact [[VER-DUT-001]]
names, so a latency that changed under mapping or placement would show as a
disagreement between the three legs rather than as a number nobody compared. No
source design document exists ([[CHR-SCOPE-002]]).

**`since=`.** Unchanged, and no baseline was bumped. Both edits state how an
existing obligation is to be checked rather than adding one, so no clause's
`since=` moved and no approval to bump was needed.

**What it invalidates.** Nothing measured, and one thing stated: a reader who
took the report's silence about latency to mean it was not checked. It was —
[[VER-STREAM-001]] has held it since the tree's first baseline — but the figure
never left the test. Beyond this tree, `harness.yaml`'s `dataflow` class now
names latency among what such a tree must specify, so the requirement is the
class's rather than this design's: a block whose contract is a function of its
input history has throughput and latency as separable facts, and a tree stating
a rate while leaving latency to a pipeline diagram has not specified its
interface.

**What changed.** The flow gained a `power` stage and this tree gained the
figure it produces. The entry below it, landed the same day, chose SLVT for speed
and named leakage as the cost it could not state; this one states it.

**Clauses added.** One, plus a decision and a question.

- **[[CON-PWR-001]]**, *Power, and what a power figure has to be measured from*
  (`kind=constraint level=should layer=L2 refines=CON-TECH-001`). It states **no
  budget** — nobody has given this block one, and a limit invented here would be
  a requirement with no source. What it states is how a figure is to be
  obtained: annotated from a recorded trace, naming the stimulus, and never from
  a tool's default switching assumption. The measurement is in its normative
  block: 3.81 mW total, 28.7 µW of it leakage, at [[CON-TECH-001]]'s technology
  and [[CON-TIME-001]]'s period.
- **[[D-0010]]**, why the figure is annotated rather than assumed, and what that
  cost.
- **[[Q-011]]**, holding what [[CON-PWR-001]] does not settle: the leakage figure
  is SLVT's alone, so the *delta* [[D-0009]] asserted as the cost of the
  threshold choice is still unmeasured.

**Clauses modified.** Two.

- **[[CON-TECH-001]]** — it said "this tree states no power figure because
  nothing in the repository measures one". That is no longer true and the
  sentence is replaced by the figure, with the comparison it still lacks named
  as [[Q-011]].
- **[[Q-010]]** — opened three days' work ago holding a margin gap, a corner gap
  and a power gap. The power gap is answered, struck through in place rather
  than deleted, and the question retitled to the two it still holds.

**Where the substance came from.** Measurement, on this host on 2026-09-18.
`hdl/scripts/power.sh` drives the routed netlist through [[VER-STIM-001]]'s own
vocabulary, records a VCD and annotates it with `read_vcd` before
`report_power`. No source design document exists ([[CHR-SCOPE-002]]).

**`since=`.** [[CON-PWR-001]] and [[Q-011]] enter at `since=0.1`, the baseline
every other clause in this tree carries, on the reading that they state how a
measurement is to be made rather than imposing a new obligation on the filter.
**Approved by the user on 2026-09-18**, in the exchange that asked for the stage;
`baseline: spec-v0.1` in [`ndf.yaml`](ndf.yaml) is unchanged.

**What it invalidates.**

- **The power number that was already there, and nothing else.** OpenROAD has
  reported power at the end of every P&R this design has ever had, from its
  default toggle rate, and that figure is in `6_finish.rpt`. It reads **5.29 mW**
  against the annotated **3.81 mW** — 39 % high, and not a bound in either
  direction, which is the whole reason [[CON-PWR-001]] forbids reporting it as a
  measurement. Any earlier reading of that file is superseded.
- **Nothing physical.** No clause about what the block computes, how fast it
  runs or how large it is moved; the netlist, the layout and the timing are the
  ones the entry below established.
- **The `flow:` table of every design.** A stage is a question each design has to
  answer: `fir` runs it; the other designs placed and routed here are `unserved`,
  because being routed is what makes a design owed a power figure and none of
  them has a driver to record activity from; and a design whose physical
  implementation another repository owns is `n/a`, for the reason its `pnr` and
  `signoff` rows already give.
- **The status report**, which now leads with an *Area, timing and power*
  table. That is the reason the stage was asked for: the three numbers were
  spread over three files and a reader comparing two runs opened six tables to
  find six figures.

---

## 2026-09-18 — a target period, the technology it is measured at, and tapered accumulators

**What changed.** The tree states a clock period for the first time. Everything
below follows from one request — this block is to run at 500 ps — and from the
measurement that answered it.

**Clauses added.** Three.

- **[[DEF-VT-001]]**, *Threshold flavour*, in the glossary. ASAP7's three
  libraries differ in transistor threshold voltage and in nothing else a design
  sees, and naming one of them made "RVT" a term of art in three clauses with no
  definition behind it — which is what the tree's own `glossary-drift` lint
  reported. It records the property the rest of this change rests on: the
  flavours are interchangeable in function and only in function.

- **[[CON-TECH-001]]**, *Reference technology* (`kind=constraint level=must
  layer=L2 refines=CON-RATE-001`). ASAP7 7.5-track, TT corner, SLVT threshold.
  It exists because [[Q-005]] was right that a frequency without a library is not
  a claim: naming a technology is what turns [[CON-TIME-001]]'s 500 ps into
  something a reader can check and an implementation can fail. It also states
  what the threshold choice buys — 1.285 / 0.984 / 0.834 ns arrival for RVT /
  LVT / SLVT on one netlist — and that its cost, leakage, is unmeasured.
- **[[Q-010]]**, holding what the closure does not cover: a 3 % margin, no
  derate, no multi-corner run, and no power figure for SLVT. Opened deliberately
  rather than leaving the three implicit in a clause that reads like signoff.

**Clauses modified.** Six, and two of them are narrowings rather than additions.
[[VER-COV-001]] additionally gained [[DEF-VT-001]] as a sixth deliberate
glossary gap, which is the one place in the tree where that list is load-bearing:
the lint derives the reported gap set from the IDs that clause names.

- **[[CON-TIME-001]]** — the target-frequency ⟨TBD⟩ becomes `500 ps` as a MUST,
  with the I/O budget in a normative block, the measured closure beside it
  (+15 ps setup slack, TNS 0, no violation on any of six axes, 348 µm² at 50 %
  utilisation), and `depends-on=CON-TECH-001`. The four paths and the sentence
  foreclosing a pipelined multiplier are untouched.
- **[[CON-RES-001]]** — the area ⟨TBD⟩ becomes 348 µm² post-route; the normative
  table's columns swap so the tapered one reads first as the requirement, and
  the flip-flop total this clause asserts becomes 153. `depends-on=CON-TECH-001`.
- **[[PRM-ACCW-001]]** — `level=tbd` → `level=should`, `default=32` →
  `default=tapered`. This tree now carries no `tbd` clause.
- **[[ARCH-BLOCK-001]]** and **[[MAC-CELL-001]]** — *identical in structure* is
  narrowed to *identical in composition*. This is the substantive edit and it is
  a weakening: under tapered accumulators the netlist carries five width shapes
  rather than one `mac_cell` instantiated six times, so the wider wording and the
  new default cannot both stand. What the clauses were written to assert survives
  intact — no cell gains an element, loses one, or connects differently, and the
  only thing that varies is one integer [[PRM-ACCW-001]] derives and
  [[FIR-RANGE-001]] proves is slack.
- **[[VER-COV-001]]** — the two ⟨TBD⟩ markers it describes are gone, so the note
  now says why [[CON-TIME-001]] and [[CON-RES-001]] stay in the reported gap
  anyway (nothing in `50-verification/` drives a build and reads its slack back)
  and records [[CON-TECH-001]] as a newly opened one.

**Questions closed.** [[Q-005]], which asked for one synthesis point with both
accumulator options built and said the ratio was what mattered. Both were built;
the ratio is 0.79x cells, 0.63x flip-flops, 0.65x critical path, 0.90x post-route
area, and −239 ps against +15 ps of setup slack at 500 ps. Its `blocks=` is kept
rather than cleared so the three clauses it held can be read back to it.

**Decision recorded.** [[D-0009]], which carries the two rejected routes and the
two things that were spent. The route not taken is the obvious one: a product
register inserted uniformly in all six cells delays the output by one cycle
without disturbing [[MAC-REC-001]]'s recurrence, and would have cost exactly
[[FIR-LAT-001]]'s one-cycle latency — a clause [[D-0001]] gives as the transposed
form's distinguishing property, that [[VER-STREAM-001]] asserts, and that
[[VER-BULK-001]]'s `8 + len` cycle count is written in terms of. It stays
available and was not needed.

**Where the substance came from.** Measurement, on this host on 2026-09-18, with
`scripts/flow.sh --design fir` and the scripts under `hdl/scripts/`. No source
design document exists ([[CHR-SCOPE-002]]). The figures are reproducible from the
run records under `designs/fir/reports/status/`.

**`since=`.** [[CON-TECH-001]] and [[Q-010]] enter at `since=0.1`, the baseline
every other clause in this tree carries, on the reading that they state facts
about a technology choice made now rather than a new obligation on the filter
itself — and [[CON-TECH-001]] *is* a new obligation, which is the argument
against that reading. **Approved by the user on 2026-09-18**, in the exchange
that approved the plan this change implements; the proposal put to them was
`since=0.1` with `baseline: spec-v0.1` unchanged, and `ndf.yaml` is unchanged.

**What it invalidates.** A good deal, all of it deliberate.

- **Every timing and area number this tree stated before today.** They were
  measured against uniform 32-bit accumulators at RVT and at a 2.0 ns probe. The
  probe is gone: `designs/fir/pnr/constraint.sdc` and `designs/fir/design.yaml`
  now say 500 ps, and the SDC's header no longer says the period has no clause
  behind it, because it now has one.
- **The uniform configuration as the thing this tree specifies.** It remains an
  explore point of [[PRM-ACCW-001]] and the right column of [[CON-RES-001]], and
  every measurement taken before today is against it, which is why neither was
  deleted.
- **Four tests in `designs/fir/tests/test_params.py`** —
  `test_the_block_is_six_cells_and_one_flip_flop`,
  `test_the_sample_net_is_the_only_broadcast`,
  `test_flip_flop_count_is_con_res_001s_uniform_column` and
  `test_arithmetic_is_six_multipliers_and_six_adders` — asserted the wider
  reading of [[ARCH-BLOCK-001]] and [[MAC-CELL-001]] against the emitted Verilog
  and fail on a tapered netlist. They were rewritten with the clauses. Nothing
  arithmetic failed: the tapered netlist matched the oracle on 6 499 015 of
  6 499 015 results with no mismatch, over [[VER-GOLD-001]]'s full stimulus.
- **The clause-to-code surface map**, which gained [[CON-TECH-001]] and follows
  the two narrowed architecture clauses.
- **The gate-level conformance legs, which could not run at all at first.**
  ASAP7 publishes behavioural Verilog for RVT alone, so the moment
  [[CON-TECH-001]] named SLVT every `..._ASAP7_75t_SL` cell became a module
  Verilator could not find, and `conform-synth` failed at elaboration having
  measured nothing. `hdl/scripts/conform.sh` now derives the models it needs
  from the platform's RVT set by renaming, which is sound for the reason the
  clause states and no further: the flavours differ in timing and power, and the
  platform's own liberty declares the same 169 cells with the same 956 pin
  facts — every direction and every boolean `function` identical across them.
  A Verilator run is zero-delay and reads exactly that part. Checked rather than
  assumed, and the check is what the comment in that script records.
- **The GDS, which for two runs did not exist.** ORFS writes the standard-cell
  LEF into a generated `klayout.lyt` whose make rule does not depend on it, so a
  build root that changed threshold flavour kept one naming the RVT library.
  Place, route and STA were unaffected — they use OpenROAD's own database — and
  only the final KLayout merge failed, leaving a full set of timing numbers and
  no layout. `hdl/scripts/pnr.sh` now drops a `klayout.lyt` that names a
  different library than the run's own. The stage had reported `PARTIAL` rather
  than claiming the stale file, which is the check that caught it.
- **The signoff DRC count, which improved.** 29 violations against 51 before
  this change, 20 of them design-side against 40. [[CON-TIME-001]] states both
  DRC numbers apart, because the router's 0 and the signoff deck's 29 are
  different checks and reading the first as the second is the mistake
  `hdl/scripts/signoff.sh` warns about on the console.
- **`lec`, which is now PARTIAL rather than `ok`.** One 32-bit `mac_cell` proof
  became five narrower ones, and three of the five do not converge — at the
  design's 100 s cap or at 300 s. The cap was deliberately not raised: [[D-0008]]
  rejected `lec` as the mapped netlist's evidence on exactly this ground, and
  `conform-synth` answers the same question by running the oracle over that
  netlist. This is a loss of a secondary check, recorded rather than papered
  over.
- **Nothing behavioural.** [[FIR-TF-001]], [[FIR-EXACT-001]], [[FIR-RANGE-001]],
  [[FIR-RATE-001]], [[FIR-LAT-001]], [[FIR-ADV-001]], [[FIR-RESET-001]],
  [[MAC-REC-001]], [[MAC-EQV-001]] and every `IO-*` clause are untouched, so the
  golden model, the cycle reference and the bulk engine did not move. That is the
  property this route was chosen for.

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
