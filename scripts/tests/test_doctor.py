"""`scripts/doctor.sh` and the table it reads, `scripts/doctor.tsv`.

The table declares every external tool the hooks, `wt.sh verify`, the tests and
the flow need, so a host can be checked before anything runs and "green" on two
hosts can be compared. Two things keep it honest, and both fail here rather than
on a new host:

* **every binary a test looks up is declared.** A `shutil.which("x")` in a test
  file whose `x` is no row of the table is a skip doctor.sh cannot explain.
* **a skip names the tool.** A skip guarded by `shutil.which("x")` says `x`, or
  the row's own name, in its reason, so the line pytest prints and the line
  doctor.sh prints can be matched by eye.

Then doctor.sh itself, on a table and a host made up here: each verdict, and
the exit code that says whether this host can commit and verify.
"""
from __future__ import annotations

import ast
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
DOCTOR = REPO / "scripts" / "doctor.sh"
TABLE = REPO / "scripts" / "doctor.tsv"

NEEDS = {"hooks", "verify", "tests", "flow"}
KINDS = {"bin", "py", "path", "run"}


def rows() -> list[dict[str, str]]:
    out, header = [], None
    for line in TABLE.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        cells = line.split("\t")
        if header is None:
            header = cells
            continue
        assert len(cells) == len(header), f"doctor.tsv: {len(cells)} cells, not {len(header)}: {line!r}"
        out.append(dict(zip(header, cells)))
    return out


def test_the_table_is_well_formed() -> None:
    rs = rows()
    assert rs, "doctor.tsv declares nothing"
    names = [r["tool"] for r in rs]
    assert len(names) == len(set(names)), "a tool is declared twice"
    for r in rs:
        assert r["need"] in NEEDS, r
        assert r["find"].split(":", 1)[0] in KINDS, r
        assert re.fullmatch(r"-|=\S+|>=[0-9][0-9.]*", r["expect"]), r
        assert r["without"].strip() and r["without"] != "-", f"{r['tool']}: say what is lost without it"
    assert {r["need"] for r in rs} == NEEDS


def default_expansion(text: str) -> str:
    """`${VAR:-default}` → default, `${VAR:+x}` and `${VAR}` → nothing: the name a
    host with none of the variables set looks for."""
    text = re.sub(r"\$\{\w+:-([^}]*)\}", r"\1", text)
    text = re.sub(r"\$\{\w+:\+(?:[^{}]|\{[^}]*\})*\}", "", text)
    return re.sub(r"\$\{\w+\}", "", text)


def declared_binaries() -> dict[str, str]:
    """binary name → the row's tool name, for every bin: alternative and every
    command word a run: probe starts."""
    out: dict[str, str] = {}
    for r in rows():
        kind, arg = r["find"].split(":", 1)
        if kind == "bin":
            for alt in arg.split("|"):
                out[Path(default_expansion(alt)).name] = r["tool"]
        elif kind == "run":
            for word in re.findall(r"[A-Za-z][\w.+-]*", default_expansion(arg)):
                out.setdefault(word, r["tool"])
    return out


def suite_files() -> list[Path]:
    files = sorted((REPO / "scripts" / "tests").glob("*.py"))
    files += sorted(REPO.glob("designs/*/tests/**/*.py"))
    return [f for f in files if "/build/" not in str(f) and f.name != Path(__file__).name]


def which_names(tree: ast.AST, cross: str | None) -> list[str]:
    """The binaries `shutil.which(...)` is asked for under a node: literals, and an
    f-string over a design's cross prefix."""
    names = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "which" and node.args):
            continue
        a = node.args[0]
        if isinstance(a, ast.Constant) and isinstance(a.value, str):
            names.append(a.value)
        elif isinstance(a, ast.JoinedStr):
            parts = []
            for v in a.values:
                if isinstance(v, ast.Constant):
                    parts.append(v.value)
                elif "CROSS" in ast.unparse(v):
                    assert cross is not None, "a CROSS prefix with no default in the design's tests"
                    parts.append(cross)
                else:
                    parts.append("?")
            names.append("".join(parts))
    return names


def cross_default(path: Path) -> str | None:
    """The cross prefix a design's tests default to (`CROSS = os.environ.get(..., "x")`)."""
    for f in path.parent.glob("*.py"):
        m = re.search(r'^CROSS = os\.environ\.get\("\w+", "([^"]+)"\)', f.read_text(encoding="utf-8"), re.M)
        if m:
            return m.group(1)
    return None


def test_every_binary_a_test_looks_up_is_declared() -> None:
    declared = declared_binaries()
    missing = []
    for f in suite_files():
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for name in which_names(tree, cross_default(f)):
            if name not in declared:
                missing.append(f"{f.relative_to(REPO)}: shutil.which({name!r})")
    assert not missing, ("tests look up binaries scripts/doctor.tsv does not declare, so doctor.sh "
                         "cannot say why they skip:\n  " + "\n  ".join(missing))


