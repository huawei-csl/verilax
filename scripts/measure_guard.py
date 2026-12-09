#!/usr/bin/env python3
"""Refuse a branch that measures less: fewer counters, fewer tests, a smaller corpus.

    scripts/measure_guard.py                  # this branch against where it left main (wt.sh verify)
    scripts/measure_guard.py --base A --head B

A better number can come from a better design or from measuring less. Deleting
the performance counters a figure is read from, the tests a pass rate is
counted over, or the programs and vectors a conformance run replays all improve
the number and nothing else. This gate (docs/ndf-harness HAR-MEAS-001) compares
the branch with the point where it left main and reports each loss:

    counters   performance-counter references in a design's sources, per design
    tests      `def test_…` functions, per tests directory
    corpus     a corpus file deleted, or a corpus data file (DATA_EXT) shortened

A loss passes only when a commit message on the branch cites a decision
`D-NNNN` that exists on the branch in the affected tree's `decisions/` (the
design's NDF tree under designs/<d>/, docs/ndf-harness otherwise) and whose
text names the flagged path or its directory.

Exit 0 when every loss is approved (or there is none), 1 when one is not,
2 on a usage error.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import PurePosixPath as P

COUNTER = re.compile(
    r"\b(?:m?hpmcounter\d*h?|mcycleh?|minstreth?|perf_?(?:cnt|counter)s?\w*|cycle_?count(?:er)?s?)\b",
    re.I)
COUNTER_EXT = {".sv", ".svh", ".v", ".vh", ".py", ".c", ".h", ".cc", ".cpp", ".hpp", ".S", ".s",
               ".scala", ".tcl"}
TEST_FN = re.compile(r"^\s*(?:async\s+)?def\s+test_\w*\s*\(", re.M)
CORPUS_DIRS = {"sw", "kat", "vectors", "fixtures", "corpus", "programs", "traces"}
# A corpus file that is data, whose lines are its entries; code is rewritten for
# other reasons, and is guarded against deletion only.
DATA_EXT = {".hex", ".mem", ".vec", ".tsv", ".csv", ".txt", ".json", ".jsonl", ".dat", ".yaml",
            ".yml", ".trace", ".log", ".in", ".out", ".golden", ".ref"}
DECISION = re.compile(r"\bD-(\d{4})\b")
# Never ours to guard: pinned upstream trees and generated output.
SKIP = re.compile(r"^(toolchains/|third_party/)|/build/|/reports/|/__pycache__/")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def files_at(rev: str) -> set[str]:
    return set(git("ls-tree", "-r", "--name-only", rev).splitlines())


def blob(rev: str, path: str) -> str:
    r = subprocess.run(["git", "show", f"{rev}:{path}"], capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""


def renames(base: str, head: str) -> dict[str, str]:
    """{old path: new path} for the files the branch renamed."""
    out = {}
    for line in git("diff", "--name-status", "-M", base, head).splitlines():
        cols = line.split("\t")
        if cols[0].startswith("R") and len(cols) == 3:
            out[cols[1]] = cols[2]
    return out


def changed(base: str, head: str) -> set[str]:
    return set(git("diff", "--name-only", "--no-renames", base, head).splitlines())


def tree_of(path: str) -> str:
    """The unit a count is kept per: designs/<d>, else the top-level directory."""
    parts = P(path).parts
    if parts[0] == "designs" and len(parts) > 2:
        return "/".join(parts[:2])
    return parts[0] if len(parts) > 1 else "."


def tests_dir(path: str) -> str | None:
    parts = P(path).parts
    if not path.endswith(".py"):
        return None
    if "tests" in parts:
        i = len(parts) - 1 - parts[::-1].index("tests")
        return "/".join(parts[:i + 1])
    return str(P(path).parent) if P(path).name.startswith("test_") else None


def is_counter_src(path: str) -> bool:
    return P(path).suffix in COUNTER_EXT


def is_corpus(path: str, bound: set[str]) -> bool:
    if path in bound or any(path.startswith(b.rstrip("/") + "/") for b in bound):
        return True
    parts = P(path).parts
    return parts[0] == "designs" and bool(CORPUS_DIRS & set(parts[2:-1]))


def corpus_bindings(rev: str) -> set[str]:
    """Paths a design.yaml binds as its program-corpus (`harness.program-corpus:`)."""
    out = set()
    for path in files_at(rev):
        if re.fullmatch(r"designs/[^/]+/design\.yaml", path):
            for m in re.finditer(r"^\s*program-corpus:\s*(\S+)", blob(rev, path), re.M):
                out.add(m.group(1).strip("'\""))
    return out


@dataclass
class Loss:
    kind: str        # counters | tests | corpus
    unit: str        # the design, tests directory, or file the count is kept for
    paths: list[str]  # the files that lost something; a decision names one, or its directory
    said: str


def count_in(rev: str, paths, pattern) -> dict[str, int]:
    return {p: len(pattern.findall(blob(rev, p))) for p in paths}


def losses(base: str, head: str) -> list[Loss]:
    before, after = files_at(base), files_at(head)
    moved = renames(base, head)
    in_rename = set(moved) | set(moved.values())
    every = sorted(moved.items()) + [(p if p in before else None, p if p in after else None)
                                     for p in sorted(changed(base, head) - in_rename)]
    out: list[Loss] = []

    def pairs(select):
        """(old path or None, new path or None) for every changed file `select` takes."""
        for old, new in every:
            if any(p and SKIP.search("/" + p) for p in (old, new)):
                continue
            if (old and select(old)) or (new and select(new)):
                yield old, new

    # counters and tests: a count per unit, compared before and after
    for kind, pattern, select, unit_of in (
            ("counters", COUNTER, is_counter_src, tree_of),
            ("tests", TEST_FN, lambda p: tests_dir(p) is not None, tests_dir)):
        tot_b, tot_a, who = defaultdict(int), defaultdict(int), defaultdict(list)
        for old, new in pairs(select):
            nb = len(pattern.findall(blob(base, old))) if old and select(old) else 0
            na = len(pattern.findall(blob(head, new))) if new and select(new) else 0
            for p, n, tot in ((old, nb, tot_b), (new, na, tot_a)):
                if p and select(p):
                    tot[unit_of(p)] += n
            if na < nb:
                who[unit_of(old)].append(f"{old}" + (" (deleted)" if new is None else
                                                     f" ({nb} → {na})"))
        for u in sorted(set(tot_b) | set(tot_a)):
            if tot_a[u] < tot_b[u]:
                paths = [w.split(" (")[0] for w in who[u]] or [u]
                what = "performance-counter references" if kind == "counters" else "test functions"
                out.append(Loss(kind, u, paths, f"{tot_b[u]} → {tot_a[u]} {what} in the changed "
                                f"files of {u}: " + "; ".join(who[u] or [u])))

    # corpus: a file deleted, or a data file shortened
    bound = corpus_bindings(base) | corpus_bindings(head)
    for old, new in pairs(lambda p: is_corpus(p, bound)):
        if not old:
            continue
        if new is None:
            out.append(Loss("corpus", old, [old], f"{old} deleted"))
            continue
        if P(old).suffix.lower() not in DATA_EXT:
            continue
        lb = sum(1 for l in blob(base, old).splitlines() if l.strip())
        la = sum(1 for l in blob(head, new).splitlines() if l.strip())
        if la < lb:
            out.append(Loss("corpus", new, [old, new], f"{new}: {lb} → {la} non-blank lines"))
    return out


def decisions_cited(base: str, head: str) -> set[str]:
    msgs = git("log", "--format=%B", f"{base}..{head}")
    return {f"D-{m}" for m in DECISION.findall(msgs)}


def decisions_dir(path: str) -> str:
    parts = P(path).parts
    if parts[0] == "designs" and len(parts) > 2:
        return f"designs/{parts[1]}/ndf/decisions"
    return "docs/ndf-harness/decisions"


def approved(loss: Loss, head: str, cited: set[str]) -> str | None:
    """The decision that approves this loss, or None."""
    ddir = decisions_dir(loss.paths[0])
    names = set()
    for p in loss.paths:
        names.add(p)
        names.add(str(P(p).parent))
    names.add(loss.unit)
    for d in sorted(cited):
        text = blob(head, f"{ddir}/{d}.md")
        if text and any(re.search(re.escape(n) + r"(?![\w.-])", text) for n in names if n != "."):
            return f"{ddir}/{d}.md"
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", default=None, help="default: the merge-base of HEAD and main")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--main", default="main")
    a = ap.parse_args()
    try:
        base = a.base or git("merge-base", a.head, a.main).strip()
    except subprocess.CalledProcessError as e:
        print(f"measure-guard: {e.stderr.strip()}", file=sys.stderr)
        return 2
    found = losses(base, a.head)
    cited = decisions_cited(base, a.head)
    bad = 0
    for l in found:
        by = approved(l, a.head, cited)
        if by:
            print(f"approved  {l.kind:8} {l.said} — by {by}")
        else:
            bad += 1
            print(f"REFUSED   {l.kind:8} {l.said}")
    if bad:
        print(f"\nmeasure-guard: {bad} loss(es) no decision approves (HAR-MEAS-001). Either keep "
              f"what is measured, or record why it goes in a D-NNNN of the affected tree's "
              f"decisions/ (designs/<d>/ndf/ under designs/, docs/ndf-harness/ otherwise) "
              f"that names the path, and cite it in a commit message on this branch.",
              file=sys.stderr)
        return 1
    if not found:
        print("measure-guard: nothing measured is lost")
    return 0


if __name__ == "__main__":
    sys.exit(main())
