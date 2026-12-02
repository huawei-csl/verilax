#!/usr/bin/env python3
"""Find lines that reached the clean MemPool tree from the pulp tree.

    scripts/clean-room-audit.py                  # the commits this branch adds over main (wt.sh verify)
    scripts/clean-room-audit.py --range A..B     # the commits of a range
    scripts/clean-room-audit.py --history        # every commit on HEAD, allow-listed ones marked

designs/mempool/ is derived from the paper (the TC 2023 article and its arXiv
source, plot data included), never the reference implementation;
designs/mempool-pulp/ admits more sources. Facts may flow from the clean tree to the pulp tree, never back
(the user, 2026-10-27). The PreToolUse hook (.agents/hooks/clean-room.py)
stops a session that has read the pulp tree from writing the clean one, but
text can still travel through a third file a clean session reads (TODO.md
did, 2026-11-05). This check looks at the result instead of the route.

It walks the history of both trees in commit order. A line added under
designs/mempool/ is a hit when it was never in the clean tree before and the
pulp tree already had it, or gains it in the same commit. A same-commit hit
does not count when the commit also changes a third design: that is a sweep
over every design (a flow stage added to each `design.yaml`), not one tree
copied into the other. Lines are compared
with whitespace collapsed and the tree's name normalised (`mempool-pulp` reads
as `mempool`), since the pulp tree began as a copy of the clean one. Lines
shorter than MIN_LEN characters, and data, netlists, layouts and generated
files, are left out: a short line or a number proves nothing.

A hit is not always a leak: a common idiom, or a fix that began in the clean
tree and came back after a copy into the pulp tree, both look the same. Such
a hit is cleared in .agents/clean-room-allow.txt, one entry per line, the
fields separated by TABs, with the reason it is not a leak:

    commit  <sha prefix>      <reason>     every hit of that commit
    line    <normalised line> <reason>     that line, in any commit

Exit 0 when every hit is cleared, 1 when one is not, 2 on a usage error.
"""
import argparse
import os
import re
import subprocess
import sys
from collections import defaultdict

ROOT = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True,
                      text=True).stdout.strip() or os.getcwd()
CLEAN = "designs/mempool/"
PULP = "designs/mempool-pulp/"
ALLOW = os.path.join(ROOT, ".agents", "clean-room-allow.txt")
MIN_LEN = 40
SKIP = re.compile(r"\.(json|ya?ml\.lock|lib|lef|def|gds|svg|pdf|png|jpe?g|csv|tsv|log|v|vcd|fst|odb|rpt)$"
                  r"|/(generated|data|build|figures)/")


def norm(line):
    line = line.replace("mempool-pulp", "mempool").replace("mempool_pulp", "mempool")
    return re.sub(r"\s+", " ", line).strip()


def commits_of(rev_range):
    out = subprocess.run(["git", "rev-list", rev_range], capture_output=True, text=True, cwd=ROOT)
    if out.returncode:
        sys.exit(f"clean-room-audit: git rev-list {rev_range}: {out.stderr.strip()}")
    return set(out.stdout.split())


def walk(head):
    """Yield (sha, subject, {tree: [(file, normalised line)]}) for each commit, oldest first."""
    proc = subprocess.Popen(
        ["git", "log", "--reverse", "--no-merges", "--topo-order", "-p", "--unified=0",
         "--no-renames", "--format=@@C %H %s", head, "--", CLEAN, PULP],
        stdout=subprocess.PIPE, text=True, errors="replace", cwd=ROOT)
    sha = subj = path = None
    added = defaultdict(list)
    for ln in proc.stdout:
        ln = ln.rstrip("\n")
        if ln.startswith("@@C "):
            if sha:
                yield sha, subj, added
            _, sha, *rest = ln.split(" ", 2)
            subj = rest[0] if rest else ""
            added = defaultdict(list)
            path = None
        elif ln.startswith("+++ "):
            path = ln[6:] if ln.startswith("+++ b/") else None
        elif ln.startswith("+") and path and not SKIP.search(path):
            n = norm(ln[1:])
            if len(n) < MIN_LEN:
                continue
            tree = PULP if path.startswith(PULP) else CLEAN if path.startswith(CLEAN) else None
            if tree:
                added[tree].append((path, n))
    if sha:
        yield sha, subj, added
    proc.wait()


