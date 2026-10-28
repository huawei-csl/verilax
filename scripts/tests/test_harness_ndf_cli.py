"""The command-line tables in `docs/ndf-harness/30-interfaces/cli.md` against the live scripts.

These clauses are what lets a harness script be rebuilt from the tree: what it
answers to, what it prints for the shell, and how `flow.sh` exits (TODO #132g2).
A table that has drifted from the script tells a rebuilder to write the wrong
interface, so each one is held to the real thing here. This is VER-CLI-001:

* `harness.py` and `design.py` offer exactly the subcommands their clauses list;
* every variable `design.py env` prints is a row or a family of CLI-ENV-001, and
  every fixed row is printed, for every design, in the clause's order;
* every variable `harness.py stage-env` prints is a family of CLI-STG-001, and
  every family that is not per-stage is printed;
* `flow.sh --help` lists exactly the options of CLI-FLOW-001.

Tables are read out of the clause at run time, never copied here.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CLI = REPO_ROOT / "docs" / "ndf-harness" / "30-interfaces" / "cli.md"
OUTPUTS = CLI.with_name("outputs.md")
PY = sys.executable


def rows(clause_id: str, nth: int = 0, source: Path = CLI) -> list[str]:
    """The nth normative block after the anchor, one line per row: header and
    continuation lines (indented) dropped."""
    text = source.read_text()
    at = text.find(f"{{#{clause_id}}}")
    assert at >= 0, f"{clause_id} is not in {source}"
    nxt = text.find("{#", at + 2)
    blocks = re.findall(r"```text ndf:normative\n(.*?)```", text[at:nxt if nxt > 0 else None], re.S)
    return [line for line in blocks[nth].splitlines()[1:]
            if line.strip() and not line.startswith(" ")]


def table(clause_id: str) -> list[str]:
    """The first column: the text before the first run of two or more spaces."""
    return [re.split(r"\s{2,}", row)[0] for row in rows(clause_id)]


def run(*argv: str) -> str:
    return subprocess.run(argv, cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout


def subcommands(script: str) -> list[str]:
    usage = run(PY, f"scripts/{script}", "--help")
    return re.search(r"\{([a-z,-]+)\}", usage).group(1).split(",")


@pytest.mark.parametrize("script,clause", [("harness.py", "CLI-HAR-001"), ("design.py", "CLI-DES-001")])
def test_the_subcommands_are_the_clauses(script, clause):
    assert subcommands(script) == table(clause)


def family(row: str) -> re.Pattern:
    return re.compile("^" + re.sub(r"<[A-Za-z]+>", "[A-Za-z0-9_]+", row) + "$")


def designs() -> list[str]:
    # Every tree `design.py env` can describe: one with a design.yaml. A spec-only
    # tree (an ndf/ and no manifest) is legitimate and reported by
    # design-consistency.py's manifest-coverage check, not here.
    names = [line.split("\t")[0] for line in run(PY, "scripts/ndf.py", "designs").splitlines()]
    return [n for n in names if (REPO_ROOT / "designs" / n / "design.yaml").exists()]


@pytest.mark.parametrize("name", designs())
def test_design_env_prints_exactly_cli_env_001(name):
    declared = table("CLI-ENV-001")
    fixed = [r for r in declared if "<" not in r]
    families = [family(r) for r in declared if "<" in r]
    names = re.findall(r"^([A-Z][A-Z0-9_]*)=", run(PY, "scripts/design.py", "env", name), re.M)
    assert [n for n in names if n in fixed] == fixed
    stray = [n for n in names if n not in fixed and not any(f.match(n) for f in families)]
    assert not stray, f"design.py env {name} prints {stray}, which CLI-ENV-001 does not name"


def test_stage_env_prints_only_cli_stg_001_families():
    want = table("CLI-STG-001")
    families = [family(r) for r in want]
    out = run(PY, "scripts/harness.py", "stage-env", "fir")
    names = re.findall(r"^([A-Z][A-Za-z0-9_]*)=", out, re.M)
    stray = sorted({n for n in names if not any(f.match(n) for f in families)})
    assert not stray, f"stage-env prints {stray}, which CLI-STG-001 does not name"
    assert all(r in names for r in want if "<" not in r)


def test_flow_sh_help_lists_exactly_cli_flow_001():
    want = set()
    for row in table("CLI-FLOW-001"):
        want.update(re.findall(r"--?[a-z][a-z-]*", row.split("<")[0]))
    usage = run("bash", "scripts/flow.sh", "--help")
    options = usage[usage.index("Options:"):]
    have = set()
    for line in options.splitlines():
        m = re.match(r"^\s{2,6}((?:-[a-z], )?--[a-z][a-z-]*)", line)
        if m:
            have.update(re.findall(r"--?[a-z][a-z-]*", m.group(1)))
    assert have == want


ANSI = re.compile(r"\x1b\[[0-9;]*m")


def headers(clause_id: str) -> list[list[str]]:
    """Every `header  col  col …` line of the clause's first block."""
    text = OUTPUTS.read_text()
    at = text.find(f"{{#{clause_id}}}")
    nxt = text.find("{#", at + 2)
    block = re.search(r"```text ndf:normative\n(.*?)```", text[at:nxt if nxt > 0 else None], re.S)
    return [re.split(r"\s{2,}", line.strip())[1:]
            for line in block.group(1).splitlines() if line.startswith("header")]


