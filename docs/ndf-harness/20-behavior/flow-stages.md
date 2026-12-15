# The stages with a body, and what a verification stage records

Most stages are a command in the catalogue. Four of them, `deps`, `impl`, `pnr`
and `signoff`, carry `body: shell`: their logic is a function
`stage_<name>()` in `scripts/flow.sh`, because it is not one command. The
clauses below state what each of those four does, closely enough to write it
again. They also state the tally a verification stage leaves behind, and two
lookups that the scripts make without saying so.

## `deps` probes the toolchain {#STG-BODY-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-STAGE-002
     derived-from=scripts/flow.sh -->

`stage_deps` MUST check these, in order:

1. For a design that names an `rtl.module` (one generated from pyCircuit), the
   pyCircuit checkout, `${PYCIRCUIT_ROOT}/include/verilog`. Its absence MUST
   fail the stage at once, with the `git submodule update --init
   toolchains/pycircuit6` command that fixes it. That is exit 1 from the
   stage's subshell, and because `deps` is not soft, the run stops. Then an
   executable `${PYCIRCUIT_BIN}/pycircuit` and `sv2v` on PATH; the absence of
   either MUST fail the stage, with the command or the README that fixes it.
   A design that names no `rtl.module` (vendored RTL: cva6-ara, xiangshan) needs no
   pyCircuit, and the stage MUST say so and go on. A design viewed through its
   `rtl-spire:` block (`DESIGN_HDL` is `spire`, [[DES-SYN-001]]) needs Spire
   instead of pyCircuit: `hdl/scripts/spire-toolchain.sh check` MUST pass —
   the checkout on its gitlink, the venv's pinned wheels, the import origin and
   a smoke test — and its failure MUST fail the stage, with the `install`
   command that fixes it. The check MUST refuse a Python older than 3.12. A
   checkout off the gitlink MUST be a warning, not a refusal, when the caller
   set `SPIRE_ROOT` itself. The smoke test MUST simulate a counter under a
   synchronous reset (`Reset.sync()`: held through the assertion, cleared at
   the edge), emit it with the reset outside the sensitivity list and have the
   flow's yosys read it; and a `reset=False, keep=True` register in it MUST
   count through the reset and be emitted in a `(* keep *)` clock-only block of
   its own. A pin that cannot do these fails `deps`.
2. ORFS's ASAP7 platform, `${ORFS_DIR}/platforms/asap7`. Its absence MUST be a
   warning and not a failure, because every stage before `synth` runs without
   a PDK.
3. `scripts/design.py check <design>`. A failure here MUST fail the stage.

Along the way, the stage MUST print the Python version, and the design's name,
title, NDF tree, RTL root and top, and build root; and each row of the run's
`tools.tsv` ([[CLI-FLOW-002]]) as `<tool> <version> · <path> · <stages>`, the
version followed by `— NOT the pinned <pin>` when the row records both a `rev`
and a `pin` and they differ. A run with no table prints `tools        none
recorded for this run`, and the stage does not fail for it.

Under `--dry-run` the stage MUST still probe, in a subshell: a check that would
fail it prints its message, then the warning `deps: a real run stops here until
the above is in place; the dry run goes on` ([[CLI-MSG-003]]), and the stage
passes, so the listing reaches every stage.

## `impl` reports whether an implementation exists {#STG-BODY-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-STAGE-002
     derived-from=scripts/flow.sh -->

When `DESIGN_HAS_IMPL` is not `1`, `stage_impl` MUST report MISSING (exit 42).
The report names the entry file that would hold the implementation, and the
command that would write it, `scripts/ndf2rtl.py --design <design>`. Otherwise
it MUST print the number of `.py` files and lines under the RTL root, and the
entry and top. The stage generates nothing. `impl-gate` and `rtl` are the
stages that act on the source.

## `pnr` places and routes, or says what is missing {#STG-BODY-003}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-STAGE-002
     derived-from=scripts/flow.sh -->

`stage_pnr` MUST run `hdl/scripts/pnr.sh` only when three files exist:
`hdl/scripts/pnr.sh`, `designs/<name>/pnr/config.mk` and
`designs/<name>/pnr/constraint.sdc`. Given those:

- it MUST first apply `needs-impl` (STG-STAGE-003);
- if `designs/<name>/hw/pnr/blocks-status.sh` is executable, it MUST run that
  instead, because the design is hardened block by block elsewhere, and return
  its status;
