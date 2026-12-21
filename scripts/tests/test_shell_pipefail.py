"""No pipe into `grep -q` in a script that sets `pipefail` (P-0036).

`grep -q` exits on its first match. If the command writing into the pipe has
not finished writing by then, its next write meets a closed pipe, it dies of
SIGPIPE (141), and `pipefail` makes that the pipeline's status: the pipe that
FOUND what it looked for reads as "not found". How often depends on the load
and on how the writer writes, never on the data, so it is a test that fails one
run in a few hundred and a gate that judges wrongly the same way:
`signoff.sh`'s gate read a `drc` row as missing 7 times in 7680 runs under 32
parallel loads, and `flow.sh` could record a stage's PARTIAL as a FAIL.

The safe forms read the whole output first: `grep -q PAT <<<"$(cmd)"`,
`[ -n "$(cmd)" ]`, or a loop over an array. This test finds the unsafe one in
every tracked bash script that turns `pipefail` on.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# A pipe (a lone `|`, not `||`) into grep with -q among its options (-q, -qx,
# -Eq, ...), --quiet or --silent.
PIPE_INTO_GREP_Q = re.compile(
    r"(?<!\|)\|&?\s*grep\b(?=[^|;&]*\s(?:-[A-Za-z]*q[A-Za-z]*|--quiet|--silent)(?:\s|$))")


def _bash_scripts() -> list[Path]:
    out = subprocess.run(["git", "-C", str(REPO_ROOT), "ls-files", "-z"],
                         check=True, capture_output=True, text=True).stdout
    found = []
    for rel in filter(None, out.split("\0")):
        path = REPO_ROOT / rel
        if not path.is_file() or path.is_symlink():
            continue
        if rel.endswith(".sh"):
            found.append(path)
            continue
        try:
            with path.open("rb") as f:
                first = f.readline(200)
        except OSError:
            continue
        if first.startswith(b"#!") and b"bash" in first:
            found.append(path)
    return found


def _offenders(text: str) -> list[tuple[int, str]]:
    return [(n, line.strip()) for n, line in enumerate(text.splitlines(), 1)
            if not line.lstrip().startswith("#") and PIPE_INTO_GREP_Q.search(line)]


def test_the_pattern_is_found_where_it_is_and_only_there() -> None:
    for bad in ("printf '%s\\n' \"${A[@]}\" | grep -qxF x || continue",
                "tar tzf f | grep -Eq '^/'",
                "live_runs x | grep -q -F y",
                "cmd | grep --quiet y"):
        assert _offenders(bad), bad
    for good in ("grep -qxF x <<<\"$(printf '%s\\n' a)\"",
                 "[ -n \"$(comm -12 a b)\" ]",
                 "cmd | grep -c x",
                 "cmd | grep -v '^#' | sort",
                 "a || grep -q x file",
                 "# printf x | grep -q y  (a comment)"):
        assert not _offenders(good), good


def test_no_pipefail_script_pipes_into_grep_q() -> None:
    found = []
    for path in _bash_scripts():
        text = path.read_text(errors="replace")
        if "pipefail" not in text:
            continue
        found += [f"{path.relative_to(REPO_ROOT)}:{n}: {line}" for n, line in _offenders(text)]
    assert not found, ("a pipe into `grep -q` under pipefail fails on a match when the "
                       "writer is still writing (SIGPIPE); read the output whole first, "
                       "e.g. grep -q PAT <<<\"$(cmd)\":\n" + "\n".join(found))
