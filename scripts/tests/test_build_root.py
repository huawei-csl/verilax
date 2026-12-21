"""Where a run writes, when that is not where the design's manifest says.

`scripts/flow.sh --build <dir>` moves one run's whole build root. The rule it
qualifies is the one the flow is built around -- one design, one build root,
every artifact at a fixed path under it -- and the rule's reason is that two
runs sharing those paths garble each other's evidence. Moving the root keeps
that reason intact: the run still owns every path it writes, they are simply
somewhere else, and the design's own `build/` and `reports/status/` are not
opened at all.

Three things have to hold for that to be true rather than nearly true, and this
file holds one test each:

* **every stage follows.** Nine stage scripts derive a build root, and all nine
  derive it from `scripts/design.py env`. So the override lives there and
  nowhere else -- the alternative is nine derivations and a run that writes
  half its evidence into the design's own tree. `check` is deliberately NOT
  overridden: what a design *declares* is what no two designs may share, and a
  run that wrote elsewhere for an afternoon has not changed that declaration.
* **it is refused where it would collide**, before either run starts: one root
  named against several designs, and a root that contains this repository.
* **the run's own output is not the tree moving.** `flow.sh` snapshots the
  working tree before and after and (until TODO #156) renamed the run `_moved_` when the two
  disagree. A `--build` root the tree has no ignore rule about would be written
  by the run that is measuring it, so every such run would withdraw numbers
  that nothing was wrong with. The exclusion is lifted out of `flow.sh` here
  rather than retyped -- a copy of a mechanism is not a test of one.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
FLOW_SH = REPO_ROOT / "scripts" / "flow.sh"
DESIGN_PY = REPO_ROOT / "scripts" / "design.py"


def _run(*args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=REPO_ROOT, capture_output=True, text=True,
                          env={**os.environ, **(env or {})})


# ── every stage asks design.py, so design.py is where the override lives ────

def test_env_reports_the_overridden_root_and_check_does_not():
    plain = _run(sys.executable, str(DESIGN_PY), "env", "fir")
    assert plain.returncode == 0, plain.stderr
    assert "DESIGN_BUILD=designs/fir/build" in plain.stdout

    moved = _run(sys.executable, str(DESIGN_PY), "env", "fir",
                 env={"FLOW_BUILD_ROOT": "build/elsewhere"})
    assert moved.returncode == 0, moved.stderr
    assert "DESIGN_BUILD=build/elsewhere" in moved.stdout
    assert "DESIGN_BUILD=designs/fir/build" not in moved.stdout

    # Everything else the block says is about the design and not about this
    # run, so nothing else may move with it.
    def without_build(out: str) -> list[str]:
        return [ln for ln in out.splitlines() if not ln.startswith("DESIGN_BUILD=")]
    assert without_build(plain.stdout) == without_build(moved.stdout)

    # The manifest still says what the manifest says. `check` is what refuses
    # two designs one build root, and an afternoon's run is not a declaration.
    checked = _run(sys.executable, str(DESIGN_PY), "check",
                   env={"FLOW_BUILD_ROOT": "designs/rv32i/build"})
    assert checked.returncode == 0, checked.stdout + checked.stderr


def test_impl_gate_reads_its_inputs_from_the_moved_root():
    """`impl-gate` is `ndf2rtl.py --gate-only`, a Python stage that loads the
    design itself rather than eval'ing `design.py env`. Its `elab` gate once
    read `<top>.elab.ys` from the manifest's root while `gen-rtl.sh` -- the
    `ir` and `verilog` gates before it -- wrote it under `--build`'s, so every
    `--build` run FAILed there over a path (P-0019). The dry run prints each
    gate's command and the brief, and runs nothing."""
    ndf2rtl = REPO_ROOT / "scripts" / "ndf2rtl.py"
    plain = _run(sys.executable, str(ndf2rtl), "--design", "fir", "--dry-run")
    assert plain.returncode == 0, plain.stdout + plain.stderr
    assert "yosys -s designs/fir/build/fir6_top.elab.ys" in plain.stdout

    moved = _run(sys.executable, str(ndf2rtl), "--design", "fir", "--dry-run",
                 env={"FLOW_BUILD_ROOT": "build/elsewhere"})
    assert moved.returncode == 0, moved.stdout + moved.stderr
    assert "yosys -s build/elsewhere/fir6_top.elab.ys" in moved.stdout
    # Nothing it would read or write -- gate, brief, transcript -- is left at
    # the design's own root.
    assert "designs/fir/build" not in moved.stdout
    assert not (REPO_ROOT / "build" / "elsewhere").exists()


# ── the two collisions, refused before anything runs ────────────────────────

def test_one_root_is_refused_for_several_designs():
    r = _run("bash", str(FLOW_SH), "--design", "fir,rv32i", "--build", "/tmp/whatever")
    assert r.returncode != 0
    assert "--build names ONE root" in r.stderr
    # Refused, not half-run: no design got as far as announcing itself.
    assert "NDF → GDS" not in r.stdout


def test_a_root_containing_the_repository_is_refused():
    r = _run("bash", str(FLOW_SH), "--design", "fir", "--build", str(REPO_ROOT.parent))
    assert r.returncode != 0
    assert "contains this repository" in r.stderr


def test_the_repository_itself_is_such_a_root():
    r = _run("bash", str(FLOW_SH), "--design", "fir", "--build", str(REPO_ROOT))
    assert r.returncode != 0
    assert "contains this repository" in r.stderr


# ── the run's record goes with its artifacts, and the design keeps its own ──

