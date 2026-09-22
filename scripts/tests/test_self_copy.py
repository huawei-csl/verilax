"""A run executes a copy of `flow.sh`, so editing it mid-run cannot reach it (TODO #101).

Bash reads a script incrementally, from a byte offset it carries between
commands, and it re-reads from that offset every time it needs more input. So a
second session saving `scripts/flow.sh` while a run is in progress does not give
that run the new script and does not give it the old one either: it splices the
new file's bytes in at the old file's offset. On 2026-09-15 a run reached its
`pnr` failure handler 46 minutes after such a save, parsed the middle of a word
(`line 1140: es: command not found`, then a syntax error four lines on) and died
before writing its report — while `bash -n scripts/flow.sh` was clean the whole
time, because the file was never broken, only the interpreter's view of it.

The fix is a copy and an `exec` of the copy, and this file holds both ends of it:

* **the hazard**, reproduced. `test_an_unguarded_script_is_corrupted_...` edits a
  script while it runs and shows the interpreter executing bytes the file never
  contained at that line. Without it the guarded case proves nothing — a test
  that only ever shows the cure works is a test that cannot tell a cure from a
  placebo.
* **the guard**, lifted out of `scripts/flow.sh` rather than retyped, because a
  copy of a mechanism is not a test of one. The same edit, against the same
  script with the guard on the front, changes nothing the run does.

The lift is by pattern, so an edit to `flow.sh` that changes what the guard *is*
shows up here, and one that renames or deletes it fails the lift rather than
silently testing a stale copy.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
FLOW_SH = REPO_ROOT / "scripts" / "flow.sh"

# From the line that reads the inherited variable to the trap that disposes of
# the copy: the whole of the mechanism and nothing that depends on the flow.
_GUARD = re.compile(
    r'^FLOW_SELF="\$\{FLOW_SELF:-\}"$.*?^trap flow_self_rm EXIT$', re.S | re.M)

# How much of the script has to sit between the point the run blocks at and the
# line whose bytes matter. Bash reads a script a block at a time, so a tail
# inside the block it has already read would survive the edit for the wrong
# reason — the hazard is about the part it has NOT read yet.
PAD_BYTES = 64 * 1024
# An odd number of bytes, so the shifted offset lands inside a word rather than
# neatly on a line boundary. That is what turns an edit into `es: command not
# found` instead of a skipped line.
SHIFT = "# " + "s" * 59


def guard_block() -> str:
    found = _GUARD.search(FLOW_SH.read_text())
    assert found, (
        f"no self-copy guard in {FLOW_SH.name} — FLOW_SELF/flow_self_rm were "
        "renamed or removed, and TODO #101 is open again")
    return found.group(0)


def victim(path: Path, *, guarded: bool) -> None:
    """A script that blocks where a real run blocks: in the middle of itself."""
    pad = "\n".join("# " + "x" * 98 for _ in range(PAD_BYTES // 100))
    path.write_text(
        "#!/usr/bin/env bash\n"
        "set -uo pipefail\n"
        f"{guard_block() if guarded else ''}\n"
        "echo body-entered\n"
        # The run's own work, standing in for forty-five minutes of P&R: it
        # blocks here, which is when the file on disk is rewritten under it.
        'while [ ! -f "$1" ]; do sleep 0.02; done\n'
        f"{pad}\n"
        # Everything a run owes is written at the end. This line is the report.
        "echo tail-reached\n"
        "exit 0\n")


def run_and_edit(path: Path, tmp_path: Path) -> subprocess.CompletedProcess:
    """Start the script, rewrite it in place while it runs, let it finish.

    In place and truncating, which is what an editor saving a file does, and
    what `git checkout` and a heredoc do as well — the case that matters is the
    one where the inode does not change, because a replaced inode is exactly
    what a running interpreter never notices.
    """
    go = tmp_path / "go"
    env = dict(os.environ, TMPDIR=str(tmp_path / "tmp"))
    (tmp_path / "tmp").mkdir(exist_ok=True)
    proc = subprocess.Popen(["bash", str(path), str(go)], cwd=tmp_path,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, env=env)
    try:
        _wait_for(lambda: "body-entered" in _peek(tmp_path), "the body to start")
        path.write_text(path.read_text().replace(
            "echo body-entered", f"echo body-entered\n{SHIFT}"))
        go.touch()
        out, err = proc.communicate(timeout=60)
    finally:
        if proc.poll() is None:                     # a test that hangs is a failure
            proc.kill()
    return subprocess.CompletedProcess(proc.args, proc.returncode, out, err)


def _peek(tmp_path: Path) -> str:
    """Whether the body has started, without reading the pipe out from under it."""
    return "body-entered" if (tmp_path / "started").exists() else ""


def _wait_for(pred, what: str, timeout: float = 20.0) -> None:
    import time
    deadline = time.time() + timeout
    while time.time() < deadline:
        if pred():
            return
        time.sleep(0.02)
    raise AssertionError(f"timed out waiting for {what}")


@pytest.fixture()
def staged(tmp_path: Path):
    """The victim writes a sentinel the test can see without draining its pipe."""
    def build(*, guarded: bool) -> Path:
        path = tmp_path / "victim.sh"
        victim(path, guarded=guarded)
        path.write_text(path.read_text().replace(
            "echo body-entered\n", 'echo body-entered\ntouch "$(dirname "$1")/started"\n', 1))
        return path
    return build


def test_an_unguarded_script_is_corrupted_by_an_edit_while_it_runs(staged, tmp_path):
    """The hazard itself, on this host and this bash.

    The evidence is a diagnostic naming a line whose content the file has never
    had — the interpreter reading the new file's bytes at the old file's offset.
    If this stops reproducing, the guarded test below stops meaning anything,
    so it says so rather than passing quietly.
    """
    result = run_and_edit(staged(guarded=False), tmp_path)
    spliced = re.search(r"line \d+: \S+: command not found", result.stderr)
    if not spliced and "tail-reached" in result.stdout and result.returncode == 0:
        pytest.skip(
            "this bash read the whole script before the edit landed — the "
            "hazard did not reproduce here, so the guarded case proves nothing")
    assert spliced or result.returncode != 0, (
        f"expected a spliced-byte failure\nstdout: {result.stdout}\n"
        f"stderr: {result.stderr}")


def test_the_guarded_script_runs_the_bytes_it_started_with(staged, tmp_path):
    """The same edit, against the same script, with the guard on the front."""
    result = run_and_edit(staged(guarded=True), tmp_path)
    assert result.returncode == 0, result.stderr
    assert "tail-reached" in result.stdout, (
        "the run did not reach its last line — which is where a real run "
        f"writes its report\nstdout: {result.stdout}\nstderr: {result.stderr}")
    assert "command not found" not in result.stderr, result.stderr
    assert "syntax error" not in result.stderr, result.stderr


def test_the_copy_is_removed_when_the_run_ends(staged, tmp_path):
    """The copy is this process's and goes with it, TMPDIR included."""
    result = run_and_edit(staged(guarded=True), tmp_path)
    assert result.returncode == 0, result.stderr
    left = list((tmp_path / "tmp").glob("flow.sh.*"))
    assert not left, f"copies left behind: {left}"


