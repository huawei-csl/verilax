"""`hdl/scripts/signoff.sh`'s three-leg gate, and the report that renders it.

TODO #28. `pnr` answers "did it route, and did it close?" out of ORFS's own
reports; `signoff` asks the three questions ORFS is not the witness for — an
independent DRC over the drawn shapes, LVS, and a simulation of the ROUTED
netlist against the design's own oracle. Three verdicts, and the thing that has
to hold is that no combination of them can read as a signoff unless all three
were made and all three passed.

Two properties are worth pinning, because both are one line long and both would
fail silently:

  * a leg that could NOT be made must not be absorbed into the passes. ASAP7 as
    vendored ships no LVS deck, so `lvs` is permanently `unsupported`, and a
    gate that ignored it would call a two-of-three run signed off forever.
  * `glsim` disagreeing is exit 1 and everything else is exit 2. That split is
    lec.sh's — a disproof stops the run, an unanswered question does not — and
    collapsing it either way loses a real distinction: a netlist that computes
    the wrong answer voids every number after it, and a missing LVS deck does
    not.

The shell half is lifted verbatim out of `signoff.sh` and executed, so these
tests exercise the code that ships. If the anchor moves, the extraction fails
loudly rather than passing against nothing.

Ported from the tree the flow was built in, where it sat under one design's
`tests/unit/` although every file it reads is this repository's. Four
assertions were rewritten onto what those files say now: the gate splits an
accepted gap from an open one (TODO #75), `PARTIAL_STAGES` and the stage map
come from `harness.yaml` rather than from `flow.sh` (TODO #91), and the width
the signoff box allows a note is asked of the renderer instead of remembered.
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
SIGNOFF_SH = REPO_ROOT / "hdl" / "scripts" / "signoff.sh"
FLOW_SH = REPO_ROOT / "scripts" / "flow.sh"
FLOW_REPORT = REPO_ROOT / "scripts" / "flow_report.py"

_SPEC = importlib.util.spec_from_file_location("flow_report", FLOW_REPORT)
assert _SPEC is not None and _SPEC.loader is not None
REPORT = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(REPORT)

LEGS = ("drc", "lvs", "glsim")
# The gate is everything after its own banner. Anchoring on the banner rather
# than on `rc=0` means adding a variable to the gate does not silently
# disconnect this file from the code it is meant to be testing.
GATE_ANCHOR = "\n# ---------------------------------------------------------------- the gate ---\n"

# The two real records, as signoff.sh wrote them on 2026-09-01. `(verdict, note)`
# per leg, in the order the file lists them.
FIR = {
    "drc": ("violations", "51 violations (40 in fir6_top, 11 inside vendored cells)"),
    "lvs": ("unsupported", "ORFS defines no KLAYOUT_LVS_FILE for asap7"),
    "glsim": ("pass", "115 passed"),
}
DRC_SKIPPED = {
    "drc": ("skipped", "not selected by --only/--skip"),
    "lvs": ("unsupported", "ORFS defines no KLAYOUT_LVS_FILE for asap7"),
    "glsim": ("pass", "PASS — all 86 outputs identical on every one of 20000 cycles"),
}
ALL_CLEAN = {
    "drc": ("pass", "0 violations from asap7.lydrc over the drawn shapes"),
    "lvs": ("pass", "6_lvs.lvsdb written"),
    "glsim": ("pass", "every compared output identical on every cycle"),
}


def write_signoff_txt(tmp_path: Path, legs: dict[str, tuple[str, str]],
                      extra: dict[str, str] | None = None) -> Path:
    """A `signoff.txt` in the format signoff.sh writes."""
    path = tmp_path / "signoff.txt"
    body = "# probe_top signed off (or not) by hdl/scripts/signoff.sh — TODO #28.\n#\n"
    body += "design\tprobe\ntop\tprobe_top\nvariant\tbase\n"
    for leg in LEGS:
        if leg in legs:
            verdict, note = legs[leg]
            body += f"{leg}\t{verdict}\t7\t{note}\n"
    for k, v in (extra or {}).items():
        body += f"{k}\t{v}\n"
    path.write_text(body, encoding="utf-8")
    return path


def _harness_stage(name: str) -> dict[str, str]:
    """One stage's scalar keys out of `harness.yaml`'s `stages:` block.

    Ten lines rather than a yaml dependency, for the reason `scripts/design.py`
    reads the same block the same way: this file asserts about two or three keys
    and a parser that mis-reads the block fails the lookup loudly.
    """
    text = (REPO_ROOT / "harness.yaml").read_text(encoding="utf-8")
    body = text.split(f"\n  {name}:\n", 1)
    assert len(body) == 2, f"harness.yaml has no stage {name!r}"
    out: dict[str, str] = {}
    for line in body[1].splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        if indent <= 2:
            break
        if indent == 4:
            key, _, value = line.strip().partition(":")
            if value.strip():
                out[key.strip()] = value.strip()
    return out


def run_gate(signoff_txt: Path) -> tuple[int, str]:
    """Execute signoff.sh's gate block against a synthetic signoff.txt."""
    text = SIGNOFF_SH.read_text(encoding="utf-8")
    assert text.count(GATE_ANCHOR) == 1, (
        f"{SIGNOFF_SH.name} no longer has exactly one gate preamble — the gate "
        "cannot be lifted out, and this file is testing nothing"
    )
    block = text.split(GATE_ANCHOR, 1)[1]
    # The gate's list membership is signoff.sh's own `among`, lifted like the
    # block: retyped here, the test would pass against a helper that ships nowhere.
    among = re.search(r"^among\(\) \{.*\}$", text, re.M)
    assert among, f"{SIGNOFF_SH.name} no longer defines among() on one line"
    prelude = "\n".join([
        "set -euo pipefail",
        f". {shlex.quote(str(REPO_ROOT / 'hdl' / 'scripts' / 'verdict.sh'))}",
        among.group(0),
        "warn() { printf '[signoff] warn: %s\\n' \"$*\" >&2; }",
        "bad()  { printf '[signoff] %s\\n' \"$*\"; }",
        "good() { printf '[signoff] %s\\n' \"$*\"; }",
        f"REPO_DIR={shlex.quote(str(REPO_ROOT))}",
        "TOP=probe_top",
        "VARIANT=base",
        "ALL_LEGS=(drc lvs glsim)",
        f"SIGNOFF_TXT={shlex.quote(str(signoff_txt))}",
        "",
    ])
    proc = subprocess.run(["bash", "-c", prelude + block],
                          capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr


# ------------------------------------------------------- the shell gate

def test_three_checks_made_and_passed_is_the_only_signoff(tmp_path: Path) -> None:
    rc, out = run_gate(write_signoff_txt(tmp_path, ALL_CLEAN))
    assert rc == 0
    assert "SIGNED OFF" in out and "NOT SIGNED OFF" not in out


def test_the_real_fir_record_is_not_a_signoff(tmp_path: Path) -> None:
    """51 DRC violations under a `pnr` row that says `drc_violations 0`."""
    rc, out = run_gate(write_signoff_txt(tmp_path, FIR))
    assert rc == 2
    assert "NOT SIGNED OFF" in out
    assert "drc" in out and "51 violations" in out


def test_a_skipped_leg_is_not_a_pass(tmp_path: Path) -> None:
    """`--skip drc` leaves two of three answers, and two is not three."""
    rc, out = run_gate(write_signoff_txt(tmp_path, DRC_SKIPPED))
    assert rc == 2
    assert "NOT SIGNED OFF" in out


def test_an_unsupported_leg_alone_still_blocks_the_signoff(tmp_path: Path) -> None:
    """ASAP7 ships no LVS deck, so this is the permanent state of a clean run.

    It must not read as a signoff, and it must not read as a failure of the
    design either — the distinction is the whole reason the leg reports
    `unsupported` rather than `error`.
    """
    legs = dict(ALL_CLEAN, lvs=("unsupported", "asap7 defines no KLAYOUT_LVS_FILE"))
    rc, out = run_gate(write_signoff_txt(tmp_path, legs))
    assert rc == 2
    assert "NOT signed off" in out
    assert "asap7 defines no KLAYOUT_LVS_FILE" in out
    # And it is an accepted gap rather than a shortfall: the gate splits it (TODO
    # #75 decided this one) from an open one, and says which it has. What is
    # still short is the user's bar (#228), and the gate names that too.
    assert "LVS is the accepted gap" in out
    assert "did not pass" not in out
    assert "not signed off by the user's bar" in out and "closure not recorded" in out


def test_a_disagreeing_netlist_is_exit_one(tmp_path: Path) -> None:
    """The one outcome that stops the run: the mask computes something else."""
    legs = dict(ALL_CLEAN, glsim=("disagrees", "verify_system.sh exited 1"))
    rc, out = run_gate(write_signoff_txt(tmp_path, legs))
    assert rc == 1
    assert "disagrees with the model" in out


def test_a_disagreement_outranks_every_other_verdict(tmp_path: Path) -> None:
    """DRC violations are exit 2 and a wrong netlist is exit 1, together."""
    legs = dict(FIR, glsim=("disagrees", "verify_system.sh exited 1"))
    rc, _ = run_gate(write_signoff_txt(tmp_path, legs))
    assert rc == 1


@pytest.mark.parametrize("verdict", ["violations", "stale", "blocked", "error"])
def test_any_leg_that_ran_and_did_not_pass_opens_the_gate(
        tmp_path: Path, verdict: str) -> None:
    for leg in LEGS:
        legs = dict(ALL_CLEAN)
        legs[leg] = (verdict, f"synthetic {verdict}")
        rc, out = run_gate(write_signoff_txt(tmp_path, legs))
        assert rc == 2, f"{leg}={verdict} was absorbed into a pass"
        assert "NOT SIGNED OFF" in out


def test_a_stale_netlist_is_named_as_such(tmp_path: Path) -> None:
    """A GDS of RTL that no longer exists is the failure #28's gate was built for."""
    legs = dict(ALL_CLEAN,
                glsim=("stale", "the routed netlist does not implement the current RTL"))
    rc, out = run_gate(write_signoff_txt(tmp_path, legs))
    assert rc == 2
    assert "does not implement the current RTL" in out


@pytest.mark.parametrize("dropped", LEGS)
def test_a_leg_missing_from_the_record_is_not_silently_clean(
        tmp_path: Path, dropped: str) -> None:
    """Two rows of `pass` are two answers, not three.

    `record` writes a row for every leg, so a short file has been truncated or
    edited — and a gate that reads three passes off two rows is a gate anybody
    can open with a text editor.
    """
    legs = {k: v for k, v in ALL_CLEAN.items() if k != dropped}
    rc, out = run_gate(write_signoff_txt(tmp_path, legs))
    assert rc == 2, out
    assert "NOT SIGNED OFF" in out
    assert f"{dropped}: no row" in out


def test_an_undecided_gap_is_not_the_accepted_one(tmp_path: Path) -> None:
    """Both are "no answer" and only one of them is still a question.

    ASAP7 shipping no LVS deck was decided (TODO #75) and the gate is short
    about it; anything else unavailable is a hole nobody has written down, and
    collapsing the two would let a new gap inherit an old argument.
    """
    legs = dict(ALL_CLEAN, glsim=("n/a", "no gate-level oracle for this design"))
    rc, out = run_gate(write_signoff_txt(tmp_path, legs))
    assert rc == 2
    assert "cannot be made here" in out
    assert "no gate-level oracle" in out
    assert "LVS is the accepted gap" not in out


# ------------------------------------------------ the user's bar (#228)
#
# Signed off on ASAP7 means (user, 2026-12-14; TODO.md G3): zero KLayout DRC
# violations in the design's own cells, the vendored ones listed; LVS n/a; the
# routed netlist passes; and `pnr` closes outside its noise floor. The records
# below are fir's, fir10ghz's and aes's as signoff.sh wrote them in December.

FULL_DECK = "toolchains/openroad/flow/platforms/asap7/drc/asap7.lydrc — the platform's full deck"
FIR_DEC = {
    "drc": ("violations", "11 violations (0 in fir6_top, 11 inside vendored cells)"),
    "lvs": ("unsupported", "ORFS defines no KLAYOUT_LVS_FILE for asap7 — accepted gap"),
    "glsim": ("pass", "99 passed, 158 deselected"),
}
FIR_DEC_FACTS = {
    "drc_deck": FULL_DECK, "drc_violations_total": "11",
    "drc_violations_design": "0", "drc_violations_library": "11",
    "pnr_closure": "closes",
    "pnr_closure_said": "setup +0.015 ns at TT clears the ±0.004 ns noise floor",
}
BAR = "SIGNED OFF (own cells; bar 2026-12-14)"


def rows_of(path: Path) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for line in path.read_text().splitlines():
        if not line.startswith("#") and "\t" in line:
            k, v = line.split("\t", 1)
            out.setdefault(k, []).append(v)
    return out


def test_fir_in_its_own_cells_meets_the_bar(tmp_path: Path) -> None:
    path = write_signoff_txt(tmp_path, FIR_DEC, FIR_DEC_FACTS)
    rc, out = run_gate(path)
    assert rc == 0, out
    assert BAR in out and "NOT SIGNED OFF" not in out
    # the vendored count is said beside the verdict, never dropped
    assert "11 inside vendored" in out and "n/a — ORFS defines no KLAYOUT_LVS_FILE" in out
    assert "clears the ±0.004 ns noise floor" in out
    assert "not the three-leg signoff" in out
    rows = rows_of(path)
    assert rows["verdict"] == [BAR]
    assert rows["verdict_said"][0].startswith("drc 0 own + 11 vendored, lvs n/a, glsim pass")


@pytest.mark.parametrize("change, said", [
    ({"drc_violations_design": "48", "drc_violations_library": "23"},
     "48 KLayout DRC violations in probe_top's own cells"),              # fir10ghz
    ({"pnr_closure": "inside-noise",
      "pnr_closure_said": "setup +0.038 ns at TT is inside the ±0.042 ns noise floor"},
     "closure inside-noise"),                                            # aes at 660 ps
    ({"pnr_closure": "floor-unmeasured"}, "closure floor-unmeasured"),   # rv32i
    ({"drc_deck": "asap7-metal.lydrc — 165 of 266 rules (metal)"},
     "not the full deck"),                                               # a subset deck
    ({"drc_violations_design": "-"}, "attributes no count"),            # tiled engine
])
def test_the_bar_is_not_met(tmp_path: Path, change: dict, said: str) -> None:
    path = write_signoff_txt(tmp_path, FIR_DEC, dict(FIR_DEC_FACTS, **change))
    rc, out = run_gate(path)
    assert rc == 2, out
    assert "NOT SIGNED OFF" in out and BAR not in out and said in out
    rows = rows_of(path)
    assert rows["verdict"] == ["NOT SIGNED OFF"] and said in rows["verdict_said"][0]


@pytest.mark.parametrize("leg, verdict", [
    ("glsim", "stale"), ("glsim", "n/a"), ("glsim", "skipped"), ("lvs", "error"),
    ("drc", "skipped"), ("drc", "error"),
])
def test_every_leg_still_has_to_answer(tmp_path: Path, leg: str, verdict: str) -> None:
    path = write_signoff_txt(tmp_path, dict(FIR_DEC, **{leg: (verdict, "x")}), FIR_DEC_FACTS)
    rc, out = run_gate(path)
    assert rc == 2 and BAR not in out, out


def test_a_disproof_is_never_signed_off_by_the_bar(tmp_path: Path) -> None:
    path = write_signoff_txt(tmp_path, dict(FIR_DEC, glsim=("disagrees", "x")), FIR_DEC_FACTS)
    rc, _ = run_gate(path)
    assert rc == 1 and rows_of(path)["verdict"] == ["DISPROVEN"]


def test_a_clean_split_deck_meets_the_bar(tmp_path: Path) -> None:
    """A `pass` is written only when every rule ran: zero there is zero in its own cells."""
    facts = dict(FIR_DEC_FACTS, drc_deck="split: metal/tiled front/deep lup/deep — 266 of 266 rules")
    for k in ("drc_violations_total", "drc_violations_design", "drc_violations_library"):
        facts.pop(k)
    path = write_signoff_txt(tmp_path, dict(FIR_DEC, drc=("pass", "0 violations from all 266 rules")), facts)
    rc, out = run_gate(path)
    assert rc == 0 and BAR in out, out


def test_the_gate_twice_over_one_record_says_it_once(tmp_path: Path) -> None:
    path = write_signoff_txt(tmp_path, FIR_DEC, FIR_DEC_FACTS)
    run_gate(path)
    run_gate(path)
    assert rows_of(path)["verdict"] == [BAR]


def test_the_report_renders_the_bar_the_gate_judged(tmp_path: Path) -> None:
    path = write_signoff_txt(tmp_path, FIR_DEC, FIR_DEC_FACTS)
    rc, _ = run_gate(path)
    head, rows = REPORT.signoff_block(path)
    body = "\n".join(rows)
    assert rc == 0 and head.startswith(BAR), head
    assert "**Signed off by the user's bar of 2026-12-14**" in body
    assert "**0** in this design's own routing and 11 inside vendored" in body
    assert "Not signed off" not in body
    # and where it is not met, the board says by what
    path = write_signoff_txt(tmp_path, FIR_DEC, dict(FIR_DEC_FACTS, drc_violations_design="48"))
    run_gate(path)
    head, rows = REPORT.signoff_block(path)
    assert head.startswith("NOT SIGNED OFF")
    assert "It is not signed off by the 2026-12-14 bar: drc: 48" in "\n".join(rows)


def test_report_and_gate_agree_on_the_bar(tmp_path: Path) -> None:
    for facts in (FIR_DEC_FACTS, dict(FIR_DEC_FACTS, pnr_closure="inside-noise")):
        path = write_signoff_txt(tmp_path, FIR_DEC, facts)
        rc, _ = run_gate(path)
        head, _ = REPORT.signoff_block(path)
        assert (rc == 0) == head.startswith("SIGNED OFF"), (facts, rc, head)


# ------------------------------------------------------- the driver

def test_flow_sh_records_signoff_as_partial() -> None:
    """Exit 2 only lands as PARTIAL if the stage is named in PARTIAL_STAGES.

    The list used to be typed into `flow.sh`; TODO #91 made `harness.yaml` own
    it, so the assertion is made at both ends — the manifest says `partial` and
    `flow.sh` fills its array from what the manifest emits. Either half alone
    would pass over a break in the other.
    """
    text = FLOW_SH.read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.startswith("PARTIAL_STAGES="))
    assert "FLOW_PARTIAL" in line, line

    env = subprocess.run([sys.executable, str(REPO_ROOT / "scripts" / "harness.py"),
                          "stage-env"], capture_output=True, text=True, check=True)
    emitted = next(l for l in env.stdout.splitlines() if l.startswith("FLOW_PARTIAL="))
    assert "signoff" in emitted.split("=", 1)[1].strip("'").split(), emitted


