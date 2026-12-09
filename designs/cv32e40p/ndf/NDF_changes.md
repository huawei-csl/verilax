# NDF change log — `designs/cv32e40p/ndf/`

**One entry per landed change to [this tree](.), newest first.** The protocol is
the one [`../../NDF.md`](../../NDF.md) sets out under **The change log**.

---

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
