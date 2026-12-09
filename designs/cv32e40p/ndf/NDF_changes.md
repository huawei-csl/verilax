# NDF change log — `designs/cv32e40p/ndf/`

**One entry per landed change to [this tree](.), newest first.** The protocol is
the one [`../../NDF.md`](../../NDF.md) sets out under **The change log**.

---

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
