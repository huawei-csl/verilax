"""What a stage cost: CPU seconds and peak RSS on every row of run.tsv that ran.

A result without its cost cannot be compared, and wall-clock seconds alone are
not the cost. `flow.sh` appends two columns to the row of every stage that ran
(`stage verdict wall_s why cpu_s peak_rss_kib`, the reason column empty), read
from getrusage(RUSAGE_CHILDREN) by an interpreter the stage's subshell execs as
its last act. The report carries them onto the board, the stage table, the
stage detail and the bottom line, and writes `—` where a row has none.

The capture is tested on the functions themselves, extracted from flow.sh and
run the way the stage loop runs them, because a full flow run is minutes.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FLOW_SH = REPO_ROOT / "scripts" / "flow.sh"
FLOW_REPORT = REPO_ROOT / "scripts" / "flow_report.py"

FUNCS = ("cost_rusage_exec", "cost_cols", "cost_say")


def _functions() -> str:
    src = FLOW_SH.read_text()
    out = []
    for f in FUNCS:
        m = re.search(rf"^{f}\(\) {{[^\n]*\n.*?^}}\n", src, re.M | re.S)
        assert m, f"flow.sh defines no {f}()"
        out.append(m.group(0))
    return "".join(out)


def _stage(tmp_path: Path, body: str, python: str = "python3") -> tuple[str, str, str]:
    """Run `body` as a stage the way flow.sh's loop does; return (rc, COST, said)."""
    script = f"""set -uo pipefail
PYTHON={python}
RUN_DIR={tmp_path}
{_functions()}
run_stage() {{ {body}; }}
s=demo
rm -f "${{RUN_DIR}}/.stage-rc" "${{RUN_DIR}}/.stage-rusage"
set -m
{{ ( set -e; run_stage "$s" ); printf '%s' "$?" > "${{RUN_DIR}}/.stage-rc"; cost_rusage_exec; }} \\
    </dev/null 2>&1 | tee "${{RUN_DIR}}/${{s}}.log" >/dev/null &
set +m
wait "$!"
COST="$(cost_cols)"
printf 'RC=%s\\n' "$(cat "${{RUN_DIR}}/.stage-rc")"
printf 'COST=%s\\n' "${{COST}}" | tr '\\t' '|'
cost_say "$s" 7 "${{COST}}"
"""
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, cwd=REPO_ROOT)
    assert r.returncode == 0, r.stderr
    rc = re.search(r"^RC=(.*)$", r.stdout, re.M).group(1)
    cost = re.search(r"^COST=(.*)$", r.stdout, re.M).group(1)
    return rc, cost, r.stdout


ALLOC = ("python3 -c 'b = bytearray(200 * 1024 * 1024); b[::4096] = b\"x\" * len(b[::4096]); "
         "sum(range(4000000))'")


def test_a_stage_that_ran_records_its_cpu_and_its_largest_process_peak(tmp_path):
    rc, cost, said = _stage(tmp_path, ALLOC)
    assert rc == "0"
    empty, why, cpu, rss = cost.split("|")
    # The leading "" is the separator before the reason column, which is empty.
    assert empty == "" and why == ""
    assert float(cpu) > 0
    # 200 MiB touched by a grandchild of the subshell: rusage propagates up.
    assert int(rss) >= 200 * 1024
    assert not (tmp_path / ".stage-rusage").exists(), "consumed, so no later stage inherits it"
    assert "demo cost: 7 s wall" in said and "peak RSS 0.2" in said


def test_a_failed_stage_still_records_what_it_cost(tmp_path):
    rc, cost, _ = _stage(tmp_path, ALLOC + "; false")
    assert rc == "1"
    assert int(cost.split("|")[3]) >= 200 * 1024


def test_no_interpreter_costs_the_row_its_figures_and_nothing_else(tmp_path):
    # The exit code is on disk before the exec, so a missing interpreter cannot
    # turn a green stage red; the row simply has no cost.
    rc, cost, said = _stage(tmp_path, "true", python="/nonexistent/python3")
    assert rc == "0"
    assert cost == ""
    assert "cost:" not in said


def test_the_stage_loop_writes_the_cost_on_both_rows_that_end_a_stage():
    src = FLOW_SH.read_text()
    row = """printf '%s\\t%s\\t%s%s\\n' "$s" "${STATUS[$s]}" "${SECS[$s]}" "${COST}" >> "${RUN_DIR}/run.tsv\""""
    # The normal end of a stage, and a hard FAIL that stops the sequence.
    assert src.count(row) == 2
    assert 'printf \'%s\' "$?" > "${RUN_DIR}/.stage-rc"; cost_rusage_exec; }' in src
    assert 'COST="$(cost_cols)"' in src