- otherwise it MUST require `make`, and then run
  `pnr.sh --design <name> [--clock-ns <ns>]`, or the relax search
  ([[STG-BODY-005]]) under `--relax-clock`.

When any of the three files is absent, the stage MUST report MISSING (exit 42).
The report lists each absent prerequisite with what it needs to contain and
each present one with a tick. The prerequisites include `<build>/<top>.v`, the
RTL that ORFS synthesises itself, and the ASAP7 platform. The mapped netlist
from `synth` is not a prerequisite, because P&R does not read it.

## `signoff` checks the GDS this run made {#STG-BODY-004}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-STAGE-002
     derived-from=scripts/flow.sh -->

`stage_signoff` MUST sign off the GDS of this run's pnr variant,
`<build>/pnr/results/asap7/<top>/<variant>/6_final.gds`. If that file and
`hdl/scripts/signoff.sh` both exist, the stage MUST require RTL and `make`, and
run `signoff.sh --design <name> --variant <variant>`. Otherwise it MUST report
MISSING (exit 42), naming the GDS it looked for.

## The relax-clock search {#STG-BODY-005}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-BODY-003
     derived-from=scripts/flow.sh -->

Under `--relax-clock`, `pnr` MUST call `pnr.sh` up to four times:

```text ndf:normative
RELAX_ATTEMPTS   4
RELAX_MARGIN     1.05
RELAX_FLOOR_NS   100
```

- **Attempt 1** runs at the design's own target, the first number after
  `set clk_period` in its SDC, which is in ps. The variant is `base`.
- **Each later attempt** runs at `(period - slack) * RELAX_MARGIN` ps, where
  slack is the previous attempt's setup slack. The variant is
  `clk<period>ps`. If that period would not be slower than the previous one,
  or there is no slack, the attempt runs at `1.5 * period` instead.
- **The last attempt** runs at `RELAX_FLOOR_NS`, a period no design misses, so
  that the run always ends with a GDS.

Each attempt after the first passes `--clock-ns <period_ps / 1000, 3 decimals>`
to `pnr.sh`. Each period is truncated to whole ps; `pnr.sh` converts the
`--clock-ns` it is handed back to ps by the rounding of [[CLI-FLOW-001]], so the
variant it writes is `clk<period>ps` exactly. The slack is the value on the
first `setup_slack_ns<TAB><ns>` line of `<build>/pnr/pnr.txt` for `base`, or of
`<build>/pnr/pnr-<variant>.txt` otherwise.

`pnr.sh` exit 0 is `closed` and ends the search. Exit 2 is `not-closed` and the
search goes on. Any other code is `error` and ends the search with that code.

Every attempt MUST be a row of `<build>/pnr/relax.tsv`:
`attempt period_ps variant rc setup_slack_ns verdict`. The search ends with
one `winner` row, which names the variant that `conform-pnr` then measures.
A relaxed winner MUST NOT be signed off: `pnr` is PARTIAL after a relaxed
search, so `signoff` and `power` are `not-run` under their `needs-stage: pnr`
([[STG-STAGE-004]], [[D-0022]], closing [[Q-004]]). The search's message MUST
say so. The search returns 0 when the target itself closed (`at-target`), and
2 when a slower clock closed (`relaxed`) or none did (`none`). The design's SDC
MUST NOT be changed: moving a target is a clause edit in the design's NDF.

## `pnr.sh` refuses a full disk, may run OpenROAD resumably, names its pyCircuit, and gives ORFS the liberty's temperatures {#STG-BODY-006}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-BODY-003
     derived-from=hdl/scripts/pnr.sh -->

Four things `pnr.sh` does around the ORFS run that [[STG-BODY-003]] calls it for
([[D-0024]], [[D-0032]]):

- **Free disk.** Before it writes anything under its work directory, `pnr.sh`
  MUST measure the free space there in whole GiB and, when `PNR_MIN_FREE_GB`
  (default `10`; `0` turns the check off) is above that figure, exit 1 with a
  message naming the free GiB, the directory and the variable. OpenROAD does not
  check up front; it fails the `.odb` write at the end of a stage that may have
  run for days.
