"""Every stage script is parsed whole before it runs, so editing it mid-run cannot reach it (TODO #113a).

#101 closed this hazard for `scripts/flow.sh` and for nothing below it. On
2026-09-23 a `cva6-ara` run died in `synth` after 3588 s with
`pnr.sh: line 304: syntax error near unexpected token '('`: `synth.sh` hands off
to `pnr.sh --to synth`, which sat in yosys for an hour while another session
saved `hdl/scripts/pnr.sh`, and bash then read the new file's bytes at the old
file's offset. `bash -n hdl/scripts/pnr.sh` was clean the whole time.

The stage scripts do not take `flow.sh`'s copy, because every one of them
resolves its repository from `${BASH_SOURCE[0]}`, and a copy in `$TMPDIR` would
resolve the wrong one. They use the other way to hold a script in memory: the
body is one `{ ... }` group, and bash parses a compound command whole before it
runs a line of it. `}; exit` is the last line bash reads from the file, so a run
never goes back to the file for more. That needs no copy and no
path change, and it covers a script however it was started: from `flow.sh`,
from `synth.sh`, or by hand.

The file has three parts:

* **the hazard**, reproduced on this bash, so the guarded case means something.
* **the guard**, lifted from `hdl/scripts/pnr.sh` rather than retyped, and the
  same in-place edit shown to change nothing the run does.
* **the census**: every `hdl/scripts/*.sh` and `scripts/*.sh` carries the guard,
  or is named below with the reason it does not need it. A new stage script
  without it fails here, not an hour into a run.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PNR_SH = REPO_ROOT / "hdl" / "scripts" / "pnr.sh"

OPEN = re.compile(r"^\{   # Bash parses this whole group before it runs a line of it.*?\n(?:    #.*\n)*",
                  re.M)
CLOSE = "}; exit\n"

# Scripts that do not need the guard, and why. Anything else must carry it.
EXEMPT = {
    # #101's copy-and-exec, which also keeps the bytes in the run's record.
    "scripts/flow.sh": "runs from its own per-run copy (TODO #101)",
    # `.` reads a sourced file whole before running it, and this one only
    # defines functions.
    "hdl/scripts/asap7-cells.sh": "a sourced library, never executed",
    "hdl/scripts/toolchains.sh": "a sourced library, never executed",
    "hdl/scripts/tech-keys.sh": "a sourced library, never executed",
    "hdl/scripts/clock.sh": "a sourced library, never executed",
    "hdl/scripts/verdict.sh": "a sourced library, never executed",
}

PAD_BYTES = 64 * 1024          # past the block bash has already buffered
SHIFT = "# " + "s" * 59        # odd-length, so the offset lands inside a word


def stage_scripts() -> list[Path]:
    return sorted([*(REPO_ROOT / "hdl" / "scripts").glob("*.sh"),
                   *(REPO_ROOT / "scripts").glob("*.sh")])


def guard_open() -> str:
    found = OPEN.search(PNR_SH.read_text())
    assert found, f"no parse-whole guard in {PNR_SH.name}: TODO #113a is open again"
    return found.group(0)


def victim(path: Path, *, guarded: bool) -> None:
    """A script that blocks in the middle of itself, the way `pnr.sh` blocks in make."""
    pad = "\n".join("# " + "x" * 98 for _ in range(PAD_BYTES // 100))
    path.write_text(
        "#!/usr/bin/env bash\n"
        "# a header, as usage() reads it\n"
        f"{guard_open() if guarded else ''}"
        "set -uo pipefail\n"
        "echo body-entered\n"
        'touch "$(dirname "$1")/started"\n'
        'while [ ! -f "$1" ]; do sleep 0.02; done\n'
        f"{pad}\n"
        "echo tail-reached\n"
        f"{CLOSE if guarded else 'exit 0' + chr(10)}")


def run_and_edit(path: Path, tmp_path: Path) -> subprocess.CompletedProcess:
    """Start the script, rewrite it in place (same inode) while it runs, let it finish."""
    import time
    go = tmp_path / "go"
    proc = subprocess.Popen(["bash", str(path), str(go)], cwd=tmp_path,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        deadline = time.time() + 20
        while not (tmp_path / "started").exists():
            assert time.time() < deadline, "timed out waiting for the body to start"
            time.sleep(0.02)
        path.write_text(path.read_text().replace(
            "echo body-entered", f"echo body-entered\n{SHIFT}"))
        go.touch()
        out, err = proc.communicate(timeout=60)
    finally:
        if proc.poll() is None:
            proc.kill()
    return subprocess.CompletedProcess(proc.args, proc.returncode, out, err)


def test_an_unguarded_script_is_corrupted_by_an_edit_while_it_runs(tmp_path):
    path = tmp_path / "victim.sh"
    victim(path, guarded=False)
    result = run_and_edit(path, tmp_path)
    spliced = re.search(r"line \d+: \S+: command not found", result.stderr)
    if not spliced and "tail-reached" in result.stdout and result.returncode == 0:
        pytest.skip("this bash read the whole script before the edit landed: the "
                    "hazard did not reproduce here, so the guarded case proves nothing")
    assert spliced or result.returncode != 0, result.stderr


def test_the_guarded_script_runs_the_bytes_it_started_with(tmp_path):
    path = tmp_path / "victim.sh"
    victim(path, guarded=True)
    result = run_and_edit(path, tmp_path)
    assert result.returncode == 0, result.stderr
    assert "tail-reached" in result.stdout, result.stdout + result.stderr
    assert "command not found" not in result.stderr, result.stderr
    assert "syntax error" not in result.stderr, result.stderr
    assert result.stdout.count("body-entered") == 1, result.stdout


def test_the_guard_keeps_the_exit_status(tmp_path):
    """`}; exit` exits with the group's status, so a failing stage still fails."""
    path = tmp_path / "fails.sh"
    path.write_text("#!/usr/bin/env bash\n" + guard_open() + "false\n" + CLOSE)
    assert subprocess.run(["bash", str(path)]).returncode == 1


@pytest.mark.parametrize("script", stage_scripts(),
                         ids=lambda p: str(p.relative_to(REPO_ROOT)))
def test_every_stage_script_carries_the_guard(script: Path):
    rel = str(script.relative_to(REPO_ROOT))
    if rel in EXEMPT:
        pytest.skip(EXEMPT[rel])
    text = script.read_text()
    lines = text.splitlines(keepends=True)
    header = 1
    while header < len(lines) and lines[header].startswith("#"):
        header += 1
    found = OPEN.match(text, sum(map(len, lines[:header])))
    assert found, (
        f"{rel}: the first line after the header comment must open the parse-whole "
        f"group (TODO #113a). Without it, an edit saved while it runs splices into it. "
        f"Copy the opening lines from hdl/scripts/pnr.sh, or name it in EXEMPT with a reason")
    assert text.endswith(CLOSE), (
        f"{rel}: the last line must be `}}; exit`, or bash goes back to the file for more")
    check = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
    assert check.returncode == 0, check.stderr
