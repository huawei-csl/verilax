#!/usr/bin/env python3
"""Each freedom a change used, the check that cleared it, and how strong that check is.

    scripts/freedoms.py check                    # this branch against where it left main (wt.sh verify)
    scripts/freedoms.py check --base A --head B
    scripts/freedoms.py ledger                   # every declared use on main, and the undeclared ones found
    scripts/freedoms.py ledger --design fir --format tsv
    scripts/freedoms.py ladder                   # the rungs, and the stages that provide each

A specification leaves an implementer room: a `kind=option` clause names a
default and the values it may explore, a `level=may` clause permits without
requiring. A change that takes such a freedom says so in its commit message
(docs/ndf-harness HAR-FREE-001), one trailer line per use:

    Uses: fir:PRM-TAPS-001=8           # <design>:<clause>=<the value taken>
    Uses: PRM-TAPS-001=8               # the design may be left out when the commit touches one
    Cleared-by: conform-rtl, lec       # optional: the stages whose verdict clears it

There is no ledger file. `ledger` builds the record from the trailers on main
(HAR-FREE-001): one row per use, with the stage that cleared it, that stage's
rung on the strength ladder (HAR-FREE-002, read out of the clause at run time),
the evidence the main checkout's board holds for these exact design sources,
and the decisions the commit cites.

`check` is the gate (HAR-FREE-003). Two uses can be seen in a diff without
being declared: a `kind=option` clause whose `default=` moves, and a constant
the design's surface map binds to an option clause taking another value in the
code. Each must be named by a `Uses:` trailer on some commit of the branch, or
the branch is refused. A MAY clause used in prose cannot be seen in a diff, and
is left to review and to the ledger.

Exit 0 when every detected use is declared, 1 when one is not, 2 on a usage error.
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import subprocess
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath as P

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ndf  # noqa: E402  (the parser every tree is read with)

CLAUSE_ID = r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-\d+"
USES = re.compile(rf"^Uses:\s*(?:(?P<design>[A-Za-z0-9_.-]+):)?(?P<clause>{CLAUSE_ID})"
                  rf"\s*=\s*(?P<value>\S.*?)\s*$", re.M)
USES_LINE = re.compile(r"^Uses:.*$", re.M)
CLEARED = re.compile(r"^Cleared-by:\s*(?P<stages>.+?)\s*$", re.M)
DECISION = re.compile(r"\bD-(\d{4})\b")
DESIGN_PATH = re.compile(r"^designs/([^/]+)/")
LADDER_CLAUSE = "HAR-FREE-002"
HARNESS_TREE = "docs/ndf-harness"
NO_STAGE = "—"


def git(*args: str, check: bool = True) -> str:
    r = subprocess.run(["git", *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise subprocess.CalledProcessError(r.returncode, ["git", *args], r.stdout, r.stderr)
    return r.stdout if r.returncode == 0 else ""


def blob(rev: str, path: str) -> str:
    r = subprocess.run(["git", "show", f"{rev}:{path}"], capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""


def files_at(rev: str, prefix: str) -> list[str]:
    return git("ls-tree", "-r", "--name-only", rev, "--", prefix).splitlines()


# ── what a commit message declares ──────────────────────────────────────────

@dataclass
class Use:
    commit: str
    design: str          # "" when the trailer named none and the commit touches several
    clause: str
    value: str
    cleared_by: list[str] = field(default_factory=list)
    decisions: list[str] = field(default_factory=list)


def designs_touched(commit: str) -> list[str]:
    names = git("diff-tree", "--no-commit-id", "--name-only", "-r", "--root", commit).splitlines()
    return sorted({m.group(1) for p in names if (m := DESIGN_PATH.match(p))})


def declared(rng: str) -> tuple[list[Use], list[tuple[str, str]]]:
    """Every `Uses:` trailer in `rng`, and the `Uses:` lines that do not parse."""
    uses, malformed = [], []
    out = git("log", "--format=%H%x00%B%x01", rng)
    for record in out.split("\x01"):
        sha, _, msg = record.strip("\n").partition("\x00")
        if not sha:
            continue
        cleared = [s for m in CLEARED.finditer(msg)
                   for s in re.split(r"[,\s]+", m.group("stages")) if s]
        decisions = sorted({f"D-{d}" for d in DECISION.findall(msg)})
        good = set()
        touched = None
        for m in USES.finditer(msg):
            good.add(m.group(0))
            design = m.group("design") or ""
            if not design:
                touched = designs_touched(sha) if touched is None else touched
                design = touched[0] if len(touched) == 1 else ""
            uses.append(Use(sha, design, m.group("clause"), m.group("value"), cleared, decisions))
        malformed += [(sha, line) for line in USES_LINE.findall(msg) if line not in good]
    return uses, malformed


# ── what a diff shows ───────────────────────────────────────────────────────

@dataclass
class Detected:
    design: str
    clause: str
    where: str           # the file the value moved in
    before: str
    after: str


def clauses(rev: str, design: str) -> dict[str, ndf.Clause]:
    out = {}
    for path in files_at(rev, f"designs/{design}/ndf"):
        if path.endswith(".md"):
            for c in ndf._parse_file(path, blob(rev, path))[0]:
                out.setdefault(c.id, c)
    return out


def option_clauses(rev: str, design: str) -> dict[str, ndf.Clause]:
    return {cid: c for cid, c in clauses(rev, design).items() if c.kind == "option"}


def freedom_kind(clause: ndf.Clause | None) -> str:
    """`option`, `may`, or what the clause is when it is neither (the ledger shows it as it is)."""
    if clause is None:
        return "not in the tree"
    if clause.kind == "option":
        return "option"
    level = clause.meta.get("level", "")
    return "may" if level == "may" else f"{clause.kind} {level}".strip()


def option_value(clause: ndf.Clause) -> str:
    """What an option clause has chosen: its `default=` and every normative row stating one."""
    rows = [" ".join(line.split()) for b in clause.blocks for line in b.splitlines()
            if "default=" in line]
    head = f"default={clause.meta['default']}" if "default" in clause.meta else ""
    return " | ".join([head] * bool(head) + rows)


def shown(value: str) -> str:
    """`option_value` as a reader wants it: the normative rows, or the key when there are none."""
    if not value:
        return "(none)"
    parts = value.split(" | ")
    return " | ".join(parts[1:]) if len(parts) > 1 and parts[0].startswith("default=") else value


def assignment(text: str, symbol: str) -> str | None:
    m = re.search(rf"^{re.escape(symbol)}\s*(?::[^=\n]*)?=(?!=)\s*(.+?)\s*(?:#.*)?$", text, re.M)
    return m.group(1) if m else None


def surface_rows(rev: str, design: str) -> tuple[dict, list[dict]]:
    manifest = blob(rev, f"designs/{design}/design.yaml")
    m = re.search(r"^surface:\s*(\S+)", manifest, re.M)
    if not m:
        return {}, []
    try:
        surface = yaml.safe_load(blob(rev, m.group(1).strip("'\""))) or {}
    except yaml.YAMLError:
        return {}, []
    return surface.get("code") or {}, surface.get("facts") or []


def detect(base: str, head: str) -> list[Detected]:
    """Every option value that moved between `base` and `head`, in every design the diff touches."""
    changed = set(git("diff", "--name-only", base, head).splitlines())
    designs = sorted({m.group(1) for p in changed if (m := DESIGN_PATH.match(p))})
    found: list[Detected] = []
    for d in designs:
        after = option_clauses(head, d)
        if not after:
            continue
        before = option_clauses(base, d)
        seen = set()
        for cid, c in sorted(after.items()):
            if cid in before and (old := option_value(before[cid])) != (new := option_value(c)):
                found.append(Detected(d, cid, c.path, shown(old), shown(new)))
                seen.add(cid)
        code, facts = surface_rows(head, d)
        root = code.get("root")
        if not root:
            continue  # a map read from a model's JSON has no source text to compare
        for row in facts:
            cid, spec = row.get("clause"), row.get("code") or {}
            if cid not in after or cid in seen or "probe" in spec:
                continue
            module = spec.get("module", code.get("module", ""))
            path = f"{root}/{module.replace('.', '/')}.py"
            if path not in changed:
                continue
            symbols = ({spec["symbol"]} if "symbol" in spec else
                       set(re.findall(r"[A-Z][A-Z0-9_]*", spec.get("expr", ""))))
            old_text, new_text = blob(base, path), blob(head, path)
            for sym in sorted(symbols):
                old, new = assignment(old_text, sym), assignment(new_text, sym)
                if old is not None and new is not None and old != new:
                    found.append(Detected(d, cid, path, f"{sym} = {old}", f"{sym} = {new}"))
                    seen.add(cid)
                    break
    return found


def cmd_check(a) -> int:
    try:
        base = a.base or git("merge-base", a.head, a.main).strip()
    except subprocess.CalledProcessError as e:
        print(f"freedoms: {e.stderr.strip()}", file=sys.stderr)
        return 2
    uses, malformed = declared(f"{base}..{a.head}")
    named = {(u.design, u.clause) for u in uses} | {("", u.clause) for u in uses if not u.design}
    bad = 0
    for sha, line in malformed:
        bad += 1
        print(f"MALFORMED {sha[:8]}  {line!r} — write `Uses: <design>:<CLAUSE-ID>=<value>`")
    for u in uses:
        print(f"declared  {u.commit[:8]}  {u.design or '?'}:{u.clause}={u.value}"
              + (f"  cleared-by {', '.join(u.cleared_by)}" if u.cleared_by else ""))
    for f in detect(base, a.head):
        if (f.design, f.clause) in named or ("", f.clause) in named:
            print(f"used      {f.design}:{f.clause}  {f.where}: {f.before} → {f.after}")
        else:
            bad += 1
            print(f"REFUSED   {f.design}:{f.clause}  {f.where}: {f.before} → {f.after}")
    if bad:
        print(f"\nfreedoms: {bad} option value(s) moved with no `Uses:` trailer naming the clause "
              f"(HAR-FREE-003). Add `Uses: <design>:<CLAUSE-ID>=<value>` to a commit message on "
              f"this branch, and `Cleared-by: <stage>` for the check that clears it.",
              file=sys.stderr)
        return 1
    if not uses:
        print("freedoms: no option value moved, and no use is declared")
    return 0


# ── the strength ladder, out of the clause ──────────────────────────────────

def ladder(repo: Path) -> list[tuple[str, list[str], str]]:
    """[(rung, the stages that provide it, the note)], strongest first, from HAR-FREE-002."""
    tree = repo / HARNESS_TREE
    for path in sorted(tree.rglob("*.md")):
        rel = str(path.relative_to(repo))
        for c in ndf._parse_file(rel, path.read_text(encoding="utf-8"))[0]:
            if c.id != LADDER_CLAUSE:
                continue
            out = []
            for line in c.blocks[0].splitlines():
                if not line.strip():
                    continue
                rung, _, rest = line.strip().partition(" ")
                rest = rest.strip()
                if rest.startswith(NO_STAGE):
                    out.append((rung, [], rest[len(NO_STAGE):].strip()))
                else:
                    out.append((rung, rest.split(), ""))
            return out
    raise SystemExit(f"freedoms: {LADDER_CLAUSE} not found under {HARNESS_TREE}")


def rung_of(stages: list[str], rungs) -> str:
    """The strongest rung any of `stages` provides; `unranked` for a stage on no rung."""
    for rung, provided, _ in rungs:
        if any(s in provided for s in stages):
            return rung
    return "unranked"


def cmd_ladder(a) -> int:
    for rung, stages, note in ladder(HERE.parent):
        print(f"{rung:12} {' '.join(stages) if stages else NO_STAGE + ' ' + note}")
    return 0


# ── the ledger ──────────────────────────────────────────────────────────────

def main_checkout() -> Path:
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir").strip()
    return Path(common).parent


def _flow_report(repo: Path):
    spec = importlib.util.spec_from_file_location("flow_report", repo / "scripts" / "flow_report.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def board(repo: Path, design: str) -> dict[str, dict]:
    """The design's board state, one row per stage (`reports/status/logs/stages.tsv`)."""
    path = repo / "designs" / design / "reports" / "status" / "logs" / "stages.tsv"
    if not path.is_file():
        return {}
    lines = path.read_text().splitlines()
    head = lines[0].lstrip("# ").split("\t") if lines and lines[0].startswith("#") else []
    rows = {}
    for line in lines[1:]:
        cols = line.split("\t")
        rows[cols[0]] = dict(zip(head, cols + [""] * (len(head) - len(cols))))
    return rows


