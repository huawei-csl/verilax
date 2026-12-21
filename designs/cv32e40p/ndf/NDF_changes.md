# NDF change log — `designs/cv32e40p/ndf/`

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
- **Scope:** `50-verification/acceptance.md` · prefixes `VER` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** the format's `gate=` key (`docs/ndf-harness` FMT-META-001),
  valued from the strength ladder HAR-FREE-002. Each value is the rung of the
  strongest stage that runs the clause's check today, read off
  `../design.yaml`'s `flow:` table, `harness.yaml` and
  `../tests/test_cv32e40p.py`.
- **Clauses added:** none
- **Clauses modified:** `VER-PIN-001`, `VER-ELAB-001`, `VER-PORT-001`,
  `VER-BENCH-001`, `VER-ISA-001` (`gate=unit`: their tests carry no marker and
  run in the `unit` stage, the compliance programs included);
  `VER-HELLO-001`, `VER-IRQ-001` (`gate=none`: their tests skip unless
  `PULP_SUITE_TESTBENCH=1`, which no stage sets, and `rtlsim` is
  `unserved`); `VER-TIME-001` (`gate=none`: its check is the `pnr` stage's
  verdict, and `pnr` is on no rung of the ladder). Metadata only; no body,
  `since=` or baseline change.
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
- **Source:** `scripts/flow.sh --design cv32e40p synth pnr` on 2026-12-09: ORFS through slang from the
  suite's file list (`hw/syn/gen-sources.sh`, `pnr/config.mk`, `pnr/constraint.sdc`),
  `build/pnr/pnr.txt`; the suite's README on its clock periods.
- **Clauses added:** `VER-TIME-001`, `Q-002`.
- **Clauses modified:** none.
- **Invalidates:** nothing.

### 2026-12-09 — the compliance programs run on this core: VER-ISA-001, Q-001 closed

- **Author:** agent · **Commit:** this entry's
- **Scope:** `50-verification/acceptance.md`, `open/Q-001.md` · prefixes `VER` `Q` · baseline `spec-v0.1`
- **Kind:** question
- **Source:** the package's `ibex/data/ibex_riscv_compliance_tb/` (84 programs and
  references), `ibex/main/shared/rtl/bus.sv`, `ibex/main/dv/riscv_compliance/rtl/
  riscv_testutil.sv` and `ibex_riscv_compliance.sv` at the pin; this tree's
  `tests/compliance/cv32e40p_compliance_tb.sv`; 84 of 84 passing, 2026-12-09.
- **Clauses added:** `VER-ISA-001`.
- **Clauses modified:** `Q-001` (`status=open` → `closed`, closing section added).
- **Invalidates:** nothing.

### 2026-12-09 — tree opened at `spec-v0.1`, projecting the suite's package at its pin

- **Author:** agent · **Commit:** this entry's
- **Scope:** the whole tree · prefixes `CHR` `ARCH` `PRM` `ISA` `BOOT` `MEM` `IRQ` `IO` `CON` `VER` `D` `Q` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** the PULP benchmark suite v0.2.2, `cv32e40p/` at the pin
  `hdl/scripts/pulp-suite.sh` names: `variants/default/filelist.f`,
  `asap7/default.sdc`, `verilator/tb_top/filelist.f`; `main/rtl/cv32e40p_core.sv`,
  `cv32e40p_cs_registers.sv`, `cv32e40p_if_stage.sv`, `cv32e40p_sleep_unit.sv`,
  `cv32e40p_int_controller.sv`, `include/cv32e40p_pkg.sv`,
  `main/bhv/cv32e40p_sim_clock_gate.sv`; `data/tb_top/README.txt` (`origin=` on
  each projected clause); Verilator 5.044's elaboration of the synthesis file
  list and of `tb_top`; the suite's two programs under its pinned PyPI
  `verilator==5.48.0` (which reports itself as 5.49, rev `4e853d8`), both
  passing on 2026-12-09.
- **Clauses added:** `CHR-INTENT-001`, `CHR-SCOPE-001`, `CHR-SCOPE-002`;
  `ARCH-TOP-001`, `ARCH-CG-001`; `PRM-CFG-001`, `PRM-DER-001`;
  `ISA-BASE-001`; `BOOT-ADDR-001`, `BOOT-FETCH-001`; `MEM-PORT-001`;
  `IRQ-MAP-001`; `IO-PORT-001`; `CON-CLK-001`; `VER-PIN-001`, `VER-ELAB-001`,
  `VER-PORT-001`, `VER-BENCH-001`, `VER-HELLO-001`, `VER-IRQ-001`; `D-0001`,
  `D-0002`; `Q-001`.
- **Clauses modified:** none. Every clause carries `since=0.1` and `status=draft`.
- **Invalidates:** nothing — there was no prior state.
