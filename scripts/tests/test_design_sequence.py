"""`--design a,b,c` is several runs, and this is what the sequencer owes them.

`scripts/flow.sh --design cva6-ara,fir` does not run one flow over two designs:
it invokes the script once per design and waits for each. Everything that makes
a run a run — its lock, its build root, its record, its report — is therefore
untouched by the feature, and what is left to get wrong is the sequencer itself:
the order, which runs it starts, which it does not, and the one code it exits
with on behalf of all of them.

So the sequencer is lifted out of `flow.sh` rather than retyped — a copy of a
mechanism is not a test of one — and driven against a stand-in for a run that
exits with whatever code the test wants. That buys the four claims a sequence
makes, in seconds rather than in the hours the real runs would take:

* every design named runs, once, in the order given, with the rest of the
  command line verbatim;
* a FAIL does not stop the sequence and a signal does — designs are unordered
  where the stages inside a run are not;
* the sequence exits with the worst code any of its runs returned;
* a name that is not a design, or is named twice, is refused before the first
  run starts rather than after the ones before it have finished.
"""
from __future__ import annotations

import os
import re
import signal
import subprocess
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
FLOW_SH = REPO_ROOT / "scripts" / "flow.sh"

# The three verdict helpers and the sequencer that uses them: from the first to
# the line that exits with the sequence's own code. Lifted by pattern, so a
# rename or a deletion in `flow.sh` fails the lift here instead of quietly
# leaving this file testing a mechanism the flow no longer has.
_SEQUENCER = re.compile(
    r'^rc_word\(\) \{.*?^    exit "\$\{worst\}"\n\}$', re.S | re.M)


def sequencer() -> str:
    found = _SEQUENCER.search(FLOW_SH.read_text())
    assert found, (
        f"no run_sequence() in {FLOW_SH.name} — the sequencer behind "
        "`--design a,b` was renamed or removed")
    return found.group(0)


def stub_run(tmp_path: Path) -> Path:
    """A stand-in for one run: it records the call and exits as told.

    `codes/<design>` is that design's exit code, `wait/<design>` a file it
    blocks on, so a test can hold the sequence in the middle of a run.
    """
    path = tmp_path / "one-run.sh"
    path.write_text(
        "#!/usr/bin/env bash\n"
        'printf "%s\\n" "$*" >> "${SEQ_LOG}"\n'
        'design="$2"\n'
        'if [ -f "${SEQ_DIR}/wait/${design}" ]; then\n'
        '    touch "${SEQ_DIR}/started.${design}"\n'
        '    while [ ! -f "${SEQ_DIR}/go" ]; do sleep 0.02; done\n'
        'fi\n'
        'rc="${SEQ_DIR}/codes/${design}"\n'
        '[ -f "${rc}" ] && exit "$(cat "${rc}")"\n'
        "exit 0\n")
    path.chmod(0o755)
    return path


def stub_python(tmp_path: Path) -> Path:
    """`design.py env <name>`, reduced to the one thing the sequencer asks it.

    The sequencer uses it as a yes/no on a name, and takes its stderr as the
    explanation when the answer is no — which is what this prints.
    """
    path = tmp_path / "design-py.sh"
    path.write_text(
        "#!/usr/bin/env bash\n"
        'for a in "$@"; do last="$a"; done\n'
        '[ -f "${SEQ_DIR}/unknown/${last}" ] && {\n'
        '    echo "design.py: no manifest at designs/${last}/design.yaml" >&2; exit 1; }\n'
        'echo "DESIGN_NAME=${last}"\n')
    path.chmod(0o755)
    return path


@pytest.fixture(autouse=True)
def _seq_dirs(tmp_path: Path) -> None:
    """What a test writes its stand-in runs' answers into."""
    for sub in ("codes", "wait", "unknown"):
        (tmp_path / sub).mkdir(exist_ok=True)


def harness(tmp_path: Path, designs, rest=()) -> Path:
    """`flow.sh` reduced to the sequencer, its callers stubbed out."""
    path = tmp_path / "sequence.sh"
    quoted = " ".join(f'"{d}"' for d in designs)
    path.write_text(
        "#!/usr/bin/env bash\n"
        "set -uo pipefail\n"
        "die()   { printf 'die: %s\\n' \"$*\" >&2; exit 1; }\n"
        "head1() { printf '== %s %s\\n' \"$1\" \"${2:-}\"; }\n"
        "warn()  { printf 'warn: %s\\n' \"$*\" >&2; }\n"
        f'PYTHON="{stub_python(tmp_path)}"\n'
        f'REPO_DIR="{tmp_path}"\n'
        f'FLOW_ORIGIN="{stub_run(tmp_path)}"\n'
        f"DESIGNS=({quoted})\n"
        f"REST=({' '.join(chr(34) + r + chr(34) for r in rest)})\n"
        f"{sequencer()}\n"
        "run_sequence\n"
        "echo 'run_sequence returned, and it must not' >&2\n"
        "exit 111\n")
    return path


