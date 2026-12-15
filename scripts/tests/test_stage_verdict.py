"""The stage-verdict library: one table of cases, run through both halves.

`hdl/scripts/verdict.sh` (sourced by flow.sh and the shell stages) and
`scripts/verdict.py` (imported by the Python stages) are one convention: 0 ok,
2 PARTIAL, 42 MISSING, anything else FAIL, and a result nothing can vouch for is
never ok. The five silent-green fixes of 2026-12-02 are rows here, so none can
come back in either language.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
VERDICT_SH = REPO_ROOT / "hdl" / "scripts" / "verdict.sh"
_SPEC = importlib.util.spec_from_file_location("verdict", REPO_ROOT / "scripts" / "verdict.py")
V = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(V)

# (case, function, arguments, expected). A record argument is "fresh" (written
# after the child started), "old" (before it) or "absent".
CASES = [
    # ---- verdict_of_rc: an exit code, read for a stage that does or does not speak each protocol
    ("0 is ok", "of_rc", (0, 0, 0), "ok"),
    ("1 is a failure", "of_rc", (1, 1, 1), "FAIL"),
    ("2 is PARTIAL from a stage that declares it", "of_rc", (2, 1, 0), "PARTIAL"),
    ("2 is a failure from a stage that does not", "of_rc", (2, 0, 1), "FAIL"),
    ("42 is MISSING from a stage that speaks the protocol", "of_rc", (42, 0, 1), "MISSING"),
    # 12-02 (1 of 5): a tool's own exit 42 under a stage that does not use it for MISSING
    ("12-02: 42 from a stage that does not speak MISSING is a failure", "of_rc", (42, 1, 0), "FAIL"),
    ("a signal (128+9) is a failure", "of_rc", (137, 1, 1), "FAIL"),
    ("pytest's usage error (4) is a failure", "of_rc", (4, 1, 1), "FAIL"),
    # ---- verdict_of_counts: a check that counts its answers
    ("every case passed", "of_counts", (12, 0, 0), "ok"),
    ("a failure outranks every pass", "of_counts", (12, 1, 0), "FAIL"),
    ("a failure outranks an open question", "of_counts", (0, 1, 3), "FAIL"),
    # 12-02 (2 of 5): pytest exits 0 when everything it collected skipped
    ("12-02: every test skipped checked nothing", "of_counts", (0, 0, 0), "PARTIAL"),
    ("nothing collected checked nothing", "of_counts", (0, 0, 0), "PARTIAL"),
    # 12-02 (3 of 5): every module PROVEN, the top never reached
    ("12-02: rows all proven, the top not proven transitively", "of_counts", (5, 0, 1), "PARTIAL"),
    ("a timeout is an open question", "of_counts", (3, 0, 2), "PARTIAL"),
    # ---- verdict_of_record: is a child's record its answer?
    ("a child that exited 0 and wrote its record", "of_record", (0, "fresh"), "fresh"),
    ("a child that exited 2 and wrote its record", "of_record", (2, "fresh"), "fresh"),
    ("an exit-0 reuse path keeps the older record", "of_record", (0, "old"), "reused"),
    # 12-02 (4 of 5): a split-deck DRC child killed mid-run, the previous run's record on disk
    ("12-02: a child that died does not hand over the old record", "of_record", (137, "old"), "died"),
    ("a child that died after writing is still not an answer", "of_record", (1, "fresh"), "died"),
    ("a PARTIAL child that left only an older record", "of_record", (2, "old"), "stale"),
    ("no report: a child that exited 0 and wrote nothing", "of_record", (0, "absent"), "none"),
    # ---- verdict_worst: one verdict for several legs
    ("every leg ok", "worst", ("ok", "ok"), "ok"),
    ("one failing leg fails the stage", "worst", ("ok", "PARTIAL", "FAIL"), "FAIL"),
    ("one partial leg", "worst", ("ok", "PARTIAL"), "PARTIAL"),
    ("a missing leg beside answered ones is partial", "worst", ("ok", "MISSING"), "PARTIAL"),
    ("every leg missing", "worst", ("MISSING", "MISSING"), "MISSING"),
    ("no legs at all checked nothing", "worst", (), "PARTIAL"),
    ("an unknown word is a failure", "worst", ("ok", "maybe"), "FAIL"),
    # ---- verdict_run_rc: a flow run's own exit code from its counts
    ("a clean run", "run_rc", (0, 0, 0, 0, 0), 0),
    ("a failure outranks every gap", "run_rc", (1, 2, 1, 3, 0), 1),
    ("a MISSING stage costs the run its 0", "run_rc", (0, 1, 0, 0, 0), 2),
    # 12-02 (5 of 5): unserved is owed and not served, like MISSING
    ("12-02: an unserved stage costs the run its exit 0", "run_rc", (0, 0, 1, 0, 0), 2),
    ("--allow-missing waives MISSING and unserved", "run_rc", (0, 1, 1, 0, 1), 0),
    ("--allow-missing does not waive PARTIAL", "run_rc", (0, 1, 0, 1, 1), 3),
    ("a PARTIAL stage", "run_rc", (0, 0, 0, 2, 0), 3),
]
NEVER_OK = [c for c in CASES if c[0].startswith("12-02") or "nothing" in c[0] or "died" in c[0]]


def _record(tmp_path: Path, kind: str, started: int) -> Path:
    p = tmp_path / f"rec-{kind}.txt"
    if kind != "absent":
        p.write_text("drc\tok\n")
        t = started + 5 if kind == "fresh" else started - 3600
        os.utime(p, (t, t))
    return p


def _args(tmp_path, fn, args):
    if fn != "of_record":
        return args
    started = int(time.time()) - 60
    return (args[0], _record(tmp_path, args[1], started), started)


def _shell(fn: str, args) -> str:
    script = f'. "{VERDICT_SH}"; verdict_{fn} "$@"'
    r = subprocess.run(["bash", "-c", script, "_", *map(str, args)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


@pytest.mark.parametrize("case, fn, args, want", CASES, ids=[c[0] for c in CASES])
def test_python_half(tmp_path, case, fn, args, want):
    assert getattr(V, fn)(*_args(tmp_path, fn, args)) == want


@pytest.mark.parametrize("case, fn, args, want", CASES, ids=[c[0] for c in CASES])
def test_shell_half(tmp_path, case, fn, args, want):
    assert _shell(fn, _args(tmp_path, fn, args)) == str(want)


@pytest.mark.parametrize("case, fn, args, want", NEVER_OK, ids=[c[0] for c in NEVER_OK])
def test_what_nothing_vouches_for_is_never_ok(tmp_path, case, fn, args, want):
    assert want not in ("ok", "fresh", "reused", 0)


def test_the_five_fixes_of_12_02_are_all_cases():
    assert len([c for c in CASES if c[0].startswith("12-02")]) == 5


@pytest.mark.parametrize("verdict, rc", [("ok", 0), ("PARTIAL", 2), ("partial", 2),
                                         ("MISSING", 42), ("FAIL", 1), ("anything", 1)])
def test_a_verdict_exits_with_its_code(verdict, rc):
    r = subprocess.run(["bash", "-c", f'. "{VERDICT_SH}"; verdict_exit "$1"; echo unreachable',
                        "_", verdict], capture_output=True, text=True)
    assert (r.returncode, r.stdout) == (rc, "")
    assert V.code(verdict) == rc
    with pytest.raises(SystemExit) as e:
        V.exit(verdict)
    assert e.value.code == rc


# ------------------------------------------------- every stage goes through it

def _stages() -> dict:
    import sys
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import harness as HM
    return HM.stages(HM.load())


def _tracked_designs() -> list[str]:
    out = subprocess.run(["git", "ls-files", "designs/*/design.yaml"], cwd=REPO_ROOT,
                         capture_output=True, text=True, check=True).stdout.split()
    return sorted({p.split("/")[1] for p in out})


def _stage_scripts() -> list[tuple[str, Path, dict]]:
    """(stage, script, its manifest entry) for every script a stage's command runs."""
    out, seen = [], set()
    for name, st in _stages().items():
        words = " ".join(str(st.get(k, "")) for k in ("owner", "map")).split()
        if name == "pnr":           # a body in flow.sh, and its by-block reporter
            words.append("designs/<name>/hw/pnr/blocks-status.sh")
        for w in words:
            if not w.endswith((".sh", ".py")) or w.startswith("<"):
                continue
            for d in (_tracked_designs() if "<name>" in w else [""]):
                p = REPO_ROOT / w.replace("<name>", d)
                if p.is_file() and (name, p) not in seen:
                    seen.add((name, p))
                    out.append((name, p, st))
    return out


