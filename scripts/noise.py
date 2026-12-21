#!/usr/bin/env python3
"""A design's measured noise floor — and whether a change is above it.

    scripts/noise.py measure --design fir10ghz --stage synth --n 8   # 8 seeded synth runs
    scripts/noise.py measure --design fir10ghz --stage pnr --n 4     # 4 seeded P&R runs
    scripts/noise.py record  --design fir10ghz                       # -> designs/fir10ghz/noise.yaml
    scripts/noise.py show    [--design fir10ghz]                     # every design's floor, or "unmeasured"
    scripts/noise.py compare --design fir10ghz --stage pnr --metric fmax_mhz 8917.12 8950.0
    scripts/noise.py closure --design fir10ghz --record <build>/pnr/pnr.txt  # closes outside the floor?
    scripts/noise.py ab --design fir10ghz --a <build A> --b <build B> [--block mac_cell] [--n 4]
    scripts/noise.py objective --design fir10ghz --a <build A> --b <build B>  # two routed runs, scored

**Why.** On provably identical logic with only the names permuted, a mapper's
delay and area move. A step that "gains" less than that has measured the tool,
not the change, and an agent iterating on a design will keep such a step as
readily as a real one. The floor is measured per design, because how far a
netlist moves depends on the netlist: a regular, hand-structured datapath maps
nearly the same under any order, a control-heavy one does not
(docs/ndf-harness/20-behavior/noise.md, HAR-NOISE-*).

**How the logic stays identical.** `hdl/scripts/synth.sh --scramble-seed <k>` and
`hdl/scripts/pnr.sh --scramble-seed <k>` give every wire and cell that is not a
port a seeded random name (`yosys rename -scramble-name`) and re-sort the design
by the new names (`yosys sort`). No cell, connection or port changes; only the
order abc, the optimiser, the placer and the router walk the design in. A seeded
run writes beside the design's own run and never over it: `synth.sh` under
`<build>/noise/synth/s<k>/`, `pnr.sh` as ORFS variant `noise-s<k>` with its
record in `<build>/pnr/pnr-noise-s<k>.txt`. A design whose sources ORFS reads
itself through slang (the PULP four) is permuted inside that read, at ORFS's
canonicalize hook, and its `synth` sample is ORFS's own synthesis, recorded
under the same `noise/synth/s<k>/` (docs/ndf-harness D-0055).

**The floor.** For each metric, the spread (max − min) over the seeds, and never
less than one unit of the last digit the record prints: a figure printed to two
decimals cannot show a smaller move. A delta between two runs whose size is at
most the floor is **within noise**. N samples' range underestimates the true one,
so the floor is a lower bound on the noise and a delta above it is not proof of
a gain either; `ab` compares two sets of samples for that.

**What is tracked.** `measure` only runs tools; the samples are the seeded runs'
own records in the build root, which is ignored. `record` reads them and writes
`designs/<name>/noise.yaml` in the checkout it runs from, with the commit the
samples were measured at. `flow_report.py` reads that file and puts the floor
beside the synth and pnr figures it quotes.

**A/B before a long run.** `ab` runs N seeds of `synth.sh` (one module with
`--block`, else the whole design) on two build roots that already hold their
emitted RTL — main's and a worktree's, say — and says per metric whether B's
samples are separated from A's by more than the floor or overlap them. Minutes,
where the full flow is hours.

**Scored on the tree's objective.** A design whose tree states a
`kind=objective` clause (FMT-OBJ-001) trades its figures at the rates that
clause gives, and the score is what an A/B is judged on, not each figure alone
(HAR-OBJ-002). `ab` adds a row scoring each seed on the rated figures synthesis
measures, and says which it cannot; `objective` scores two finished builds
from their `pnr.txt` and `power.txt` against the floor the rates make of each
figure's own.

Stdlib only; the design is read through `scripts/design.py env`, the objective
through `scripts/ndf.py`, its one reader.
"""
from __future__ import annotations

import argparse
import math
import re
import shlex
import statistics
import subprocess
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
NOISE_FILE = "noise.yaml"

# What each stage's record states that a name permutation can move, and which way
# is better. Only figures with enough printed digits to show a move are listed:
# synth's `wns_ns` prints two decimals (10 ps at a 113 ps clock), so its delay is
# read from `arrival_ns`, the critical path's arrival, printed to four.
METRICS: dict[str, dict[str, str]] = {
    "synth": {"area_um2": "lower", "arrival_ns": "lower", "cells": "lower"},
    # setup_slack_ns is the deciding corner's (TT); setup_slack_ns_ss the slow
    # corner's, which is reported beside it and decides nothing (pnr.sh
    # REPORT_CORNERS). Each has its own floor: the two corners' slacks need not
    # move together when the names move.
    "pnr": {"design_area_um2": "lower", "setup_slack_ns": "higher", "fmax_mhz": "higher",
            "setup_slack_ns_ss": "higher"},
}
UNITS = {"area_um2": "µm²", "design_area_um2": "µm²", "arrival_ns": "ns",
         "setup_slack_ns": "ns", "setup_slack_ns_ss": "ns", "fmax_mhz": "MHz", "cells": "cells"}
