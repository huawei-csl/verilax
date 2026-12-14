#!/usr/bin/env python3
"""Predictions written before a run, scored against what the run measured.

    scripts/predictions.py check [FILE ...]
    scripts/predictions.py score --file designs/fir10ghz/ITERATIONS.md --section I16 \\
        --build designs/fir10ghz/build [--variant base] --record status_fir10ghz_1a2b3c4d

A step on a design is taken on a guess of what it will gain. Written down
before the run, the guess can be held to the routed figure afterwards, and the
error is a measurement of the guesser (docs/ndf-harness HAR-DRIFT-005, D-0041).
The two lines, in the step's own section of a design's `ITERATIONS.md` or an
experiment's `README.md`:

    predicted (2026-12-10): area_um2 870, fmax_mhz 8900, power_mw 34
    scored (status_fir10ghz_1a2b3c4d): area_um2 870 vs 861 (+1.0 %), ...

`score` reads the routed figures from the build root's `pnr/pnr.txt` (or the
variant's) and `power/power.txt`, and writes the `scored` line under the
`predicted` one. It refuses a section that is already scored: a prediction is
not revised after its run, and neither is its score.

`check` reads every iteration log and experiment README (or the files named)
and exits 1 on a malformed `predicted`/`scored` line or a `scored` line with no
prediction above it. A prediction with no score, in a section that names a run
(`status_<design>_...`), is a warning: the run exists and nobody read the guess
against it. Warnings never change the exit code.
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# figure -> (record, key, scale to the predicted unit)
FIGURES: dict[str, tuple[str, str, float]] = {
    "area_um2":       ("pnr", "design_area_um2", 1.0),
    "fmax_mhz":       ("pnr", "fmax_mhz", 1.0),
    "setup_slack_ns": ("pnr", "setup_slack_ns", 1.0),
    "power_mw":       ("power", "total_w", 1000.0),
}

BULLET = r"^\s*(?:[-*]\s+)?"
PREDICTED = re.compile(BULLET + r"predicted\b(.*)$")
SCORED = re.compile(BULLET + r"scored\b(.*)$")
PRED_FULL = re.compile(r"^\s*\((\d{4}-\d{2}-\d{2})\):\s*(.+?)\s*$")
SCORE_FULL = re.compile(r"^\s*\(([^)]+)\):\s*(.+?)\s*$")
TERM = re.compile(r"^([a-z_0-9]+)\s+([-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?\d+)?)$")
SCORE_TERM = re.compile(r"^([a-z_0-9]+)\s+(\S+)\s+vs\s+(\S+)\s+\(([^)]*)\)$")
HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
RUN = re.compile(r"\bstatus_[A-Za-z0-9-]+_[0-9a-f]{7,}")


@dataclass
class Finding:
    path: Path
    line: int
    level: str       # error | warning
    text: str

    def __str__(self) -> str:
        try:
            p = self.path.relative_to(REPO)
        except ValueError:
            p = self.path
        return f"{p}:{self.line}: {self.level}: {self.text}"


def parse_predicted(rest: str) -> tuple[str, dict[str, float]]:
    """(date, {figure: value}) of a `predicted` line's tail, or ValueError."""
    m = PRED_FULL.match(rest)
    if not m:
        raise ValueError("expected `predicted (YYYY-MM-DD): <figure> <value>, ...`")
    out: dict[str, float] = {}
    for term in m.group(2).split(","):
        t = TERM.match(term.strip())
        if not t:
            raise ValueError(f"`{term.strip()}` is not `<figure> <number>`")
        if t.group(1) not in FIGURES:
            raise ValueError(f"unknown figure `{t.group(1)}` (known: {', '.join(FIGURES)})")
        out[t.group(1)] = float(t.group(2))
    return m.group(1), out


def parse_scored(rest: str) -> tuple[str, list[tuple[str, str, str, str]]]:
    m = SCORE_FULL.match(rest)
    if not m:
        raise ValueError("expected `scored (<run or record>): <figure> <p> vs <m> (<error>), ...`")
    terms = []
    for term in m.group(2).split(", "):
        t = SCORE_TERM.match(term.strip())
        if not t or t.group(1) not in FIGURES:
            raise ValueError(f"`{term.strip()}` is not `<figure> <predicted> vs <measured> (<error>)`")
        terms.append(t.groups())
    return m.group(1), terms


@dataclass
class Section:
    title: str
    start: int            # index of the heading line (-1: before any heading)
    end: int              # index one past its last line
    names_run: bool


def sections(lines: list[str]) -> list[Section]:
    heads = [(i, HEADING.match(l).group(2)) for i, l in enumerate(lines) if HEADING.match(l)]
    bounds = [(-1, "")] + heads
    out = []
    for k, (i, title) in enumerate(bounds):
        end = bounds[k + 1][0] if k + 1 < len(bounds) else len(lines)
        body = "\n".join(lines[i + 1:end])
        out.append(Section(title, i, end, bool(RUN.search(title + "\n" + body))))
    return out