def test_the_body_runs_once_and_not_once_per_exec(staged, tmp_path):
    """`exec` replaces the process; a guard that re-armed would loop forever."""
    result = run_and_edit(staged(guarded=True), tmp_path)
    assert result.stdout.count("body-entered") == 1, result.stdout


def test_a_nested_invocation_takes_a_copy_of_its_own(tmp_path: Path):
    """The guard asks "am I the copy?", not "is FLOW_SELF set?".

    A stage that invoked `flow.sh` again would inherit FLOW_SELF from the run
    around it. Under a set-test that inner run would skip its own copy and read
    the tree's file — the same bug, one level down, and invisible because the
    variable says it is protected.
    """
    inner = tmp_path / "inner.sh"
    inner.write_text("#!/usr/bin/env bash\nset -uo pipefail\n"
                     + guard_block() + "\n"
                     'echo "inner-self=${FLOW_SELF}"\n'
                     'echo "inner-source=${BASH_SOURCE[0]}"\n')
    env = dict(os.environ, TMPDIR=str(tmp_path),
               FLOW_SELF=str(tmp_path / "some-other-runs-copy"))
    out = subprocess.run(["bash", str(inner)], capture_output=True, text=True,
                         env=env, cwd=tmp_path)
    assert out.returncode == 0, out.stderr
    self_line = [ln for ln in out.stdout.splitlines() if ln.startswith("inner-self=")]
    src_line = [ln for ln in out.stdout.splitlines() if ln.startswith("inner-source=")]
    assert self_line and src_line, out.stdout
    got = self_line[0].split("=", 1)[1]
    assert got != str(tmp_path / "some-other-runs-copy"), (
        "the nested run kept the outer run's FLOW_SELF and never copied itself")
    assert got == src_line[0].split("=", 1)[1], (
        f"the nested run is not executing its own copy: {out.stdout}")


def test_the_run_keeps_the_copy_it_executed(tmp_path: Path):
    """`flow.sh` puts the copy in the run's record, and collects it with it.

    Structural, because the alternative is a full run: the two lines that put
    `${RUN_DIR}/flow.sh` there and carry it into `reports/status/<run>/` are
    what make a report answerable about which bytes produced its numbers.
    """
    text = FLOW_SH.read_text()
    assert 'cp -f "${FLOW_SELF}" "${RUN_DIR}/flow.sh"' in text, \
        "the run no longer keeps the copy it executed (TODO #101)"
    assert "for f in run.tsv meta.tsv flow.sh; do" in text, \
        "collect_run no longer carries flow.sh into the report's directory"
