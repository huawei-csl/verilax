"""`hdl/scripts/pnr.sh`'s ROUTED-vs-CLOSED gate, and the report that renders it.

TODO #71: ORFS reaching `finish` means the design routed. `make` exits 0 for a
GDS with 1 691 setup violations exactly as for one with none, so `flow.sh`
printed a green `pnr` row for a design whose own `pnr.txt` led with WNS
−6.755 ns against a 1 ns target. Every *file* was honest; the one line a reader
skims said `ok`.

The fix is a conjunction of four things, and each of them is one line long — a
`gate_verdict`, a name in `PARTIAL_STAGES`, and two status tests in the report. Any
one of them silently reverting restores the false green, which is exactly the
class of defect nobody notices, so this file pins all four.

The shell half is not re-implemented here: the gate block is lifted verbatim out
of `pnr.sh` and executed, so what these tests exercise is the code that ships. If
the anchor it is lifted at moves, the extraction fails loudly rather than passing
against nothing.

Ported from the tree the flow was built in, where it sat under one design's
`tests/unit/` although `pnr.sh`, `flow.sh` and `flow_report.py` are all this
repository's. Three things were rewritten in the move: the per-design `n/a` sets
the figure sweep runs on are read from the manifests instead of copied here,
`PARTIAL_STAGES` is asserted at both ends now that `harness.yaml` owns it
(TODO #91), and the lone-edge case is built rather than named, the stage that
used to supply it having left the figure. The sweep also found one open routing
gap on its first run here — `finalv -> power`, closed by TODO #103 with an `at:`
on the `power` artifact row, and the sweeps carry no exemption now.
"""
from __future__ import annotations

import importlib.util
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PNR_SH = REPO_ROOT / "hdl" / "scripts" / "pnr.sh"
FLOW_SH = REPO_ROOT / "scripts" / "flow.sh"
FLOW_REPORT = REPO_ROOT / "scripts" / "flow_report.py"

_SPEC = importlib.util.spec_from_file_location("flow_report", FLOW_REPORT)
assert _SPEC is not None and _SPEC.loader is not None
REPORT = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(REPORT)

_DSPEC = importlib.util.spec_from_file_location(
    "design_for_pnr_gate", REPO_ROOT / "scripts" / "design.py")
assert _DSPEC is not None and _DSPEC.loader is not None
DM = importlib.util.module_from_spec(_DSPEC)
sys.modules[_DSPEC.name] = DM             # dataclasses resolve through sys.modules
_DSPEC.loader.exec_module(DM)

# The six axes ORFS itself measures and writes into pnr.txt. Setup alone was the
# sketch #71 rejected: gating on one while the file records six would imply the
# other five were checked.
AXES = ("setup", "hold", "drc", "max_slew", "max_fanout", "max_cap")

GATE_ANCHOR = "\ngate_verdict=ok\n"

# Two real records the gate has to separate, keys and values as pnr.sh writes
# them: a large design's 2026-08-31 route, which ROUTED and did not close, and
# fir6_top's, which did both. The first is the record TODO #71 was opened over;
# its design is not this repository's to name, and nothing the gate does depends
# on which design it came from — the numbers are the whole input.
NOT_CLOSED = {
    "clock_period_ps": "1000", "setup_slack_ns": "-6.755", "tns_ns": "-4272.693",
    "fmax_mhz": "128.95", "design_area_um2": "25480", "utilization_pct": "56",
    "drc_violations": "0", "setup_violations": "1691", "hold_violations": "0",
    "max_slew_violations": "168", "max_fanout_violations": "0",
    "max_cap_violations": "0", "gds_bytes": "267460148",
    "gds": "designs/large/build/pnr/results/asap7/large_top/base/6_final.gds",
}
FIR = {
    "clock_period_ps": "2000", "setup_slack_ns": "0.672", "tns_ns": "0.000",
    "fmax_mhz": "753.23", "design_area_um2": "386", "utilization_pct": "47",
    "drc_violations": "0", "setup_violations": "0", "hold_violations": "0",
    "max_slew_violations": "0", "max_fanout_violations": "0",
    "max_cap_violations": "0", "gds_bytes": "3554716",
    "gds": "designs/fir/build/pnr/results/asap7/fir6_top/base/6_final.gds",
}


def write_pnr_txt(tmp_path: Path, facts: dict[str, str], name: str = "pnr.txt") -> Path:
    """A `pnr.txt` in the format pnr.sh writes: comment header, then key<TAB>value."""
    path = tmp_path / name
    body = "# probe_top placed and routed on ASAP7 by hdl/scripts/pnr.sh, through ORFS.\n#\n"
    body += "".join(f"{k}\t{v}\n" for k, v in facts.items())
    path.write_text(body, encoding="utf-8")
    return path


