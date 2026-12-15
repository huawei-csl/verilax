"""`unserved` is its own verdict on the status board, never an `n/a` (TODO #144d).

The two skips are different claims (the flow skill's verdict table): `n/a` says
the design has no need of what the stage does, `unserved` says it does and this
repository cannot provide it. The flow skips both, and before #144d it recorded
both as `n/a`, so rv32i's board listed six owed stages under "do not apply to
this design at all ... Those are not gaps".
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FLOW_REPORT = REPO_ROOT / "scripts" / "flow_report.py"
sys.path.insert(0, str(REPO_ROOT / "scripts"))
import design as DM  # noqa: E402

DESIGN = "rv32i"


def _reason(stage: str) -> str:
    d = DM.load(DESIGN)
    return " ".join((d.unserved.get(stage) or d.not_applicable[stage]).split())


def _render(tmp_path: Path, rows: list[tuple[str, str, str]]) -> tuple[str, str]:
    run_dir = tmp_path / "flow-logs" / "run1"
    run_dir.mkdir(parents=True)
    selected = " ".join(s for s, _, _ in rows)
    (run_dir / "meta.tsv").write_text("".join(f"{k}\t{v}\n" for k, v in (
        ("name", "run1"), ("design", DESIGN), ("design_build", "build"),
        ("design_top", "rv32i_core"), ("repo", str(tmp_path)),
        ("date", "2026-10-26 10:00 UTC"), ("commit", "abc1234"), ("dirty", "no"),
        ("stages_selected", selected),
        ("invocation", f"scripts/flow.sh --design {DESIGN} {selected}"))))
    (run_dir / "run.tsv").write_text("".join(f"{s}\t{st}\t0\t{why}\n" for s, st, why in rows))
    for s, st, why in rows:
        (run_dir / f"{s}.log").write_text(f"  ↳ {why}\n")
    out = tmp_path / "status"
    r = subprocess.run([sys.executable, str(FLOW_REPORT), "--run-dir", str(run_dir),
                        "--out-dir", str(out), "--no-html"],
                       capture_output=True, text=True, cwd=REPO_ROOT)
    assert r.returncode == 0, r.stderr
    return (out / "status.md").read_text(), (out / "logs" / "stages.tsv").read_text()


def _row(md: str, stage: str) -> str:
    m = re.search(rf"^\| `{stage}` \|.*$", md, re.M)
    assert m, f"no row for {stage}"
    return m.group(0)


def _bottom_line(md: str) -> str:
    return md.split("::: bluf", 1)[1].split("\n:::", 1)[0]


def _not_applicable(md: str) -> str:
    """The one line under the stage table that names every n/a stage."""
    return next(line for line in md.splitlines() if line.startswith("**Not applicable to"))


def _check_apart(md: str, state: str) -> None:
    assert "⊘ unserved" in _row(md, "power")
    assert "n/a" not in _row(md, "power")
    # An n/a stage is not a row of the stage table and has no stage detail; it
    # is named, with its reason, in the line and the fold under the table.
    assert not re.search(r"^\| `esl` \|", md, re.M)
    assert "## `esl`" not in md
    assert re.search(r"^power\tunserved\t", state, re.M)
    assert re.search(r"^esl\tn/a\t", state, re.M)
    # `esl` is excused and `power` is not, and the line that lists what does not
    # apply must name only the first.
    na_line = _not_applicable(md)
    assert "`esl`" in na_line and "`power`" not in na_line
    assert f"- `esl` — {_reason('esl')}" in md
    bottom = _bottom_line(md)
    # ...and the bottom line names `power` as unserved, a gap, and counts it.
    # (with every other stage rv32i's manifest leaves unserved, since the board
    # counts the manifest's stages and not only the rows a run wrote)
    assert re.search(r"\*\*\d+ unserved\*\* — owed and not served, a gap: [^;]*`power`", bottom)
    n_na = sum(1 for st in DM.STAGES if DM.load(DESIGN).stage_verdict(st)[0] == DM.NA
               and st not in DM.load(DESIGN).unserved)
    assert f"; {n_na} n/a" in bottom
    assert "## `power` — unserved" in md
    assert "Owed by `rv32i` and not served by this repository" in md


def test_an_unserved_row_renders_as_unserved(tmp_path):
    md, state = _render(tmp_path, [("power", "unserved", _reason("power")),
                                   ("esl", "n/a", _reason("esl"))])
    _check_apart(md, state)


def test_an_older_n_a_row_for_an_unserved_stage_is_relabelled(tmp_path):
    """A record flow.sh wrote before #144d: `n/a` with the unserved row's own reason."""
    md, state = _render(tmp_path, [("power", "n/a", _reason("power")),
                                   ("esl", "n/a", _reason("esl"))])
    _check_apart(md, state)


def test_an_n_a_row_with_another_reason_stays_n_a(tmp_path):
    """A real `n/a` under an earlier manifest is not rewritten into a claim it never made."""
    md, state = _render(tmp_path, [("power", "n/a", "no power stage for this design")])
    assert "`power`" in _not_applicable(md)
    assert "- `power` — no power stage for this design" in md
    assert re.search(r"^power\tn/a\t", state, re.M)


def test_flow_sh_records_unserved_apart_from_n_a():
    """flow.sh's skip branch takes its word from DESIGN_UNSERVED, not DESIGN_NA alone."""
    src = (REPO_ROOT / "scripts" / "flow.sh").read_text()
    assert 'unserved_stage() { case " ${DESIGN_UNSERVED:-} "' in src
    assert 'skip="unserved"' in src
    assert '"$s" "${skip}" "0" "$(na_reason "$s")" >> "${RUN_DIR}/run.tsv"' in src


# --- the run's exit code keeps the two apart too ------------------------------
#
# The board did, the exit code did not: a run whose only skips were `unserved`
# exited 0, exactly like one whose skips were all `n/a`. `unserved` is owed and
# not served -- a gap -- so it costs the run its 0 the way MISSING does, and
# `--allow-missing` waives both. The tail of flow.sh is lifted and run.

FLOW_SH = (REPO_ROOT / "scripts" / "flow.sh").read_text()


def _exit_of(**counts: int) -> int:
    i = FLOW_SH.index('if [ -n "${STOPPED}" ]; then\n    case "${STOPPED}"')
    j = FLOW_SH.index("\nexit \"$(verdict_run_rc ", i)
    j = FLOW_SH.index("\n", j + 1)
    env = {"STOPPED": "", "FAILED": 0, "MISSING_N": 0, "UNSERVED_N": 0,
           "NA_N": 0, "PARTIAL_N": 0, "ALLOW_MISSING": 0, **counts}
    script = (f". '{REPO_ROOT / 'hdl' / 'scripts' / 'verdict.sh'}'\n"
              + "".join(f"{k}={v!r}\n" for k, v in env.items()) + FLOW_SH[i:j + 1])
    return subprocess.run(["bash", "-c", script]).returncode


def test_unserved_exits_like_missing_and_n_a_does_not() -> None:
    assert _exit_of(NA_N=3) == 0
    assert _exit_of(UNSERVED_N=1) == 2
    assert _exit_of(UNSERVED_N=1, ALLOW_MISSING=1) == 0
    assert _exit_of(UNSERVED_N=1, PARTIAL_N=1) == 2
    assert _exit_of(UNSERVED_N=1, FAILED=1) == 1