- **Resumable OpenROAD.** When `LONGRUN_DMTCP` is set and non-empty, `pnr.sh`
  MUST hand ORFS, as `OPENROAD_EXE`, the wrapper that `hdl/scripts/longrun.sh
  wrapper <openroad> <work>/longrun` writes, so every OpenROAD step runs under
  DMTCP and can be checkpointed, stopped (the step exits 75, so the stage fails)
  and resumed by re-running the same command. When it is unset, OpenROAD MUST
  run as it would without this clause. Either way the layout and the verdict of
  a run that completes MUST be the same.
- **Provenance.** The `# provenance:` comment line of `<build>/pnr/pnr.txt`
  MUST name this repository's short commit (with `-dirty` when its tree is
  dirty), then `pyCircuit 6 <commit>`, where `<commit>` is the short `HEAD` of
  `PYCIRCUIT_ROOT`: the toolchain that emitted the design. For a design built
  from its `rtl-spire:` block it MUST name `Spire <commit>` instead, the short
  `HEAD` of `SPIRE_ROOT`. (The `6` stays in the
  line, where `DESIGN_PYCIRCUIT` once put `4` or `6`, so the line reads as it
  always did.)
- **Corner temperatures.** `pnr.sh` MUST pass ORFS, as make command-line
  arguments, `TC_TEMPERATURE`, `BC_TEMPERATURE` and `WC_TEMPERATURE` set to the
  `nom_temperature` of the asap7 platform's RVT liberty for TT, FF and SS, with
  a `C` suffix, on the build's command line and on the query that
  `pnr.txt`'s `orfs_temperature` row is read from. A corner whose liberty
  cannot be read MUST be left to ORFS. `signoff.sh` MUST pass the same
  arguments to its ORFS targets. ORFS's `platforms/asap7/config.mk` swaps TC
  and BC, and the vendored submodule is not edited to correct it ([[D-0032]]).

## The pyCircuit 6 wrapper declares a 1-bit port as a scalar {#STG-BODY-007}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-STAGE-002
     derived-from=hdl/scripts/pyc_export.py -->

The Verilog wrapper that `hdl/scripts/pyc_export.py wrapper` writes around a
pyCircuit 6 design's top, which `rtl` emits as `<top>.v`, MUST declare every
port, and every internal net it adds for a port, with no range when the width is
1 and `[<width-1>:0]` otherwise ([[D-0024]]). A `[0:0]` clock port makes every
derived clock net `clk[0]`-style, and OpenROAD's SPEF round trip then misses the
clock tree's nets (STA-1650), so the final timing would run with no parasitics
on the clock. The ports `pyc_clk` and `pyc_rst` are renamed `clk` and `rst`;
`rtl.in-reset` ([[DES-SYN-001]]) adds its muxes behind these declarations.

## `power` runs a design's own activity driver when it brings one {#STG-BODY-008}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-STAGE-002
     derived-from=hdl/scripts/power.sh -->