def printed_headers(out: str) -> list[list[str]]:
    """Every row of a printed table that sits directly above its rule of dashes."""
    lines = ANSI.sub("", out).splitlines()
    return [re.split(r"\s{2,}", lines[i].strip()) for i in range(len(lines) - 1)
            if lines[i + 1].strip() and set(lines[i + 1].replace(" ", "")) == {"-"}]


@pytest.mark.parametrize("clause,argv", [
    ("CLI-OUT-002", ("harness.py", "roles")),
    ("CLI-OUT-003", ("harness.py", "show", "fir")),
    ("CLI-OUT-004", ("harness.py", "report", "fir")),
    ("CLI-OUT-006", ("harness.py", "freshness", "fir")),
    ("CLI-OUT-007", ("design.py", "list")),
])
def test_each_table_prints_the_header_its_clause_states(clause, argv):
    want = headers(clause)
    have = printed_headers(run(PY, f"scripts/{argv[0]}", *argv[1:]))
    for header in want:
        if header[-1].startswith("<design>"):
            assert any(h[:len(header) - 1] == header[:-1] for h in have), (header, have)
        else:
            assert header in have, f"{clause}: {header} not among {have}"


def test_freshness_shell_prints_only_stg_fresh_005_families():
    """`flow.sh --reuse` evals this block, so a renamed variable silently disables reuse."""
    text = (REPO_ROOT / "docs" / "ndf-harness" / "20-behavior" / "freshness.md")
    want = [re.split(r"\s{2,}", row)[0]
            for row in rows("STG-FRESH-005", source=text)]
    families = [family(r) for r in want]
    out = run(PY, "scripts/harness.py", "freshness", "fir", "--shell")
    names = re.findall(r"^([A-Z][A-Za-z0-9_]*)=", out, re.M)
    stray = sorted({n for n in names if not any(f.match(n) for f in families)})
    assert not stray, f"freshness --shell prints {stray}, which STG-FRESH-005 does not name"
    assert "FLOW_CURRENT" in names and any(n.startswith("FLOW_FRESH_") for n in names)


def test_meta_tsv_keys_are_exactly_cli_flow_002():
    """The run record's keys: the board, the cluster fold and the tests all read
    `meta.tsv` by key (`design_build`, `pnr_variant`, `moved_paths`), so a key a
    rebuild cannot know is a key it cannot write."""
    want = [r.split()[0] for r in rows("CLI-FLOW-002")]
    src = (REPO_ROOT / "scripts" / "flow.sh").read_text()
    have = list(dict.fromkeys(re.findall(r"(?<![\w-])meta ([a-z_]+) ", src)))
    assert sorted(want) == sorted(have)
