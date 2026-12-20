"""How much of a power figure was MEASURED, and the flag that decides it.

TODO #108. `read_vcd` seeds pin activities by matching a VCD variable's scoped
name against a pin in the routed database; OpenSTA then propagates activity to
every pin the trace did not reach. Both halves are silent, so a figure seeded
at 12 % and a figure seeded at 100 % print identically — on `fir` they are
3.81 mW and 2.42 mW, a 36 % disagreement with no visible difference between
them.

What was missing was one verilator flag. Yosys names every cell and every
internal net it creates `_1234_`, verilator traces no such name unless told
to, and `--trace-underscore` is the telling: 1 477 variables become 19 857 and
the annotation goes from 1 162 of 9 556 pins to 9 556 of 9 556. Nothing warns
if the flag comes off again and the number stays presentable, which is the
defect class this file exists for.

So three things are pinned here, and each is one line in the script it lives
in:

  * `--trace-underscore` on power.sh's verilator line,
  * `report_activity_annotation` in the OpenROAD script it generates, which is
    where the denominator comes from — a wire count is not it, and grepping one
    while reporting the other overstated the coverage by 2.7x,
  * the arithmetic over that report, and the floor it warns below.

The shell half is not re-implemented: the coverage block is lifted verbatim out
of `power.sh` and executed against synthetic OpenROAD logs, so what runs here
is the code that ships. If the anchor moves, the extraction fails loudly rather
than passing against nothing.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
POWER_SH = REPO_ROOT / "hdl" / "scripts" / "power.sh"
FLOW_REPORT = REPO_ROOT / "scripts" / "flow_report.py"

_SPEC = importlib.util.spec_from_file_location("flow_report_for_power", FLOW_REPORT)
assert _SPEC is not None and _SPEC.loader is not None
REPORT = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(REPORT)

# The block runs from the helper that reads a row of report_activity_annotation
# to the section that writes power.txt.
BLOCK_START = "ann_row() {"
BLOCK_END = "# ── power.txt ─"

# fir6_top's own layout, measured: every leaf pin OpenSTA will ask for an
# activity, and the two states of the trace that reaches them.
FIR_PINS = 9556
FIR_SEEDED_BEFORE = 1162


def power_sh() -> str:
    return POWER_SH.read_text(encoding="utf-8")


def coverage_block() -> str:
    """power.sh's coverage arithmetic, lifted at its two anchors."""
    text = power_sh()
    assert text.count(BLOCK_START) == 1, (
        f"{POWER_SH.name} no longer has exactly one `{BLOCK_START}` — the "
        "coverage block cannot be lifted out, and this file is testing nothing"
    )
    assert text.count(BLOCK_END) == 1, (
        f"{POWER_SH.name} no longer has exactly one `{BLOCK_END}` section marker"
    )
    return text.split(BLOCK_START, 1)[1].split(BLOCK_END, 1)[0]


def run_coverage(log_body: str, tmp_path: Path, *,
                 default_activity: int = 0, floor: str = "95") -> dict[str, str]:
    """Execute the lifted block against a synthetic openroad.log.

    Returns the four values power.txt is written from, plus whatever the block
    warned on stderr — which is the only thing that distinguishes a qualified
    figure from a clean one at the console.
    """
    log = tmp_path / "openroad.log"
    log.write_text(log_body, encoding="utf-8")
    script = "\n".join([
        "set -uo pipefail",
        f'LOG={log!s}',
        f'DEFAULT_ACTIVITY={default_activity}',
        f'MIN_COVERAGE={floor}',
        r"""warn() { printf 'WARN %s\n' "$*" >&2; }""",
        BLOCK_START + coverage_block(),
        r"""printf 'seeded=%s\ntotal=%s\ncoverage=%s\nnote=%s\n' """
        r""""${PIN_SEEDED}" "${PIN_TOTAL}" "${COVERAGE}" "${COVERAGE_NOTE}" """,
    ])
    proc = subprocess.run(["bash", "-c", script], text=True, capture_output=True)
    assert proc.returncode == 0, proc.stderr
    out = dict(line.split("=", 1) for line in proc.stdout.splitlines() if "=" in line)
    out["stderr"] = proc.stderr
    return out