def run_gate(pnr_txt: Path | None, *, coherent: int = 1, to: str = "",
             rc: int = 0, noise: Path | None = None, seed: str = "") -> tuple[int, str]:
    """Execute pnr.sh's gate block against a synthetic pnr.txt.

    Everything after the `gate_verdict=ok` anchor is the gate, and it reads only the
    variables set here — so the block runs unmodified and this test cannot drift
    from the script the way a re-implementation would.
    """
    text = PNR_SH.read_text(encoding="utf-8")
    assert text.count(GATE_ANCHOR) == 1, (
        f"{PNR_SH.name} no longer has exactly one `gate_verdict=ok` line — the gate "
        "cannot be lifted out, and this file is testing nothing"
    )
    block = text.split(GATE_ANCHOR, 1)[1]
    prelude = "\n".join([
        "set -euo pipefail",
        f". {shlex.quote(str(REPO_ROOT / 'hdl' / 'scripts' / 'verdict.sh'))}",
        "warn() { printf '[pnr] warn: %s\\n' \"$*\" >&2; }",
        "step() { printf '[pnr] %s\\n' \"$*\"; }",
        f"REPO_DIR={shlex.quote(str(REPO_ROOT))}",
        "TOP=probe_top",
        "TARGET_PS=1000",
        f"TO={shlex.quote(to)}",
        f"rc={rc}",
        f"coherent={coherent}",
        "DESIGN=probe",
        f"SCRAMBLE_SEED={shlex.quote(seed)}",
        # No floor unless a test names one: an empty noise.yaml, never the live
        # design's, so a re-measured floor cannot move these verdicts.
        f"PNR_NOISE_FILE={shlex.quote(str(noise) if noise else '/dev/null')}",
        f"PNR_TXT={shlex.quote(str(pnr_txt) if pnr_txt else '/nonexistent')}",
        "gate_verdict=ok",
        "",
    ])
    proc = subprocess.run(["bash", "-c", prelude + block],
                          capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr


# ------------------------------------------------------- the shell gate

def test_a_routed_and_closed_design_exits_zero(tmp_path: Path) -> None:
    """`fir` is what keeps the gate from being vacuous: it routes AND closes."""
    code, out = run_gate(write_pnr_txt(tmp_path, FIR))
    assert code == 0, out
    assert "did not CLOSE" not in out


def test_the_closed_line_names_the_period_the_run_was_measured_at(tmp_path: Path) -> None:
    """P-0021: a `--clock-ns` exploration that closed was announced at the
    committed SDC's period (`TARGET_PS`), not its own. The harness sets
    TARGET_PS=1000 and `fir`'s record ran at 2000 ps -- the shape of
    `--clock-ns 2` over a 1 ns target -- so the line must say 2000, as the
    not-closed branch already did."""
    code, out = run_gate(write_pnr_txt(tmp_path, FIR))
    assert code == 0, out
    assert "every constraint ORFS measured is met at 2000 ps" in out
    assert "1000 ps" not in out

    # No period in the record: an unanswered `?`, never the target's.
    facts = {k: v for k, v in FIR.items() if k != "clock_period_ps"}
    _, out = run_gate(write_pnr_txt(tmp_path, facts))
    assert "every constraint ORFS measured is met at ? ps" in out


def test_the_real_non_closing_record_exits_two(tmp_path: Path) -> None:
    """The record that motivated TODO #71 must not be green, and must name both axes."""
    code, out = run_gate(write_pnr_txt(tmp_path, NOT_CLOSED))
    assert code == 2, out
    assert "ROUTED but did not CLOSE" in out
    assert "setup: 1691" in out
    assert "max_slew: 168" in out


@pytest.mark.parametrize("axis", AXES)
def test_every_axis_alone_is_enough_to_open_the_gate(tmp_path: Path, axis: str) -> None:
    """All six, not setup alone.

    This is the objection #71 raised against its own sketch: gating on setup
    while pnr.txt records five more would imply the other five were checked. One
    violation on any single axis, with every other number clean, has to be
    enough — so a future narrowing to setup fails here six ways.
    """
    facts = dict(FIR)
    facts[f"{axis}_violations"] = "1"
    code, out = run_gate(write_pnr_txt(tmp_path, facts))
    assert code == 2, f"{axis} violation did not open the gate:\n{out}"
    assert f"{axis}: 1 violation(s)" in out


def test_negative_slack_alone_opens_the_gate(tmp_path: Path) -> None:
    """`6_finish.rpt` omits `setup violation count` when it is zero.

    A gate that depended on a line the report only sometimes prints would go
    green on the shape of the report rather than on the design, so the worst
    slack is checked as well as the count.
    """
    facts = {k: v for k, v in FIR.items() if not k.endswith("_violations")}
    facts["drc_violations"] = "0"
    facts["setup_slack_ns"] = "-0.250"
    code, out = run_gate(write_pnr_txt(tmp_path, facts))
    assert code == 2, out
    assert "setup: worst slack -0.250 ns" in out


def test_setup_is_reported_once_when_both_signals_fire(tmp_path: Path) -> None:
    """1 691 violations AND −6.755 ns are one finding, not two."""
    _, out = run_gate(write_pnr_txt(tmp_path, NOT_CLOSED))
    assert out.count("setup:") == 1, out


def test_makes_own_failure_outranks_the_gate(tmp_path: Path) -> None:
    """A run that died in placement has no numbers to judge; its rc is the finding."""
    code, _ = run_gate(write_pnr_txt(tmp_path, FIR), rc=1)
    assert code == 1


def test_makes_exit_2_is_a_failure_not_partial(tmp_path: Path) -> None:
    """GNU make exits 2 on any error. Passed through, it read as PARTIAL -- routed
    and not closed -- and --relax-clock went on to a slower clock over a crash."""
    code, out = run_gate(write_pnr_txt(tmp_path, FIR), rc=2)
    assert code == 1, out
    assert "make exited 2" in out


def test_a_partial_target_is_not_gated(tmp_path: Path) -> None:
    """`--to floorplan` asked for part of the flow and got what it asked for."""
    code, _ = run_gate(None, coherent=0, to="floorplan")
    assert code == 0


def test_incoherent_reports_on_a_full_run_are_not_green() -> None:
    """`make` said it worked and there is nothing to judge — the same shape of
    answer as a violation, and it must not be `ok` either."""
    code, out = run_gate(None, coherent=0, to="")
    assert code == 2, out
    assert "cannot say whether" in out


# ------------------------------------------------- closes outside the noise floor

FLOOR_AT_TT = """\
design: probe
pnr:
  measured: 2026-12-15
  commit: 0123abcd
  seeds: [1, 2, 3, 4]
  corner: TT
  setup_slack_ns:
    samples: [-0.004, 0, 0, -0.005]
    median: -0.002
    floor: 0.005
  setup_slack_ns_ss:
    samples: [-0.050, -0.041, -0.047, -0.044]
    median: -0.0455
    floor: 0.009
"""


def _floor(tmp_path: Path, text: str = FLOOR_AT_TT) -> Path:
    path = tmp_path / "noise.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_slack_inside_the_floor_is_not_a_closure(tmp_path: Path) -> None:
    """+1 ps against a ±5 ps floor at the same corner has measured the tool:
    every axis met, and still PARTIAL, saying why."""
    facts = dict(FIR, setup_slack_ns="0.001", corner="TT", deciding_corner="TT")
    pnr = write_pnr_txt(tmp_path, facts)
    code, out = run_gate(pnr, noise=_floor(tmp_path))
    assert code == 2, out
    assert "inside the ±0.005 ns noise floor" in out
    rows = pnr.read_text()
    assert "closure\tinside-noise\n" in rows and "slack_floor_ns\t0.005\n" in rows
    # The slow corner's floor rides along for the board, and judges nothing.
    assert "slack_floor_ns_ss\t0.009\n" in rows


def test_a_slack_outside_the_floor_closes(tmp_path: Path) -> None:
    facts = dict(FIR, setup_slack_ns="0.012", corner="TT", deciding_corner="TT")
    pnr = write_pnr_txt(tmp_path, facts)
    code, out = run_gate(pnr, noise=_floor(tmp_path))
    assert code == 0, out
    assert "clears the ±0.005 ns noise floor" in out
    assert "closure\tcloses\n" in pnr.read_text()


def test_the_slow_corners_slack_decides_nothing(tmp_path: Path) -> None:
    """SS is reported beside TT: a negative SS slack under a TT closure is
    still a closure."""
    facts = dict(FIR, setup_slack_ns="0.012", corner="TT", deciding_corner="TT",
                 setup_slack_ns_ss="-0.033", tns_ns_ss="-1.072", reported_corners="SS")
    code, out = run_gate(write_pnr_txt(tmp_path, facts), noise=_floor(tmp_path))
    assert code == 0, out


def test_a_floor_of_another_corner_is_no_floor(tmp_path: Path) -> None:
    """A floor measured on SS-decided runs does not bound TT's slack: the run
    closes, and the record says the floor at its corner is unmeasured."""
    at_ss = FLOOR_AT_TT.replace("  corner: TT\n", "  corner: SS\n")
    facts = dict(FIR, setup_slack_ns="0.001", corner="TT", deciding_corner="TT")
    pnr = write_pnr_txt(tmp_path, facts)
    code, out = run_gate(pnr, noise=_floor(tmp_path, at_ss))
    assert code == 0, out
    assert "measured at SS, not at TT" in out
    assert "closure\tfloor-unmeasured\n" in pnr.read_text()


def test_a_floor_recorded_without_a_corner_is_tts(tmp_path: Path) -> None:
    """Every floor recorded before the corner was is a TT-decided run's."""
    legacy = FLOOR_AT_TT.replace("  corner: TT\n", "")
    facts = dict(FIR, setup_slack_ns="0.001", corner="TT")
    code, out = run_gate(write_pnr_txt(tmp_path, facts), noise=_floor(tmp_path, legacy))
    assert code == 2, out
    facts = dict(FIR, setup_slack_ns="0.001", corner="SS", deciding_corner="SS")
    code, out = run_gate(write_pnr_txt(tmp_path, facts), noise=_floor(tmp_path, legacy))
    assert code == 0, out


def test_no_floor_closes_and_says_it_is_unmeasured(tmp_path: Path) -> None:
    pnr = write_pnr_txt(tmp_path, dict(FIR, corner="TT"))
    code, out = run_gate(pnr)
    assert code == 0, out
    assert "no slack floor is measured" in out


def test_a_noise_sample_is_not_judged_against_its_own_floor(tmp_path: Path) -> None:
    facts = dict(FIR, setup_slack_ns="0.001", corner="TT", deciding_corner="TT")
    pnr = write_pnr_txt(tmp_path, facts)
    code, out = run_gate(pnr, noise=_floor(tmp_path), seed="3")
    assert code == 0, out
    assert "closure" not in pnr.read_text()


def test_the_report_renders_inside_noise_as_not_closed(tmp_path: Path) -> None:
    facts = dict(FIR, setup_slack_ns="0.001", corner="TT", deciding_corner="TT",
                 closure="inside-noise", slack_floor_ns="0.005",
                 closure_said="setup +0.001 ns at TT is inside the ±0.005 ns noise floor")
    head, body = REPORT.pnr_block(write_pnr_txt(tmp_path, facts))
    assert head.startswith("ROUTED, INSIDE NOISE"), head
    assert "Routed and closed" not in "\n".join(body)


def test_the_report_shows_every_corner_and_marks_the_deciding_one(tmp_path: Path) -> None:
    facts = dict(FIR, setup_slack_ns="0.047", tns_ns="0.000", corner="TT",
                 deciding_corner="TT", orfs_corners="tc bc", reported_corners="SS",
                 setup_slack_ns_tt="0.047", tns_ns_tt="0.000", hold_slack_ns_tt="0.009",
                 setup_slack_ns_ff="0.088", hold_slack_ns_ff="0.017",
                 setup_slack_ns_ss="-0.033", tns_ns_ss="-1.072", slack_floor_ns_ss="0.009")
    head, body = REPORT.pnr_block(write_pnr_txt(tmp_path, facts))
    row = next(l for l in body if l.startswith("| **Per corner**"))
    assert row.index("SS (reported, decides nothing)") < row.index("TT **deciding**") \
        < row.index("FF:"), row
    assert "setup -0.033 ns (±0.009 ns floor) (TNS -1.072)" in row
    assert "setup 0.047 ns at TT" in head


def test_a_record_without_corners_says_so(tmp_path: Path) -> None:
    _, body = REPORT.pnr_block(write_pnr_txt(tmp_path, dict(FIR, corner="TT",
                                                            orfs_corners="tc bc")))
    row = next(l for l in body if l.startswith("| **Per corner**"))
    assert "not measured" in row and "no slow-corner slack is reported" in row


# ------------------------------------------------------- the driver wiring

def test_flow_sh_records_pnr_as_partial() -> None:
    """One name in one array is what turns exit 2 into PARTIAL instead of FAIL."""
    text = FLOW_SH.read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.startswith("PARTIAL_STAGES="))
    assert "FLOW_PARTIAL" in line, line
    # The name moved into `harness.yaml` with the rest of the flow's shape
    # (TODO #91), so the claim is made at both ends: the manifest says `partial`
    # and `flow.sh` fills its array from what the manifest emits.
    env = subprocess.run([sys.executable, str(REPO_ROOT / "scripts" / "harness.py"),
                          "stage-env"], capture_output=True, text=True, check=True)
    emitted = next(l for l in env.stdout.splitlines() if l.startswith("FLOW_PARTIAL="))
    assert "pnr" in emitted.split("=", 1)[1].strip("'").split(), emitted