A design whose tests directory (`DESIGN_TESTS`, default `designs/<name>/tests`)
holds `power_driver.py` brings its own activity run, and `hdl/scripts/power.sh`
MUST use it in place of the `fir6_sim` harness ([[MAN-STAGE-024]], [[D-0025]]).
A design with neither keeps its MISSING. `power.sh --driver <script>` MUST use
that script in place of the design's `power_driver.py`, under the same call
contract, so another netlist (an experiment's variant) can be measured; it MUST
exit 1 for the variant `base`, which the design's own driver measures, and for a
file that does not exist. For a driver's run:

- **The call.** `power.sh` MUST run `power_driver.py --netlist <6_final.v>
  --out <out>/sim --vcd <out>/activity.vcd --period-ticks <n> --timescale <ts>`,
  plus `--workload <w>` when `power.sh` was given `--workload <w>`. The driver's
  last line of output is space-separated `key=value` pairs and MUST name
  `scope=`, the VCD scope the netlist's instances sit under; `power.sh` MUST exit
  1 when it names none, and MUST pass the scope to `read_vcd -scope` in braces
  (a scope with generate indices carries `[ ]`). `--workload` on a design with no
  driver MUST exit 1. A workload's outputs go under `<out>/<workload>/`.
- **What it reads.** Every `designs/<name>/pnr/lib/*.lib` (the design's macro
  liberty) is read beside the cell liberty, for every design, so a macro is not
  reported at 0. Where `designs/<name>/pnr/lib-power/` holds a file of the same
  name, `power.sh` MUST read that one in its place ([[D-0026]]): a power-only
  view of the macro, which synthesis and P&R never read. A driver's run also
  reads `<variant results>/6_final.spef` when ORFS wrote one; the `fir6` path
  reads no SPEF.
- **What it writes.** `power.txt` MUST carry `parasitics`, the SPEF's
  repository-relative path or `none`, one `macro_liberty` row per macro
  liberty read (its repository-relative path), and, for each of the driver's `window=`,
  `workload=` and `scope=`, the row `activity_window`, `activity_workload` and
  `activity_scope`, and `activity_driver`, the repository-relative path of the
  driver that traced the activity; `activity_seed` is written only on the
  `fir6` path. A
  driver's run MUST also write `instances.json`, OpenROAD's
  `report_power -instances [get_cells *] -format json`, which a design's own
  breakdown reads.

## `pnr.sh` closes on six axes, and an axis with no row is not met {#STG-BODY-009}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-BODY-003
     depends-on=HAR-VRD-004 derived-from=hdl/scripts/pnr.sh -->

A run is *coherent* when `6_finish.rpt` and `6_final.gds` exist and no earlier
stage's output is newer than the report. For a coherent run `pnr.sh` MUST judge
six axes from `pnr.txt`: `setup`, `hold`, `drc`, `max_slew`, `max_fanout` and
`max_cap` ([[D-0048]]).

- An axis is unmet when its `<axis>_violations` row is not 0; `setup` is also
  unmet when `setup_slack_ns` is negative.
- An axis with no row MUST be unmet, as `not reported — no count in ORFS's
  reports, so not known to be met`; `setup` alone is answered by a
  `setup_slack_ns` row as well.
- `drc_violations` is the number of `violation type:` lines in
  `5_route_drc.rpt`, and MUST be absent, not 0, when that report is absent (a
  clean route writes it empty).
- `setup` is also unmet when its slack is inside the design's noise floor at
  the deciding corner ([[HAR-NOISE-006]]); `scripts/noise.py closure` judges
  it and its rows are appended to `pnr.txt`. Not judged for a noise sample.
- Before the record is written, `hdl/scripts/corner-sta.tcl` reads the
  finished layout through ORFS's `run` target with the run's own variables,
  `CORNERS` widened by the config's `REPORT_CORNERS` for that STA alone, and
  prints each corner's setup and hold worst slack and TNS. `pnr.txt`
  carries them as `setup_slack_ns_<c>`, `tns_ns_<c>`, `hold_slack_ns_<c>` and
  `hold_tns_ns_<c>` (`c` the liberty's spelling, lower case), with
  `deciding_corner` (the setup corner among `CORNERS`, never a reported one),
  `reported_corners` and `corners_measured`; a figure it could not give has no
  row, and when it does not finish no per-corner row is written.
- Any unmet axis is PARTIAL (exit 2), with a warning naming each. None is `ok`,
  with `closed   every constraint ORFS measured is met at <p> ps (setup, hold,
  DRC, slew, fanout, cap)`. `<p>`, in this line and in the not-closed warning,
  is `pnr.txt`'s `clock_period_ps`, the period the run was measured at — never
  the committed SDC's target — and `?` when there is no row.
- A run of the whole flow (no `--to`) with no coherent reports is PARTIAL.
- A non-zero `make` MUST be FAIL (exit 1) whatever its code, with `make exited
  <rc> — the flow did not finish, so there is no layout to judge`, and it
  outranks the gate: GNU make's own 2 would otherwise read as PARTIAL, and
  [[STG-BODY-005]] would relax the clock over a crash.

## `lec.sh` records a verdict per module, asks ABC what SAT left open, and owes the top {#STG-BODY-010}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-STAGE-002
     depends-on=HAR-VRD-004 derived-from=hdl/scripts/lec.sh -->

`hdl/scripts/lec.sh` MUST record each module it checks as `PROVEN`, `UNPROVEN`,
`TIMEOUT` or `ERROR` in `<build>/lec/lec.tsv` ([[MAN-STAGE-019]], [[D-0048]]).

- **Each side.** The gate side of module M is M's mapped netlist with every
  other module taken from the RTL. Those RTL children MUST pass `opt_expr; opt
  -noff -keepdc; opt_clean`, the `opt` the gold side's `prep` runs, so that
  `equiv_make` never pairs a net that is renamed on one side only.
- **The after-reset check.** A row the SAT engine leaves `TIMEOUT` or
  `UNPROVEN` MUST be asked again of ABC, as an after-reset sequential miter
  (`read_aiger; zero; strash; dprove`), unless `--no-sec` or `LEC_SEC=0` is
  given or the host has no ABC (a warning then says so). `Networks are
  equivalent`, or a line starting `UNSATISFIABLE`, makes the row `PROVEN`;
  `Networks are not equivalent` (in any case), or a line starting
  `SATISFIABLE`, makes it `UNPROVEN`; either way its method gains `-sec`. Any
  other answer leaves the SAT verdict standing.
- **The exit.** The verdict is [[HAR-VRD-004]]'s *counts*, with `PROVEN` rows
  passed, `UNPROVEN` and `ERROR` rows failed, and as open questions every
  `TIMEOUT` row plus one when the top is not `PROVEN` transitively, across its
  whole subtree: not checked, `--skip`ped, left out of a module list, or with
  a child that never ran. So 1 for any `UNPROVEN` or `ERROR`; otherwise 2 for a
  timeout, an unproven top or no `PROVEN` row at all; otherwise 0.

## A split DRC deck counts only the record its own run wrote {#STG-BODY-011}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-BODY-004
     depends-on=HAR-VRD-004 derived-from=hdl/scripts/signoff.sh -->

Under a split `signoff-drc:`, `signoff.sh` runs each deck as a child that
writes `signoff-<deck>.txt`. A child's record MUST count as the deck's answer
only when [[HAR-VRD-004]]'s *record* reading of it is `fresh`, or `reused`
(the child exited 0 and kept an older record on purpose: the
`SIGNOFF_DRC_REUSE=1` path, reported in a `drc_reused` row). `died`, `stale`
and `none` MUST make the deck an error, named with the child's exit code and
its log, so the `drc` leg is `error` — never `pass`, and never the previous
run's count read as this layout's ([[D-0048]]).

## `rtl` holds pyCircuit to the pinned revision {#STG-BODY-012}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-STAGE-002
     derived-from=hdl/scripts/gen-rtl.sh -->

`hdl/scripts/gen-rtl.sh` MUST compare `PYCIRCUIT_ROOT`'s `HEAD` with the
revision this tree pins: the `toolchains/pycircuit6` gitlink, read with `git
ls-tree` (no submodule objects needed); `PYCIRCUIT_REV` overrides it. A
mismatch is a warning naming the `git checkout` that fixes it. With no pin to
read (no git) it MUST warn that the revision is not verified, and MUST NOT
compare against a revision written into the script. `--no-rev-check` skips the
comparison.

## Under `--hdl spire`, `rtl` emits the registered blocks, then the top {#STG-BODY-013}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-STAGE-002
     depends-on=DES-SYN-001 derived-from=hdl/scripts/gen-rtl.sh -->

For a design viewed through its `rtl-spire:` block ([[DES-SYN-001]]), `rtl`
MUST run `hdl/scripts/spire-toolchain.sh check` again (log
`<build>/<top>.spire-toolchain.txt`; a failure names the `install` command),
refuse a block with no `rtl-spire.reset`, and then emit `<build>/<top>.v` with
`SPIRE_PYTHON` running `hdl/scripts/spire_export.py` on `rtl-spire.module`,
with a clock and the reset style `rtl-spire.reset` names. The text is Spire's
own. The emitted modules MUST be each registered `spire_hier` block once, then
`<top>`, in that order — one module when none is registered — and any other
set of modules, a class that is not a Spire component, or a design that emits
no clocked process MUST be refused. An empty `<top>.v` after a successful
export is an error.

## Each cell-mapping record states its technology {#STG-BODY-014}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-STAGE-002
     derived-from=hdl/scripts/tech-keys.sh -->

`synth/area.txt`, `pnr/pnr.txt` and `power/power.txt` MUST each carry the rows
that `hdl/scripts/tech-keys.sh`'s `tech_keys` writes, so the three spell them
alike:

```text ndf:normative
row                    value
platform               asap7
cell_library           asap7sc7p5t
cell_tracks            7.5
vt                     the Vt flavour mapped against
corner                 the liberty's spelling: TT, FF or SS
orfs_corner            ORFS's spelling: TC, BC or WC
voltage_v              the first liberty's nom_voltage, ? when unreadable
temperature_c          the first liberty's nom_temperature, ? when unreadable
operating_conditions   the first liberty's default_operating_conditions, ? when unreadable
liberty                the liberty file names, space-separated
```

In `pnr.txt` they are the setup corner's, and `vt` is the first entry of ORFS's
resolved `VT_LIST`; with more than one entry, `vt_list` holds them all. When the
hold corner differs, `pnr.txt` adds `hold_voltage_v` and `hold_temperature_c`
from its liberty. `vt_from` MUST name where make's database (`make -p`) says
`ASAP7_USE_VT` was last set — `ASAP7_USE_VT in <file>`, `platform default
(ASAP7_USE_VT unset in <config>)` when that file lies under ORFS, `ASAP7_USE_VT
from the environment`, `ASAP7_USE_VT on the make command line`, or `not
recorded (make did not report ASAP7_USE_VT)` — because the resolved value is
never empty (ORFS defaults it), so a config naming no flavour would otherwise
read as one that did.

## A surface map's `expr` row is arithmetic, never code {#STG-BODY-015}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-STAGE-002
     derived-from=scripts/ndf_surface.py -->

A surface map row's `code:` names a `symbol` of its module, an `expr`, a `probe`
or a `json` key. `scripts/ndf_surface.py` MUST evaluate an `expr` as arithmetic
only — numbers, the module's constants, `+ - * / // % **`, unary `+` and `-`,
and parentheses — and refuse anything else as an error, never running it. A
name the module does not define makes the row's code value MISSING.

## What a verification stage drove {#STG-TALLY-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-CLASS-002
     depends-on=CHR-GOAL-002 derived-from=scripts/flow.sh -->

A stage with an independent oracle MUST write a tally, the artifact it marks
`records: stimulus` (`FLOW_TALLY_<s>`, CLI-STG-001). The tally is a
`key<TAB>value` file:

```text ndf:normative
compared   required   comparisons made against the oracle; comparisons, not tests or cycles
matched    required   of those, the ones that agreed; absent when oracle is unbanded
oracle     optional   independent | co-generated | unbanded; absent means independent
subject    optional   what was compared, when it is not the design itself
streams    optional   context, printed when non-zero
traces     optional   likewise
cycles     optional   likewise
samples    optional   likewise
```

The run summary MUST print, under each such stage,
`<compared> compared · <pct>% matched[ · drove <context>]`. The percentage has
three decimals and MUST NOT round up to `100.000` while `matched < compared`.

An `unbanded` tally is a measurement against a reference with no agreed band
([[D-0015]]). It has no `matched`, and the summary MUST print
`<compared> timed, no band` for it, with no percentage. It MUST NOT enter any
total.

Totals MUST be kept per oracle kind and never summed across kinds. The ratio is
recomputed from the summed counts, never averaged. A million co-generated
comparisons are not a million checks of the design.

A stage that writes no tally MUST print nothing. A row of zeros would claim the
stage drove nothing, which is a different and false statement.

## How an `ndf-meta` binding finds its clause {#HAR-BIND-004}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-BIND-001
     derived-from=scripts/harness.py -->

The binding `ndf-meta:<key>` MUST look through every `*.md` under the design's
`ndf:` tree, in sorted path order. Each `<key>=<path>` token in an
`<!-- ndf: … -->` comment is one hit, attributed to the last `{#ID}` anchor
before the comment. Every hit counts. The first is the role's path, and any
later hit that names a different path is a conflict ([[HAR-BIND-002]]).

## Where the repository is {#CLI-ROOT-001}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-HAR-001
     derived-from=scripts/harness.py -->

Each script MUST take the repository root to be the parent of the `scripts/`
directory it sits in. For the Python scripts that is
`Path(__file__).resolve().parent.parent`. `flow.sh` runs a copy of itself
([[CLI-FLOW-002]]), so it MUST resolve the root from the path of the original
script, which the copy receives as `FLOW_ORIGIN`:
`$(cd "$(dirname "${FLOW_ORIGIN:-${BASH_SOURCE[0]}}")/.." && pwd)`. It MUST NOT use
the current directory or an environment variable for this. Every
repository-relative path in a manifest resolves against that root.