def annotation_log(**rows: int) -> str:
    """`report_activity_annotation`'s output, which prints only non-zero rows."""
    body = "[WARNING STA-1212] a liberty complaint, which is not a row\n"
    body += "".join(f"{k:<11} {v:>5}\n" for k, v in rows.items() if v)
    return body


# ── the flag ──────────────────────────────────────────────────────────────

def test_verilator_traces_underscore_names():
    """Without this the trace carries 12 % of the pins and nothing says so."""
    line = [ln for ln in power_sh().splitlines() if "FIR6_VERILATOR_ARGS=" in ln]
    assert len(line) == 1, "power.sh no longer builds the traced harness in one place"
    assert "--trace-underscore" in line[0], (
        "power.sh's verilator line lost --trace-underscore. Yosys names every "
        "cell `_1234_` and verilator skips those unless asked, so read_vcd can "
        f"seed no more than {FIR_SEEDED_BEFORE} of fir's {FIR_PINS} pins and "
        "report_power still prints a plausible number."
    )
    assert "--trace " in line[0] or line[0].rstrip().endswith("--trace"), (
        "--trace-underscore only widens what --trace writes; it does not turn "
        "tracing on"
    )


def test_tcl_asks_the_tool_for_the_denominator():
    """The coverage's denominator is the tool's pin count, not a wire count."""
    text = power_sh()
    assert "report_activity_annotation" in text, (
        "power.sh no longer asks OpenSTA how many pins it annotated, so the "
        "coverage would have to be inferred from the netlist — fir has 3 540 "
        f"wires and {FIR_PINS} leaf pins, and read_vcd annotates pins"
    )
    tcl = text.split("} > \"${TCL}\"", 1)[0]
    assert tcl.rindex("report_activity_annotation") < tcl.rindex("report_power"), (
        "the annotation report has to run before report_power, or the log's "
        "last rows are not the ones the parser reads"
    )


# ── the arithmetic ────────────────────────────────────────────────────────

def test_full_coverage_is_clean(tmp_path: Path):
    got = run_coverage(annotation_log(vcd=FIR_PINS, unannotated=0), tmp_path)
    assert got["seeded"] == str(FIR_PINS)
    assert got["total"] == str(FIR_PINS)
    assert got["coverage"] == "100.0"
    assert got["note"] == ""
    assert "WARN" not in got["stderr"]


def test_partial_coverage_is_qualified(tmp_path: Path):
    """The state TODO #108 found: a presentable number, seeded at 12 %."""
    got = run_coverage(
        annotation_log(vcd=FIR_SEEDED_BEFORE, unannotated=FIR_PINS - FIR_SEEDED_BEFORE),
        tmp_path)
    assert got["seeded"] == str(FIR_SEEDED_BEFORE)
    assert got["total"] == str(FIR_PINS)
    assert got["coverage"] == "12.2"
    assert str(FIR_PINS) in got["note"] and "12.2" in got["note"]
    assert "WARN" in got["stderr"]
    assert "--trace-underscore" in got["stderr"], (
        "the warning has to name the flag, or a reader has this file's whole "
        "investigation to redo"
    )


def test_the_denominator_counts_every_origin(tmp_path: Path):
    """A future read_saif or set_power_activity is seeding too, not a hole."""
    got = run_coverage(annotation_log(vcd=100, saif=50, input=25, unannotated=25),
                       tmp_path)
    assert got["total"] == "200"
    assert got["seeded"] == "175"
    assert got["coverage"] == "87.5"


