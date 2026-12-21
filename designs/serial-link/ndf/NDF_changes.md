# NDF change log — `designs/serial-link/ndf/`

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
  strongest stage that runs the clause's tests today, read off
  `designs/serial-link/tests/test_serial_link.py`, the design's `flow:` table
  in `design.yaml` and `harness.yaml`'s `unit` stage.
- **Clauses added:** none
- **Clauses modified:** `VER-PIN-001`, `VER-ELAB-001`, `VER-REG-001`,
  `VER-PORT-001`, `VER-STRUCT-001` (`gate=unit`: their tests run in the `unit`
  stage on every run); `VER-TB-001` (`gate=none`: its test skips unless
  `PULP_SUITE_TESTBENCH=1`, which no stage sets, and `rtlsim`, `conform-rtl`,
  `conform-synth` and `conform-pnr` are `unserved` here — the testbench runs
  by hand, outside the flow); `VER-TIME-001` (`gate=none`: its check is
  `pnr`'s own verdict, a stage the ladder does not rank, and no ranked stage
  checks any of it). Metadata only; no body, `since=` or baseline change.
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

### 2026-12-09 — the routed design checked against the suite's SDC: VER-TIME-001, Q-004

- **Author:** agent · **Commit:** this entry's
- **Scope:** `50-verification/acceptance.md`, `open/Q-002.md`, `open/Q-003.md`, `open/Q-004.md` · prefixes `VER` `Q` · baseline `spec-v0.1`
- **Kind:** question
- **Source:** `scripts/flow.sh --design serial-link synth pnr` on 2026-12-09: ORFS through slang from the
  suite's file list (`hw/syn/gen-sources.sh`, `pnr/config.mk`, `pnr/constraint.sdc`),
  `build/pnr/pnr.txt`; the suite's README on its clock periods; the receive-overrun sweep of `tests/overrun/sweep.py` and its flit logs, 2026-12-09.
- **Clauses added:** `VER-TIME-001`, `Q-003`, `Q-004`.
- **Clauses modified:** `Q-002` (a section of the sweep's measurements added; still open); 
- **Invalidates:** nothing.

### 2026-12-09 — the upstream testbench runs: VER-TB-001 passes, Q-001 closed

- **Author:** agent · **Commit:** this entry's
- **Scope:** `50-verification/acceptance.md`, `open/Q-001.md` · prefixes `VER` `Q` · baseline `spec-v0.1`
- **Kind:** question
- **Source:** the suite's `tb_axi_slink`, 16 cases, under Verilator `ea338be9`
  and Z3 4.13.3 installed by `hdl/scripts/pulp-suite.sh`, 2026-12-09.
- **Clauses added:** none.
- **Clauses modified:** `VER-TB-001` (names its command and model; no longer
  owed; `since=` unchanged); `Q-001` (`status=open` → `closed`, closing section
  added).
- **Invalidates:** nothing.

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