def test_flow_sh_calls_the_script_rather_than_reporting_missing() -> None:
    text = FLOW_SH.read_text(encoding="utf-8")
    body = text.split("stage_signoff() {", 1)[1].split("\n}", 1)[0]
    assert "hdl/scripts/signoff.sh --design" in body
    # MISSING is still the right answer for a design that has never been routed,
    # and the reason must name the GDS rather than the script.
    assert "6_final.gds" in body


def test_the_stage_manifest_names_the_script_that_implements_signoff() -> None:
    """The stage map was a comment block in `flow.sh` and is `harness.yaml` now
    (TODO #91). What it has to say is unchanged: this stage is implemented, and
    the file that implements it is named rather than described."""
    stage = _harness_stage("signoff")
    assert stage["map"] == "hdl/scripts/signoff.sh"
    assert SIGNOFF_SH.is_file()
    assert "DRC" in stage["title"]


# ------------------------------------------------------- the report

def test_report_renders_all_three_legs(tmp_path: Path) -> None:
    head, rows = REPORT.signoff_block(write_signoff_txt(tmp_path, FIR))
    body = "\n".join(rows)
    assert "NOT SIGNED OFF" in head
    for leg in ("DRC", "LVS", "Gate-level sim"):
        assert leg in body, f"{leg} missing from the rendered block"