def test_default_activity_seeds_nothing_and_says_so(tmp_path: Path):
    """`--default-activity` prints one row, and 0 % is the honest reading."""
    got = run_coverage(annotation_log(unannotated=FIR_PINS), tmp_path,
                       default_activity=1)
    assert got["total"] == str(FIR_PINS)
    assert got["seeded"] == "0"
    assert got["coverage"] == "0.0"
    assert got["note"] == "", (
        "the default-activity leg is not a partly-seeded measurement, it is a "
        "different figure of the same name — power.txt already says which"
    )


def test_a_log_without_the_report_yields_no_coverage(tmp_path: Path):
    """An older OpenSTA, or a hand-edited TCL: no number rather than a wrong one."""
    got = run_coverage("Annotated 1162 pin activities.\n", tmp_path)
    assert got["total"] == "0"
    assert got["coverage"] == ""
    assert got["note"] == ""


def test_the_floor_is_a_floor(tmp_path: Path):
    log = annotation_log(vcd=94, unannotated=6)
    assert run_coverage(log, tmp_path, floor="95")["note"] != ""
    assert run_coverage(log, tmp_path, floor="90")["note"] == ""


# ── what the report says about it ─────────────────────────────────────────

def power_txt(tmp_path: Path, **facts: str) -> Path:
    path = tmp_path / "power.txt"
    base = {
        "design": "fir", "top": "fir6_top", "variant": "base",
        "corner": "TT", "vt": "SLVT", "clock_period_ps": "500",
        "activity": "simulated", "activity_seed": "12345",
        "internal_w": "1.64e-03", "switching_w": "7.51e-04",
        "leakage_w": "2.83e-05", "total_w": "2.42e-03",
    }
    base.update(facts)
    body = "# fir6_top post-layout power by hdl/scripts/power.sh.\n#\n"
    body += "".join(f"{k}\t{v}\n" for k, v in base.items())
    path.write_text(body, encoding="utf-8")
    return path


def test_report_prints_the_fraction(tmp_path: Path):
    head, lines = REPORT.power_block(power_txt(
        tmp_path, activity_pins=str(FIR_PINS), activity_pins_total=str(FIR_PINS),
        activity_coverage_pct="100.0", activity_coverage_floor_pct="95"))
    assert "100 % of the pins" in head
    assert any("Coverage" in ln and "100.0 %" in ln for ln in lines)


def test_report_marks_a_partly_seeded_figure(tmp_path: Path):
    _head, lines = REPORT.power_block(power_txt(
        tmp_path, total_w="3.81e-03", activity_pins=str(FIR_SEEDED_BEFORE),
        activity_pins_total=str(FIR_PINS), activity_coverage_pct="12.2",
        activity_coverage_floor_pct="95"))
    row = next(ln for ln in lines if "Coverage" in ln)
    assert "12.2 %" in row
    assert "propagated" in row, (
        "a reader told only '12.2 %' will read the other 87.8 % as missing "
        "rather than as OpenSTA's model of it"
    )
    assert "**" in row, "a figure below the floor has to look different from one above"


def test_report_says_nothing_it_was_not_told(tmp_path: Path):
    """A power.txt from before #108 carries no counts; the row is then absent."""
    head, lines = REPORT.power_block(power_txt(tmp_path, activity_pins="1162"))
    assert not any("Coverage" in ln for ln in lines)
    assert "% of the pins" not in head


@pytest.mark.parametrize("facts", [
    {"activity_pins": "0", "activity_pins_total": "0"},
    {"activity_pins": "9556", "activity_pins_total": ""},
    {"activity_pins": "n/a", "activity_pins_total": "9556"},
])
def test_coverage_helper_declines_rather_than_divides(tmp_path: Path, facts):
    assert REPORT._coverage(facts) is None


# ── and the box in the figure, which is where a skimmer stops ─────────────
#
# The stage block and the area/timing table both carry the watts and the
# coverage together. The figure did not: its `power` box said "watts, from a
# measured trace" — a label, true of every run this repository will ever do, on
# the one box a reader who skims the figure instead of the tables will stop at.
# The numbers are in the file the box is drawn from; these pin them onto it.


