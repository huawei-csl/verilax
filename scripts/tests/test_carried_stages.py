"""A run that starts mid-flow shows the stages it skipped, and who wrote them.

`flow.sh --from pnr` routes a netlist `synth` left on disk days earlier. Its
report used to list `pnr` alone, so a reader had no way to tell from it that the
netlist came out of a run whose `synth` was recorded FAIL (cva6-ara,
2026-09-28). The report now carries a row for every stage before this run's
last one that the run did not run, marked ↩, naming the earlier run whose
MANIFEST.tsv holds the sha256 of the bytes still on disk.

What is pinned here:

* a carried row names the run that WROTE the file, by hash — not merely the
  newest run that ran the stage;
* bytes no record matches are `unrecorded`, never credited to a run;
* a carried FAIL reaches the bottom line;
* carried rows are not counted as this run's verdicts;
* a run that skipped nothing carries nothing.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FLOW_REPORT = REPO_ROOT / "scripts" / "flow_report.py"

NETLIST = "build/pnr/results/asap7/top/base/1_2_yosys.v"
LINT = "build/ndf-lint.txt"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _record(root: Path, name: str, date: str, rows: list[tuple[str, str]],
            hashed: list[tuple[str, str, str]]) -> None:
    d = root / name
    (d / "logs").mkdir(parents=True)
    (d / "meta.tsv").write_text(f"name\t{name}\ndate\t{date}\ninvocation\tscripts/flow.sh --design fir\n")
    (d / "run.tsv").write_text("".join(f"{s}\t{st}\t1\n" for s, st in rows))
    (d / "MANIFEST.tsv").write_text(
        "# artifact\tstage\tbytes\tsha256\tkept\n"
        + "".join(f"{p}\t{s}\t1\t{h}\tno\n" for p, s, h in hashed))


def _setup(tmp_path: Path, run_rows: list[tuple[str, str]], selected: str) -> tuple[Path, Path]:
    for rel, body in ((NETLIST, "module top; endmodule\n"), (LINT, "lint v2\n")):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(body)
    out = tmp_path / "out"
    arch = out / "archive"
    # The run that wrote today's netlist, and recorded synth FAIL over it.
    _record(arch, "status_old_fail", "2026-09-23 08:43 UTC",
            [("spec", "ok"), ("synth", "FAIL")],
            [(NETLIST, "synth", _sha("module top; endmodule\n")),
             (LINT, "spec", _sha("lint v1\n"))])
    # A NEWER run whose synth was ok — over a different netlist. Picking the
    # newest ok would credit it with bytes it never wrote.
    _record(arch, "status_newer_ok", "2026-09-25 08:00 UTC",
            [("synth", "ok")],
            [(NETLIST, "synth", _sha("module top; wire w; endmodule\n"))])
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "meta.tsv").write_text(
        "".join(f"{k}\t{v}\n" for k, v in (
            ("name", "status_x"), ("design", "fir"), ("design_build", "build"),
            ("repo", str(tmp_path)), ("stages_selected", selected))))
    (run_dir / "run.tsv").write_text("".join(f"{s}\t{st}\t1\n" for s, st in run_rows))
    return run_dir, out


def _render(run_dir: Path, out: Path) -> str:
    r = subprocess.run(["python3", str(FLOW_REPORT), "--run-dir", str(run_dir),
                        "--out-dir", str(out), "--no-html"],
                       capture_output=True, text=True, cwd=REPO_ROOT)
    assert r.returncode == 0, r.stderr
    return (out / "status_x.md").read_text()


def _row(md: str, stage: str) -> str:
    m = re.search(rf"^\| `{stage}` \|.*$", md, re.M)
    assert m, f"no row for {stage}"
    return m.group(0)


def test_a_carried_row_names_the_run_that_wrote_the_bytes(tmp_path):
    md = _render(*_setup(tmp_path, [("pnr", "PARTIAL")], "pnr"))
    synth = _row(md, "synth")
    assert "↩ FAIL" in synth
    assert "(archive/status_old_fail.html)" in synth
    assert "status_newer_ok" not in synth


def test_bytes_no_record_wrote_are_unrecorded(tmp_path):
    md = _render(*_setup(tmp_path, [("pnr", "PARTIAL")], "pnr"))
    spec = _row(md, "spec")
    assert "↩ unrecorded" in spec and "status_old_fail" not in spec


def test_a_carried_fail_reaches_the_bottom_line_and_not_the_counts(tmp_path):
    md = _render(*_setup(tmp_path, [("pnr", "PARTIAL")], "pnr"))
    bluf = md.split("::: bluf")[1].split(":::")[0]
    assert "were not run by this run" in bluf
    assert "`synth` was recorded **FAIL** by `status_old_fail`" in bluf
    # This run's own tally is unchanged by what it carried.
    assert "0 stage(s) ran green" in bluf and "none failed" in bluf
    # And the runs it drew on are listed with where their records live.
    assert "archive/status_old_fail/" in md


def test_carried_rows_sit_in_flow_order_before_the_stage_that_read_them(tmp_path):
    md = _render(*_setup(tmp_path, [("pnr", "PARTIAL")], "pnr"))
    assert md.index("| `synth` |") < md.index("| `pnr` |")


def test_a_run_that_skipped_nothing_carries_nothing(tmp_path):
    md = _render(*_setup(tmp_path, [("deps", "ok")], "deps"))
    assert "↩" not in md