def run(path: Path, tmp_path: Path, **popen) -> subprocess.CompletedProcess:
    env = dict(os.environ, SEQ_DIR=str(tmp_path), SEQ_LOG=str(tmp_path / "log"))
    return subprocess.run(["bash", str(path)], capture_output=True, text=True,
                          env=env, cwd=tmp_path, timeout=60, **popen)


def calls(tmp_path: Path) -> list[str]:
    """The design each run was started for, in the order they were started."""
    log = tmp_path / "log"
    if not log.exists():
        return []
    return [line.split()[1] for line in log.read_text().splitlines() if line.strip()]


def code(tmp_path: Path, design: str, rc: int) -> None:
    (tmp_path / "codes" / design).write_text(str(rc))


# ------------------------------------------------- what the sequence runs

def test_every_design_runs_once_and_in_the_order_given(tmp_path):
    result = run(harness(tmp_path, ["cva6-ara", "fir", "rv32i"]), tmp_path)
    assert result.returncode == 0, result.stderr
    assert calls(tmp_path) == ["cva6-ara", "fir", "rv32i"]


def test_each_run_gets_the_rest_of_the_command_line_verbatim(tmp_path):
    """The flags are the invocation's, not the first design's.

    `--design a,b --to rtl --dry-run` asks the same question of both designs,
    so the sequencer hands every run the arguments it did not consume itself.
    """
    rest = ["--to", "rtl", "--exclude", "pnr,lec", "--dry-run", "backends"]
    result = run(harness(tmp_path, ["fir", "rv32i"], rest=rest), tmp_path)
    assert result.returncode == 0, result.stderr
    lines = (tmp_path / "log").read_text().splitlines()
    assert lines == [f"--design fir {' '.join(rest)}",
                     f"--design rv32i {' '.join(rest)}"], lines


def test_a_failing_design_does_not_stop_the_sequence(tmp_path):
    """Designs are unordered; the stages inside a run are not.

    A failed stage makes the numbers after it meaningless, which is why FAIL
    halts a run. Nothing `fir` does changes what `rv32i` measures, so a red
    design that stopped the sequence would throw away the rest of a matrix
    somebody asked for and waited for.
    """
    code(tmp_path, "fir", 1)
    result = run(harness(tmp_path, ["fir", "rv32i", "cva6-ara"]), tmp_path)
    assert calls(tmp_path) == ["fir", "rv32i", "cva6-ara"], result.stdout
    assert result.returncode == 1


@pytest.mark.parametrize("rc", [130, 129, 143])
def test_a_signalled_design_stops_the_sequence(tmp_path, rc):
    """^C is a request to stop THIS, not a verdict on the design.

    A run that was signalled ends at 129/130/143 — and the sequence ends with
    it, because the person who typed ^C is waiting for a prompt and not for the
    next design.
    """
    code(tmp_path, "fir", rc)
    result = run(harness(tmp_path, ["fir", "rv32i"]), tmp_path)
    assert calls(tmp_path) == ["fir"], "the sequence started a run after a signalled one"
    assert result.returncode == rc
    assert "signalled" in result.stderr, result.stderr


def test_the_designs_that_never_ran_are_named_as_not_run(tmp_path):
    """A design missing from the summary reads as one that passed."""
    code(tmp_path, "fir", 130)
    result = run(harness(tmp_path, ["fir", "rv32i", "cva6-ara"]), tmp_path)
    for design in ("rv32i", "cva6-ara"):
        assert re.search(rf"{design}\s+not-run", result.stdout), result.stdout