def build_with_power(tmp_path: Path, **facts: str) -> dict:
    """A `meta` whose build root holds a power.txt, for `graph_notes`."""
    build = tmp_path / "b" / "power"
    build.mkdir(parents=True, exist_ok=True)
    (build / "power.txt").write_text(
        power_txt(tmp_path, **facts).read_text(encoding="utf-8"), encoding="utf-8")
    return {"repo": str(tmp_path), "design_build": "b", "design_top": "fir6_top"}


def box_note(tmp_path: Path, **facts: str) -> str:
    meta = build_with_power(tmp_path, **facts)
    return REPORT.graph_notes(tmp_path, {"power": "ok"}, meta)["power"]


def test_the_box_carries_the_watts_and_what_they_rest_on(tmp_path: Path):
    note = box_note(tmp_path, activity_pins=str(FIR_PINS),
                    activity_pins_total=str(FIR_PINS),
                    activity_coverage_pct="100.0", activity_coverage_floor_pct="95")
    assert "2.42 mW" in note
    assert "28.3 µW leakage" in note
    # The corner and the period, because 2.42 mW at 500 ps TT/SLVT and 2.42 mW
    # at some other corner are two different claims wearing one number.
    assert "500 ps TT/SLVT" in note
    assert "100 % of pins seeded" in note


def test_the_box_says_when_most_of_the_figure_came_from_the_tool(tmp_path: Path):
    """12 % is the state #108 found, and the box has to look different in it."""
    note = box_note(tmp_path, total_w="3.81e-03", activity_pins=str(FIR_SEEDED_BEFORE),
                    activity_pins_total=str(FIR_PINS), activity_coverage_pct="12.2",
                    activity_coverage_floor_pct="95")
    assert "3.81 mW" in note
    assert "12 % of pins seeded" in note
    assert "part model" in note, (
        "a bare fraction reads as a statistic; what a reader has to take off "
        "this box is that most of the watts beside it are OpenSTA's model"
    )


def test_the_box_leads_with_a_default_activity_figure(tmp_path: Path):
    """The two print in the same units and differ by more than 2x on fir."""
    note = box_note(tmp_path, activity="default", total_w="5.29e-03")
    assert note.startswith("TOOL DEFAULT ACTIVITY — ")
    assert "5.29 mW" in note
    assert "seeded" not in note, "there is no trace, so there is no coverage to state"


def test_the_box_says_the_count_when_that_is_all_it_was_told(tmp_path: Path):
    """A power.txt from before the denominator: a count, not a fraction of it."""
    note = box_note(tmp_path, total_w="3.81e-03", leakage_w="2.87e-05",
                    activity_pins=str(FIR_SEEDED_BEFORE))
    assert "3.81 mW" in note
    assert f"{FIR_SEEDED_BEFORE:,}".replace(",", "\u2009") in note
    assert "%" not in note


def test_no_power_txt_leaves_the_manifest_note_alone(tmp_path: Path):
    """No figure this run, so the box falls back to what harness.yaml says."""
    (tmp_path / "b" / "power").mkdir(parents=True)
    meta = {"repo": str(tmp_path), "design_build": "b", "design_top": "fir6_top"}
    assert "power" not in REPORT.graph_notes(tmp_path, {"power": "ok"}, meta)


@pytest.mark.parametrize("facts", [
    {"activity_pins": str(FIR_PINS), "activity_pins_total": str(FIR_PINS),
     "activity_coverage_pct": "100.0", "activity_coverage_floor_pct": "95"},
    {"total_w": "3.81e-03", "activity_pins": str(FIR_SEEDED_BEFORE),
     "activity_pins_total": str(FIR_PINS), "activity_coverage_pct": "12.2",
     "activity_coverage_floor_pct": "95"},
    {"activity": "default", "total_w": "5.29e-03"},
])
def test_the_note_fits_the_box_it_is_drawn_in(tmp_path: Path, facts):
    """186 px wide and three lines; past that `_wrap` elides, and a note that
    ends in an ellipsis is a verdict a reader cannot act on."""
    lines = REPORT._wrap(box_note(tmp_path, **facts),
                         REPORT.DETAIL_W, REPORT.DETAIL_SIZE, REPORT.DETAIL_MAX)
    assert len(lines) <= REPORT.DETAIL_MAX
    assert not lines[-1].endswith("…")


