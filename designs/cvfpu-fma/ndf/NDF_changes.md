# NDF change log — `designs/cvfpu-fma/ndf/`

**One entry per landed change to [this tree](.), newest first.** The protocol is
the one [`../../NDF.md`](../../NDF.md) sets out under **The change log**.

---

### 2026-12-21 — the flow freedoms: five options and the decision behind them

- **Author:** agent · **Commit:** this entry's
- **Scope:** `40-constraints/flow-freedoms.md` (new), `decisions/D-0003.md` (new),
  `README.md` (layout row) · prefixes `PRM`, `D` · baseline `spec-v0.1`
- **Kind:** added, decision
- **Source:** the user's choice of 2026-12-21 ([[D-0003]]); OpenROAD-flow-scripts'
  `flow/scripts/variables.yaml`; this design's `../pnr/config.mk` for the defaults
- **Clauses added:** `PRM-UTIL-001`, `PRM-DENS-001`, `PRM-ASPECT-001`,
  `PRM-ABC-001`, `PRM-HIER-001` (`kind=option level=may`, `since=0.1`
  tentative, no approval asked), `D-0003`
- **Clauses modified:** none
- **Invalidates:** nothing measured: every default is the value the flow runs
  today, so no layout changes. `scripts/ndf.py options` now lists five options
  for this tree.

### 2026-12-21 — the verif clauses say how strongly they are checked: `gate=`

- **Author:** agent · **Commit:** this entry's
- **Scope:** `50-verification/acceptance.md` · prefixes `VER` · baseline
  `spec-v0.1`
- **Kind:** refined
- **Source:** the format's `gate=` key (`docs/ndf-harness` FMT-META-001),
  valued from the strength ladder HAR-FREE-002. Each value is the rung of the
  strongest stage that runs the clause's tests today, read off
  `designs/cvfpu-fma/tests/test_cvfpu_fma.py`, `designs/cvfpu-fma/design.yaml`'s
  `flow:` table and `harness.yaml`'s `unit` stage.
- **Clauses added:** none
- **Clauses modified:** `VER-PIN-001`, `VER-ELAB-001`, `VER-PORT-001`,
  `VER-ARITH-001`, `VER-HS-001` (`gate=unit`: their tests carry no marker and
  run in the `unit` stage on every run; VER-ARITH-001's and VER-HS-001's
  Verilator vector bench too, the conform legs being unserved for this
  design); `VER-TB-001` (`gate=none`: its test runs only with
  `PULP_SUITE_TESTBENCH=1`, which no stage sets, and `rtlsim` and the conform
  legs are unserved here); `VER-TIME-001` (`gate=none`: its check is the `pnr`
  stage's verdict, and `pnr` is on no rung of the ladder). Metadata only; no
  body, `since=` or baseline change.
- **Invalidates:** nothing measured. `scripts/ndf.py coverage` now splits this
  tree's verif clauses and the L1 contracts they verify by rung.

### 2026-12-09 — the power grid's IR-drop limit: CON-IR-001

- **Author:** andri · **Commit:** this entry's
- **Scope:** `40-constraints/power-grid.md` · prefixes `CON` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** the user's limits of 2026-12-09 (static IR drop below 5 % and
  dynamic below 10 % of VDD), recorded as D-0038 in the harness tree
  (`docs/ndf-harness/`).
- **Clauses added:** `CON-IR-001`
- **Clauses modified:** none. `since=0.1` on the new clause; no baseline change.
- **Invalidates:** nothing measured. The `ir-em` stage now holds ORFS's static
  IR drop to this clause.

### 2026-12-09 — the routed design checked against the suite's SDC: VER-TIME-001, Q-002

- **Author:** agent · **Commit:** this entry's
- **Scope:** `50-verification/acceptance.md`, `open/Q-002.md` · prefixes `VER` `Q` · baseline `spec-v0.1`
- **Kind:** question
- **Source:** `scripts/flow.sh --design cvfpu-fma synth pnr` on 2026-12-09: ORFS through slang from the
  suite's file list (`hw/syn/gen-sources.sh`, `pnr/config.mk`, `pnr/constraint.sdc`),
  `build/pnr/pnr.txt`; the suite's README on its clock periods.
- **Clauses added:** `VER-TIME-001`, `Q-002`.
- **Clauses modified:** none.
- **Invalidates:** nothing.

### 2026-12-09 — tree opened at `spec-v0.1`, projecting the suite's package at its pin

- **Author:** agent · **Commit:** this entry's
- **Scope:** the whole tree · prefixes `CHR` `ARCH` `PRM` `ARITH` `SPC` `FLAG` `HS` `IO` `CON` `VER` `D` `Q` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** the PULP benchmark suite v0.2.2, `cvfpu/` at the pin
  `hdl/scripts/pulp-suite.sh` names: `variants/fp32_fma/cvfpu_fp32_fma_synth.sv`,
  `variants/fp32_fma/filelist.f`, `variants/fp32_fma/asap7/default.sdc`,
  `main/src/fpnew_fma.sv`, `fpnew_rounding.sv`, `fpnew_classifier.sv`,
  `fpnew_pkg.sv`, `data/cvfpu_tb/README.txt` (`origin=` on each projected
  clause); Verilator 5.044's elaboration of the synthesis file list for the
  values of `PRM-DER-001`; a 1 000 000-vector comparison against
  `tests/fp32_fma_ref.py` for `FLAG-UF-001` and `Q-001`; the suite's UVM
  regression under its pinned Verilator `08bbef72`, 300 of 300 cases passing on
  2026-12-09, for `VER-TB-001`.
- **Clauses added:** `CHR-INTENT-001`, `CHR-SCOPE-001`, `CHR-SCOPE-002`;
  `ARCH-TOP-001`, `ARCH-COMB-001`; `PRM-CFG-001`, `PRM-DER-001`;
  `ARITH-OP-001`, `ARITH-RND-001`, `ARITH-ZERO-001`, `ARITH-DP-001`;
  `SPC-NAN-001`, `SPC-INF-001`, `SPC-BOX-001`; `FLAG-SET-001`, `FLAG-UF-001`;
  `HS-PASS-001`; `IO-PORT-001`; `CON-CLK-001`; `VER-PIN-001`, `VER-ELAB-001`,
  `VER-PORT-001`, `VER-ARITH-001`, `VER-HS-001`, `VER-TB-001`; `D-0001`,
  `D-0002`; `Q-001`.
- **Clauses modified:** none. Every clause carries `since=0.1` and `status=draft`.
- **Invalidates:** nothing — there was no prior state.