# ------------------------------------------------------- the report

def test_report_headline_leads_with_the_verdict(tmp_path: Path) -> None:
    """The stage row is the one line a reader skims — the whole of #71."""
    head, body = REPORT.pnr_block(write_pnr_txt(tmp_path, NOT_CLOSED))
    assert head.startswith("ROUTED, NOT CLOSED")
    assert "setup" in head and "max slew" in head
    assert any("Routed, not closed." in l for l in body)
    # The multiple is what makes a slack legible, and it is the number in the
    # item's own title.
    assert any("7.75x the clock" in l for l in body), body


def test_report_says_closed_when_it_is(tmp_path: Path) -> None:
    head, body = REPORT.pnr_block(write_pnr_txt(tmp_path, FIR))
    assert head.startswith("closed on every axis")
    assert any("Routed and closed" in l for l in body)
    # ...and still says what closing does not buy. Since TODO #28 there is a stage
    # that makes those three checks, so the sentence names it rather than saying
    # they do not exist — but it must still refuse to let `closed` read as signed
    # off, which is the property this line has always been pinning.
    assert any("not **signed off**" in l and "`signoff`" in l and "#28" in l
               for l in body), body


def test_report_and_shell_gate_agree(tmp_path: Path) -> None:
    """The row, the exit code and the table are three renderings of one fact.

    Both halves read the same `*_violations` keys out of the same file, and this
    walks every axis to prove they cannot disagree about any one of them.
    """
    for axis in AXES:
        facts = dict(FIR)
        facts[f"{axis}_violations"] = "3"
        path = write_pnr_txt(tmp_path, facts, name=f"pnr-{axis}.txt")
        code, _ = run_gate(path)
        head, _ = REPORT.pnr_block(path)
        assert (code == 2) is head.startswith("ROUTED, NOT CLOSED"), (
            f"{axis}: shell gate said {code}, report headline said {head!r}"
        )