def is_sweep(sha):
    names = subprocess.run(["git", "show", "--no-renames", "--name-only", "--format=", sha],
                           capture_output=True, text=True, cwd=ROOT).stdout.split()
    designs = {n.split("/")[1] for n in names if n.startswith("designs/") and n.count("/") >= 2}
    return len(designs - {"mempool", "mempool-pulp"}) > 0


def allow_list():
    commits, lines = [], {}
    try:
        with open(ALLOW) as f:
            for i, raw in enumerate(f, 1):
                raw = raw.rstrip("\n")
                if not raw.strip() or raw.lstrip().startswith("#"):
                    continue
                parts = [p for p in raw.split("\t") if p.strip()]
                if len(parts) < 3 or parts[0] not in ("commit", "line"):
                    sys.exit(f"clean-room-audit: {ALLOW}:{i}: want `commit|line<TAB>what<TAB>reason`")
                if parts[0] == "commit":
                    commits.append(parts[1].strip())
                else:
                    lines[norm(parts[1])] = parts[2]
    except FileNotFoundError:
        pass
    return commits, lines


def audit(head, report):
    """Hits per commit, for the commits in `report` (None: all)."""
    seen_clean, seen_pulp = set(), set()
    hits = []
    for sha, subj, added in walk(head):
        pulp_now = {n for _, n in added[PULP]}
        found = []
        for path, n in added[CLEAN]:
            if n not in seen_clean and (n in seen_pulp or n in pulp_now):
                found.append((path, n, "same commit" if n not in seen_pulp else "earlier"))
        seen_pulp |= pulp_now
        seen_clean |= {n for _, n in added[CLEAN]}
        if found and all(w == "same commit" for _, _, w in found) and is_sweep(sha):
            found = []
        if found and (report is None or sha in report):
            hits.append((sha, subj, found))
    return hits


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--range", help="A..B: report the commits of this range (default: main..HEAD's own)")
    g.add_argument("--history", action="store_true", help="report every commit on HEAD")
    a = ap.parse_args()

    if a.history:
        head, report = "HEAD", None
    else:
        rng = a.range
        if not rng:
            base = subprocess.run(["git", "merge-base", "HEAD", "main"], capture_output=True,
                                  text=True, cwd=ROOT).stdout.strip()
            if not base:
                print("clean-room-audit: no merge base with main; nothing to check")
                return 0
            rng = f"{base}..HEAD"
        if ".." not in rng:
            print("clean-room-audit: --range wants A..B", file=sys.stderr)
            return 2
        head, report = rng.split("..", 1)[1] or "HEAD", commits_of(rng)
        if not report:
            print(f"clean-room-audit: {rng} holds no commits; nothing to check")
            return 0

    allowed_commits, allowed_lines = allow_list()
    bad = 0
    for sha, subj, found in audit(head, report):
        by_commit = next((c for c in allowed_commits if sha.startswith(c)), None)
        open_hits = [h for h in found if not by_commit and h[1] not in allowed_lines]
        mark = "cleared" if not open_hits else "HIT"
        print(f"{mark:7} {sha[:9]} {subj[:90]}")
        for path, n, when in found:
            ok = by_commit or n in allowed_lines
            print(f"   {'ok ' if ok else '!! '} {path}: {n[:140]}  (in the pulp tree {when})")
        bad += len(open_hits)
    if bad:
        print(f"\nclean-room-audit: {bad} line(s) under {CLEAN} came from {PULP}.\n"
              "The clean tree takes nothing from the pulp tree (designs/mempool's D-0001). Rewrite\n"
              "them from the paper in a session that has not read the pulp tree, or, if a line is an\n"
              "idiom or began in the clean tree, clear it with its reason in .agents/clean-room-allow.txt.",
              file=sys.stderr)
        return 1
    print("clean-room-audit: no line under designs/mempool/ came from designs/mempool-pulp/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
