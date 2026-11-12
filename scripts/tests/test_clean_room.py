"""The clean-room guard on designs/mempool/: the PreToolUse hook's taint rules and
scripts/clean-room-audit.py's line-history check (docs/clean-room-audit.md)."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
HOOK = REPO / ".agents" / "hooks" / "clean-room.py"
AUDIT = REPO / "scripts" / "clean-room-audit.py"
LONG = "a line long enough for the audit to count it, forty characters or more"


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "repo"
    for d in ("designs/mempool/hw", "designs/mempool-pulp/hw", "designs/xiangshan", ".agents/hooks"):
        (r / d).mkdir(parents=True)
    (r / "designs" / "README.md").write_text("designs\n")
    shutil.copy(REPO / ".agents" / "clean-room-sources.txt", r / ".agents" / "clean-room-sources.txt")
    (r / "TODO.md").write_text(
        "# TODO\n\n- [ ] #140 **other.**\n  - text of 140\n"
        "- [ ] #141 **`mempool`: reproduce.**\n  - [ ] #141f **group.** body of 141f\n"
        "- [ ] #148 **`mempool-pulp`.**\n  - body of 148\n")
    (r / "designs" / "mempool" / "hw" / "a.sv").write_text("module a; endmodule\n")
    git(r, "init", "-q", "-b", "main")
    git(r, "add", "-A")
    git(r, "commit", "-q", "-m", "init")
    return r


def hook(root, home, session, tool, inp, cwd=None):
    ev = {"session_id": session, "tool_name": tool, "tool_input": inp, "cwd": str(cwd or root)}
    p = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(ev), text=True,
                       capture_output=True, env={**os.environ, "HOME": str(home),
                                                 "AGENT_PROJECT_DIR": str(root)})
    return p.returncode


@pytest.fixture
def run(root, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    return lambda session, tool, inp, cwd=None: hook(root, home, session, tool, inp, cwd)


def test_a_fresh_session_writes_the_clean_tree(root, run):
    assert run("s1", "Write", {"file_path": str(root / "designs/mempool/hw/b.sv"), "content": ""}) == 0


@pytest.mark.parametrize("tool,inp", [
    ("Read", {"file_path": "designs/mempool-pulp/hw/x.sv"}),
    ("Read", {"file_path": "designs/xiangshan/config.mk"}),
    ("Bash", {"command": "cat designs/*/design.yaml"}),
    ("Bash", {"command": "grep -rn foo ."}),
    ("Bash", {"command": "git grep -n foo"}),
    ("Grep", {"pattern": "foo"}),
    ("Glob", {"pattern": "**/*.sv", "path": "designs"}),
    ("Bash", {"command": "find . -name '*.sv' | xargs grep -l module"}),
    ("Bash", {"command": "cd designs && grep -rl module"}),
])
def test_reading_another_design_bars_writing_the_clean_tree(root, run, tool, inp):
    assert run("s2", tool, inp) == 0
    assert run("s2", "Edit", {"file_path": str(root / "designs/mempool/hw/a.sv"),
                              "old_string": "a", "new_string": "b"}) == 2


@pytest.mark.parametrize("tool,inp", [
    ("Read", {"file_path": "designs/README.md"}),
    ("Read", {"file_path": "designs/mempool/hw/a.sv"}),
    ("Bash", {"command": "grep -rn foo designs/mempool"}),
    ("Bash", {"command": "ls designs/"}),
    ("Glob", {"pattern": "designs/mempool/**/*.sv"}),
    ("Grep", {"pattern": "foo", "path": "designs/mempool"}),
    ("Bash", {"command": "cd . && grep -rn foo TODO.md | head"}),
    ("Bash", {"command": "ls -la designs/*/ && echo designs/xiangshan"}),
    ("Bash", {"command": "grep -rn blackbox $ORFS_DIR/scripts/*.tcl"}),
    ("Bash", {"command": "find . -name '*.sv'"}),
    ("Bash", {"command": "grep -rn \"Q-007\\|Q-008\" designs/mempool/hw | head -30"}),
])
def test_the_clean_tree_and_the_designs_listing_do_not_mark(root, run, tool, inp):
    assert run("s3", tool, inp) == 0
    assert run("s3", "Write", {"file_path": str(root / "designs/mempool/hw/b.sv"), "content": ""}) == 0


@pytest.mark.parametrize("cmd,rc", [
    ("sed -i s/a/b/ designs/mempool/hw/a.sv", 2),
    ("python3 - <<'EOF'\nopen('designs/mempool/hw/a.sv','w').write('x')\nEOF", 2),
    ("cp /tmp/x designs/mempool/hw/a.sv", 2),
    ("cd designs/mempool && echo x > hw/a.sv", 2),
    ("cat designs/mempool/hw/a.sv", 0),
    ("grep -n module designs/mempool/hw/a.sv 2>/dev/null", 0),
])
def test_a_marked_session_cannot_write_the_clean_tree_from_bash(root, run, cmd, rc):
    run("s4", "Read", {"file_path": "designs/mempool-pulp/hw/x.sv"})
    assert run("s4", "Bash", {"command": cmd}) == rc


def test_a_marked_session_cannot_commit_clean_tree_changes(root, run):
    run("s5", "Read", {"file_path": "designs/xiangshan/x"})
    assert run("s5", "Bash", {"command": "git commit -qm x"}) == 0
    (root / "designs/mempool/hw/a.sv").write_text("module a; wire w; endmodule\n")
    assert run("s5", "Bash", {"command": "git commit -qam x"}) == 2
    assert run("s5", "Bash", {"command": f"cd {root} && scripts/wt.sh land"}) == 2


def test_a_marked_session_cannot_edit_todo_141(root, run):
    todo = str(root / "TODO.md")
    assert run("s6", "Edit", {"file_path": todo, "old_string": "body of 141f", "new_string": "x"}) == 0
    run("s6", "Read", {"file_path": "designs/mempool-pulp/x"})
    assert run("s6", "Edit", {"file_path": todo, "old_string": "body of 141f", "new_string": "x"}) == 2
    assert run("s6", "Edit", {"file_path": todo, "old_string": "body of 148", "new_string": "x"}) == 0
    assert run("s6", "Edit", {"file_path": todo, "old_string": "text of 140", "new_string": "x"}) == 0
    assert run("s6", "Bash", {"command": "python3 - <<'E'\ns=open('TODO.md').read().replace('#141f','x')\nE"}) == 2
    assert run("s6", "Bash", {"command": "grep -n '#141' TODO.md"}) == 0


# --- the audit ---------------------------------------------------------------

def audit(repo, *args):
    p = subprocess.run([sys.executable, str(AUDIT), *args], cwd=repo, text=True, capture_output=True)
    return p.returncode, p.stdout + p.stderr


def commit(repo, files, msg):
    for path, text in files.items():
        f = repo / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", msg)
    return subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True,
                          text=True).stdout.strip()


def test_a_line_the_pulp_tree_had_first_is_a_hit(root):
    commit(root, {"designs/mempool-pulp/hw/p.sv": f"// {LONG} pulp\n"}, "pulp")
    bad = commit(root, {"designs/mempool/hw/c.sv": f"// {LONG} pulp\n"}, "copied back")
    rc, out = audit(root, "--history")
    assert rc == 1 and f"HIT     {bad[:9]}" in out
    (root / ".agents" / "clean-room-allow.txt").write_text(f"commit\t{bad[:9]}\tan idiom\n")
    assert audit(root, "--history")[0] == 0
    (root / ".agents" / "clean-room-allow.txt").write_text(f"line\t// {LONG} pulp\tan idiom\n")
    assert audit(root, "--history")[0] == 0


def test_a_line_from_the_clean_tree_copied_into_pulp_is_not(root):
    commit(root, {"designs/mempool/hw/c.sv": f"// {LONG} clean\n"}, "clean")
    commit(root, {"designs/mempool-pulp/hw/c.sv": f"// {LONG} clean\n"}, "fork")
    commit(root, {"designs/mempool/hw/d.sv": f"// {LONG} clean\n"}, "reuse")
    assert audit(root, "--history")[0] == 0


def test_a_sweep_over_every_design_is_not_a_hit_but_a_pair_is(root):
    line = f"# {LONG} sweep\n"
    commit(root, {"designs/mempool/d.yaml": line, "designs/mempool-pulp/d.yaml": line,
                  "designs/xiangshan/d.yaml": line}, "sweep")
    assert audit(root, "--history")[0] == 0
    pair = f"# {LONG} pair\n"
    commit(root, {"designs/mempool/e.yaml": pair, "designs/mempool-pulp/e.yaml": pair}, "pair")
    assert audit(root, "--history")[0] == 1


def test_range_mode_reports_only_the_range(root):
    commit(root, {"designs/mempool-pulp/hw/p.sv": f"// {LONG} old\n"}, "pulp")
    old = commit(root, {"designs/mempool/hw/c.sv": f"// {LONG} old\n"}, "old leak")
    rc, out = audit(root, "--range", f"{old}..HEAD")
    assert rc == 0 and "holds no commits" in out
    commit(root, {"designs/mempool/hw/e.sv": f"// {LONG} old\n// again\n"}, "unrelated")
    rc, _ = audit(root, "--range", f"{old}..HEAD")
    assert rc == 0  # the line was in the clean tree before the range, leak or not
    commit(root, {"designs/mempool-pulp/hw/q.sv": f"// {LONG} new\n"}, "pulp again")
    commit(root, {"designs/mempool/hw/f.sv": f"// {LONG} new\n"}, "new leak")
    rc, _ = audit(root, "--range", f"{old}..HEAD")
    assert rc == 1