def design_tree(rev: str, design: str) -> str:
    return git("rev-parse", "-q", "--verify", f"{rev}:designs/{design}", check=False).strip()


def counts(repo: Path, design: str, stage: str, fr) -> str:
    build = repo / "designs" / design / "build"
    if stage == "lec":
        tsv = build / "lec" / "lec.tsv"
        if tsv.is_file():
            rows = [l.split("\t") for l in tsv.read_text().splitlines()[1:] if l.strip()]
            proven = sum(1 for r in rows if len(r) > 5 and r[5] == "PROVEN")
            return f"{proven}/{len(rows)} modules proven"
        return ""
    rel = fr.STIMULUS_STAGES.get(stage) if fr else None
    tally = fr.read_stimulus(build / rel) if rel else {}
    if tally.get("compared"):
        return f"{tally.get('matched', 0)}/{tally['compared']} compared, {tally.get('oracle')}"
    return ""


def evidence(repo: Path, use: Use, stages: list[str], fr) -> str:
    """What the main checkout's board holds for `stages` on exactly this commit's design sources."""
    rows, mine = board(repo, use.design), design_tree(use.commit, use.design)
    said = []
    for s in stages:
        row = rows.get(s)
        if not row:
            said.append(f"{s}: not on the board")
            continue
        ran = row.get("commit", "")
        same = (mine and not row.get("patchid") and ran
                and design_tree(ran, use.design) == mine)
        if not same:
            said.append(f"{s}: no run on these sources (board: {row.get('verdict')} at {ran or '?'})")
            continue
        n = counts(repo, use.design, s, fr)
        said.append(f"{s}: {row.get('verdict')} at {ran}" + (f", {n}" if n else ""))
    return "; ".join(said)