def test_a_stop_aimed_at_the_sequencer_lets_the_running_design_finish(tmp_path):
    """TERM to the sequencer ends the sequence, and never a run in half.

    Bash holds a trapped signal until the foreground child returns, which is the
    behaviour that matters here: the design being measured keeps its twenty
    minutes and its report, and the sequence stops before starting another.
    """
    (tmp_path / "wait" / "fir").touch()
    path = harness(tmp_path, ["fir", "rv32i"])
    env = dict(os.environ, SEQ_DIR=str(tmp_path), SEQ_LOG=str(tmp_path / "log"))
    proc = subprocess.Popen(["bash", str(path)], env=env, cwd=tmp_path, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        deadline = time.time() + 20
        while not (tmp_path / "started.fir").exists():
            assert time.time() < deadline, "the first run never started"
            time.sleep(0.02)
        proc.send_signal(signal.SIGTERM)
        time.sleep(0.2)                      # the signal is held, not delivered
        assert proc.poll() is None, "the sequencer died mid-run instead of holding the signal"
        (tmp_path / "go").touch()
        out, err = proc.communicate(timeout=30)
    finally:
        if proc.poll() is None:
            proc.kill()
    assert calls(tmp_path) == ["fir"], "the sequence started a run after being stopped"
    assert proc.returncode == 143, err
    assert "stopped by SIGTERM" in err, err


# ------------------------------------------------- the code it exits with

@pytest.mark.parametrize("codes,expected", [
    ([0, 0, 0], 0),          # every design green
    ([0, 3, 0], 3),          # one answered part of a question
    ([3, 2, 0], 2),          # a stage nobody has written outranks a PARTIAL
    ([3, 2, 1], 1),          # and a FAIL outranks both
    ([0, 127, 3], 127),      # a code this flow does not issue outranks all of them
])
def test_the_sequence_exits_with_the_worst_code_any_run_returned(tmp_path, codes, expected):
    """One run ranks its stages 1 > 2 > 3 > 0; the sequence ranks its runs the same.

    Inventing a second ranking is how a sequence of three designs, one of them
    red, exits 0 because the last one was green.
    """
    designs = ["fir", "rv32i", "cva6-ara"]
    for design, rc in zip(designs, codes):
        code(tmp_path, design, rc)
    result = run(harness(tmp_path, designs), tmp_path)
    assert result.returncode == expected, result.stdout


def test_every_run_is_reported_with_the_word_its_code_means(tmp_path):
    designs = ["fir", "rv32i", "cva6-ara"]
    for design, rc in zip(designs, [1, 2, 3]):
        code(tmp_path, design, rc)
    out = run(harness(tmp_path, designs), tmp_path).stdout
    assert re.search(r"fir\s+FAIL", out), out
    assert re.search(r"rv32i\s+MISSING", out), out
    assert re.search(r"cva6-ara\s+PARTIAL", out), out


# ------------------------------------------------- what it refuses, and when

def test_a_name_that_is_not_a_design_is_refused_before_the_first_run(tmp_path):
    """Otherwise a typo in the third name is found after two complete runs."""
    (tmp_path / "unknown" / "fr").touch()
    result = run(harness(tmp_path, ["fir", "rv32i", "fr"]), tmp_path)
    assert calls(tmp_path) == [], "a run was started under a sequence that cannot finish"
    assert result.returncode == 1
    assert "no design manifest for 'fr'" in result.stderr, result.stderr
    assert "no manifest at designs/fr/design.yaml" in result.stderr, result.stderr


def test_a_design_named_twice_is_refused(tmp_path):
    """One run per design, and a sequence is several of them, not an exception.

    The second run of a design shares every artifact path with the first and
    would overwrite its evidence — the same reason the build root holds a lock.
    """
    result = run(harness(tmp_path, ["fir", "rv32i", "fir"]), tmp_path)
    assert calls(tmp_path) == [], result.stdout
    assert result.returncode == 1
    assert "twice" in result.stderr, result.stderr


def test_an_empty_name_is_refused(tmp_path):
    """`--design fir,,rv32i` is a typo, and the middle field is not a design."""
    result = run(harness(tmp_path, ["fir", "", "rv32i"]), tmp_path)
    assert calls(tmp_path) == [], result.stdout
    assert result.returncode == 1
    assert "empty name" in result.stderr, result.stderr


# ------------------------------------------------- the driver around it

def test_the_driver_sequences_only_when_more_than_one_design_is_named(tmp_path):
    """One design stays one process: the sequencer is not in its path at all.

    Structural, because the alternative is a real run. `--design fir` must reach
    the body of `flow.sh` in this process, the way it always has — a sequencer
    that also wrapped the single-design case would put every run one exec
    further from the terminal that started it.
    """
    text = FLOW_SH.read_text()
    assert '[ "${#DESIGNS[@]}" -gt 1 ] && run_sequence' in text, \
        "flow.sh no longer dispatches to the sequencer on a multi-design --design"
    assert 'DESIGN="${DESIGNS[0]}"' in text, \
        "flow.sh no longer resolves a single --design to the design it runs"


def test_the_sequence_re_invokes_the_tree_and_not_this_runs_copy(tmp_path):
    """${FLOW_ORIGIN}, never ${FLOW_SELF} (TODO #101).

    The copy belongs to the process that made it and is removed when that
    process exits, so a run reading it would be a run whose own bytes can be
    deleted out from under it. Each design takes a copy of its own instead.
    """
    body = sequencer()
    assert '"${BASH:-bash}" "${FLOW_ORIGIN}" --design "${d}"' in body, \
        "the sequence no longer starts each design from the script in the tree"
    assert "FLOW_SELF" not in body, \
        "the sequence starts a run on a copy that belongs to another process"