# ── the report ──────────────────────────────────────────────────────────────

def _run(tmp_path: Path, name: str, rows: list[str], date: str) -> Path:
    run_dir = tmp_path / "flow-logs" / name
    run_dir.mkdir(parents=True)
    stages = [r.split("\t")[0] for r in rows]
    (run_dir / "meta.tsv").write_text("".join(f"{k}\t{v}\n" for k, v in (
        ("name", name), ("design", "fir"), ("design_build", "build"),
        ("design_top", "fir6_top"), ("repo", str(tmp_path)), ("date", date),
        ("commit", "abc1234"), ("dirty", "no"), ("stages_selected", " ".join(stages)),
        ("invocation", f"scripts/flow.sh --design fir {' '.join(stages)}"))))
    (run_dir / "run.tsv").write_text("".join(r + "\n" for r in rows))
    for s in stages:
        (run_dir / f"{s}.log").write_text(f"[{s}] in {name}\n")
    return run_dir


def _render(tmp_path: Path, run_dir: Path) -> str:
    out = tmp_path / "status"
    r = subprocess.run(["python3", str(FLOW_REPORT), "--run-dir", str(run_dir),
                        "--out-dir", str(out), "--no-html"],
                       capture_output=True, text=True, cwd=REPO_ROOT)
    assert r.returncode == 0, r.stderr
    return (out / "status.md").read_text()


def _cells(md: str, stage: str) -> list[str]:
    m = re.search(rf"^\| `{stage}` \|(.*)\|$", md, re.M)
    assert m, f"no row for {stage}"
    return [c.strip() for c in m.group(1).split("|")]


def test_the_stage_table_shows_cpu_and_peak_rss_and_dashes_the_unknown(tmp_path):
    md = _render(tmp_path, _run(tmp_path, "run1", [
        "rtl\tok\t3\t\t2.4\t153600",                  # 150 MiB
        "synth\tok\t600\t\t5400.0\t3355443",           # 3.2 GiB
        "lint\tok\t5",                                 # an older flow.sh: no cost
    ], "2026-10-01 10:00 UTC"))
    head = re.search(r"^\| Stage \|.*$", md, re.M).group(0)
    assert "| Time | CPU | Peak RSS |" in head
    assert _cells(md, "rtl")[4:6] == ["2.4 s", "150 MiB"]
    assert _cells(md, "synth")[4:6] == ["5 400 s", "3.2 GiB"]
    assert _cells(md, "lint")[4:6] == ["—", "—"]
    # The bottom line totals what was measured and says it was not all of it.
    assert "1.50 core-h CPU, peak RSS 3.2 GiB (`synth`) over 2 of the 3 stages" in md
    # The stage detail heading carries it too.
    assert "## `synth` — ok (600 s, 5 400 s CPU, peak RSS 3.2 GiB" in md
    state = (tmp_path / "status" / "logs" / "stages.tsv").read_text()
    assert state.splitlines()[0].endswith("\tcpu_s\trss_kib")
    assert re.search(r"^synth\tok\t600\t.*\t5400\.0\t3355443$", state, re.M)


def test_a_row_carried_from_an_earlier_run_keeps_that_runs_cost(tmp_path):
    _render(tmp_path, _run(tmp_path, "run1", ["synth\tok\t600\t\t5400.0\t3355443"],
                           "2026-10-01 10:00 UTC"))
    md = _render(tmp_path, _run(tmp_path, "run2", ["rtl\tok\t3\t\t2.4\t153600"],
                                "2026-10-02 10:00 UTC"))
    assert _cells(md, "synth")[4:6] == ["5 400 s", "3.2 GiB"]
    # The bottom line is the latest run's alone, and all of it was measured.
    assert "0.001 core-h CPU, peak RSS 150 MiB (`rtl`)." in md


def test_a_reason_row_is_not_read_as_a_cost(tmp_path):
    # n/a, reused, not-run and KILLED rows carry a reason in column four and no
    # cost; a number in the reason must not be taken for one.
    md = _render(tmp_path, _run(tmp_path, "run1", [
        "rtl\tok\t3\t\t2.4\t153600",
        "synth\tKILLED\t60\thost memory fell to 4.1 GiB, below the 8 GiB --mem-floor",
    ], "2026-10-01 10:00 UTC"))
    assert _cells(md, "synth")[4:6] == ["—", "—"]
    assert "over 1 of the 2 stages" in md