def test_report_never_calls_two_of_three_a_signoff(tmp_path: Path) -> None:
    head, rows = REPORT.signoff_block(write_signoff_txt(tmp_path, DRC_SKIPPED))
    assert "NOT SIGNED OFF" in head
    assert "**Not signed off.**" in "\n".join(rows)


def test_report_says_signed_off_only_when_it_is(tmp_path: Path) -> None:
    head, rows = REPORT.signoff_block(write_signoff_txt(tmp_path, ALL_CLEAN))
    assert head.startswith("SIGNED OFF")
    assert "**Signed off.**" in "\n".join(rows)


def test_report_leads_with_the_disproof_when_there_is_one(tmp_path: Path) -> None:
    legs = dict(ALL_CLEAN, glsim=("disagrees", "verify_system.sh exited 1"))
    _, rows = REPORT.signoff_block(write_signoff_txt(tmp_path, legs))
    assert "does not compute what the model says" in "\n".join(rows)


def test_report_and_shell_gate_agree(tmp_path: Path) -> None:
    """Two renderings of one fact, not two opinions about it."""
    for legs in (ALL_CLEAN, FIR, DRC_SKIPPED,
                 dict(ALL_CLEAN, glsim=("disagrees", "x"))):
        path = write_signoff_txt(tmp_path, legs)
        rc, _ = run_gate(path)
        head, _ = REPORT.signoff_block(path)
        assert (rc == 0) == head.startswith("SIGNED OFF"), (legs, rc, head)