def test_the_caption_explains_the_fraction_on_the_box(tmp_path: Path):
    """A number on a box and no word for what it means is decoration.

    What each box means is the same in every report, so it is written once, in
    the reading guide every report links (`flow_report.GUIDE_DOC`)."""
    guide = (Path(REPORT.__file__).resolve().parents[1] / REPORT.GUIDE_DOC).read_text()
    power = guide.split("**The `power` box**", 1)[1].split("\n- ", 1)[0]
    assert "propagates" in power and "activity" in power and "seeded" in power


# ── and the prose, which is the only place the cause is written down ──────

def test_the_script_explains_the_underscore(tmp_path: Path):
    """#108's cause took a day to find; the header is where it stays found."""
    header = power_sh().split("set -uo pipefail", 1)[0]
    for owed in ("--trace-underscore", "underscore", "read_vcd", "propagat"):
        assert re.search(owed, header, re.IGNORECASE), (
            f"power.sh's header no longer mentions {owed!r} — the reason the "
            "flag is on the verilator line is then nowhere"
        )


# ── a macro with no liberty ───────────────────────────────────────────────
# h264's MIT baseline (TODO #167e) was routed with five macros of its own and
# measured with h264's two macro libraries: report_power's Macro row read 0 W
# with no warning, and its energy per frame left the macros out. The check
# lives in the generated Tcl, and the gate in the shell reads what it prints.

MACRO_GATE_START = "# ── The gate: a macro with no liberty"


def test_tcl_names_every_macro_without_a_liberty_cell():
    tcl = power_sh().split("} > \"${TCL}\"", 1)[0]
    assert "POWER-NOLIB" in tcl and "get_lib_cells -quiet" in tcl, (
        "power.sh's Tcl no longer lists the routed macros with no liberty cell"
    )
    assert tcl.index("read_db") < tcl.index("POWER-NOLIB") < tcl.rindex("report_power"), (
        "the macro check has to run on the loaded database, before the report"
    )


def _macro_gate(log_body: str, tmp_path: Path) -> subprocess.CompletedProcess:
    text = power_sh()
    assert text.count(MACRO_GATE_START) == 1, "the macro gate cannot be lifted out"
    block = MACRO_GATE_START + text.split(MACRO_GATE_START, 1)[1].split("\nANNOTATED=", 1)[0]
    log = tmp_path / "openroad.log"
    log.write_text(log_body, encoding="utf-8")
    script = "\n".join([
        f"LOG={log!s}", f"REPO_DIR={tmp_path!s}", f"MACRO_DIR={tmp_path!s}/pnr",
        r"""bad() { printf 'BAD %s\n' "$*" >&2; }""",
        block, "echo passed",
    ])
    return subprocess.run(["bash", "-c", script], text=True, capture_output=True)


def test_a_macro_without_liberty_refuses_the_run(tmp_path: Path):
    proc = _macro_gate("POWER-NOLIB fakeram7_512x68 1\nTotal 1 2 3 4\n", tmp_path)
    assert proc.returncode == 1 and "passed" not in proc.stdout
    assert "fakeram7_512x68 (1 instances)" in proc.stderr
    assert "--macros-from" in proc.stderr


def test_every_macro_with_liberty_passes(tmp_path: Path):
    proc = _macro_gate("Total 1 2 3 4\n", tmp_path)
    assert proc.returncode == 0 and "passed" in proc.stdout, proc.stderr
