"""`designs/<name>/experiments/` — the shape, and the runner that depends on it.

An experiment is the one thing under `designs/` that this repository does not
gate for existence: a design that never needed one owes no reason for that
(`scripts/design-consistency.py` reports `n/a`, not `pending`). What it does
gate is the shape of the ones that exist, and the reason is mechanical rather
than tidy — `scripts/experiment.py` finds an experiment by that shape and runs
it by it. A directory the gate accepts and the runner cannot run, or the other
way round, is two readings of one convention, which is the failure
`design-consistency.py` exists to catch everywhere else.

So the two halves are tested against each other here:

* the rules, as a function over a directory (`experiment_problems`), which is
  why they were lifted out of `check_design` — a fake repository is a lot of
  scaffolding to ask about a missing `run.sh`;
* the runner, against a fake repository that is real from `experiment.py`'s own
  point of view: `REPO_ROOT` is derived from `__file__`, so the two readers are
  *copied* into it rather than symlinked, which `Path.resolve()` would follow
  straight back here;
* and the claim that on the real tree they agree.

The runner's own contract, held below: the child runs at the repository root
with the design resolved into its environment, its arguments and its exit code
pass through untouched, the log and the `run.tsv` land under the build root, and
**one writer per build root** — a live `flow.sh` run refuses it, and so does a
live experiment, which is the half that was missing until 2026-09-28.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT_PY = REPO_ROOT / "scripts" / "experiment.py"
CONSISTENCY_PY = REPO_ROOT / "scripts" / "design-consistency.py"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module           # dataclasses resolve through sys.modules
    spec.loader.exec_module(module)
    return module


DC = _load("design_consistency_for_experiments", CONSISTENCY_PY)


def _experiment(root: Path, slug: str, *, readme=True, runner=True,
                executable=True, body="exit 0") -> Path:
    one = root / slug
    one.mkdir(parents=True)
    if readme:
        (one / "README.md").write_text(f"# {slug}\n\nThe question.\n")
    if runner:
        script = one / "run.sh"
        script.write_text(f"#!/usr/bin/env bash\n{body}\n")
        script.chmod(0o755 if executable else 0o644)
    return one


# ── the shape ───────────────────────────────────────────────────────────────

def test_a_well_formed_experiment_has_no_problems(tmp_path):
    _experiment(tmp_path, "clock-sweep")
    (tmp_path / "README.md").write_text("# experiments\n")
    assert DC.experiment_problems(tmp_path) == []


def test_an_empty_tree_is_not_a_divergence(tmp_path):
    # `experiments/` with nothing in it is a design that has not run one yet.
    # The gate calls that `pending`; what it must not call it is DIVERGES.
    assert DC.experiment_problems(tmp_path) == []


def test_the_pieces_the_runner_needs_are_each_required(tmp_path):
    _experiment(tmp_path, "no-readme", readme=False)
    _experiment(tmp_path, "no-runner", runner=False)
    _experiment(tmp_path, "not-executable", executable=False)
    found = " ".join(DC.experiment_problems(tmp_path))
    assert "no-readme/README.md" in found
    assert "no-runner/run.sh" in found
    assert "not-executable/run.sh is not executable" in found


def test_a_file_beside_the_experiments_is_a_divergence(tmp_path):
    # Everything but the index README is inside an experiment, because the slug
    # is also a path under the build root and a loose script has no out dir.
    _experiment(tmp_path, "sweep")
    (tmp_path / "README.md").write_text("# experiments\n")
    assert DC.experiment_problems(tmp_path) == []
    (tmp_path / "helper.py").write_text("# stray\n")
    assert any("helper.py" in p for p in DC.experiment_problems(tmp_path))


def test_a_slug_is_lowercase_and_kebab(tmp_path):
    _experiment(tmp_path, "Clock_Sweep")
    assert any("not a lowercase slug" in p for p in DC.experiment_problems(tmp_path))


# ── the runner ──────────────────────────────────────────────────────────────

def _fake_repo(tmp_path: Path, *, body: str) -> tuple[Path, Path]:
    """A repository `experiment.py` believes in: its own copy of both readers."""
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    for one in ("experiment.py", "design.py", "manifest.py"):
        shutil.copy2(REPO_ROOT / "scripts" / one, repo / "scripts" / one)
    # `design.py` reads the stage list out of it, and a symlink is enough: it
    # opens the path and never resolves it.
    (repo / "harness.yaml").symlink_to(REPO_ROOT / "harness.yaml")

    design = repo / "designs" / "probe"
    (design / "ndf").mkdir(parents=True)
    (design / "design.yaml").write_text(
        "design: probe\n"
        "title: a design that exists to be run against\n"
        "ndf: designs/probe/ndf\n"
        "build: designs/probe/build\n"
        "tests: designs/probe/tests\n"
        "flow:\n"
        "  deps: run\n")
    _experiment(design / "experiments", "echo", body=body)
    # A checkout, because the runner reads a frozen copy of one
    # (scripts/src_copy.sh, TODO #156) and that copy is taken from git.
    shutil.copy2(REPO_ROOT / "scripts" / "src_copy.sh", repo / "scripts" / "src_copy.sh")
    (repo / ".gitignore").write_text("build/\n.flow-src/\n")
    git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True,
                                    capture_output=True, text=True)
    git("init", "-q")
    git("add", "-A")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "probe")
    return repo, design


def _run(repo: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(repo / "scripts" / "experiment.py"), *args],
                          cwd=tmp_cwd(repo), capture_output=True, text=True,
                          env={**os.environ, **(env or {})})


def tmp_cwd(repo: Path) -> Path:
    # Deliberately NOT the repo: the runner puts the child at the repository
    # root itself, and running it from elsewhere is what proves that.
    return repo.parent


BODY = """
{
  echo "cwd=$PWD"
  echo "experiment=${EXPERIMENT}"
  echo "design=${EXPERIMENT_DESIGN}"
  echo "dir=${EXPERIMENT_DIR}"
  echo "out=${EXPERIMENT_OUT}"
  echo "build=${DESIGN_BUILD}"
  echo "experiments=${DESIGN_EXPERIMENTS}"
  echo "args=$*"
} > "${EXPERIMENT_OUT}/seen.txt"
echo "the experiment spoke"
exit ${EXIT_WITH:-0}
"""


def test_the_child_gets_the_design_the_paths_and_the_arguments(tmp_path):
    repo, design = _fake_repo(tmp_path, body=BODY)
    out = design / "build" / "experiments" / "echo"

    done = _run(repo, "run", "probe/echo", "--", "--periods", "500,600")
    assert done.returncode == 0, done.stdout + done.stderr

    seen = dict(line.split("=", 1) for line in
                (out / "seen.txt").read_text().splitlines())
    # The child runs at the root of the frozen copy of the repository, never
    # at the caller's cwd and never in the live checkout (TODO #156).
    src = Path(seen["cwd"])
    assert src.parent == repo / ".flow-src", seen["cwd"]
    assert (src / ".flow-src-complete").is_file()
    assert seen["experiment"] == "echo"
    assert seen["design"] == "probe"
    assert seen["dir"] == str(src / "designs" / "probe" / "experiments" / "echo")
    assert seen["out"] == str(out)
    assert seen["build"] == "designs/probe/build"        # resolved, as a stage script sees it
    assert seen["experiments"] == "designs/probe/experiments"
    assert seen["args"] == "--periods 500,600"


def test_the_log_and_the_record_land_under_the_build_root(tmp_path):
    repo, design = _fake_repo(tmp_path, body=BODY)
    out = design / "build" / "experiments" / "echo"

    done = _run(repo, "run", "probe/echo", env={"EXIT_WITH": "7"})
    assert done.returncode == 7, "the experiment's own exit code, not the runner's"
    assert "the experiment spoke" in done.stdout, "the run is streamed while it runs"
    assert "the experiment spoke" in (out / "run.log").read_text()

    record = dict(line.split("\t", 1) for line in (out / "run.tsv").read_text().splitlines()
                  if "\t" in line and not line.startswith("#"))
    assert record["experiment"] == "echo"
    assert record["design"] == "probe"
    assert record["exit"] == "7"
    assert record["out"] == "designs/probe/build/experiments/echo"

    listed = _run(repo, "list")
    assert "probe/echo" in listed.stdout
    assert "exit 7" in listed.stdout, "a failed run is not a run that did not happen"


def test_the_out_dir_follows_a_moved_build_root(tmp_path):
    repo, design = _fake_repo(tmp_path, body=BODY)
    done = _run(repo, "run", "probe/echo", env={"FLOW_BUILD_ROOT": "build/try7"})
    assert done.returncode == 0, done.stdout + done.stderr
    assert (repo / "build" / "try7" / "experiments" / "echo" / "run.log").is_file()
    assert not (design / "build").exists(), (
        "the design's own build root was opened by a run that was told not to")


def _sleeper(tag: str) -> subprocess.Popen:
    """A live process whose /proc cmdline contains `tag`."""
    return subprocess.Popen([sys.executable, "-c", f"import time; time.sleep(60)  # {tag}"])


def test_a_live_flow_run_holds_the_root_and_a_dead_one_does_not(tmp_path):
    repo, design = _fake_repo(tmp_path, body=BODY)
    lock = design / "build" / ".flow.pid"
    lock.parent.mkdir(parents=True)

    holder = _sleeper("flow.sh")
    try:
        lock.write_text(f"{holder.pid}\n")
        held = _run(repo, "run", "probe/echo")
        assert held.returncode != 0
        assert "a flow run" in held.stderr, held.stderr
        assert "--force" in held.stderr

        forced = _run(repo, "run", "probe/echo", "--force")
        assert forced.returncode == 0, forced.stdout + forced.stderr
    finally:
        holder.kill(); holder.wait()

    # A lock left behind by a run that is gone is not a lock, the way it is not
    # one in flow.sh.
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    lock.write_text(f"{dead.pid}\n")
    stale = _run(repo, "run", "probe/echo")
    assert stale.returncode == 0, stale.stdout + stale.stderr


def test_a_pid_that_was_reused_is_not_a_lock(tmp_path):
    """Liveness alone would let any process inherit the lock by pid number.

    flow.sh reads /proc/<pid>/cmdline for its own name rather than sending
    signal 0, and this does the same: the pid below is alive and is not a flow
    run, so it holds nothing.
    """
    repo, design = _fake_repo(tmp_path, body=BODY)
    lock = design / "build" / ".flow.pid"
    lock.parent.mkdir(parents=True)
    other = _sleeper("something-else-entirely")
    try:
        lock.write_text(f"{other.pid}\n")
        done = _run(repo, "run", "probe/echo")
        assert done.returncode == 0, done.stdout + done.stderr
    finally:
        other.kill(); other.wait()


def test_one_experiment_at_a_time_in_a_build_root(tmp_path):
    """The gap that nearly cost a measurement on 2026-09-28.

    Two experiment runs write the same `<build>/pnr/results/.../clk*ps/` and
    `<build>/power/` paths. `flow.sh` has always refused a second run of one
    design; this file refused a flow run and not a second experiment, so the
    only thing standing between two sweeps was one of them asking first.
    """
    repo, design = _fake_repo(tmp_path, body=BODY)
    lock = design / "build" / ".experiment.pid"
    lock.parent.mkdir(parents=True)

    holder = _sleeper("experiment.py")
    try:
        lock.write_text(f"{holder.pid}\n")
        held = _run(repo, "run", "probe/echo")
        assert held.returncode != 0
        assert "another experiment" in held.stderr, held.stderr
    finally:
        holder.kill(); holder.wait()

    # And it is released when the run ends, or the next one inherits a refusal.
    assert _run(repo, "run", "probe/echo").returncode == 0
    assert not lock.exists(), "the lock outlived the run that took it"


FLOW_SH = REPO_ROOT / "scripts" / "flow.sh"


def _flow(build: Path) -> subprocess.CompletedProcess:
    """A flow run that gets as far as the lock and no further than a dry run."""
    return subprocess.run(
        ["bash", str(FLOW_SH), "--design", "fir", "--build", str(build),
         "--dry-run", "--no-report", "rtl"],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=120)


def test_flow_sh_refuses_a_root_a_live_experiment_holds(tmp_path):
    """The other half of the interlock (TODO #116). An experiment refused to
    start under a flow run; the flow did not read the experiment's lock, so a
    run started mid-sweep took the root out from under it."""
    lock = tmp_path / ".experiment.pid"
    holder = _sleeper("experiment.py")
    try:
        lock.write_text(f"{holder.pid}\n")
        held = _flow(tmp_path)
        assert held.returncode != 0
        assert "an experiment" in held.stderr, held.stderr
        assert not (tmp_path / ".flow.pid").exists(), "it took the lock it was refused"
    finally:
        holder.kill(); holder.wait()

    # Once the experiment is gone its lock is not one, and the run clears it.
    stale = _flow(tmp_path)
    assert stale.returncode == 0, stale.stderr
    assert "stale lock" in stale.stderr
    assert not lock.exists()


def test_flow_sh_runs_under_the_experiment_that_called_it(tmp_path):
    """An experiment whose run.sh calls the flow is the root's one writer, not
    a rival: the holder is this run's own ancestor."""
    lock = tmp_path / ".experiment.pid"
    parent = subprocess.Popen(
        [sys.executable, "-c",
         "import subprocess, sys; sys.stdin.read(); "
         f"sys.exit(subprocess.run(['bash', {str(FLOW_SH)!r}, '--design', 'fir', "
         f"'--build', {str(tmp_path)!r}, '--dry-run', '--no-report', 'rtl'], "
         "capture_output=True).returncode)  # experiment.py"],
        cwd=REPO_ROOT, stdin=subprocess.PIPE)
    lock.write_text(f"{parent.pid}\n")
    parent.communicate(b"", timeout=120)
    assert parent.returncode == 0
    assert lock.exists(), "the flow removed a live experiment's lock"


def test_the_lock_is_taken_for_the_duration_and_names_this_process(tmp_path):
    repo, design = _fake_repo(tmp_path, body="""
cat "${DESIGN_BUILD_ABS:-$PWD/designs/probe/build}/.experiment.pid" > "${EXPERIMENT_OUT}/held.txt" 2>/dev/null || true
echo held
""")
    done = _run(repo, "run", "probe/echo")
    assert done.returncode == 0, done.stdout + done.stderr
    seen = (design / "build" / "experiments" / "echo" / "held.txt").read_text().strip()
    assert seen.isdigit(), f"no pid was written while the run was in flight: {seen!r}"
    assert not (design / "build" / ".experiment.pid").exists()


def test_an_unknown_experiment_says_what_there_is(tmp_path):
    repo, _ = _fake_repo(tmp_path, body=BODY)
    done = _run(repo, "run", "probe/nope")
    assert done.returncode != 0
    assert "probe/echo" in done.stderr, "the error names what exists"


# ── the two halves, on the real tree ────────────────────────────────────────

def test_every_experiment_the_runner_finds_is_one_the_gate_accepts():
    EX = _load("experiment_runner", EXPERIMENT_PY)
    for exp in EX.every():
        root = REPO_ROOT / exp.dir
        assert (root / "run.sh").is_file(), f"{exp.ref} has no run.sh"
        assert os.access(root / "run.sh", os.X_OK), f"{exp.ref}/run.sh is not executable"
        assert DC.experiment_problems(root.parent) == [], (
            f"{exp.design}'s experiments tree diverges: "
            f"{DC.experiment_problems(root.parent)}")