def test_report_carries_the_drc_split(tmp_path: Path) -> None:
    """A DRC count that does not say how much of it is ours is not usable."""
    path = write_signoff_txt(tmp_path, FIR, extra={
        "drc_violations_total": "51",
        "drc_violations_design": "40",
        "drc_violations_library": "11",
    })
    _, rows = REPORT.signoff_block(path)
    body = "\n".join(rows)
    assert "**51**" in body and "**40**" in body and "11 inside vendored" in body


def test_report_is_empty_for_a_design_that_has_no_record() -> None:
    head, rows = REPORT.signoff_block(REPO_ROOT / "no" / "such" / "signoff.txt")
    assert head == "" and rows == []


# ------------------------------------------------- the DRC attribution (#76)
#
# 51 violations under a green `pnr` row reads as a floorplan defect, and for the
# families ORFS's own reference design violates too it is not one. These tests
# hold the two halves of that: the attribution is rendered when it was measured,
# and `unmatched` is never rendered as though it meant "ours".

def test_report_attributes_families_to_the_platform(tmp_path: Path) -> None:
    path = write_signoff_txt(tmp_path, FIR, extra={
        "drc_violations_total": "51",
        "drc_violations_design": "40",
        "drc_violations_library": "11",
        "drc_control_reference": "gcd",
        "drc_families_platform": "M1.S.2,M1.S.6,M4.S.5,V1.S.4",
        "drc_families_unmatched": "-",
    })
    _, rows = REPORT.signoff_block(path)
    body = "\n".join(rows)
    assert "gcd" in body and "M1.S.2" in body
    assert "Platform" in body
    assert "Nothing is left over" in body