def test_a_partial_pnr_still_has_a_gds() -> None:
    """The gate must not flip the report into the *unsafe* falsehood.

    `reached_gds` used to be `("pnr" in ok)`, so a PARTIAL row would have printed
    "No GDS was produced, and none could be" over a 267 MB GDS — a
    worse claim than the green row #71 set out to fix.
    """
    src = FLOW_REPORT.read_text(encoding="utf-8")
    line = next(l for l in src.splitlines() if l.strip().startswith("reached_gds ="))
    assert "partial" in line, line
    # ...and the figure's `gds` box keeps its numbers on a PARTIAL run. The
    # tuple gained `reused` when --reuse landed (TODO #104) and is now spelled
    # `(*STOOD_BEHIND, "PARTIAL")`; what this asserts is unchanged — PARTIAL is
    # among the verdicts under which the box is read — so the check follows the
    # constant rather than pinning the literal it used to be written out as.
    assert '"reused"' in src.split("STOOD_BEHIND = ", 1)[1].split("\n", 1)[0]
    assert 'get("pnr") in (*STOOD_BEHIND, "PARTIAL")' in src


def test_partial_prose_is_not_lec_specific() -> None:
    """"nothing it checked was disproven" over a `pnr` row reading −6.755 ns is
    the report contradicting its own table."""
    src = FLOW_REPORT.read_text(encoding="utf-8")
    assert "PARTIAL_WHY" in src
    assert "routed the design and did not close it" in src


# ------------------------------------------------- the figure's `gds` box


def box_stroke(svg: str, title: str) -> str:
    """The stroke colour of the box whose first line of text is `title`.

    Boxes are emitted as rect-then-title-then-detail, so the rect is the line
    before the title. Parsed rather than eyeballed because the whole point of the
    colour is that a reader does not have to read the numbers to see the verdict.
    """
    lines = svg.splitlines()
    i = next(n for n, l in enumerate(lines) if l.endswith(f">{title}</text>"))
    m = re.search(r'stroke="(#[0-9a-fA-F]{6})"', lines[i - 1])
    assert m, lines[i - 1]
    return m.group(1)


