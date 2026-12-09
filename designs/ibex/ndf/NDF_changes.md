# NDF change log — `designs/ibex/ndf/`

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
- **Source:** `scripts/flow.sh --design ibex synth pnr` on 2026-12-09: ORFS through slang from the
  suite's file list (`hw/syn/gen-sources.sh`, `pnr/config.mk`, `pnr/constraint.sdc`),
  `build/pnr/pnr.txt`; the suite's README on its clock periods.
- **Clauses added:** `VER-TIME-001`, `Q-002`.
- **Clauses modified:** none.
- **Invalidates:** nothing.

### 2026-12-09 — fetch enable and the interrupts driven: VER-IRQ-001, Q-001 closed

- **Author:** agent · **Commit:** this entry's
- **Scope:** `20-behavior/interrupts.md`, `50-verification/acceptance.md`, `open/Q-001.md` · prefixes `IRQ` `VER` `Q` · baseline `spec-v0.1`
- **Kind:** question
- **Source:** `main/rtl/ibex_pkg.sv` (`ExcCauseIrqNm`) and `ibex_controller.sv` at
  the pin; this tree's `tests/irq/` bench and program, run 2026-12-09.
- **Clauses added:** `VER-IRQ-001`.
- **Clauses modified:** `IRQ-MAP-001` (states `mcause` for each interrupt and
  0x8000001f for `irq_nm_i`; `since=` unchanged); `Q-001` (`status=open` →
  `closed`, closing section added).
- **Invalidates:** nothing.

### 2026-12-09 — tree opened at `spec-v0.1`, projecting the suite's package at its pin

- **Author:** agent · **Commit:** this entry's
- **Scope:** the whole tree · prefixes `CHR` `ARCH` `PRM` `ISA` `BOOT` `MEM` `IRQ` `IO` `CON` `VER` `D` `Q` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** the PULP benchmark suite v0.2.2, `ibex/` at the pin
  `hdl/scripts/pulp-suite.sh` names: `variants/minimal/ibex_minimal_synth.sv`,
  `ibex_synth.sv`, `filelist.f`, `asap7/default.sdc`, the three testbench file
  lists; `main/rtl/ibex_pkg.sv`, `ibex_top.sv`, `ibex_core.sv`,
  `ibex_if_stage.sv`, `ibex_cs_registers.sv`, `ibex_wb_stage.sv`,
  `ibex_load_store_unit.sv`, `ibex_prefetch_buffer.sv`;
  `data/ibex_riscv_compliance_tb/README.md` (`origin=` on each projected
  clause); Verilator 5.044's elaboration of the synthesis file list and of the
  two testbench tops; the suite's three testbenches under its pinned Verilator
  `ea338be9`, 86 of 86 cases passing on 2026-12-09.
- **Clauses added:** `CHR-INTENT-001`, `CHR-SCOPE-001`, `CHR-SCOPE-002`;
  `ARCH-TOP-001`, `ARCH-PIPE-001`; `PRM-CFG-001`, `PRM-DER-001`,
  `PRM-DBG-001`; `ISA-BASE-001`, `ISA-EXCL-001`; `BOOT-ADDR-001`,
  `BOOT-FETCH-001`; `MEM-PORT-001`, `MEM-MIS-001`, `MEM-PREF-001`;
  `IRQ-MAP-001`; `IO-PORT-001`; `CON-CLK-001`; `VER-PIN-001`, `VER-ELAB-001`,
  `VER-PORT-001`, `VER-BENCH-001`, `VER-COMP-001`, `VER-SYS-001`,
  `VER-COSIM-001`; `D-0001`, `D-0002`, `D-0003`; `Q-001`.
- **Clauses modified:** none. Every clause carries `since=0.1` and `status=draft`.
- **Invalidates:** nothing — there was no prior state.