# A slack crosses zero, so a percentage of it is meaningless; its floor is in ns.
NO_PCT = {"setup_slack_ns", "setup_slack_ns_ss"}


# ---------------------------------------------------------------- records

def read_record(path: Path) -> dict[str, str]:
    """The `key<TAB>value` lines of an area.txt or pnr.txt; comments skipped."""
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for line in path.read_text(errors="replace").splitlines():
        if line.startswith("#") or "\t" not in line:
            continue
        key, _, rest = line.partition("\t")
        out.setdefault(key, rest.split("\t")[0])   # first wins: the per-module table comes last
    return out


def _decimals(text: str) -> int:
    return len(text.split(".", 1)[1]) if "." in text else 0


@dataclass
class Sample:
    seed: int
    path: Path
    values: dict[str, str]          # metric -> the string the record printed


def clock_tag(clock_ns: str | None) -> str:
    """pnr.sh's variant tag for `--clock-ns`, `clk<ps>ps_`, or "" for the design's
    own clock. A sample taken at an exploratory clock is `pnr-clk<ps>ps_noise-s<n>`
    (pnr.sh orders the clock's tag before the seed's)."""
    if not clock_ns:
        return ""
    try:
        ps = round(float(clock_ns) * 1000)
    except ValueError:
        raise SystemExit(f"noise: --clock-ns wants nanoseconds, got {clock_ns!r}")
    if ps <= 0:
        raise SystemExit(f"noise: --clock-ns {clock_ns} is no period")
    return f"clk{ps}ps_"


def sample_paths(build: Path, stage: str, block: str = "", clock: str = "") -> dict[int, Path]:
    """Every seeded record of a stage under a build root, by seed. `clock` is a
    `clock_tag()`: the pnr samples taken at that exploratory clock, never mixed
    with those at the design's own."""
    if stage == "synth":
        base = build / "noise" / "synth" / (f"blocks/{block}" if block else "")
        found = {}
        for d in base.glob("s*") if base.is_dir() else []:
            m = re.fullmatch(r"s(\d+)", d.name)
            if m and (d / "area.txt").is_file():
                found[int(m.group(1))] = d / "area.txt"
        return found
    if stage == "pnr":
        found = {}
        for p in (build / "pnr").glob(f"pnr-{clock}noise-s*.txt") if (build / "pnr").is_dir() else []:
            m = re.fullmatch(rf"pnr-{re.escape(clock)}noise-s(\d+)\.txt", p.name)
            if m:
                found[int(m.group(1))] = p
        return found
    raise SystemExit(f"noise: unknown stage {stage!r} (synth or pnr)")


def read_samples(build: Path, stage: str, block: str = "",
                 seeds: list[int] | None = None, clock: str = "") -> list[Sample]:
    out = []
    for seed, path in sorted(sample_paths(build, stage, block, clock).items()):
        if seeds is not None and seed not in seeds:
            continue
        rec = read_record(path)
        vals = {m: rec[m] for m in METRICS[stage] if rec.get(m) not in (None, "", "—", "?")}
        out.append(Sample(seed, path, vals))
    return out


# ---------------------------------------------------------------- the floor

@dataclass
class Floor:
    metric: str
    samples: list[float]
    resolution: float
    floor: float
    median: float

    @property
    def spread(self) -> float:
        return max(self.samples) - min(self.samples)

    @property
    def floor_pct(self) -> float | None:
        if self.metric in NO_PCT or self.median == 0:
            return None
        return 100.0 * self.floor / abs(self.median)


def floor_of(metric: str, printed: list[str]) -> Floor:
    """The floor of one metric over its printed samples (HAR-NOISE-002)."""
    vals = [float(v) for v in printed]
    resolution = 10.0 ** -max(_decimals(v) for v in printed)
    spread = max(vals) - min(vals)
    return Floor(metric, vals, resolution, max(spread, resolution), statistics.median(vals))


def floors(samples: list[Sample], stage: str) -> dict[str, Floor]:
    out = {}
    for metric in METRICS[stage]:
        printed = [s.values[metric] for s in samples if metric in s.values]
        if len(printed) >= 2:
            out[metric] = floor_of(metric, printed)
    return out


# ---------------------------------------------------------------- noise.yaml
# A fixed, small shape, written and read here: maps of maps of scalars and flow
# lists, two-space indents. Stdlib only, like design.py, so no YAML library.

def _fmt(x: float) -> str:
    s = f"{x:.6f}".rstrip("0").rstrip(".")
    return s if s not in ("-0", "") else "0"


def dump_yaml(data: dict, indent: int = 0) -> list[str]:
    out = []
    for k, v in data.items():
        pad = "  " * indent
        if isinstance(v, dict):
            out.append(f"{pad}{k}:")
            out.extend(dump_yaml(v, indent + 1))
        elif isinstance(v, list):
            out.append(f"{pad}{k}: [{', '.join(str(x) for x in v)}]")
        else:
            # A string with a space is quoted, as build_section writes it, so a
            # section read back by load_yaml (which strips the quotes) and kept
            # by `record` is written out the way it was read in.
            if isinstance(v, str) and " " in v and v[:1] not in "\"'":
                v = f'"{v}"'
            out.append(f"{pad}{k}: {v}")
    return out