def graph(pnr_status: str, tmp_path: Path) -> str:
    statuses = {s: "ok" for s in ("impl", "spec", "rtl", "backends", "check-backends",
                                  "rtlsim", "sweep", "isa", "synth", "lec")}
    statuses["pnr"] = pnr_status
    # `repo` is an empty directory on purpose: every box is then drawn as a file
    # that does not exist, and what is left in the stroke is the verdict alone.
    return REPORT.artifact_graph(statuses, tmp_path,
                                 meta={"design_build": "designs/large/build",
                                       "design_top": "large_top"})


def test_a_partial_pnr_does_not_draw_a_plain_gds_box(tmp_path: Path) -> None:
    """#71 again, one box further in.

    The row said PARTIAL and the figure drew `6_final.gds` exactly as it draws a
    file nobody has a reservation about — same grey stroke as the design's `.mlir`.
    A reader who skims the figure rather than the table saw a GDS that closed.
    """
    assert box_stroke(graph("PARTIAL", tmp_path), "6_final.gds") == REPORT.COLOUR["PARTIAL"]
    assert box_stroke(graph("FAIL", tmp_path), "6_final.gds") == REPORT.COLOUR["FAIL"]
    ok = box_stroke(graph("ok", tmp_path), "6_final.gds")
    assert ok not in (REPORT.COLOUR["PARTIAL"], REPORT.COLOUR["FAIL"])


def test_the_legend_names_the_amber_box_when_the_figure_has_one(tmp_path: Path) -> None:
    """A colour a reader cannot look up is decoration."""
    assert "written by an incomplete stage" in graph("PARTIAL", tmp_path)
    assert "written by an incomplete stage" not in graph("ok", tmp_path)


def test_the_gds_note_leads_with_the_verdict(tmp_path: Path) -> None:
    """The box is 186 px wide and "17134 µm² · DRC 0" fills it with good news."""
    build = tmp_path / "b" / "pnr"
    build.mkdir(parents=True)
    meta = {"repo": str(tmp_path), "design_build": "b", "design_top": "large_top"}

    write_pnr_txt(build, NOT_CLOSED)
    partial = REPORT.graph_notes(tmp_path, {"pnr": "PARTIAL"}, meta)
    assert partial["gds"].startswith("NOT CLOSED — ")
    assert "µm²" in partial["gds"]
    # A clean DRC count is not the news about a design missing its clock, and the
    # verdict needs the room. A dirty one IS part of the news, so it stays.
    assert "DRC 0" not in partial["gds"]
    write_pnr_txt(build, {**NOT_CLOSED, "drc_violations": "12"})
    assert "DRC 12" in REPORT.graph_notes(tmp_path, {"pnr": "PARTIAL"}, meta)["gds"]

    write_pnr_txt(build, FIR)
    closed = REPORT.graph_notes(tmp_path, {"pnr": "ok"}, meta)
    assert not closed["gds"].startswith("NOT CLOSED")
    assert "DRC 0" in closed["gds"]


# ------------------------------------------------- the figure's arrows
#
# Nothing pinned the router's geometry, and the figure had been drawing several
# stages on one line since the conform-* triple and the signoff box were added.
# In the densest of them `lec` and `pnr` shared 732 px, `synth` and `pnr` shared
# 517 px, and the label stack over the design's `.v` read `pnr / lec / pnr / synth`
# above a SINGLE arrow. A reader counting dependencies out of the RTL box counted
# one. The colours were right, the boxes were right, and four claims were drawn
# on top of each other — the same class of defect as #71's green `pnr` row: every
# part honest, the picture wrong.
#
# So these tests measure the emitted path geometry rather than trusting it. They
# are about the router, not about any one design: the figure is built from the
# design's own n/a set and the run's stage selection, both of which drop boxes and
# re-index the grid, so a route that is clear in one design's figure can collide
# in another's. That re-indexing is exactly what made rv32i's figure the worst of
# the three.

# The stages the figure draws, in the flow's own order — `harness.yaml`'s, read
# through `design.py`, so a stage added to the flow joins the `--to` sweep
# without anyone remembering to extend a list here.
_DRAWN = {e[2] for e in REPORT.GRAPH_EDGES}
FLOW_ORDER = [s for s in DM.STAGES if s in _DRAWN]


def not_applicable() -> dict[str, set[str]]:
    """What each design in the tree declares it has no need of.

    Read from the manifests rather than copied into this file: a copy is how the
    figure comes to be measured against a design shape no design has. Both `n/a`
    and `unserved` count, because the figure drops a box for either — it draws
    what the flow runs, and the flow skips both (TODO #87).

    The first entry is not a design: it is a design with NOTHING skipped, which
    is the densest figure the router can be asked for and the one the collision
    tests below actually bite on. No manifest in the tree has to have that shape
    for the router to owe it, and on a checkout where none does, dropping it
    would quietly retire the hardest case.
    """
    out: dict[str, set[str]] = {"every-stage": set()}
    for name in DM.known_designs():
        d = DM.load(name)
        out[name] = {s for s in DM.STAGES if d.stage_verdict(s)[0] == DM.NA}
    return out


# There was one pair the sweeps below were allowed to skip, and this is where the
# exemption lived: `finalv -> power`, found on this file's first run in this
# repository. `power` had arrived as a stage with no `at:` of its own, so depth
# put its box one column LEFT of the `finalv` it reads and the edge ran backwards
# through `gds` for 186 px, sharing 29 px with `gds -> signoff`. TODO #103 closed
# it with `at: 7 1` on the artifact row, and the strict xfail that guarded the
# skip reported XPASS the moment it landed — which is what made the exemption
# removable rather than permanent, and why nothing here excuses an edge today.
# A future gap belongs in the same shape: a named pair, a skip, and a strict
# xfail that fails the run when the pair stops needing it.


