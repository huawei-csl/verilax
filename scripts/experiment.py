#!/usr/bin/env python3
"""The experiments a design has been put through — the index, and the runner.

    scripts/experiment.py list                     # every experiment, and when it last ran
    scripts/experiment.py list --design fir        # one design's
    scripts/experiment.py show fir/clock-sweep     # its question, and its last run
    scripts/experiment.py run fir/clock-sweep      # run it
    scripts/experiment.py run clock-sweep -- --periods 500,600   # arguments pass through

An **experiment** is a run the design is not for. The flow measures a design at
the numbers it is FOR — `designs/<name>/pnr/constraint.sdc`'s period, the
manifest's `vt:`, the corner every figure is quoted against — and stops there,
deliberately: `flow_report.py` reads `pnr.txt` and only `pnr.txt`, so an
exploration can never become the design's headline number. What was missing was
anywhere to keep the exploration itself. `scripts/flow.sh --build /tmp/try7`
already names the case ("an experiment, a branch measured beside main, a run
somebody wants to keep") and leaves the question, the script and the answer
wherever the person who ran it happened to put them (TODO #105).

`designs/<name>/experiments/<slug>/` is that place, and it holds three things:

    README.md    the question, the method, and the result it recorded
    run.sh       what this file runs — every path repo-relative, cwd the repo
    <whatever>   the experiment's own helpers: a collector, a plotting script

**The tree keeps the question and the answer; the build root keeps the
evidence.** Everything a run generates goes to `<build>/experiments/<slug>/`,
inside the build root the design already owns exclusively and already
gitignores — so a rerun overwrites its own evidence and never the tree, and the
conclusion survives in the README where a reader can find it without rerunning
anything. That is the same split `designs/README.md` draws between a design and
its `build/`, applied one level down.

**One writer per build root.** An experiment writes the paths a flow run writes
— `<build>/pnr/results/…`, `<build>/power/` — so `run` refuses to start while
either a `flow.sh` run or another experiment holds that root, and takes
`<build>/.experiment.pid` for its own duration. Both checks read
`/proc/<pid>/cmdline` rather than sending signal 0, the way `flow.sh` does, so a
pid that has been reused holds nothing. `flow.sh` reads the same lock back and
refuses to start under a live experiment, unless the experiment is its own
ancestor — a `run.sh` that calls the flow. `--force` runs without taking a lock:
that flag is already a statement that the caller knows what else is in the root.

**An experiment is not a stage.** It has no row in `harness.yaml`, no row in any
design's `flow:` table, and no verdict in any report. A stage is something every
design must answer for; an experiment is a question one person had once, and the
honest state for a design that never had it is not `n/a` with a reason — it is
an empty directory, or no directory at all. What IS checked is the shape of the
ones that exist: `scripts/design-consistency.py` gates it, because a directory
this file cannot run is a directory nobody reruns.

Stdlib only, single file, no repository imports beyond `design.py` itself — the
same contract `scripts/design.py` and `scripts/design-consistency.py` keep.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_design_module():
    """`scripts/design.py` as a module — the manifest reader, not a second copy."""
    script = REPO_ROOT / "scripts" / "design.py"
    spec = importlib.util.spec_from_file_location("design_manifest", script)
    if spec is None or spec.loader is None:          # pragma: no cover - install error
        raise SystemExit(f"experiment: cannot load {script}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module                  # dataclasses resolve through sys.modules
    spec.loader.exec_module(module)
    return module


DM = _load_design_module()

RUNNER = "run.sh"
LOCK_FILE = ".experiment.pid"
DESCRIPTION = "README.md"
META = "run.tsv"
LOG = "run.log"


# ---------------------------------------------------------------- discovery

@dataclass
class Experiment:
    design: str
    slug: str
    dir: str                      # repo-relative, the source tree
    out: str                      # repo-relative, under the design's build root

    @property
    def ref(self) -> str:
        return f"{self.design}/{self.slug}"

    @property
    def runner(self) -> str:
        return f"{self.dir}/{RUNNER}"

    @property
    def title(self) -> str:
        """The README's first heading — one line, and the whole of `list`'s right column."""
        readme = REPO_ROOT / self.dir / DESCRIPTION
        if not readme.is_file():
            return "(no README.md)"
        for line in readme.read_text().splitlines():
            if line.startswith("# "):
                return line[2:].strip()
        return "(no heading in README.md)"

    def last_run(self) -> dict[str, str]:
        """The `run.tsv` the last run left under the build root, or nothing."""
        meta = REPO_ROOT / self.out / META
        if not meta.is_file():
            return {}
        out = {}
        for line in meta.read_text().splitlines():
            if line.startswith("#") or "\t" not in line:
                continue
            key, _, value = line.partition("\t")
            out[key] = value
        return out


def _build_root(design) -> str:
    """Where this run builds — the manifest's `build:`, unless the flow moved it.

    `scripts/flow.sh --build` moves a whole run's root and every stage follows
    it through `design.py env`. An experiment writes beside those stages and
    runs them, so it follows the same override: the alternative is an
    experiment whose own output lands in the design's tree while the pnr it
    just invoked wrote somewhere else.
    """
    return os.environ.get("FLOW_BUILD_ROOT") or design.build


def for_design(name: str) -> list[Experiment]:
    """One design's experiments, by the canonical shape and nothing declared."""
    d = DM.load(name)
    build = _build_root(d)
    root = REPO_ROOT / d.experiments
    if not root.is_dir():
        return []
    return [
        Experiment(design=name, slug=one.name,
                   dir=f"{d.experiments}/{one.name}",
                   out=f"{build}/experiments/{one.name}")
        for one in sorted(root.iterdir())
        if one.is_dir() and one.name != "__pycache__"
    ]