def _scalar(text: str):
    text = text.strip()
    if text.startswith("[") and text.endswith("]"):
        return [_scalar(x) for x in text[1:-1].split(",") if x.strip()]
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        return text


def load_yaml(text: str) -> dict:
    root: dict = {}
    stack: list[tuple[int, dict]] = [(-1, root)]
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split(" #", 1)[0].rstrip() if not raw.lstrip().startswith("#") else ""
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        key, sep, rest = line.strip().partition(":")
        if not sep:
            raise ValueError(f"line {n}: expected `key: value`, got {raw!r}")
        while stack[-1][0] >= indent:
            stack.pop()
        parent = stack[-1][1]
        if rest.strip():
            parent[key] = _scalar(rest)
        else:
            parent[key] = {}
            stack.append((indent, parent[key]))
    return root


def noise_path(design_dir: Path) -> Path:
    return design_dir / NOISE_FILE


def load_noise(design_dir: Path) -> dict:
    """designs/<name>/noise.yaml as a dict; {} when the design has none."""
    p = noise_path(design_dir)
    if not p.is_file():
        return {}
    return load_yaml(p.read_text(encoding="utf-8"))


def stage_floor(noise: dict, stage: str, metric: str) -> float | None:
    try:
        return float(noise[stage][metric]["floor"])
    except (KeyError, TypeError, ValueError):
        return None


def within(noise: dict, stage: str, metric: str, a: float, b: float) -> bool | None:
    """True when |b − a| is at most the floor; None when there is no floor."""
    f = stage_floor(noise, stage, metric)
    if f is None:
        return None
    return abs(b - a) <= f + 1e-12


def describe(noise: dict, stage: str) -> str:
    """One line for a report: the stage's floor per metric, or ''."""
    sec = noise.get(stage) if isinstance(noise, dict) else None
    if not isinstance(sec, dict):
        return ""
    bits = []
    for metric in METRICS.get(stage, {}):
        m = sec.get(metric)
        if not isinstance(m, dict) or "floor" not in m:
            continue
        pct = f" ({m['floor_pct']} %)" if "floor_pct" in m else ""
        bits.append(f"{metric} ±{m['floor']} {UNITS.get(metric, '')}{pct}".replace("  ", " "))
    if not bits:
        return ""
    seeds = sec.get("seeds", [])
    n = len(seeds) if isinstance(seeds, list) else "?"
    return (f"{', '.join(bits)} — spread over {n} name permutations at "
            f"`{sec.get('commit', '?')}` ({sec.get('measured', '?')})")


# ---------------------------------------------------------------- commands