def check_file(path: Path) -> list[Finding]:
    lines = path.read_text(errors="replace").splitlines()
    found: list[Finding] = []
    fence = False
    for sec in sections(lines):
        pending: int | None = None      # line index of a predicted line not yet scored
        for i in range(sec.start + 1, sec.end):
            line = lines[i]
            if line.lstrip().startswith("```"):
                fence = not fence
            if fence:
                continue
            if (m := PREDICTED.match(line)) and m.group(1).lstrip().startswith("("):
                try:
                    parse_predicted(m.group(1))
                except ValueError as e:
                    found.append(Finding(path, i + 1, "error", f"malformed prediction: {e}"))
                    continue
                if pending is not None and sec.names_run:
                    found.append(Finding(path, pending + 1, "warning", "prediction never scored"))
                pending = i
            elif (m := SCORED.match(line)) and m.group(1).lstrip().startswith("("):
                try:
                    parse_scored(m.group(1))
                except ValueError as e:
                    found.append(Finding(path, i + 1, "error", f"malformed score: {e}"))
                    continue
                if pending is None:
                    found.append(Finding(path, i + 1, "error", "a score with no prediction above it"))
                pending = None
        if pending is not None and sec.names_run:
            found.append(Finding(path, pending + 1, "warning",
                                 f"prediction never scored, and section `{sec.title[:60]}` names a run "
                                 f"(scripts/predictions.py score)"))
    return found


def default_files(repo: Path = REPO) -> list[Path]:
    """Tracked files only, through `design.py`'s one list of them (`tracked_paths`)."""
    import importlib.util
    dm = sys.modules.get("design_manifest")
    if dm is None:
        spec = importlib.util.spec_from_file_location("design_manifest", REPO / "scripts" / "design.py")
        dm = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = dm
        spec.loader.exec_module(dm)
    return sorted(dm.tracked_paths(repo, "ITERATIONS.md")
                  + dm.tracked_paths(repo, "experiments/*/README.md"))


def facts_of(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if path.is_file():
        for line in path.read_text(errors="replace").splitlines():
            if not line.startswith("#") and "\t" in line:
                k, _, rest = line.partition("\t")
                out.setdefault(k.strip(), rest.split("\t")[0].strip())
    return out


def measured(build: Path, variant: str) -> dict[str, float]:
    recs = {
        "pnr": facts_of(build / "pnr" / ("pnr.txt" if variant == "base" else f"pnr-{variant}.txt")),
        "power": facts_of(build / "power" / ("power.txt" if variant == "base" else f"power-{variant}.txt")),
    }
    out = {}
    for fig, (rec, key, scale) in FIGURES.items():
        try:
            out[fig] = float(recs[rec][key]) * scale
        except (KeyError, ValueError):
            pass
    return out


def fmt(v: float) -> str:
    return f"{v:.6g}"


def score_terms(pred: dict[str, float], meas: dict[str, float]) -> list[str]:
    terms = []
    for fig, p in pred.items():
        if fig not in meas:
            terms.append(f"{fig} {fmt(p)} vs - (not measured)")
        elif fig == "setup_slack_ns":
            terms.append(f"{fig} {fmt(p)} vs {fmt(meas[fig])} ({(p - meas[fig]) * 1000:+.1f} ps)")
        elif meas[fig] == 0:
            terms.append(f"{fig} {fmt(p)} vs 0 (no ratio)")
        else:
            terms.append(f"{fig} {fmt(p)} vs {fmt(meas[fig])} ({(p / meas[fig] - 1) * 100:+.1f} %)")
    return terms


def score(path: Path, section: str, build: Path, variant: str, record: str) -> str:
    lines = path.read_text().splitlines(keepends=True)
    plain = [l.rstrip("\n") for l in lines]
    want = re.compile(rf"^{re.escape(section)}(?:\s|$|[—:,(])")
    secs = [s for s in sections(plain) if s.start >= 0 and want.match(s.title)]
    if len(secs) != 1:
        raise SystemExit(f"predictions: {len(secs)} sections of {path} are titled `{section} …`; need one")
    sec = secs[0]
    idx = [i for i in range(sec.start + 1, sec.end)
           if (m := PREDICTED.match(plain[i])) and m.group(1).lstrip().startswith("(")]
    if len(idx) != 1:
        raise SystemExit(f"predictions: section `{section}` holds {len(idx)} predictions; need one")
    i = idx[0]
    if any((m := SCORED.match(plain[j])) and m.group(1).lstrip().startswith("(")
           for j in range(i + 1, sec.end)):
        raise SystemExit(f"predictions: section `{section}` is already scored; a score is not revised")
    _, pred = parse_predicted(PREDICTED.match(plain[i]).group(1))
    meas = measured(build, variant)
    if not meas:
        raise SystemExit(f"predictions: no routed figure under {build} (variant {variant}) -- run pnr first")
    indent = re.match(BULLET, plain[i]).group(0)
    line = f"{indent}scored ({record}): " + ", ".join(score_terms(pred, meas))
    lines.insert(i + 1, line + "\n")
    path.write_text("".join(lines))
    return line.strip()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="lint every predicted/scored line")
    c.add_argument("files", nargs="*", type=Path)
    s = sub.add_parser("score", help="score one section's prediction against a build's routed figures")
    s.add_argument("--file", type=Path, required=True)
    s.add_argument("--section", required=True, help="the heading's first word, e.g. I16")
    s.add_argument("--build", type=Path, required=True)
    s.add_argument("--variant", default="base")
    s.add_argument("--record", required=True, help="the run id or record the figures come from")
    a = ap.parse_args(argv)
    if a.cmd == "score":
        print(score(a.file, a.section, a.build, a.variant, a.record))
        return 0
    files = a.files or default_files()
    findings = [f for p in files for f in check_file(p)]
    for f in findings:
        print(f)
    errors = sum(f.level == "error" for f in findings)
    print(f"[predictions] {len(files)} file(s), {errors} error(s), "
          f"{len(findings) - errors} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
