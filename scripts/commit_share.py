#!/usr/bin/env python3
"""Where a span of commits went, by design — and the share a named set of designs got.

    scripts/commit_share.py --designs fir,aes,xiangshan                 # the last 7 days on main
    scripts/commit_share.py --designs fir,aes,xiangshan 2ebd8e84..7ce59393
    scripts/commit_share.py --designs fir,aes,xiangshan --since 2026-12-21 --until 2026-12-28
    scripts/commit_share.py --designs fir,aes,xiangshan --json

**What it counts.** Every non-merge commit in the span, read from `git log`. A
commit *goes to* a design when it changes a path under `designs/<name>/`. One
that changes k designs gives each 1/k of a commit, so a sweep over every design
(a manifest format, a lint budget) is not counted as work on each of them, and
the weighted rows plus the commits under no design (scripts, the harness, docs)
add up to the total. The `touched` column is the plain count, for comparison.

**The share.** The weighted commits that went to the designs of `--designs`,
over all the span's commits — the figure a weekly review quotes for "how much
of the week went to these designs". It is a count of commits, not of lines or
hours: a design worked in a few large commits reads lower than one worked in
many small ones, so read it with the per-design rows beside it.

**Reproducible.** Given a revision range (`A..B`) the answer depends only on the
history; `--since`/`--until` dates read commit dates, and the default (the last
7 days up to `--ref`, `main` by default) moves with the clock, so quote the
range it prints (`span:`) rather than the dates.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESIGNS = "designs/"


def git(*args: str, cwd: Path = ROOT) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout


def commits(span: list[str], cwd: Path = ROOT) -> list[tuple[str, str, set[str]]]:
    """``(sha, subject, designs it changes)`` for every non-merge commit in ``span``,
    newest first. A design is the directory right under ``designs/``; a file
    directly in ``designs/`` (its README) belongs to none."""
    out = git("log", "--no-merges", "--format=\x1e%H\x1f%s", "--name-only", *span, "--",
              cwd=cwd)
    rows = []
    for rec in out.split("\x1e")[1:]:
        head, _, files = rec.partition("\n")
        sha, _, subject = head.partition("\x1f")
        touched = set()
        for f in files.splitlines():
            if f.startswith(DESIGNS):
                parts = f[len(DESIGNS):].split("/", 1)
                if len(parts) == 2 and parts[0]:
                    touched.add(parts[0])
        rows.append((sha, subject, touched))
    return rows


def span_args(rng: str | None, since: str | None, until: str | None, ref: str) -> list[str]:
    if rng:
        if since or until:
            raise SystemExit("commit_share: give a range or --since/--until, not both")
        return [rng]
    args = [f"--since={since or '7 days ago'}"]
    if until:
        args.append(f"--until={until}")
    return args + [ref]


def summarise(rows, chosen: list[str]) -> dict:
    touched_n = Counter()
    weight = Counter()
    none = 0
    for _, _, touched in rows:
        touched_n.update(touched)
        for d in touched:
            weight[d] += 1 / len(touched)
        if not touched:
            none += 1
    total = len(rows)
    hit = sum(weight[d] for d in chosen)
    order = sorted(touched_n, key=lambda d: (-weight[d], d))
    return {
        "total": total,
        "designs": chosen,
        "share_commits": round(hit, 2),
        "share": (hit / total) if total else None,
        "per_design": {d: {"commits": round(weight[d], 2), "touched": touched_n[d]}
                       for d in order},
        "no_design": none,
        "newest": rows[0][0] if rows else None,
        "oldest": rows[-1][0] if rows else None,
    }


def render(s: dict, label: str) -> str:
    lines = []
    span = (f"{s['oldest'][:8]}^..{s['newest'][:8]}" if s["total"] else "(empty)")
    lines.append(f"span: {span}   {s['total']} commits")
    chosen = set(s["designs"])
    w = max([len(d) for d in s["per_design"]] + [len("(no design)")])
    lines.append(f"    {'design':<{w}}  commits   share  touched")
    for d, r in s["per_design"].items():
        mark = "*" if d in chosen else " "
        pct = 100 * r["commits"] / s["total"]
        lines.append(f"  {mark} {d:<{w}}  {r['commits']:7.1f}  {pct:5.1f} %  {r['touched']:7d}")
    for d in sorted(chosen - set(s["per_design"])):
        lines.append(f"  * {d:<{w}}  {0:7.1f}  {0:5.1f} %  {0:7d}")
    if s["total"]:
        pct = 100 * s["no_design"] / s["total"]
        lines.append(f"    {'(no design)':<{w}}  {s['no_design']:7.1f}  {pct:5.1f} %")
    share = "n/a (no commits)" if s["share"] is None else (
        f"{s['share_commits']:.1f}/{s['total']} = {100 * s['share']:.1f} %")
    lines.append(f"{label} share ({', '.join(s['designs'])}): {share}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("range", nargs="?", help="a revision range, e.g. A..B (default: --since)")
    ap.add_argument("--designs", required=True,
                    help="comma-separated designs whose share is printed (marked *)")
    ap.add_argument("--label", default="flagship", help="what the share line calls them")
    ap.add_argument("--since", help="commit date to start at (default: 7 days ago)")
    ap.add_argument("--until", help="commit date to stop at")
    ap.add_argument("--ref", default="main", help="the branch a date span is read on")
    ap.add_argument("--json", action="store_true", help="the summary as JSON")
    a = ap.parse_args(argv)
    chosen = [d for d in (x.strip() for x in a.designs.split(",")) if d]
    unknown = [d for d in chosen if not (ROOT / DESIGNS / d).is_dir()]
    if unknown:
        print(f"commit_share: no such design: {', '.join(unknown)}", file=sys.stderr)
        return 1
    rows = commits(span_args(a.range, a.since, a.until, a.ref))
    s = summarise(rows, chosen)
    print(json.dumps(s, indent=2) if a.json else render(s, a.label))
    return 0


if __name__ == "__main__":
    sys.exit(main())