SCRIPTS = _stage_scripts()


def test_the_scan_finds_the_stage_scripts():
    found = {p.relative_to(REPO_ROOT).as_posix() for _, p, _ in SCRIPTS}
    for want in ("hdl/scripts/pnr.sh", "hdl/scripts/lec.sh", "hdl/scripts/conform.sh",
                 "scripts/pytest_or_gap.py", "scripts/ndf-check.sh", "scripts/drift.py",
                 "hdl/scripts/orfs_checks.py", "designs/rv32i/sim/verif/verify_isa.sh"):
        assert want in found, want


@pytest.mark.parametrize("stage, script, st", SCRIPTS,
                         ids=[f"{s}:{p.relative_to(REPO_ROOT)}" for s, p, _ in SCRIPTS])
def test_a_stage_script_answers_2_and_42_through_the_library(stage, script, st):
    """No bare 42 anywhere, and no bare 2 from a stage that reads 2 as PARTIAL --
    a usage error or a dying helper exiting 2 there would read as an amber row."""
    import re
    text = script.read_text()
    code = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))
    code = re.sub(r"'[^'\n]*'|\"(?:[^\"\\\n]|\\.)*\"", "''", code)    # quoted text says, it does not exit
    if script.suffix == ".sh":
        assert not re.search(r"\b(exit|return) 42\b", code), "a bare 42: use verdict_exit MISSING"
        if st.get("on-exit-2") == "partial":
            assert not re.search(r"\bexit 2\b", code), "a bare exit 2: use verdict_exit"
        if re.search(r"\bverdict_", code):
            assert re.search(r"^\s*\. .*verdict\.sh", text, re.M), "uses verdict_* without sourcing it"
    else:
        assert not re.search(r"(=|return|exit\()\s*42\b", code), "a bare 42: use verdict.MISSING"
        if st.get("on-exit-2") == "partial":
            assert not re.search(r"(return|exit\()\s*2\b", code), "a bare 2: use verdict.PARTIAL"
        if re.search(r"\bV\.", code):
            assert "import verdict as V" in text


def test_flow_reads_every_stage_exit_through_the_library():
    flow = (REPO_ROOT / "scripts" / "flow.sh").read_text()
    code = "\n".join(l for l in flow.splitlines() if not l.lstrip().startswith("#"))
    assert ". hdl/scripts/verdict.sh" in flow
    assert 'verdict="$(verdict_of_rc "${rc}" "${speaks_2}" 1)"' in code
    assert "verdict_run_rc" in code
    import re
    assert not re.search(r'"\$\{rc\}" = (2|42)\b|return 42\b|&& exit [123]\b', code)