def _segments(d: str) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """The axis-aligned polyline an `M/H/V/L` path string describes."""
    out: list = []
    x = y = 0.0
    for op, arg in re.findall(r"([MLHV])([-\d.,]+)", d):
        nums = [float(v) for v in arg.split(",") if v != ""]
        if op == "M":
            x, y = nums
            continue
        nx, ny = (nums if op == "L" else
                  (nums[0], y) if op == "H" else (x, nums[0]))
        if (x, y) != (nx, ny):
            out.append(((x, y), (nx, ny)))
        x, y = nx, ny
    return out


def _span(a1: float, a2: float, b1: float, b2: float) -> float:
    lo, hi = max(min(a1, a2), min(b1, b2)), min(max(a1, a2), max(b1, b2))
    return hi - lo if hi > lo else 0.0


def _shared_length(s, t) -> float:
    """How much line two segments draw on top of each other, in px.

    Collinear only. Two arrows *crossing* is unavoidable in a grid figure and
    reads fine; two arrows running along each other is one arrow.
    """
    (ax1, ay1), (ax2, ay2) = s
    (bx1, by1), (bx2, by2) = t
    a_vert, b_vert = ax1 == ax2, bx1 == bx2
    if a_vert != b_vert:
        return 0.0
    if a_vert:
        return _span(ay1, ay2, by1, by2) if ax1 == bx1 else 0.0
    return _span(ax1, ax2, bx1, bx2) if ay1 == by1 else 0.0


def _through_box(seg, bx: float, by: float) -> float:
    """How much of a segment runs inside a box it neither starts nor ends at."""
    (x1, y1), (x2, y2) = seg
    if x1 == x2:
        return _span(y1, y2, by, by + REPORT.NH) if bx < x1 < bx + REPORT.NW else 0.0
    return _span(x1, x2, bx, bx + REPORT.NW) if by < y1 < by + REPORT.NH else 0.0


def figures():
    """Every figure the flow can draw: four designs × four verdicts × `--to`.

    A verdict changes only colour, but it is cheap to carry and a router that
    ever branched on one would be caught here rather than in a report.
    """
    stages = sorted(_DRAWN)
    for design, na in not_applicable().items():
        for verdict in ("ok", "MISSING", "FAIL", "PARTIAL"):
            for upto in [None, *FLOW_ORDER]:
                statuses = {s: ("n/a" if s in na else verdict) for s in stages}
                meta = {"design_build": f"hdl/build/{design}",
                        "design_ndf": f"designs/{design}/ndf",
                        "design_rtl": f"designs/{design}/rtl",
                        "design_top": f"{design}_top"}
                if upto is not None:
                    selected = [s for s in FLOW_ORDER[:FLOW_ORDER.index(upto) + 1]
                                if statuses.get(s) != "n/a"]
                    if not selected:
                        continue
                    meta["stages_selected"] = " ".join(selected)
                yield f"{design}/{verdict}/{upto or 'all'}", statuses, meta


def arrows(statuses: dict, meta: dict, tmp_path: Path):
    """The drawn edges, paired with the `(src, dst, stage)` each one is.

    Read back out of the emitted SVG rather than recomputed, so what is measured
    is the picture a reader gets. The pairing is positional, which the length
    assertion pins: `artifact_graph` emits one arrow per kept edge, in order.
    """
    svg = REPORT.artifact_graph(statuses, tmp_path, meta=meta, notes={})
    nodes, edges = REPORT.graph_for(meta, statuses)
    paths = re.findall(r'<path d="([^"]+)"[^>]*marker-end', svg)
    assert len(paths) == len(edges), f"{len(paths)} arrows for {len(edges)} edges"
    boxes = {k: (REPORT.MARGIN + v[0] * REPORT.CPITCH,
                 REPORT.MARGIN + v[1] * REPORT.RPITCH) for k, v in nodes.items()}
    return list(zip(edges, paths)), boxes, svg


def test_arrows_from_different_sources_are_never_drawn_on_top_of_each_other(
        tmp_path: Path) -> None:
    """A shared line has to mean a shared source, or it means the wrong file.

    Arrows out of ONE box may overlap: everything leaving the netlist box is that
    file being read, and a trunk that branches is what that is. Two sources on
    one line is the defect — a reader traces it back to a file that is not the
    one the arrow is about.
    """
    worst = []
    for name, statuses, meta in figures():
        drawn, _boxes, _svg = arrows(statuses, meta, tmp_path)
        for i in range(len(drawn)):
            for j in range(i + 1, len(drawn)):
                (e1, d1), (e2, d2) = drawn[i], drawn[j]
                if e1[0] == e2[0]:
                    continue
                shared = max((_shared_length(s, t) for s in _segments(d1)
                              for t in _segments(d2)), default=0.0)
                if shared > 0.01:
                    worst.append(f"{name}: {e1[0]}→{e1[1]} ({e1[2]}) and "
                                 f"{e2[0]}→{e2[1]} ({e2[2]}) share {shared:.1f} px")
    assert not worst, "\n".join(worst[:12])


