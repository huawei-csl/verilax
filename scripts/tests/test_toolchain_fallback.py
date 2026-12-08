"""A worktree's empty submodules fall back to the main checkout's toolchains.

`scripts/wt.sh new` makes a git worktree whose submodules are uninitialised —
an empty directory each. hdl/scripts/toolchains.sh resolves pyCircuit and ORFS
to the checkout's own copy when it is populated and to the main checkout's
otherwise, so a worktree runs the flow without cloning 1.1 GB of ORFS.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
HELPER = REPO_ROOT / "hdl" / "scripts" / "toolchains.sh"


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
                   cwd=cwd, check=True, capture_output=True)


def _resolve(repo: Path, env_extra: str = "") -> dict[str, str]:
    out = subprocess.run(
        ["bash", "-c", f'{env_extra} REPO_DIR="{repo}"; . "{HELPER}"; '
                       'echo "$PYCIRCUIT_ROOT"; echo "$OPENROAD_ROOT"; echo "$ORFS_DIR"; '
                       'echo "$SPIRE_ROOT"; echo "$SPIRE_PYTHON"'],
        capture_output=True, text=True, check=True,
        env={"PATH": "/usr/bin:/bin", "HOME": "/home/u"}).stdout.split("\n")
    return {"pycircuit": out[0], "openroad": out[1], "orfs": out[2],
            "spire": out[3], "spire_python": out[4]}


def _main(tmp_path: Path) -> Path:
    main = tmp_path / "main"
    (main / "toolchains" / "pycircuit6").mkdir(parents=True)
    (main / "toolchains" / "pycircuit6" / "marker").write_text("main\n")
    (main / "toolchains" / "openroad" / "flow").mkdir(parents=True)
    (main / "toolchains" / "spire" / "src").mkdir(parents=True)
    _git(main, "init", "-q")
    (main / "README").write_text("x\n")
    _git(main, "add", "README")
    _git(main, "commit", "-qm", "init")
    return main


def test_a_worktree_with_empty_submodules_uses_the_main_checkouts(tmp_path):
    main = _main(tmp_path)
    wt = tmp_path / "wt"
    _git(main, "worktree", "add", "-q", str(wt))
    (wt / "toolchains" / "pycircuit6").mkdir(parents=True)     # empty, as wt.sh leaves it
    got = _resolve(wt)
    assert got["pycircuit"] == str(main / "toolchains" / "pycircuit6")
    assert got["orfs"] == str(main / "toolchains" / "openroad" / "flow")


def test_a_populated_own_copy_wins(tmp_path):
    main = _main(tmp_path)
    wt = tmp_path / "wt"
    _git(main, "worktree", "add", "-q", str(wt))
    (wt / "toolchains" / "pycircuit6").mkdir(parents=True)
    (wt / "toolchains" / "pycircuit6" / "marker").write_text("own\n")
    assert _resolve(wt)["pycircuit"] == str(wt / "toolchains" / "pycircuit6")


def test_an_explicit_variable_is_never_overruled(tmp_path):
    main = _main(tmp_path)
    assert _resolve(main, "PYCIRCUIT_ROOT=/elsewhere;")["pycircuit"] == "/elsewhere"
    assert _resolve(main)["pycircuit"] == str(main / "toolchains" / "pycircuit6")


def test_spire_falls_back_like_the_others_and_its_venv_is_outside_the_repo(tmp_path):
    main = _main(tmp_path)
    wt = tmp_path / "wt"
    _git(main, "worktree", "add", "-q", str(wt))
    (wt / "toolchains" / "spire").mkdir(parents=True)        # empty, as wt.sh leaves it
    got = _resolve(wt)
    assert got["spire"] == str(main / "toolchains" / "spire")
    assert got["spire_python"] == "/home/u/.local/share/verilax/spire-venv/bin/python"
    assert _resolve(wt, "XDG_DATA_HOME=/xdg;")["spire_python"] == "/xdg/verilax/spire-venv/bin/python"
    assert _resolve(wt, "SPIRE_PYTHON=/other/python;")["spire_python"] == "/other/python"
    assert _resolve(wt, "SPIRE_ROOT=/cand;")["spire"] == "/cand"