def test_an_unmatched_family_is_not_reported_as_ours(tmp_path: Path) -> None:
    """`unmatched` means the reference never exercised it, not that it is ours.

    gcd carries 259 M4 polygons against fir6_top's 1227, so a family at fir's
    M4.S.3 rate would be expected to appear 0.42 times in the reference and
    appears 0. Rendering that as a design defect would be the wrong conclusion
    drawn from a sample-size difference.
    """
    path = write_signoff_txt(tmp_path, FIR, extra={
        "drc_violations_total": "51",
        "drc_violations_design": "40",
        "drc_violations_library": "11",
        "drc_control_reference": "gcd",
        "drc_families_platform": "M1.S.2",
        "drc_families_unmatched": "M4.S.3,M4.S.4",
    })
    _, rows = REPORT.signoff_block(path)
    body = "\n".join(rows)
    assert "M4.S.3" in body
    assert "not the same as their being this floorplan's" in body
    assert "drc-bracket.drc" in body


def test_no_attribution_is_rendered_when_the_control_never_ran(tmp_path: Path) -> None:
    """An unrun control must not read as a clean attribution."""
    path = write_signoff_txt(tmp_path, FIR, extra={
        "drc_violations_total": "51",
        "drc_violations_design": "40",
        "drc_violations_library": "11",
    })
    _, rows = REPORT.signoff_block(path)
    body = "\n".join(rows)
    assert "Platform" not in body and "Nothing is left over" not in body


# --------------------------------------------- the breakdown parser (#76)
#
# signoff.sh and drc-control.sh must attribute against counts produced the same
# way, so they share one parser. These tests hold the two properties the
# attribution rests on.

def _lyrdb(tmp_path: Path, items: list[tuple[str, str]], blank_desc: str = "") -> Path:
    """A minimal KLayout report database: (rule, cell) per violation."""
    cats = sorted({r for r, _ in items})
    body = ['<?xml version="1.0" encoding="utf-8"?>', "<report-database>", " <categories>"]
    for c in cats:
        name = "  " if (blank_desc and c == "__blank__") else c
        desc = blank_desc if (blank_desc and c == "__blank__") else f"{c} : some rule : 9nm"
        body.append(f"  <category><name>{name}</name><description>{desc}</description>"
                    "<categories></categories></category>")
    body.append(" </categories>")
    for rule, cell in items:
        name = "  " if (blank_desc and rule == "__blank__") else rule
        body.append(f" <item><category>'{name}'</category><cell>{cell}</cell>"
                    "<values><value>polygon: (0,0;0,1;1,1)</value></values></item>")
    body.append("</report-database>")
    path = tmp_path / "6_drc.lyrdb"
    path.write_text("\n".join(body), encoding="utf-8")
    return path