def test_a_fan_out_shares_one_trunk(tmp_path: Path) -> None:
    """The permission is also the intent: same-source edges MUST share the stub.

    Laning per edge and laning per source both pass the test above. The figure
    the second one draws is the one with less ink in it, and nothing else in this
    file would notice if a later change went back to five separate lines out of
    the RTL box.
    """
    statuses = {s: "ok" for s in {e[2] for e in REPORT.GRAPH_EDGES}}
    meta = {"design_build": "designs/large/build", "design_top": "large_top"}
    nodes, _edges = REPORT.graph_for(meta, statuses)
    drawn, boxes, _svg = arrows(statuses, meta, tmp_path)
    # A same-column edge leaves the bottom edge, not the right one, so it is not
    # part of this trunk — `verilog` writes the elab log directly beneath it.
    out = [(e, _segments(d)) for e, d in drawn
           if e[0] == "verilog" and nodes[e[0]][0] != nodes[e[1]][0]]
    assert len(out) >= 4, "the RTL box is the fan-out this test is about"
    # One departure point, and the branches leave it at different x: a trunk.
    assert len({segs[0][0] for _e, segs in out}) == 1, \
        "every arrow out of one box leaves it at the same point, on one stub"
    assert len({segs[0][1] for _e, segs in out}) > 1, \
        "and they part company, or they would be one arrow to one place"


def test_no_arrow_runs_through_a_box_it_does_not_touch(tmp_path: Path) -> None:
    """The gutter and the channel exist so a long edge crosses white space.

    Both are only as good as the choice of which one to take, and that choice is
    made from the source's row — so an edge steered into a channel by one design's
    grid can be steered into a box by another's.
    """
    crossings = []
    for name, statuses, meta in figures():
        drawn, boxes, _svg = arrows(statuses, meta, tmp_path)
        for (edge, d) in drawn:
            for seg in _segments(d):
                for key, (bx, by) in boxes.items():
                    if key in (edge[0], edge[1]):
                        continue
                    inside = _through_box(seg, bx, by)
                    if inside > 0.01:
                        crossings.append(f"{name}: {edge[0]}→{edge[1]} ({edge[2]}) "
                                         f"runs {inside:.1f} px through {key}")
    assert not crossings, "\n".join(crossings[:12])


def test_every_arrow_stays_on_the_canvas_and_on_its_boxes(tmp_path: Path) -> None:
    """A lane is an offset into shared white space, and it may not leave it.

    The step shrinks to fit the span it is spread across; if that ever stops
    holding, an arrow detaches from the box edge it is supposed to touch or runs
    off the figure, and both are silent — the SVG still renders.
    """
    for name, statuses, meta in figures():
        drawn, boxes, svg = arrows(statuses, meta, tmp_path)
        size = re.search(r'width="(\d+)" height="(\d+)"', svg)
        assert size, name
        width, height = int(size.group(1)), int(size.group(2))
        for (edge, d) in drawn:
            points = [p for seg in _segments(d) for p in seg]
            for (x, y) in points:
                assert 0 <= x <= width and 0 <= y <= height, f"{name}: {edge} at {x},{y}"
            # The first point leaves the source box and the last touches the
            # target: an arrowhead in open space points at nothing.
            for key, point in ((edge[0], points[0]), (edge[1], points[-1])):
                bx, by = boxes[key]
                assert bx <= point[0] <= bx + REPORT.NW, f"{name}: {edge} at {key}"
                assert by <= point[1] <= by + REPORT.NH, f"{name}: {edge} at {key}"


def test_a_box_is_never_drawn_behind_the_box_it_reads() -> None:
    """A stated column and a derived one may not disagree about direction.

    What replaces the `finalv -> power` xfail, and it is deliberately the general
    statement rather than that pair again: the defect was not about `power`, it
    was about a box whose column is DERIVED descending from one whose column is
    STATED. Depth is computed from the `from` graph and never reads an `at:`, so
    a stage arriving downstream of the stated row-0 spine lands at a depth the
    spine has already run past, and its arrow points backwards — every box
    honest, the picture wrong (TODO #71, #103).

    The three sweeps above would catch that only when the backwards edge happens
    to strike a box or share a line. This asks the question directly, so the next
    stage to arrive behind its own input is named here rather than wherever its
    arrow first collided with something.
    """
    for name, statuses, meta in figures():
        nodes, edges = REPORT.graph_for(meta, statuses)
        for src, dst, stage in edges:
            if nodes[src][0] > nodes[dst][0]:
                raise AssertionError(
                    f"{name}: {src}→{dst} ({stage}) is drawn from column "
                    f"{nodes[src][0]} to column {nodes[dst][0]} — backwards. "
                    f"Give {dst} an `at:` right of {src} in harness.yaml.")


def test_a_lone_edge_is_drawn_exactly_where_it_always_was(tmp_path: Path) -> None:
    """Laning centres on the midpoint it replaces, so it is not a re-layout.

    An edge with nothing else in its channel must land on the midpoint of both
    box edges, exactly where it was drawn before laning existed. The figure is
    built to make one: every stage but `spec` is `n/a`, which drops every other
    box and leaves `ndf -> lint` alone on row 0.

    A design really does draw figures this sparse — `--to spec`, or a manifest
    that runs nothing else — so this is not a contrived shape. It is chosen by
    construction rather than named, because the stage whose row was its own when
    this test was written (`area`) has since left the figure altogether, and a
    named lone edge is a test that silently stops having a subject.
    """
    stages = {e[2] for e in REPORT.GRAPH_EDGES}
    statuses = {s: ("ok" if s == "spec" else "n/a") for s in stages}
    meta = {"design_build": "designs/large/build", "design_top": "large_top"}
    drawn, boxes, _svg = arrows(statuses, meta, tmp_path)
    assert len(drawn) == 1, [e for e, _ in drawn]
    (edge, d), = drawn
    (sx, sy), (tx, ty) = _segments(d)[0][0], _segments(d)[-1][1]
    src, dst = boxes[edge[0]], boxes[edge[1]]
    assert (sx, sy) == (src[0] + REPORT.NW, src[1] + REPORT.NH / 2)
    assert (tx, ty) == (dst[0], dst[1] + REPORT.NH / 2)


