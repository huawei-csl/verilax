# NDF change log — `designs/serial-link/ndf/`

**One entry per landed change to [this tree](.), newest first.** The protocol is
the one [`../../NDF.md`](../../NDF.md) sets out under **The change log**.

---

### 2026-12-08 — tree opened at `spec-v0.1`, projecting the suite's package at its pin

- **Author:** agent · **Commit:** this entry's
- **Scope:** the whole tree · prefixes `CHR` `ARCH` `PRM` `PROT` `LINK` `PHY` `REG` `IO` `CON` `VER` `D` `Q` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** the PULP benchmark suite v0.2.2, `serial_link/` at the pin
  `hdl/scripts/pulp-suite.sh` names: `main/src/slink.sv`, `slink_pkg.sv`,
  `slink_prot_layer.sv`, `slink_link_layer.sv`, `slink_phys_layer.sv`,
  `regs/slink_reg_pkg.sv`, `regs/slink_reg.sv`, `main/test/tb_axi_slink.sv`,
  `variants/default/serial_link_synth.sv`, `variants/default/asap7/default.sdc`,
  `data/tb_axi_slink/` (`origin=` on each projected clause); Verilator 5.044's
  elaboration of the synthesis file list for the values of `PRM-DER-001`.
- **Clauses added:** `CHR-INTENT-001`, `CHR-SCOPE-001`, `CHR-SCOPE-002`;
  `ARCH-TOP-001`, `ARCH-LAYER-001`, `ARCH-CLK-001`; `PRM-CFG-001`,
  `PRM-DER-001`; `PROT-XFER-001`, `PROT-PKT-001`, `PROT-ARB-001`,
  `PROT-CRD-001`, `PROT-UNP-001`; `LINK-SPLIT-001`, `LINK-FIFO-001`,
  `LINK-RAW-001`; `PHY-TX-001`, `PHY-RX-001`; `REG-MAP-001`, `REG-CTRL-001`;
  `IO-PORT-001`, `IO-AXI-001`; `CON-CLK-001`; `VER-PIN-001`, `VER-ELAB-001`,
  `VER-TB-001`, `VER-REG-001`, `VER-PORT-001`, `VER-STRUCT-001`; `D-0001`, `D-0002`; `Q-001`, `Q-002`.
- **Clauses modified:** none. Every clause carries `since=0.1` and `status=draft`.
- **Invalidates:** nothing — there was no prior state.