def _written_naming(tops, since_ns: int, needle: str) -> list[Path]:
    """Files under `tops` written since `since_ns` whose text names `needle`."""
    out = []
    for top in tops:
        for p in (top.rglob("*") if top.exists() else ()):
            try:
                st = p.stat()
                if p.is_file() and st.st_mtime_ns >= since_ns and st.st_size < 1 << 20 \
                        and needle in p.read_text(errors="replace"):
                    out.append(p)
            except OSError:            # removed by whoever else is writing there
                continue
    return out


# The claim is about this run's own files: nothing it wrote lands under fir's
# build root or status board. Not "nothing changed there" — in a whole-repository
# `pytest -n auto` fir's own suite builds its simulator under that root while
# this test runs (measured at 209f4e7c: `build/sim/obj_dir`, `build/spire`), so
# what this run wrote is told apart by its `--build` root, a fresh tmp path that
# its record names (`invocation`, `design_build`) and nothing else can.
@pytest.mark.xdist_group("fir-build-root")
def test_a_run_writes_under_the_given_root_and_not_under_the_design(tmp_path):
    own_build = REPO_ROOT / "designs" / "fir" / "build"
    own_reports = REPO_ROOT / "designs" / "fir" / "reports" / "status"
    start = time.time_ns() - 1_000_000_000     # mtime granularity, with a margin

    root = tmp_path / "run7"
    r = _run("bash", str(FLOW_SH), "--design", "fir", "--build", str(root),
             "--to", "deps", "--dry-run")
    # Not the exit code: `deps` probes host tools this test does not require.
    # Where the run put itself is the claim.
    assert (root / "flow-logs").is_dir(), r.stdout + r.stderr
    records = list((root / "flow-logs").iterdir())
    assert len(records) == 1, records
    assert (records[0] / "meta.tsv").is_file()

    # The record says where it measured, in the words a reader would type.
    meta = dict(
        line.split("\t", 1) for line in
        (records[0] / "meta.tsv").read_text().splitlines() if "\t" in line)
    assert meta["design_build"] == str(root)

    leaked = _written_naming((own_build, own_reports), start, str(root))
    assert leaked == [], "a --build run wrote under the design's own roots"


# ── the run's own output is not the tree moving ─────────────────────────────

_EXCLUDE = re.compile(r"^TREE_EXCLUDE=\(.*?^esac", re.S | re.M)


def _tree_exclude(build_root: str, flow_build_root: str) -> list[str]:
    """flow.sh's own exclusion list, lifted and asked what it holds."""
    found = _EXCLUDE.search(FLOW_SH.read_text())
    assert found, "no TREE_EXCLUDE block in flow.sh — it was renamed or removed"
    script = ('set -u\nBUILD_ROOT="$1"\nFLOW_BUILD_ROOT="$2"\nCHECKOUT="$3"\n'
              + found.group(0) + '\nprintf "%s\\n" "${TREE_EXCLUDE[@]}"\n')
    r = subprocess.run(["bash", "-c", script, "_", build_root, flow_build_root,
                        str(REPO_ROOT)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.splitlines()


def test_a_default_run_excludes_only_the_status_directory():
    assert _tree_exclude("", "") == [":(exclude)designs/*/reports/status/*"]


def test_an_in_tree_build_root_is_excluded_from_the_tree_identity():
    got = _tree_exclude("/anywhere", "scratch-run")
    assert ":(exclude)scratch-run/*" in got


def test_an_ignored_in_tree_root_is_not_excluded_by_pathspec():
    """`git add -A` skips it already, and in the run's frozen copy a design's
    `build/` is a symlink: an exclude beyond it makes git refuse the whole add,
    and a dirty tree was recorded as clean (every `--hdl` run's root)."""
    assert _tree_exclude("/anywhere", "designs/fir/build/spire") == [
        ":(exclude)designs/*/reports/status/*"]


def test_a_root_outside_the_tree_adds_nothing():
    # `git add -A` never reaches it, and a ../-walk is not a pathspec.
    assert _tree_exclude("/tmp/run7", "../../tmp/run7") == [
        ":(exclude)designs/*/reports/status/*"]


# ── a dry run is offered to a reader who has installed nothing ───────────────

def test_a_dry_run_lists_every_stage_where_deps_would_stop_a_real_run(tmp_path):
    """README's quick start gives `--dry-run` among the commands that need no
    install, and in a fresh clone the design's pyCircuit checkout is not there.
    `deps` is a probe rather than a command, so it runs under `--dry-run` too,
    and its `die` used to end the listing at the first stage (found by the
    release's fresh-clone test, 2026-12-02). The probe still reports what is
    absent; the listing goes on. A real run still stops at `deps`."""
    env = dict(os.environ, PYCIRCUIT_ROOT=str(tmp_path / "no-pyc"))
    env.pop("PYCIRCUIT6_ROOT", None)
    dry = subprocess.run(
        ["bash", str(FLOW_SH), "--design", "fir", "--build", str(tmp_path / "dry"),
         "--to", "rtl", "--dry-run", "--no-report"],
        cwd=REPO_ROOT, env=env, capture_output=True, text=True, timeout=300)
    # stdout and stderr together: the run writes both through its own log
    out = dry.stdout + dry.stderr
    assert "Populate the pin" in out, out
    assert "the dry run goes on" in out, out
    assert "── spec ──" in out and "── rtl ──" in out, out

    real = subprocess.run(
        ["bash", str(FLOW_SH), "--design", "fir", "--build", str(tmp_path / "real"),
         "--to", "spec", "--no-report"],
        cwd=REPO_ROOT, env=env, capture_output=True, text=True, timeout=300)
    out = real.stdout + real.stderr
    assert real.returncode != 0, out
    assert "Populate the pin" in out, out
    assert "── spec ──" not in out, out