def _breakdown(args: list[str]) -> str:
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "hdl" / "scripts" / "drc_breakdown.py"), *args],
        capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


def test_a_family_only_in_a_vendored_cell_is_not_the_designs(tmp_path: Path) -> None:
    """The reference baseline names families in its OWN top cell only.

    A violation inside DFFHQNx1 is present in every ASAP7 design that
    instantiates the cell, so counting it as something the reference "violates"
    would attribute a library defect to whoever routed last.
    """
    # V1.S.4 straddles the split the way it really does: gcd's report has three,
    # of which one is in the top cell and two are inside DFFHQNx1. A baseline
    # that recorded the total would claim the reference violates it three times.
    lyrdb = _lyrdb(tmp_path, [
        ("M1.S.2", "gcd"), ("M1.S.2", "gcd"),
        ("V1.S.4", "gcd"),
        ("V1.S.4", "DFFHQNx1_ASAP7_75t_R"), ("V1.S.4", "DFFHQNx1_ASAP7_75t_R$VAR1"),
        ("LIG.S.4-5", "DFFHQNx1_ASAP7_75t_R"),
    ])
    out = tmp_path / "control.tsv"
    stdout = _breakdown([str(lyrdb), "gcd", str(out), "--reference"])
    assert stdout.split()[:3] == ["6", "3", "3"]
    rows = [l.split("\t") for l in out.read_text().splitlines() if l.startswith("design-rule")]
    assert [r[1] for r in rows] == ["M1.S.2", "V1.S.4"]
    counts = {r[1]: r[2] for r in rows}
    assert counts["V1.S.4"] == "1", (
        "the baseline count must be the top-cell count, not the total — V1.S.4 has "
        "three violations here and only one of them is the reference's own routing")
    assert counts["M1.S.2"] == "2"
    # LIG.S.4-5 lives only inside a vendored cell, so it is the library's in
    # every design and must not enter the baseline at all.
    assert "LIG.S.4-5" not in counts


def test_attribution_splits_platform_from_unmatched(tmp_path: Path) -> None:
    ref_dir = tmp_path / "ref"
    ref_dir.mkdir()
    ref_lyrdb = _lyrdb(ref_dir, [("M1.S.2", "gcd"), ("V1.S.4", "gcd")])
    baseline = ref_dir / "control.tsv"
    _breakdown([str(ref_lyrdb), "gcd", str(baseline), "--reference"])

    des_dir = tmp_path / "des"
    des_dir.mkdir()
    des_lyrdb = _lyrdb(des_dir, [
        ("M1.S.2", "fir6_top"), ("V1.S.4", "fir6_top"), ("M4.S.3", "fir6_top"),
    ])
    out = des_dir / "drc.tsv"
    stdout = _breakdown([str(des_lyrdb), "fir6_top", str(out), "--baseline", str(baseline)])
    lines = stdout.splitlines()
    assert lines[1] == "2 1", stdout
    assert lines[2] == "reference\tgcd"
    assert lines[3] == "platform\tM1.S.2,V1.S.4"
    assert lines[4] == "unmatched\tM4.S.3"


def test_a_blank_rule_name_is_recovered_from_its_description(tmp_path: Path) -> None:
    """asap7.lydrc:296 passes "  " as M1.S.2's category.

    18 of fir6_top's 40 violations arrive with no rule name. If the name were
    not recovered they would attribute as a family called "(unnamed rule)",
    which matches nothing in the baseline and would land in `unmatched`.
    """
    lyrdb = _lyrdb(tmp_path, [("__blank__", "fir6_top")],
                   blank_desc="M1.S.2 : Min. spacing between two M1 edges : 25nm")
    out = tmp_path / "drc.tsv"
    _breakdown([str(lyrdb), "fir6_top", str(out), "--reference"])
    text = out.read_text()
    assert "design-rule\tM1.S.2\t1" in text
    assert "(unnamed rule)" not in text


def test_a_rule_whose_name_holds_its_description_is_labelled_by_its_id(tmp_path: Path) -> None:
    """asap7.lydrc:255 drops a comma, so LIG.LISD.S.7's name is "<id><id> : <text>".

    Its `<description/>` is then empty and self-closing. A regex over
    `<description>...</description>` read past it and paired the NEXT
    category's description with the garbled name, which left V2.M3.AUX.2 and
    its siblings with no description in every drc.tsv (TODO #142).
    """
    glued = ("LIG.LISD.S.7LIG.LISD.S.7 : Min. corner-to-corner spacing between "
             "LISD and LIG not on the same net : 15nm")
    lyrdb = tmp_path / "6_drc.lyrdb"
    lyrdb.write_text("\n".join([
        '<?xml version="1.0" encoding="utf-8"?>', "<report-database>", " <categories>",
        f"  <category><name>{glued}</name><description/><categories></categories></category>",
        "  <category><name>V2.M3.AUX.2</name><description>V2.M3.AUX.2 : V2 must be as wide as M3"
        "</description><categories></categories></category>",
        " </categories>",
        f" <item><category>'{glued}'</category><cell>rv32i_core</cell></item>",
        " <item><category>'V2.M3.AUX.2'</category><cell>rv32i_core</cell></item>",
        "</report-database>"]), encoding="utf-8")
    out = tmp_path / "drc.tsv"
    _breakdown([str(lyrdb), "rv32i_core", str(out), "--reference"])
    rows = {r[1]: r for r in (l.split("\t") for l in out.read_text().splitlines())
            if r[0] == "rule"}
    assert set(rows) == {"LIG.LISD.S.7", "V2.M3.AUX.2"}
    assert rows["LIG.LISD.S.7"][3].startswith("LIG.LISD.S.7 : Min. corner-to-corner")
    assert rows["V2.M3.AUX.2"][3] == "V2.M3.AUX.2 : V2 must be as wide as M3"