def reason_text(node: ast.AST) -> str:
    """The literal text of a skip reason, f-string holes left out."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value for v in node.values if isinstance(v, ast.Constant))
    return ""


def skips_guarded_by_which(tree: ast.AST, cross: str | None):
    """(binaries looked up, reason) for each `skipif(<cond with which>, reason=…)`, and
    for each `pytest.skip(…)` inside a function that looks a binary up."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and ast.unparse(node.func).endswith("mark.skipif") and node.args:
            names = which_names(node.args[0], cross)
            reason = next((k.value for k in node.keywords if k.arg == "reason"), None)
            if names and reason is not None:
                yield names, reason_text(reason), node.lineno
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names = which_names(node, cross)
            if not names:
                continue
            for call in ast.walk(node):
                if (isinstance(call, ast.Call) and ast.unparse(call.func) == "pytest.skip"
                        and call.args):
                    yield names, reason_text(call.args[0]), call.lineno


def test_a_skip_for_a_missing_binary_names_it() -> None:
    declared = declared_binaries()
    unnamed = []
    for f in suite_files():
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for names, reason, line in skips_guarded_by_which(tree, cross_default(f)):
            said = reason.lower()
            ok = all(n.lower() in said or declared.get(n, "\0").lower() in said for n in names)
            if not ok:
                unnamed.append(f"{f.relative_to(REPO)}:{line}: {reason!r} names none of {names}")
    assert not unnamed, ("a skip that does not name the tool it lacks:\n  " + "\n  ".join(unnamed))


# ---- doctor.sh on a made-up host --------------------------------------------------

def fake_tool(bin_dir: Path, name: str, says: str) -> None:
    p = bin_dir / name
    p.write_text(f"#!/bin/sh\necho '{says}'\n")
    p.chmod(0o755)


def run_doctor(tmp_path: Path, table: list[tuple[str, ...]], local_env: str = "", *args: str):
    t = tmp_path / "doctor.tsv"
    t.write_text("# made up\ntool\tneed\tfind\tversion\texpect\twithout\n"
                 + "".join("\t".join(r) + "\n" for r in table))
    env_file = tmp_path / "local.env"
    env_file.write_text(local_env)
    env = {k: v for k, v in os.environ.items() if k not in ("YOSYS_EXE", "PYTHON")}
    env.update(PATH=f"{tmp_path / 'bin'}:/usr/bin:/bin", DOCTOR_TABLE=str(t),
               DOCTOR_LOCAL_ENV=str(env_file))
    r = subprocess.run(["bash", str(DOCTOR), *args], capture_output=True, text=True, env=env,
                       timeout=120)
    return r


def verdicts(stdout: str) -> dict[str, str]:
    lines = stdout.splitlines()
    assert lines[0].split("\t")[:3] == ["tool", "need", "verdict"]
    return {c[0]: c[2] for c in (l.split("\t") for l in lines[1:])}


def test_each_verdict_and_the_exit_code(tmp_path: Path) -> None:
    b = tmp_path / "bin"
    b.mkdir()
    (tmp_path / "later").mkdir()
    fake_tool(b, "leaky", "leaky 8.0.0")
    fake_tool(b, "sim", "Sim 5.044 2026-01-01")
    fake_tool(b, "synth", "Synth 0.51")
    fake_tool(tmp_path / "later", "eqv", "EQV v0.63")
    table = [
        ("leaky", "hooks", "bin:leaky", "--version", ">=8.30.1", "commits are refused"),
        ("sim", "tests", "bin:sim", "--version", "=5.044", "sims skip"),
        ("synth", "tests", "bin:synth", "-V", "=0.63", "lint skips"),
        ("absent", "tests", "bin:no-such-tool-here", "--version", "-", "x skips"),
        ("eqv", "tests", "bin:${EQV:-eqv}", "--version", "-", "equivalence skips"),
        ("checker", "flow", "run:echo checking; echo 'pin is off' >&2; exit 1", "out", "-", "a stage stops"),
        ("dir", "flow", "path:${LATER}", "-", "-", "a stage stops"),
    ]
    local_env = f"EQV={tmp_path / 'later' / 'eqv'}\nLATER={tmp_path / 'later'}\n"
    r = run_doctor(tmp_path, table, local_env, "--tsv")
    assert verdicts(r.stdout) == {"leaky": "old", "sim": "ok", "synth": "differs",
                                  "absent": "missing", "eqv": "env-only",
                                  "checker": "fails", "dir": "ok"}, r.stdout + r.stderr
    assert r.returncode == 1, "a hooks tool below its floor means this host cannot commit"

    fake_tool(b, "leaky", "leaky 8.30.1")
    r = run_doctor(tmp_path, table, local_env)
    assert r.returncode == 0, r.stdout + r.stderr
    last = r.stdout.strip().splitlines()[-1]
    assert last.startswith("verdict: hooks: ok (1) · verify: ok (0) · tests: "), last
    assert "absent missing" in last and "eqv env-only" in last and "checker fails" in last
    assert "pin is off" in r.stdout, "a failing run: probe says why"


@pytest.mark.parametrize("arg", ["--bogus"])
def test_a_usage_error_exits_2(arg: str) -> None:
    r = subprocess.run(["bash", str(DOCTOR), arg], capture_output=True, text=True)
    assert r.returncode == 2 and "unknown argument" in r.stderr