def every() -> list[Experiment]:
    out: list[Experiment] = []
    for name in DM.known_designs():
        out.extend(for_design(name))
    return out


def resolve(ref: str) -> Experiment:
    """`<design>/<slug>`, or a bare `<slug>` when exactly one design has it."""
    found = every()
    if "/" in ref:
        design, _, slug = ref.partition("/")
        match = [e for e in found if e.design == design and e.slug == slug]
    else:
        match = [e for e in found if e.slug == ref]
    if len(match) == 1:
        return match[0]
    if not match:
        have = ", ".join(e.ref for e in found) or "none"
        raise SystemExit(
            f"experiment: no experiment {ref!r}\n"
            f"  there are: {have}\n"
            f"  an experiment is designs/<name>/experiments/<slug>/ — see "
            f"`scripts/design-consistency.py rules`")
    raise SystemExit(
        f"experiment: {ref!r} is ambiguous — {', '.join(e.ref for e in match)}\n"
        f"  name the design as well: <design>/<slug>")


# ---------------------------------------------------------------- running

def _held_by(lock: Path, needle: str) -> str:
    """The pid holding `lock`, if it is alive AND still the process that took it.

    Liveness alone is not enough and `flow.sh` already knows it: that script
    checks `/proc/<pid>/cmdline` for its own name rather than sending signal 0,
    because a pid outlives its process and the next thing to get that number
    would inherit the lock. Same check here, same reason — a stale lock is not a
    refusal, and neither is a pid that now belongs to somebody's editor.
    """
    try:
        pid = int(lock.read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return ""
    try:
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:                                   # no such process
        return ""
    if needle.encode() not in cmdline:                # the pid was reused
        return ""
    return str(pid)


def _locks(build: str) -> list[str]:
    """Whoever is already writing this build root — a flow run, or an experiment.

    One writer per build root is the invariant `--design` exists to hold, and an
    experiment writes the same paths a run does: `<build>/pnr/results/...` and
    `<build>/power/`. `flow.sh` has enforced it against itself since the
    beginning; this file did not enforce it at all until 2026-09-28, when two
    experiment runs came within one courtesy message of interleaving their P&R.

    The root and not the design: `--build` moves the lock with everything else,
    so a run measuring elsewhere is not one this collides with.
    """
    out = []
    for name, needle, what in ((".flow.pid", "flow.sh", "a flow run"),
                               (LOCK_FILE, "experiment.py", "another experiment")):
        lock = REPO_ROOT / build / name
        pid = _held_by(lock, needle)
        if pid:
            out.append(f"{what} (pid {pid}) holds {lock.relative_to(REPO_ROOT)}")
    return out


def _frozen_copy(build: str) -> Path:
    """The copy of this checkout an experiment reads, with its output roots linked.

    `scripts/src_copy.sh` takes it and links every ignored path; the build root
    and the top-level build/ are linked explicitly, so a root no run has written
    yet is a link into the checkout and not a directory that dies with the copy.
    A failure is fatal: an experiment that silently read the live tree would be
    the very thing the copy exists to stop.
    """
    tool = REPO_ROOT / "scripts" / "src_copy.sh"
    try:
        src = Path(subprocess.run(["bash", str(tool), str(REPO_ROOT)], check=True,
                                  capture_output=True, text=True).stdout.strip())
        links = ["build"] + ([build] if not (build.startswith("/") or build.startswith("..")) else [])
        subprocess.run(["bash", str(tool), "--link", str(REPO_ROOT), str(src), *links],
                       check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as err:
        raise SystemExit(f"experiment: could not take the frozen copy this run reads:\n{err.stderr}")
    return src


def _provenance(root: Path = REPO_ROOT) -> dict[str, str]:
    def git(*args: str) -> str:
        try:
            return subprocess.run(["git", "-C", str(root), *args],
                                  capture_output=True, text=True, timeout=10
                                  ).stdout.strip()
        except (OSError, subprocess.SubprocessError):       # pragma: no cover
            return "?"
    return {
        "repo": git("describe", "--always", "--dirty") or "?",
        "branch": git("rev-parse", "--abbrev-ref", "HEAD") or "?",
        "host": os.uname().nodename,
    }


def cmd_run(args) -> int:
    exp = resolve(args.experiment)
    design = DM.load(exp.design)

    runner = REPO_ROOT / exp.runner
    if not runner.is_file():
        raise SystemExit(f"experiment: {exp.runner} does not exist — an experiment is "
                         f"a directory carrying {DESCRIPTION} and {RUNNER}")
    if not os.access(runner, os.X_OK):
        raise SystemExit(f"experiment: {exp.runner} is not executable — "
                         f"`chmod +x {exp.runner}`")

    build = _build_root(design)
    held = _locks(build)
    if held and not args.force:
        raise SystemExit(
            "experiment: " + "; ".join(held) + "\n"
            f"  it writes under {build} and so does this — one writer per build\n"
            f"  root, which is what that lock is for. Wait for it, or --force if you\n"
            f"  know the two do not share a path.")

    out = REPO_ROOT / exp.out
    out.mkdir(parents=True, exist_ok=True)

    # Take the lock before the first byte is written, and drop it however this
    # exits. `--force` runs without taking one: it is already a statement that
    # the caller knows what else is in the root, and writing a lock in that case
    # would evict a holder this run has just agreed to coexist with.
    lock = REPO_ROOT / build / LOCK_FILE
    lock.parent.mkdir(parents=True, exist_ok=True)
    took_lock = not args.force
    if took_lock:
        lock.write_text(f"{os.getpid()}\n")

    # The tree the child reads: a frozen copy, as a flow run's is (TODO #156,
    # scripts/src_copy.sh). An experiment runs for hours in the main checkout
    # while peers land there; reading the copy, it measures the tree it started
    # from, and `wt.sh land` need not wait for it. Its output still reaches the
    # build root, which the copy holds as a link to the checkout's.
    src = _frozen_copy(build)

    # The child gets the design resolved, the way every stage script does, plus
    # where it is and where it writes. `run.sh` therefore derives no path of its
    # own -- the same reason the stage scripts eval `design.py env`.
    env = dict(os.environ)
    for line in subprocess.run([sys.executable, str(src / "scripts" / "design.py"),
                                "env", exp.design], capture_output=True, text=True,
                               check=True).stdout.splitlines():
        key, _, value = line.partition("=")
        env[key] = shlex.split(value)[0] if value else ""
    env.update({
        "EXPERIMENT": exp.slug,
        "EXPERIMENT_DESIGN": exp.design,
        "EXPERIMENT_DIR": str(src / exp.dir),
        "EXPERIMENT_OUT": str(out),
        "REPO_DIR": str(src),
        # A run.sh that calls flow.sh: that run is already in a copy, and its
        # record names the checkout, not the copy, as its repository.
        "FLOW_SRC_ROOT": str(src),
        "FLOW_CHECKOUT": str(REPO_ROOT),
    })

    argv = [str(src / exp.runner), *args.rest]
    prov = _provenance(src)
    started = datetime.now(timezone.utc).astimezone()
    print(f"\033[36m[experiment]\033[0m {exp.ref} — {exp.title}")
    print(f"\033[36m[experiment]\033[0m run  {' '.join(shlex.quote(a) for a in argv)}")
    print(f"\033[36m[experiment]\033[0m out  {exp.out}")

    t0 = time.monotonic()
    log = out / LOG
    # Streamed and teed: an experiment is long, and a log you can only read
    # afterwards is a log you watch nothing with.
    with log.open("w") as handle:
        handle.write(f"# {exp.ref} — {' '.join(argv)}\n")
        handle.write(f"# started {started.isoformat(timespec='seconds')} "
                     f"· {prov['repo']} · {prov['host']}\n")
        handle.flush()
        proc = subprocess.Popen(argv, cwd=src, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, bufsize=1)
        assert proc.stdout is not None
        for line in proc.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()
            handle.write(line)
        rc = proc.wait()
    seconds = round(time.monotonic() - t0, 1)

    with (out / META).open("w") as handle:
        handle.write(f"# {exp.ref}, by scripts/experiment.py. key<TAB>value, the shape\n")
        handle.write(f"# pnr.txt, area.txt and power.txt already use.\n#\n")
        for key, value in (
            ("experiment", exp.slug), ("design", exp.design),
            ("source", exp.dir), ("out", exp.out),
            ("argv", " ".join(argv[1:])),
            ("started", started.isoformat(timespec="seconds")),
            ("seconds", str(seconds)), ("exit", str(rc)),
            ("repo", prov["repo"]), ("branch", prov["branch"]), ("host", prov["host"]),
            ("src", str(src)),
        ):
            handle.write(f"{key}\t{value}\n")

    if took_lock:
        try:
            if _held_by(lock, "experiment.py") == str(os.getpid()):
                lock.unlink()
        except OSError:                               # pragma: no cover - raced
            pass

    mark = "\033[32m[experiment]\033[0m" if rc == 0 else "\033[31m[experiment]\033[0m"
    print(f"{mark} exit {rc} in {seconds}s — {exp.out}/{LOG}")
    if rc == 0:
        print(f"\033[36m[experiment]\033[0m record what it answered in {exp.dir}/{DESCRIPTION} "
              f"— the build root is wiped by the next run")
    return rc


# ---------------------------------------------------------------- reading

def cmd_list(args) -> int:
    found = for_design(args.design) if args.design else every()
    if not found:
        where = f"designs/{args.design}/experiments" if args.design else "any design"
        print(f"no experiments under {where}.")
        print("an experiment is designs/<name>/experiments/<slug>/, carrying "
              "README.md and run.sh")
        return 0
    width = max(len(e.ref) for e in found)
    for exp in found:
        last = exp.last_run()
        when = last.get("started", "")[:10]
        rc = last.get("exit")
        state = "never run" if not last else (
            f"ran {when}" if rc == "0" else f"ran {when}, exit {rc}")
        print(f"  {exp.ref:<{width}}  {exp.title}")
        print(f"  {'':<{width}}  {state} · {exp.dir}")
    return 0


def cmd_show(args) -> int:
    exp = resolve(args.experiment)
    print(f"{exp.ref} — {exp.title}")
    print(f"  source   {exp.dir}")
    print(f"  runner   {exp.runner}")
    print(f"  out      {exp.out}")
    last = exp.last_run()
    if last:
        print("  last run")
        for key in ("started", "seconds", "exit", "argv", "repo", "host"):
            if last.get(key):
                print(f"    {key:<9}{last[key]}")
    else:
        print(f"  last run never — `scripts/experiment.py run {exp.ref}`")

    out = REPO_ROOT / exp.out
    if out.is_dir():
        files = sorted(one for one in out.iterdir())
        if files:
            print(f"  evidence under {exp.out}")
            width = max(len(one.name) for one in files[:20]) + 2
            for one in files[:20]:
                size = "dir" if one.is_dir() else f"{one.stat().st_size} B"
                print(f"    {one.name:<{width}}{size}")
            if len(files) > 20:
                print(f"    … {len(files) - 20} more")

    readme = REPO_ROOT / exp.dir / DESCRIPTION
    if readme.is_file() and not args.quiet:
        print()
        print(readme.read_text().rstrip())
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="experiment.py", description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("list", help="every experiment, and when it last ran")
    p.add_argument("--design", help="only this design's")

    p = sub.add_parser("show", help="one experiment's question, and its last run")
    p.add_argument("experiment")
    p.add_argument("-q", "--quiet", action="store_true", help="skip the README body")

    p = sub.add_parser("run", help="run one experiment")
    p.add_argument("experiment")
    p.add_argument("--force", action="store_true",
                   help="run although a flow run holds the build root's lock")
    # `nargs="*"` and not `REMAINDER`: REMAINDER swallows this parser's own
    # flags the moment they follow the experiment's name, so `run <ref> --force`
    # silently passed --force to the experiment and ran against a held lock.
    p.add_argument("rest", nargs="*", metavar="-- ARG",
                   help="arguments after -- go to the experiment's run.sh")

    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 2
    if getattr(args, "rest", None) and args.rest and args.rest[0] == "--":
        args.rest = args.rest[1:]
    return {"list": cmd_list, "show": cmd_show, "run": cmd_run}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