def test_a_missing_baseline_is_not_an_error(tmp_path: Path) -> None:
    """The control is optional; an absent baseline reports no attribution."""
    lyrdb = _lyrdb(tmp_path, [("M1.S.2", "fir6_top")])
    out = tmp_path / "drc.tsv"
    stdout = _breakdown([str(lyrdb), "fir6_top", str(out),
                         "--baseline", str(tmp_path / "nope.tsv")])
    assert stdout.strip() == "1 1 0"
    assert "attribution" not in out.read_text()


# --------------------------- a blocked harness is not a disproof (#76)
#
# `disagrees` is the only verdict in signoff.sh that exits 1, and it asserts the
# thing on the mask computes something else. On 2026-09-02 a shell whose PATH
# lacked verilator made the fir leg say exactly that about a netlist #28 had
# already shown correct 115 times: "19 passed, 96 errors in 0.39s". pytest's own
# ERROR/FAILURE split is the discriminator -- an error is raised at fixture
# setup, so the experiment never ran.

def test_a_blocked_harness_is_partial_not_a_disproof(tmp_path: Path) -> None:
    legs = dict(FIR)
    legs["glsim"] = ("blocked", "the harness could not run — 96 pytest errors at setup, "
                                "0 failures: HarnessError: verilator is not on PATH")
    path = write_signoff_txt(tmp_path, legs)
    rc, out = run_gate(path)
    assert rc == 2, f"a harness that never ran must not exit 1 (a disproof): {out}"
    assert "disagrees with the model" not in out
    head, _ = REPORT.signoff_block(path)
    assert not head.startswith("SIGNED OFF")


@pytest.mark.parametrize(
    "summary, verdict",
    [
        ("19 passed, 96 errors in 0.39s", "blocked"),
        ("3 failed, 112 passed in 88.10s", "disagrees"),
        ("2 failed, 4 errors, 100 passed in 20s", "disagrees"),
        ("1 error in 0.10s", "blocked"),
    ],
)
def test_setup_errors_and_real_failures_are_told_apart(
        tmp_path: Path, summary: str, verdict: str) -> None:
    """The two sed expressions signoff.sh classifies a failing run with.

    Lifted out of the script rather than restated, so editing the script's
    version and not this file cannot leave the test passing against nothing.
    """
    # Join the script's line continuations first, so each assignment is one
    # line however the source happens to be wrapped.
    text = SIGNOFF_SH.read_text(encoding="utf-8").replace("\\\n", " ")
    picked = []
    for var in ("failed", "errors"):
        found = [l.strip() for l in text.splitlines() if l.strip().startswith(f"{var}=$(sed -nE")]
        if len(found) != 1:
            pytest.fail(f"signoff.sh no longer assigns `{var}` with exactly one sed "
                        f"expression ({len(found)} found) — this test is checking nothing")
        picked.append(found[0])
    snippet = "\n".join(picked).replace('"${OUT}/glsim/pytest.log"', '"$LOG"')
    assert "$LOG" in snippet and "${OUT}" not in snippet, snippet
    # The CONDITION comes out of the script too. Restating it here instead would
    # leave this test passing against its own copy while the script's version
    # said anything at all -- checked by mutation, which is how that was found.
    cond = [l.strip() for l in text.splitlines()
            if l.strip().startswith("if [") and '"${errors:-}"' in l]
    if len(cond) != 1:
        pytest.fail("signoff.sh no longer guards the blocked verdict with exactly one "
                    f"condition on ${{errors}} ({len(cond)} found) — nothing is tested")
    log = tmp_path / "pytest.log"
    log.write_text(summary + "\n", encoding="utf-8")
    script = "\n".join([
        "set -uo pipefail",
        f"LOG={shlex.quote(str(log))}",
        snippet,
        cond[0],
        '  echo blocked',
        'else',
        '  echo disagrees',
        'fi',
    ])
    proc = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == verdict, (summary, proc.stdout, proc.stderr)


# ------------------------------------------------------- the figure
#
# The stage row and the stage detail both say what the three legs found; the
# figure did not, and the figure is the half of the report a reader skims. It
# ended at `6_final.gds` and `6_final.v` — two solid boxes carrying a routed
# design's numbers — with nothing on the page saying whether anything had asked
# them the mask-shop question. These tests pin the box, its two inputs and the
# one line it carries.