def undeclared(rng: str, known: set[tuple[str, str, str]]) -> list[tuple[str, Detected]]:
    """Option moves in `rng` that no trailer of their own commit names."""
    paths = ["designs/*/ndf/*", "designs/*/hw/*", "designs/*/tests/*"]
    shas = git("log", "--format=%H", "-G", "default=|^[A-Z][A-Z0-9_]* *[:=]", rng, "--", *paths).split()
    out = []
    for sha in shas:
        parent = git("rev-parse", "-q", "--verify", f"{sha}^", check=False).strip()
        if not parent:
            continue
        for f in detect(parent, sha):
            if (sha, f.design, f.clause) not in known and (sha, "", f.clause) not in known:
                out.append((sha, f))
    return out


def cmd_ledger(a) -> int:
    repo = main_checkout()
    rungs = ladder(HERE.parent)  # this checkout's clause; the board is the main checkout's
    rng = a.range or a.main
    uses, malformed = declared(rng)
    if a.design:
        uses = [u for u in uses if u.design == a.design]
    try:
        fr = _flow_report(HERE.parent)
    except Exception:  # the ledger still prints the rows; counts are an addition
        fr = None
    rows = []
    for u in uses:
        if u.cleared_by:
            rung, ev = rung_of(u.cleared_by, rungs), evidence(repo, u, u.cleared_by, fr)
        else:
            mine = [d for d in u.decisions
                    if blob(u.commit, f"designs/{u.design}/ndf/decisions/{d}.md")]
            rung, ev = ("review", "") if mine else ("none", "")
        kind = freedom_kind(clauses(u.commit, u.design).get(u.clause)) if u.design else "?"
        rows.append((u.commit[:8], u.design or "?", u.clause, kind, u.value,
                     ", ".join(u.cleared_by) or NO_STAGE, rung, ev or NO_STAGE,
                     ", ".join(u.decisions) or NO_STAGE))
    known = {(u.commit, u.design, u.clause) for u in uses}
    recent = a.main  # all of it, when it is shorter than --detect-last
    if git("rev-parse", "-q", "--verify", f"{a.main}~{a.detect_last}", check=False).strip():
        recent = f"{a.main}~{a.detect_last}..{a.main}"
    late = [] if a.no_detect else undeclared(a.range or recent, known)
    late = [(s, f) for s, f in late if not a.design or f.design == a.design]
    for sha, f in late:
        cited = sorted({f"D-{d}" for d in DECISION.findall(git("log", "-1", "--format=%B", sha))})
        rows.append((sha[:8], f.design, f.clause, "option", f"{f.before} → {f.after}",
                     NO_STAGE, "undeclared", NO_STAGE, ", ".join(cited) or NO_STAGE))

    head = ("commit", "design", "clause", "kind", "value", "cleared by", "rung", "evidence",
            "decisions")
    if a.format == "tsv":
        print("\t".join(head))
        for r in rows:
            print("\t".join(r))
        return 0
    print("| " + " | ".join(head) + " |")
    print("|" + "---|" * len(head))
    for r in rows:
        print("| " + " | ".join(c.replace("|", "\\|") for c in r) + " |")
    tally = defaultdict(int)
    for r in rows:
        tally[r[6]] += 1
    print("\n| rung | rows | provided by |")
    print("|---|---|---|")
    for rung, stages, note in rungs:
        print(f"| {rung} | {tally.get(rung, 0)} | {' '.join(stages) if stages else NO_STAGE + ' ' + note} |")
    for extra in ("unranked", "undeclared"):
        if tally.get(extra):
            print(f"| {extra} | {tally[extra]} | — |")
    for sha, line in malformed:
        print(f"\nmalformed trailer in {sha[:8]}: {line}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="the wt.sh verify gate")
    c.add_argument("--base", default=None, help="default: the merge-base of HEAD and main")
    c.add_argument("--head", default="HEAD")
    c.add_argument("--main", default="main")
    l = sub.add_parser("ledger", help="one row per use, generated from the trailers")
    l.add_argument("--design")
    l.add_argument("--main", default="main")
    l.add_argument("--range", default=None, help="a git range; default: all of main")
    l.add_argument("--detect-last", type=int, default=200,
                   help="look for undeclared option moves in main's last N commits (default 200)")
    l.add_argument("--no-detect", action="store_true", help="declared uses only")
    l.add_argument("--format", choices=("md", "tsv"), default="md")
    sub.add_parser("ladder", help="the strength ladder, from HAR-FREE-002")
    a = ap.parse_args(argv)
    return {"check": cmd_check, "ledger": cmd_ledger, "ladder": cmd_ladder}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