def _stage_labels(svg: str) -> list[tuple[str, float, float, float, float]]:
    """Every stage label as `(text, x0, y0, x1, y1)`, in the figure's own units.

    Each label is drawn twice — a white halo, then the fill — so only the fill
    copy is taken or every label would be counted as colliding with itself. The
    box is the text's advance width at 10px monospace and its cap-to-descender
    band around the baseline, which is what a reader sees.

    The hex class accepts both cases: `COLOUR["FAIL"]` is `#C7000B`, so a
    lowercase-only pattern silently finds no labels on exactly the figures where
    a missing label would matter most.
    """
    out = []
    for m in re.finditer(r'<text x="(-?\d+)" y="(-?\d+)" font-size="10" '
                         r'font-family="monospace" fill="(#[0-9a-fA-F]{6})">([^<]+)</text>',
                         svg):
        x, y, text = int(m.group(1)), int(m.group(2)), m.group(4)
        out.append((text, x, y - 8, x + 6.0 * len(text), y + 2))
    return out


def test_every_written_file_is_labelled_with_the_stage_that_wrote_it(
        tmp_path: Path) -> None:
    """The convention: the process that creates a file is named above its box.

    Not on the arrow. A name on a line answers "what is this line", which is a
    question about the figure; above the box it answers "what made this file",
    which is the question a reader brought. One label per box, because in this
    flow one stage writes one file — three arrows into `sys/*.dump` are all
    `check-backends`, and `lec` reads two files to write one table.
    """
    for name, statuses, meta in figures():
        drawn, boxes, svg = arrows(statuses, meta, tmp_path)
        labels = _stage_labels(svg)
        writers: dict = {}
        for (src, dst, stage), _d in drawn:
            writers.setdefault(dst, set()).add(stage)
        for dst, stages in writers.items():
            assert len(stages) == 1, f"{name}: {dst} written by {stages}"
            stage, = stages
            bx, by = boxes[dst]
            near = [t for (t, x0, y0, x1, y1) in labels
                    if t == stage and abs(y1 - (by - 5)) < 12 and bx <= x0 <= bx + REPORT.NW]
            assert near, f"{name}: nothing names {stage} above {dst}"
        # And nothing is named that writes nothing: a box with no incoming arrow
        # is an input to the flow, and no stage in it made that file.
        assert len(labels) == sum(len(v) for v in writers.values()), \
            f"{name}: {len(labels)} labels for {len(writers)} written files"


def test_no_label_is_drawn_over_an_arrow_or_a_box(tmp_path: Path) -> None:
    """A stage name with a line through it is worse than no name at all.

    The bottom of a row channel is where the label of the box below it goes, and
    the channel is also where long edges travel — so `lec`, above `lec/lec.tsv`,
    was struck through by the arrow from the RTL box. `LABEL_BAND` is the fix and
    this is what holds it: channel lanes get the channel minus that band.
    """
    struck = []
    for name, statuses, meta in figures():
        drawn, boxes, svg = arrows(statuses, meta, tmp_path)
        labels = _stage_labels(svg)
        for (text, x0, y0, x1, y1) in labels:
            for _edge, d in drawn:
                for (px1, py1), (px2, py2) in _segments(d):
                    if (min(px1, px2) <= x1 and max(px1, px2) >= x0
                            and min(py1, py2) <= y1 and max(py1, py2) >= y0):
                        struck.append(f"{name}: {text!r} crossed by an arrow")
            for key, (bx, by) in boxes.items():
                if x0 < bx + REPORT.NW and x1 > bx and y0 < by + REPORT.NH and y1 > by:
                    struck.append(f"{name}: {text!r} drawn over box {key}")
        for i, a in enumerate(labels):          # and not over each other
            for b in labels[i + 1:]:
                if a[1] < b[3] and a[3] > b[1] and a[2] < b[4] and a[4] > b[2]:
                    struck.append(f"{name}: {a[0]!r} and {b[0]!r} overlap")
    assert not struck, "\n".join(sorted(set(struck))[:12])


# ------------------------------------------- an axis with no row is not "met"

@pytest.mark.parametrize("axis", [a for a in AXES if a != "setup"])
def test_an_axis_ORFS_did_not_report_is_not_met(tmp_path: Path, axis: str) -> None:
    """A missing 5_route_drc.rpt, or a 6_finish.rpt without the hold, slew,
    fanout or cap count, used to leave the gate printing "every constraint ORFS
    measured is met" over an axis nobody measured."""
    facts = {k: v for k, v in FIR.items() if k != f"{axis}_violations"}
    code, out = run_gate(write_pnr_txt(tmp_path, facts))
    assert code == 2, out
    assert f"{axis.removeprefix('max_')}: not reported" in out
    assert "is met" not in out


def test_setup_is_answered_by_its_worst_slack_alone(tmp_path: Path) -> None:
    facts = {k: v for k, v in FIR.items() if k != "setup_violations"}
    code, out = run_gate(write_pnr_txt(tmp_path, facts))
    assert code == 0, out


def test_setup_with_neither_count_nor_slack_is_not_met(tmp_path: Path) -> None:
    facts = {k: v for k, v in FIR.items() if k not in ("setup_violations", "setup_slack_ns")}
    code, out = run_gate(write_pnr_txt(tmp_path, facts))
    assert code == 2, out
    assert "setup: not reported" in out


def test_a_missing_drc_report_is_not_written_as_zero() -> None:
    src = PNR_SH.read_text(encoding="utf-8")
    assert "${drc:-0}" not in src
    assert '[ -f "${RPT_DIR}/5_route_drc.rpt" ]' in src