def graph_with_signoff(tmp_path: Path, legs: dict, status: str,
                       extra: dict | None = None) -> tuple[str, dict]:
    """(svg, notes) for a run whose `signoff` recorded `legs`.

    `repo` is `tmp_path` and the record is written where the stage writes it, so
    the figure resolves the same path the stage detail does — the point being
    that neither has its own opinion about where the verdicts live.
    """
    build = tmp_path / "b" / "signoff"
    build.mkdir(parents=True, exist_ok=True)
    written = write_signoff_txt(build.parent, legs, extra)   # tmp/b/signoff.txt
    (build / "signoff.txt").write_text(written.read_text(encoding="utf-8"),
                                       encoding="utf-8")
    meta = {"repo": str(tmp_path), "design_build": "b", "design_top": "probe_top"}
    statuses = {s: "ok" for s in ("impl", "spec", "rtl", "backends", "synth",
                                  "lec", "pnr", "conform-rtl", "conform-synth",
                                  "conform-pnr")}
    statuses["signoff"] = status
    notes = REPORT.graph_notes(tmp_path, statuses, meta)
    return REPORT.artifact_graph(statuses, tmp_path, meta=meta, notes=notes), notes


def test_the_figure_draws_a_signoff_box(tmp_path: Path) -> None:
    svg, _ = graph_with_signoff(tmp_path, FIR, "PARTIAL")
    assert ">signoff/signoff.txt</text>" in svg


def test_the_signoff_box_carries_the_verdict_not_a_byte_count(tmp_path: Path) -> None:
    """The one box on the figure that can answer "is this GDS signed off"."""
    _, notes = graph_with_signoff(tmp_path, FIR, "PARTIAL",
                                  extra={"drc_violations_total": "51"})
    assert notes["signoff"].startswith("NOT SIGNED OFF")
    # The two legs that did not pass, and the DRC count that says which kind of
    # problem it is. `glsim` passed, so it is not in the line.
    assert "51 DRC" in notes["signoff"] and "no LVS" in notes["signoff"]
    assert "sim" not in notes["signoff"]
    # A note wider than the box is a note nobody reads — asked of the renderer
    # rather than of a remembered character count, which is what let this
    # assertion outlive the eleven deliberate characters of "(accepted)".
    lines = REPORT._wrap(notes["signoff"], REPORT.DETAIL_W,
                         REPORT.DETAIL_SIZE, REPORT.DETAIL_MAX)
    assert len(lines) <= REPORT.DETAIL_MAX, (notes["signoff"], lines)


def test_the_signoff_box_says_signed_off_only_when_it_is(tmp_path: Path) -> None:
    _, notes = graph_with_signoff(tmp_path, ALL_CLEAN, "ok")
    assert notes["signoff"].startswith("SIGNED OFF")


def test_the_signoff_box_leads_with_a_disproof(tmp_path: Path) -> None:
    """A wrong answer outranks two missing ones — nothing after it is readable."""
    legs = dict(ALL_CLEAN, glsim=("disagrees", "the routed netlist differs"))
    _, notes = graph_with_signoff(tmp_path, legs, "FAIL")
    assert notes["signoff"].startswith("DISPROVEN")


def test_the_signoff_box_is_amber_on_a_partial_run(tmp_path: Path) -> None:
    """Same property #71 pinned for the GDS box, one stage further on: a plain
    box over a two-of-three record reads as a signoff to anyone who skims."""
    def stroke(svg: str) -> str:
        lines = svg.splitlines()
        i = next(n for n, l in enumerate(lines)
                 if l.endswith(">signoff/signoff.txt</text>"))
        m = re.search(r'stroke="(#[0-9a-fA-F]{6})"', lines[i - 1])
        assert m, lines[i - 1]
        return m.group(1)

    assert stroke(graph_with_signoff(tmp_path, FIR, "PARTIAL")[0]) \
        == REPORT.COLOUR["PARTIAL"]
    assert stroke(graph_with_signoff(tmp_path, ALL_CLEAN, "ok")[0]) \
        not in (REPORT.COLOUR["PARTIAL"], REPORT.COLOUR["FAIL"])


def test_the_figure_shows_signoff_reading_both_of_its_inputs() -> None:
    """DRC reads the drawn shapes and glsim simulates the routed netlist.

    One arrow would describe a different stage: only the GDS says signoff is a
    geometry check, only the netlist says it is a simulation. It is both.
    """
    sources = {src for src, dst, stage in REPORT.GRAPH_EDGES
               if dst == "signoff" and stage == "signoff"}
    assert sources == {"gds", "finalv"}, sources


def test_the_signoff_box_follows_the_variant(tmp_path: Path) -> None:
    """`--clock-ns` routes into a sibling directory and signs off there too.

    Without this the box resolves the base run's record while the tables report
    the exploration's — a solid box over the wrong verdict.
    """
    nodes, _ = REPORT.graph_for({"design_build": "b", "design_top": "t",
                                 "pnr_variant": "clk900ps"},
                                {s: "ok" for s in ("impl", "spec", "rtl", "backends",
                                                   "synth", "lec", "pnr", "signoff",
                                                   "conform-rtl", "conform-synth",
                                                   "conform-pnr")})
    assert nodes["signoff"][3] == "b/signoff/clk900ps/signoff.txt", nodes["signoff"]