def _design_env(name: str) -> dict[str, str]:
    """`scripts/design.py env <name>` as a dict — the same eval every stage does."""
    out = subprocess.run([sys.executable, str(REPO_ROOT / "scripts" / "design.py"), "env", name],
                         capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit(f"noise: no design manifest for {name!r} — scripts/design.py list")
    env = {}
    for line in out.stdout.splitlines():
        m = re.match(r"(?:export\s+)?([A-Z_][A-Z0-9_]*)=(.*)$", line.strip())
        if m:
            words = shlex.split(m.group(2))
            env[m.group(1)] = words[0] if words else ""
    return env


def _paths(design: str, build: str | None) -> tuple[Path, Path, dict[str, str]]:
    env = _design_env(design)
    design_dir = REPO_ROOT / env.get("DESIGN_DIR", f"designs/{design}")
    b = Path(build).resolve() if build else REPO_ROOT / env["DESIGN_BUILD"]
    return design_dir, b, env


def _seeds(args) -> list[int]:
    if args.seeds:
        seeds = [int(x) for x in args.seeds.split(",") if x.strip()]
    else:
        seeds = list(range(1, args.n + 1))
    if any(s <= 0 for s in seeds):
        raise SystemExit("noise: seeds are positive integers (yosys refuses 0)")
    return seeds


def _run_seed(stage: str, design: str, build: Path, seed: int, block: str, default_build: Path,
              extra: list[str], clock_ns: str | None = None) -> int:
    if stage == "synth":
        cmd = ["bash", str(REPO_ROOT / "hdl/scripts/synth.sh"), "--design", design,
               "--scramble-seed", str(seed)]
        if build != default_build:
            cmd += ["--out-dir", str(build)]
        if block:
            cmd += ["--block", block]
    else:
        if build != default_build:
            raise SystemExit("noise: pnr samples are taken in the design's own build root "
                             "(pnr.sh has no --out-dir); run from the checkout that owns it")
        if block:
            raise SystemExit("noise: --block is a synth-only A/B instrument")
        cmd = ["bash", str(REPO_ROOT / "hdl/scripts/pnr.sh"), "--design", design,
               "--scramble-seed", str(seed)]
        if clock_ns:
            cmd += ["--clock-ns", clock_ns]
    cmd += extra
    print(f"[noise] {stage} seed {seed}: {' '.join(cmd[1:])}", flush=True)
    return subprocess.run(cmd, cwd=REPO_ROOT).returncode


def cmd_measure(args) -> int:
    _, build, _ = _paths(args.design, args.build)
    _, default_build, _ = _paths(args.design, None)
    seeds = _seeds(args)
    if args.clock_ns and args.stage != "pnr":
        raise SystemExit("noise: --clock-ns samples pnr at an exploratory clock; synth's has none")
    clock = clock_tag(args.clock_ns)
    failed = []
    for seed in seeds:
        rc = _run_seed(args.stage, args.design, build, seed, args.block or "", default_build,
                       args.extra, args.clock_ns)
        # pnr's exit 2 is PARTIAL: routed, and the record written, but not closed. A
        # sample that misses timing is still a sample -- its slack is the measurement,
        # and a floor that left out the seeds that do not close would be too small.
        if rc == 2 and args.stage == "pnr" and seed in sample_paths(build, "pnr", clock=clock):
            print(f"[noise] seed {seed}: routed, not closed (exit 2) — kept as a sample")
        elif rc != 0:
            failed.append((seed, rc))
            print(f"[noise] seed {seed} exited {rc}", file=sys.stderr)
    samples = read_samples(build, args.stage, args.block or "", seeds, clock)
    _print_floors(args.stage, samples)
    if failed:
        print(f"[noise] {len(failed)} of {len(seeds)} seeds failed: "
              f"{', '.join(f's{s} (exit {rc})' for s, rc in failed)}", file=sys.stderr)
        return 1
    return 0


def _print_floors(stage: str, samples: list[Sample]) -> None:
    fl = floors(samples, stage)
    print(f"[noise] {stage}: {len(samples)} samples (seeds "
          f"{', '.join(str(s.seed) for s in samples) or 'none'})")
    for metric, f in fl.items():
        pct = f" = {f.floor_pct:.3f} % of the median" if f.floor_pct is not None else ""
        print(f"  {metric:16s} min {_fmt(min(f.samples))}  max {_fmt(max(f.samples))}  "
              f"median {_fmt(f.median)}  floor {_fmt(f.floor)}{pct}")


def _git(*a: str) -> str:
    out = subprocess.run(["git", "-C", str(REPO_ROOT), *a], capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else ""


def _tool_line(stage: str, path: Path) -> str:
    for line in path.read_text(errors="replace").splitlines():
        if stage == "synth" and line.startswith("# yosys:"):
            return re.sub(r"\s*\(git sha1 ([0-9a-f]+)[^)]*\)", r" (\1)", line[len("# yosys:"):].strip()
                          ).split(" [")[0]
    return ""


def build_section(stage: str, samples: list[Sample], commit: str, when: str) -> dict:
    fl = floors(samples, stage)
    sec: dict = {"measured": when, "commit": commit,
                 "seeds": [s.seed for s in samples]}
    tool = _tool_line(stage, samples[0].path) if samples else ""
    if tool:
        sec["tool"] = f'"{tool}"'
    if stage == "pnr":
        # The corner the samples' setup slack belongs to: a floor is a floor of
        # one corner's slack, and a closure is judged against its own (closure()).
        corners = {read_record(s.path).get("deciding_corner")
                   or read_record(s.path).get("corner", "") for s in samples}
        corners.discard("")
        if len(corners) == 1:
            sec["corner"] = corners.pop()
        # The period the samples were routed at: the design's own, or the
        # exploratory clock `measure --clock-ns` asked for (h264 at 3.6 ns).
        periods = {read_record(s.path).get("clock_period_ps", "") for s in samples}
        periods.discard("")
        if len(periods) == 1:
            sec["clock_ps"] = periods.pop()
    for metric, f in fl.items():
        m = {"samples": [_fmt(v) for v in f.samples], "median": _fmt(f.median),
             "floor": _fmt(f.floor)}
        if f.floor_pct is not None:
            m["floor_pct"] = f"{f.floor_pct:.3f}"
        if f.spread < f.resolution:
            m["note"] = f'"no move at the printed resolution ({_fmt(f.resolution)})"'
        sec[metric] = m
    return sec


HEADER = """\
# The measured noise floor of {design}'s figures: the same logic with every
# non-port name permuted (yosys rename -scramble-name + sort), one run per seed.
# A delta between two runs no larger than a metric's `floor` is within noise
# (docs/ndf-harness/20-behavior/noise.md). `floor` is the spread over the seeds,
# and at least one unit of the last printed digit; N seeds' spread is a lower
# bound on the noise, not its whole range.
#
# Written by `scripts/noise.py record --design {design}` from the seeded runs'
# records; re-measure with `scripts/noise.py measure`, never edit by hand.
"""


def cmd_record(args) -> int:
    design_dir, build, env = _paths(args.design, args.build)
    top_v = build / f"{env.get('DESIGN_TOP', '')}.v"
    data: dict = {"design": args.design}
    old = load_noise(design_dir)
    commit = args.commit or _git("rev-parse", "--short=8", "HEAD")
    if not commit:
        raise SystemExit("noise: no commit to record — pass --commit")
    wrote = []
    for stage in ("synth", "pnr"):
        samples = read_samples(build, stage, clock=clock_tag(args.clock_ns) if stage == "pnr" else "")
        if top_v.is_file():
            stale = [s for s in samples if s.path.stat().st_mtime < top_v.stat().st_mtime]
            if stale:
                print(f"[noise] {stage}: ignoring {len(stale)} sample(s) older than "
                      f"{top_v.name}: seeds {', '.join(str(s.seed) for s in stale)}",
                      file=sys.stderr)
                samples = [s for s in samples if s not in stale]
        if len(samples) >= 2:
            data[stage] = build_section(stage, samples, commit, args.date or date.today().isoformat())
            wrote.append(f"{stage} ({len(samples)} seeds)")
        elif stage in old:
            data[stage] = old[stage]           # keep what was measured before
    if not wrote:
        print(f"[noise] no stage has two or more current samples under {build} — "
              f"run `scripts/noise.py measure` first", file=sys.stderr)
        return 1
    text = HEADER.format(design=args.design) + "\n".join(dump_yaml(data)) + "\n"
    noise_path(design_dir).write_text(text, encoding="utf-8")
    print(f"[noise] wrote {noise_path(design_dir).relative_to(REPO_ROOT)}: {', '.join(wrote)}")
    return 0


def _all_designs() -> list[str]:
    return sorted(p.parent.name for p in (REPO_ROOT / "designs").glob("*/design.yaml"))


def cmd_show(args) -> int:
    names = [args.design] if args.design else _all_designs()
    for name in names:
        noise = load_noise(REPO_ROOT / "designs" / name)
        for stage in ("synth", "pnr"):
            line = describe(noise, stage)
            print(f"{name:14s} {stage:6s} {line or 'unmeasured'}")
    return 0


# ---------------------------------------------------------------- the objective

def _ndf():
    """`scripts/ndf.py`, the objective clause's one reader."""
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    import ndf
    return ndf


def read_objective(design: str, root: Path | None = None):
    """The design's `kind=objective`, or None; a malformed one is an error."""
    nd = _ndf()
    try:
        return nd.read_objective(design, root or REPO_ROOT)
    except nd.NdfError as exc:
        raise SystemExit(f"noise: {design}: {exc}") from None


def objective_figures(pnr: dict[str, str], power: dict[str, str]) -> tuple[dict[str, float],
                                                                          dict[str, str]]:
    """The figures an objective rates, read from one run's pnr.txt and power.txt.

    Returns the figures and, for each one absent, why. Energy is power times the
    period it was measured at (W x ps = pJ), and only from a simulated trace: a
    figure from the tool's default activity is not a measurement of the design.
    """
    figures: dict[str, float] = {}
    why: dict[str, str] = {}
    try:
        figures["area"] = float(pnr["design_area_um2"])
    except (KeyError, ValueError):
        why["area"] = "no post-route area in pnr.txt"
    try:
        fmax = float(pnr["fmax_mhz"])
        if fmax <= 0:
            raise ValueError
        figures["period"] = 1e6 / fmax
    except (KeyError, ValueError):
        why["period"] = "no post-route fmax in pnr.txt"
    if not power.get("total_w"):
        why["energy"] = "no power figure"
    elif power.get("activity") != "simulated":
        why["energy"] = (f"power from {power.get('activity') or 'unstated'} activity, "
                         "not a simulated trace")
    else:
        try:
            figures["energy"] = float(power["total_w"]) * float(power["clock_period_ps"])
        except (KeyError, ValueError):
            why["energy"] = "power.txt states no clock_period_ps"
    return figures, why


def infeasible(pnr: dict[str, str]) -> str:
    """Why a run breaks a cap the records show, or "" when none it can read.

    An objective ranks what the caps admit; a run outside them is not scored.
    The clock is the cap every routed record states.
    """
    try:
        slack = float(pnr.get("setup_slack_ns", ""))
    except ValueError:
        return ""
    if slack < 0:
        return f"setup slack {pnr['setup_slack_ns']} ns: the clock target is not met"
    return ""


# A pnr floor recorded before its corner was (2026-12-15) was measured on runs
# whose CORNERS were `tc bc`, so its setup slack is TT's.
FLOOR_CORNER_BEFORE_RECORDED = "TT"

CLOSES, INSIDE, VIOLATED, UNMEASURED = "closes", "inside-noise", "violated", "floor-unmeasured"


@dataclass
class Closure:
    verdict: str            # CLOSES | INSIDE | VIOLATED | UNMEASURED, or "" when no slack
    slack_ns: float | None
    corner: str             # the corner the slack was read at (pnr.txt deciding_corner/corner)
    floor_ns: float | None  # the floor it was judged against, at that corner
    floor_from: str         # "<commit> <date>, N seeds at <corner>" or why there is none
    said: str               # one sentence for the gate, the board and the ledger


def closure(pnr: dict[str, str], noise: dict) -> Closure:
    """Does a routed run close OUTSIDE its design's measured noise floor?

    The setup slack is the deciding corner's (pnr.txt `setup_slack_ns`, the worst
    over the corners the layout was optimised against -- TT for setup -- and
    `deciding_corner` names it; a corner only reported beside it, SS, decides
    nothing). A slack is a closure only
    when it exceeds the floor of that slack measured at THAT corner: a margin no
    larger than how far the slack moves when only the names move has measured the
    tool, not the design. A floor measured at another corner is not this one's;
    the verdict is then `floor-unmeasured`, which still closes, and says so.
    """
    corner = pnr.get("deciding_corner") or pnr.get("corner", "") or "?"
    try:
        slack = float(pnr.get("setup_slack_ns", ""))
    except ValueError:
        return Closure("", None, corner, None, "", "no setup slack in the record")
    sec = noise.get("pnr") if isinstance(noise, dict) else None
    floor = stage_floor(noise, "pnr", "setup_slack_ns")
    f_corner = (sec.get("corner") if isinstance(sec, dict) else None) or FLOOR_CORNER_BEFORE_RECORDED
    if floor is not None and f_corner != corner:
        where = (f"the slack floor (±{_fmt(floor)} ns) was measured at {f_corner}, "
                 f"not at {corner}")
        floor = None
    elif floor is None:
        where = "no slack floor is measured for this design"
    else:
        seeds = sec.get("seeds", []) if isinstance(sec, dict) else []
        where = (f"{sec.get('commit', '?')} {sec.get('measured', '?')}, "
                 f"{len(seeds) if isinstance(seeds, list) else '?'} seeds at {f_corner}")
    s = f"{slack:+.3f} ns at {corner}"
    if slack < 0:
        return Closure(VIOLATED, slack, corner, floor, where,
                       f"setup {s}: the clock is not met")
    if floor is None:
        return Closure(UNMEASURED, slack, corner, None, where,
                       f"setup {s} meets the clock; whether it is outside the tool's noise "
                       f"is not known — {where}")
    if slack <= floor + 1e-12:
        return Closure(INSIDE, slack, corner, floor, where,
                       f"setup {s} is inside the ±{_fmt(floor)} ns noise floor ({where}): "
                       f"not a closure")
    return Closure(CLOSES, slack, corner, floor, where,
                   f"setup {s} clears the ±{_fmt(floor)} ns noise floor ({where})")


def cmd_closure(args) -> int:
    """The closure rows for a pnr record: printed for pnr.sh to append, exit 0
    closes (outside the floor, or no floor), 2 inside noise or violated, 3 no slack."""
    if args.noise:
        noise = load_yaml(Path(args.noise).read_text(encoding="utf-8"))
    else:
        design_dir, _, _ = _paths(args.design, None)
        noise = load_noise(design_dir)
    c = closure(read_record(Path(args.record)), noise)
    if not c.verdict:
        print(f"# {c.said}")
        return 3
    print(f"closure\t{c.verdict}")
    if c.floor_ns is not None:
        print(f"slack_floor_ns\t{_fmt(c.floor_ns)}")
    print(f"slack_floor_from\t{c.floor_from}")
    print(f"closure_said\t{c.said}")
    # The slow corner's slack floor, for the board to print beside SS's slack.
    # It judges nothing: SS is reported, TT decides.
    ss = stage_floor(noise, "pnr", "setup_slack_ns_ss")
    if ss is not None:
        print(f"slack_floor_ns_ss\t{_fmt(ss)}")
    return 0 if c.verdict in (CLOSES, UNMEASURED) else 2


def objective_floor(noise: dict, rates: dict[str, float]) -> tuple[float, list[str]]:
    """The score's floor from the figures' own (pnr), and the rated figures with none.

    Each figure's floor as a percentage, times its rate, summed: the score moves
    by at most that when only the names move. Linear, so an upper bound on the
    combined floor rather than an estimate of it. A period's relative floor is
    its fmax's.
    """
    source = {"area": "design_area_um2", "period": "fmax_mhz"}
    total, missing = 0.0, []
    for metric, rate in rates.items():
        try:
            total += rate * float(noise["pnr"][source[metric]]["floor_pct"])
        except (KeyError, TypeError, ValueError):
            missing.append(metric)
    return total, missing


def cmd_objective(args) -> int:
    design_dir, _, _ = _paths(args.design, None)
    obj = read_objective(args.design)
    if obj is None:
        print(f"{args.design}: its tree states no kind=objective clause, so there is no "
              "score to judge; compare the figures one by one (`compare`)")
        return 3
    runs = []
    for label, build in (("A", Path(args.a)), ("B", Path(args.b))):
        pnr = read_record(build / "pnr" / "pnr.txt")
        power = read_record(build / "power" / "power.txt")
        figures, why = objective_figures(pnr, power)
        runs.append((label, build, pnr, figures, why))
    print(f"[noise] objective {obj.describe()}")
    print(f"  {'figure':8s} {'A':>12s} {'B':>12s}  rate")
    for metric, rate in obj.rates.items():
        cells = [f"{r[3][metric]:.4g}" if metric in r[3] else "—" for r in runs]
        print(f"  {metric:8s} {cells[0]:>12s} {cells[1]:>12s}  {rate:g}")
    gaps = [f"{label} {m}: {w}" for label, _, _, figs, why in runs
            for m, w in why.items() if m in obj.rates]
    if gaps:
        print("  not scored — " + "; ".join(gaps))
        return 3
    for label, build, pnr, _, _ in runs:
        why_not = infeasible(pnr)
        if why_not:
            print(f"  not scored — {label} is outside the caps ({why_not})")
            return 3
    sa, _, _ = obj.score(runs[0][3])
    sb, _, _ = obj.score(runs[1][3])
    delta, _ = obj.delta(runs[0][3], runs[1][3])
    print(f"  score A {sa:+.2f}, B {sb:+.2f} (% of area against {obj.clause}'s reference); "
          f"Δ {delta:+.2f}")
    floor, missing = objective_floor(load_noise(design_dir), obj.rates)
    if missing:
        print(f"  no measured floor for {', '.join(missing)} — neither noise nor a gain can "
              f"be claimed (the measured part of the floor is ±{floor:.2f})")
        return 3
    if abs(delta) <= floor + 1e-12:
        print(f"  Δ {delta:+.2f} is within noise (floor ±{floor:.2f})")
    else:
        print(f"  Δ {delta:+.2f} is above the floor (±{floor:.2f}) — "
              f"{'B better' if delta < 0 else 'B worse'}")
    return 0


# Which synth figure stands for each rated one in a synth A/B, and its scale.
SYNTH_FIGURE = {"area": ("area_um2", 1.0), "period": ("arrival_ns", 1000.0)}


def ab_objective_row(obj, sa: list[Sample], sb: list[Sample]) -> list[str]:
    """`ab`'s objective row: each seed scored on the rated figures synth measures.

    Scored against A's medians, so A sits near zero and B's median is the Δ.
    A rated figure synthesis has no measure of (energy) is named, and the
    verdict is marked partial: it ranks what was measured, not the objective.
    """
    used = {m: SYNTH_FIGURE[m] for m in obj.rates if m in SYNTH_FIGURE}
    unmeasured = [m for m in obj.rates if m not in SYNTH_FIGURE]
    if not used:
        return [f"  objective      not scored: synthesis measures none of "
                f"{', '.join(obj.rates)}"]

    def figs(sample: Sample) -> dict[str, float] | None:
        out = {}
        for metric, (key, scale) in used.items():
            if key not in sample.values:
                return None
            out[metric] = float(sample.values[key]) * scale
        return out

    fa = [f for f in map(figs, sa) if f]
    fb = [f for f in map(figs, sb) if f]
    if len(fa) < 2 or len(fb) < 2:
        return ["  objective      not measured on both sides"]
    ref = {m: statistics.median(f[m] for f in fa) for m in used}

    def score(f: dict[str, float]) -> float:
        return sum(obj.rates[m] * 100.0 * math.log(f[m] / ref[m]) for m in used)

    va, vb = [score(f) for f in fa], [score(f) for f in fb]
    ma, mb = statistics.median(va), statistics.median(vb)
    floor = max(max(va) - min(va), max(vb) - min(vb))
    overlap = not (max(vb) < min(va) or max(va) < min(vb))
    if overlap or abs(mb - ma) <= floor + 1e-12:
        verdict = "within noise"
    else:
        verdict = "B better" if mb < ma else "B worse"
    lines = [f"  {'objective':14s} {ma:>+12.3f} {mb:>+12.3f} {mb - ma:>+10.3f} "
             f"{floor:>10.3f}  {verdict}"
             + (" (partial)" if unmeasured else "")]
    lines.append(f"  (score in % of area, {obj.clause}'s rates on {', '.join(used)}"
                 + (f"; {', '.join(unmeasured)} has no synth measure, so the verdict "
                    "ranks the rest only" if unmeasured else "") + ")")
    return lines


def cmd_compare(args) -> int:
    design_dir, _, _ = _paths(args.design, None)
    noise = load_noise(design_dir)
    f = stage_floor(noise, args.stage, args.metric)
    delta = args.b - args.a
    if f is None:
        print(f"{args.metric}: Δ {_fmt(delta)} — no measured floor for {args.design}/{args.stage} "
              f"(scripts/noise.py measure --design {args.design} --stage {args.stage}); "
              "neither noise nor a gain can be claimed")
        return 3
    if abs(delta) <= f + 1e-12:
        print(f"{args.metric}: Δ {_fmt(delta)} is within noise (floor ±{_fmt(f)})")
        return 0
    better = METRICS[args.stage].get(args.metric, "lower")
    good = (delta < 0) == (better == "lower")
    print(f"{args.metric}: Δ {_fmt(delta)} is above the floor (±{_fmt(f)}, "
          f"{abs(delta) / f:.1f}×) — {'better' if good else 'worse'}")
    return 0


def ab_verdict(stage: str, metric: str, a: list[str], b: list[str]) -> str:
    """Whether B's samples are separated from A's by more than their noise."""
    fa, fb = floor_of(metric, a), floor_of(metric, b)
    floor = max(fa.floor, fb.floor)
    delta = fb.median - fa.median
    lo_a, hi_a, lo_b, hi_b = min(fa.samples), max(fa.samples), min(fb.samples), max(fb.samples)
    overlap = not (hi_b < lo_a or hi_a < lo_b)
    if overlap or abs(delta) <= floor + 1e-12:
        return "within noise"
    good = (delta < 0) == (METRICS[stage][metric] == "lower")
    return "B better" if good else "B worse"


def cmd_ab(args) -> int:
    a, b = Path(args.a).resolve(), Path(args.b).resolve()
    _, default_build, _ = _paths(args.design, None)
    seeds = _seeds(args)
    for build in (a, b):
        for seed in seeds:
            if args.reuse and seed in sample_paths(build, "synth", args.block or ""):
                continue
            rc = _run_seed("synth", args.design, build, seed, args.block or "", default_build,
                           args.extra)
            if rc != 0:
                print(f"[noise] {build}: seed {seed} exited {rc}", file=sys.stderr)
                return 1
    sa = read_samples(a, "synth", args.block or "", seeds)
    sb = read_samples(b, "synth", args.block or "", seeds)
    what = f"block {args.block}" if args.block else "the whole design"
    print(f"[noise] A/B of {what}, synth, {len(seeds)} name permutations each")
    print(f"  A {a}\n  B {b}")
    print(f"  {'metric':14s} {'A median':>12s} {'B median':>12s} {'Δ':>10s} {'floor':>10s}  verdict")
    for metric in METRICS["synth"]:
        va = [s.values[metric] for s in sa if metric in s.values]
        vb = [s.values[metric] for s in sb if metric in s.values]
        if len(va) < 2 or len(vb) < 2:
            print(f"  {metric:14s} not measured on both sides")
            continue
        fa, fb = floor_of(metric, va), floor_of(metric, vb)
        print(f"  {metric:14s} {_fmt(fa.median):>12s} {_fmt(fb.median):>12s} "
              f"{_fmt(fb.median - fa.median):>10s} {_fmt(max(fa.floor, fb.floor)):>10s}  "
              f"{ab_verdict('synth', metric, va, vb)}")
    obj = read_objective(args.design)
    if obj is not None:
        for line in ab_objective_row(obj, sa, sb):
            print(line)
    if args.block:
        print("  (a block's slack budgets its boundary at zero: compare it against itself only)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="noise.py", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def seeds_opts(p):
        p.add_argument("--n", type=int, default=8, help="seeds 1..N (default 8)")
        p.add_argument("--seeds", help="explicit comma-separated seeds instead of --n")
        p.add_argument("extra", nargs="*", help="after --: passed to synth.sh / pnr.sh")

    p = sub.add_parser("measure", help="run N seeded samples of a stage")
    p.add_argument("--design", required=True)
    p.add_argument("--stage", choices=("synth", "pnr"), required=True)
    p.add_argument("--block", help="synth one module (an A/B instrument; not recorded)")
    p.add_argument("--build", help="a build root other than the design's own (synth only)")
    p.add_argument("--clock-ns", help="pnr only: sample at this exploratory clock (pnr.sh --clock-ns)")
    seeds_opts(p)
    p.set_defaults(func=cmd_measure)

    p = sub.add_parser("record", help="write designs/<name>/noise.yaml from the samples")
    p.add_argument("--design", required=True)
    p.add_argument("--build", help="read samples from this build root (default: the design's)")
    p.add_argument("--commit", help="the commit the samples were measured at (default: HEAD)")
    p.add_argument("--date", help="the measurement date (default: today)")
    p.add_argument("--clock-ns", help="record the pnr samples taken at this exploratory clock")
    p.set_defaults(func=cmd_record)

    p = sub.add_parser("show", help="every design's floor, or `unmeasured`")
    p.add_argument("--design")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("compare", help="is the delta from A to B within the floor?")
    p.add_argument("--design", required=True)
    p.add_argument("--stage", choices=("synth", "pnr"), required=True)
    p.add_argument("--metric", required=True)
    p.add_argument("a", type=float)
    p.add_argument("b", type=float)
    p.set_defaults(func=cmd_compare)

    p = sub.add_parser("closure",
                       help="does a pnr record close outside the design's noise floor?")
    p.add_argument("--design", required=True)
    p.add_argument("--record", required=True, help="a pnr.txt (or pnr-<variant>.txt)")
    p.add_argument("--noise", help="a noise.yaml other than the design's own")
    p.set_defaults(func=cmd_closure)

    p = sub.add_parser("objective",
                       help="score two finished builds on the tree's kind=objective")
    p.add_argument("--design", required=True)
    p.add_argument("--a", required=True, help="build root A (holds pnr/pnr.txt, power/power.txt)")
    p.add_argument("--b", required=True, help="build root B")
    p.set_defaults(func=cmd_objective)

    p = sub.add_parser("ab", help="module-level A/B of two build roots, N seeds each")
    p.add_argument("--design", required=True)
    p.add_argument("--a", required=True, help="build root A (holds its emitted <top>.v)")
    p.add_argument("--b", required=True, help="build root B")
    p.add_argument("--block", help="one module of the design (synth.sh --block)")
    p.add_argument("--reuse", action="store_true", help="keep seeds already sampled")
    seeds_opts(p)
    p.set_defaults(func=cmd_ab, n=4)

    args = ap.parse_args(argv)
    if args.cmd in ("measure", "ab") and not args.seeds and args.n < 2:
        ap.error("a floor needs at least two seeds")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
