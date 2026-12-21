#!/usr/bin/env python3
"""results_ledger.py — every headline figure of a design, with what produced it.

A number in a report is publishable only when a reader can get from it to the
commit it was measured at, the exact command that measured it, and the record it
was read from (the `flow` skill, "Every number is traceable and reproducible").
The records that hold the figures — `build/` and the status board — are ignored
files, so no clone has them, and a README that quotes a board quotes something
nobody else can see. This keeps a tracked ledger per design instead:
`designs/<d>/RESULTS.tsv`, one row per headline figure.

    collect --design D [--out F]   read the board's runs and the build's records,
                                   write the *candidate* ledger (ignored, beside
                                   the board; flow.sh calls this after each run)
    record  --design D|--all       in a worktree: recompute the candidate from the
                                   main checkout's board, map each run's commit to
                                   one main has, and merge into the tracked ledger;
                                   a row changes only when its figure changes
    check                          every tracked ledger is well formed and cites
                                   commits HEAD has
    tables [--check]               regenerate the README result tables from the
                                   ledgers (--check: exit 1 when one is stale)
    gate --base REV                a branch that adds a measured figure to a
                                   tracked report without a citation, or a line
                                   citing a commit main does not have, fails
    audit [PATH…] [--summary]      every line of the reports that states a figure,
                                   and whether it is cited; and every line citing
                                   a commit main does not have (`unresolved`)
    moves MSGFILE                  the `commit-msg` hook: a staged change to a
                                   ledger's DRC count (EXPLAINED) is refused
                                   unless the message gives old → new and a reason

Columns of a ledger row:

    figure      what is measured (FIGURES below)
    variant     the P&R variant (`base`, or the one --clock-ns/--relax-clock named);
                a layout built from a second front end (`flow.sh --hdl <h>`, into
                designs/<d>/build/<h>/) is `<h>:<variant>`, e.g. `spire:clk3600ps`
    corner      the PVT corner it is measured at, `-` where none applies
    value       exactly as the record holds it
    unit
    commit      the commit on main to check out to reproduce it, `-` if none
    measured_at the commit the run really ran on, when it is not `commit`
    patch       the run's patch id when it ran dirty (`:outside-inputs` when the
                patch touched none of the design's inputs)
    trace       main | mapped | dirty | untraceable (TRACES below)
    run         the run id, under designs/<d>/reports/status/logs/runs/ (for an
                `<h>:` variant, under designs/<d>/build/<h>/reports/status/…)
    command     the flow.sh line, with every option it was given
    record      the file and key the value was read from
    date        when the run started (UTC)

Run commits are mapped, not trusted: `wt.sh land` rebases a branch, so a run in a
worktree names a commit main never gets. Such a commit is mapped to the main
commit with the same patch id, and only when the design's inputs (INPUTS) are
byte-identical between the two; otherwise the row is `untraceable` and the
README tables withhold the figure until it is measured again at a commit main
has. Stdlib only.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

COLUMNS = ("figure", "variant", "corner", "value", "unit", "commit", "measured_at",
           "patch", "trace", "run", "command", "record", "date")

TRACES = {
    "main": "measured at a commit main has",
    "mapped": "measured at a branch commit that landed as `commit`, the design's inputs identical",
    "dirty": "measured with uncommitted changes to the design's inputs; the patch is not published",
    "untraceable": "no commit main has reproduces it; withheld from the README tables",
}
PUBLISHABLE = ("main", "mapped")

# (figure, record, key, unit, stage, corner key in that record or "")
# `record` is relative to the build root, with {pnr}, {power} and {signoff} for a
# variant's own file.
FIGURES = (
    ("clock_period", "pnr/{pnr}", "clock_period_ps", "ps", "pnr", ""),
    ("setup_slack", "pnr/{pnr}", "setup_slack_ns", "ns", "pnr", "corner"),
    ("setup_tns", "pnr/{pnr}", "tns_ns", "ns", "pnr", "corner"),
    ("setup_violations", "pnr/{pnr}", "setup_violations", "count", "pnr", "corner"),
    # Whether that slack clears the design's noise floor at that corner
    # (scripts/noise.py closure), and the slow corner's slack, reported beside
    # the deciding (typical) one's and deciding nothing: `=SS` is a corner the
    # key itself names.
    ("closure", "pnr/{pnr}", "closure", "verdict", "pnr", "corner"),
    ("setup_slack_ss", "pnr/{pnr}", "setup_slack_ns_ss", "ns", "pnr", "=SS"),
    ("setup_tns_ss", "pnr/{pnr}", "tns_ns_ss", "ns", "pnr", "=SS"),
    ("hold_violations", "pnr/{pnr}", "hold_violations", "count", "pnr", "hold_corner"),
    ("area", "pnr/{pnr}", "design_area_um2", "um2", "pnr", ""),
    ("utilization", "pnr/{pnr}", "utilization_pct", "%", "pnr", ""),
    ("drc_router", "pnr/{pnr}", "drc_violations", "count", "pnr", ""),
    ("power_total", "{power}", "total_w", "W", "power", "corner"),
    ("power_leakage", "{power}", "leakage_w", "W", "power", "corner"),
    ("power_activity", "{power}", "activity", "-", "power", ""),
    ("drc_own", "{signoff}", "drc_violations_design", "count", "signoff", ""),
    ("drc_library", "{signoff}", "drc_violations_library", "count", "signoff", ""),
    ("lvs", "{signoff}", "lvs", "verdict", "signoff", ""),
    ("glsim", "{signoff}", "glsim", "verdict", "signoff", ""),
    ("signoff", "{signoff}", "", "verdict", "signoff", ""),
)
# A stage that ran in a run, as opposed to one skipped, reused or not applicable.
RAN = ("ok", "PARTIAL", "FAIL", "KILLED")

HOST_PATH = re.compile(r"(?:/home/|/Users/|/storage/|/scratch/|/tmp/|/root/)\S*")


# ── records ──────────────────────────────────────────────────────────────────

def read_kv(path: Path) -> dict[str, list[str]]:
    """A `key<TAB>value…` record as {key: [fields…]}; comments and blanks skipped."""
    out: dict[str, list[str]] = {}
    try:
        text = path.read_text(errors="replace")
    except OSError:
        return out
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        out.setdefault(parts[0], parts[1:])
    return out


def first(kv: dict[str, list[str]], key: str, default: str = "") -> str:
    v = kv.get(key)
    return v[0] if v else default


@dataclass
class Run:
    name: str
    dir: Path
    meta: dict[str, list[str]]
    stages: dict[str, str] = field(default_factory=dict)
    seconds: float = 0.0

    @property
    def date(self) -> str:
        return first(self.meta, "date")

    @property
    def variant(self) -> str:
        return first(self.meta, "pnr_variant", "base") or "base"

    def started(self) -> float | None:
        try:
            t = _dt.datetime.strptime(self.date.replace(" UTC", ""), "%Y-%m-%d %H:%M")
        except ValueError:
            return None
        return t.replace(tzinfo=_dt.timezone.utc).timestamp()

    def ended(self) -> float | None:
        """When its last stage finished, near enough: the start plus every stage's
        wall time. A record written well after that is some other run's."""
        start = self.started()
        return None if start is None else start + self.seconds


def load_runs(board: Path, design: str) -> list[Run]:
    runs = []
    for meta in sorted((board / "logs" / "runs").glob("*/meta.tsv")):
        kv = read_kv(meta)
        if first(kv, "design") != design:
            continue
        run = Run(meta.parent.name, meta.parent, kv)
        for stage, f in read_kv(meta.parent / "run.tsv").items():
            run.stages[stage] = f[0] if f else ""
            try:
                run.seconds += float(f[1]) if len(f) > 1 and f[1] else 0.0
            except ValueError:
                pass
        runs.append(run)
    runs.sort(key=lambda r: (r.started() or 0, r.name))
    return runs


def producing_run(runs: list[Run], stage: str, variant: str, record: Path) -> Run | None:
    """The run whose output `record` is: the latest that ran `stage` for `variant`
    and was running when the record was last written. None when no run on the
    board was (a job whose record never reached the board wrote it)."""
    try:
        mtime = record.stat().st_mtime
    except OSError:
        return None
    for run in reversed(runs):
        if run.variant != variant or run.stages.get(stage) not in RAN:
            continue
        start, end = run.started(), run.ended()
        if start is None or start > mtime + 60:
            continue
        # The run's minute-rounded start, its report and fold after the last stage.
        return run if end is not None and mtime <= end + RUN_TAIL else None
    return None


RUN_TAIL = 15 * 60


def public_command(run: Run) -> str:
    """The run's flow.sh line, with any host path replaced by a placeholder."""
    cmd = first(run.meta, "invocation", "-")
    for k in ("src", "repo"):
        root = first(run.meta, k)
        if root:
            cmd = cmd.replace(root.rstrip("/") + "/", "")
    return HOST_PATH.sub("<path>", cmd) or "-"


def variants(build: Path) -> list[str]:
    out = ["base"] if (build / "pnr" / "pnr.txt").exists() else []
    for p in sorted((build / "pnr").glob("pnr-*.txt")):
        out.append(p.stem[len("pnr-"):])
    return out


def signoff_verdict(kv: dict[str, list[str]], stage_status: str) -> str:
    """The ledger's signoff cell. A record that meets the user's bar (2026-12-14,
    hdl/README.md) carries the gate's own `verdict` row, and that is the cell, with
    what it rests on beside it; otherwise the stage verdict and the three legs."""
    verdict = first(kv, "verdict")
    if verdict.startswith("SIGNED OFF"):
        said = first(kv, "verdict_said")
        return f"{verdict} ({said})" if said else verdict
    legs = []
    for leg in ("drc", "lvs", "glsim"):
        if leg in kv and kv[leg]:
            legs.append(f"{leg} {kv[leg][0]}")
    return f"{stage_status or '?'} ({', '.join(legs)})" if legs else (stage_status or "")


def hdls(design: str, root: Path) -> list[str]:
    """The second front ends `design.yaml` declares (`rtl-<h>:`), each built by
    `flow.sh --hdl <h>` into a build root of its own, designs/<d>/build/<h>/."""
    try:
        text = (root / "designs" / design / "design.yaml").read_text()
    except OSError:
        return []
    return sorted(set(re.findall(r"^rtl-([\w-]+):", text, re.M)))


def build_roots(design: str, root: Path) -> list[tuple[str, Path, Path]]:
    """(prefix, build root, its board) for the design's own front end and for each
    second one: an `--hdl` run keeps its records and its board under its own root."""
    build = root / "designs" / design / "build"
    out = [("", build, root / "designs" / design / "reports" / "status")]
    for h in hdls(design, root):
        out.append((f"{h}:", build / h, build / h / "reports" / "status"))
    return out


def run_dir(source: Path, design: str, row: dict[str, str]) -> Path:
    """The board directory that holds `row`'s run."""
    hdl = row["variant"].split(":", 1)[0] if ":" in row["variant"] else ""
    board = (source / "designs" / design / "build" / hdl / "reports" / "status") if hdl \
        else (source / "designs" / design / "reports" / "status")
    return board / "logs" / "runs" / row["run"]


def collect(design: str, root: Path) -> list[dict[str, str]]:
    """Candidate rows for `design` from the board and build root under `root`, and
    from each `--hdl` build root's own (P-0034)."""
    rows: list[dict[str, str]] = []
    for prefix, build, board in build_roots(design, root):
        rows += _collect(design, root, prefix, build, board)
    return rows


def _collect(design: str, root: Path, prefix: str, build: Path,
             board: Path) -> list[dict[str, str]]:
    runs = load_runs(board, design)
    rel = build.relative_to(root).as_posix()
    rows: list[dict[str, str]] = []
    for variant in variants(build):
        pnr = "pnr.txt" if variant == "base" else f"pnr-{variant}.txt"
        sign = "signoff/signoff.txt" if variant == "base" else f"signoff/{variant}/signoff.txt"
        # power.sh writes an exploration's record under power/<variant>/.
        pwr = "power/power.txt" if variant == "base" else f"power/{variant}/power.txt"
        pnr_kv = read_kv(build / "pnr" / pnr)
        for fig, rec, key, unit, stage, ckey in FIGURES:
            relrec = rec.format(pnr=pnr, signoff=sign, power=pwr)
            path = build / relrec
            kv = pnr_kv if relrec.startswith("pnr/") else read_kv(path)
            if not kv:
                continue
            if stage == "power":
                # A power record says which variant it measured.
                if (first(kv, "variant", "base") or "base") != variant:
                    continue
            run = producing_run(runs, stage, variant, path)
            if run is None and variant != "base":
                # A leftover record of an exploration no run on the board made: it
                # is not a figure anybody can trace, and listing it says nothing.
                continue
            if fig == "signoff":
                value = signoff_verdict(kv, run.stages.get("signoff", "") if run else "")
                where = relrec
            else:
                if key not in kv or not kv[key]:
                    continue
                value = kv[key][0]
                where = f"{relrec}:{key}"
            corner = (ckey[1:] if ckey.startswith("=") else first(kv, ckey)) if ckey else ""
            if not corner and ckey == "hold_corner":
                corner = first(pnr_kv, "hold_corner")
            dirty = run is not None and first(run.meta, "dirty") == "yes"
            rows.append({
                "figure": fig, "variant": prefix + variant, "corner": corner or "-",
                "value": value, "unit": unit,
                "commit": first(run.meta, "commit", "-") if run else "-",
                "measured_at": "-",
                "patch": first(run.meta, "patchid", "-") if dirty else "-",
                "trace": "dirty" if dirty else ("unmapped" if run else "untraceable"),
                "run": run.name if run else "-",
                "command": public_command(run) if run else "-",
                "record": f"{rel}/{where}",
                "date": run.date if run else "-",
            })
    return rows


# ── the ledger file ──────────────────────────────────────────────────────────

def header(design: str) -> str:
    return (
        f"# designs/{design}/RESULTS.tsv — {design}'s headline figures, each with the commit\n"
        "# and command that measured it. Written by `scripts/results_ledger.py record`; a row\n"
        "# changes only when its figure changes. Columns and trace values: the script's\n"
        "# docstring. To reproduce a row: check out `commit`, run `command`.\n")


def write_ledger(path: Path, design: str, rows: list[dict[str, str]]) -> str:
    rows = sorted(rows, key=_order)
    text = header(design) + "\t".join(COLUMNS) + "\n"
    for r in rows:
        text += "\t".join(_clean(r.get(c, "-")) for c in COLUMNS) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    old = path.read_text() if path.exists() else None
    if old != text:
        path.write_text(text)
    return text


def _clean(v: str) -> str:
    return (v or "-").replace("\t", " ").replace("\n", " ")


def _order(r: dict[str, str]):
    figs = [f[0] for f in FIGURES]
    return (r["variant"] != "base", r["variant"],
            figs.index(r["figure"]) if r["figure"] in figs else 99, r["corner"])


def read_ledger(path: Path) -> list[dict[str, str]]:
    rows = []
    cols: list[str] | None = None
    for line in path.read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if cols is None:
            cols = parts
            continue
        rows.append(dict(zip(cols, parts)))
    return rows


def ledger_columns(path: Path) -> list[str]:
    for line in path.read_text().splitlines():
        if line and not line.startswith("#"):
            return line.split("\t")
    return []


# ── commits: which one main has ──────────────────────────────────────────────

def git(*args: str, repo: Path = REPO, check: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          check=check)


def inputs(design: str, hdl: str) -> list[str]:
    """What a run of `design` reads, as git pathspecs: the design's tree (not its
    prose or this ledger), the flow's scripts (not their tests), the manifest of
    stages, and the toolchain pins it builds with."""
    tools = ["toolchains/openroad"]
    tools.append("toolchains/spire" if hdl == "spire" else "toolchains/pycircuit6")
    return [f"designs/{design}", "hdl", "scripts", "harness.yaml", *tools,
            f":(exclude)designs/{design}/RESULTS.tsv",
            f":(exclude)designs/{design}/ITERATIONS.md",
            ":(exclude)scripts/tests", ":(exclude,glob)**/README.md"]


def patch_files(patch: Path) -> list[str] | None:
    try:
        text = patch.read_text(errors="replace")
    except OSError:
        return None
    return sorted(set(re.findall(r"^diff --git a/(\S+) b/", text, re.M)))


def touches(paths: list[str], specs: list[str]) -> bool:
    inc = [s for s in specs if not s.startswith(":(")]
    exc = [re.sub(r"^:\([^)]*\)", "", s) for s in specs if s.startswith(":(")]

    def under(p: str, s: str) -> bool:
        if s.startswith("**/"):
            return p.endswith("/" + s[3:]) or p == s[3:]
        return p == s or p.startswith(s.rstrip("/") + "/")
    return any(any(under(p, s) for s in inc) and not any(under(p, s) for s in exc)
               for p in paths)


def map_commit(commit: str, specs: list[str], main: str = "main",
               repo: Path = REPO) -> tuple[str, str, str]:
    """(commit to cite, measured_at, trace) for a run that ran at `commit`."""
    full = git("rev-parse", "--verify", "-q", f"{commit}^{{commit}}", repo=repo).stdout.strip()
    if not full:
        return "-", commit, "untraceable"
    if git("merge-base", "--is-ancestor", full, main, repo=repo).returncode == 0:
        return full[:8], "-", "main"
    pid = _patch_ids(full, repo).get(full)
    base = git("merge-base", full, main, repo=repo).stdout.strip()
    if not pid or not base:
        return "-", full[:8], "untraceable"
    for cand, cpid in _patch_ids(f"{base}..{main}", repo).items():
        if cpid != pid:
            continue
        same = git("diff", "--quiet", full, cand, "--", *specs, repo=repo).returncode == 0
        return (cand[:8], full[:8], "mapped") if same else ("-", full[:8], "untraceable")
    return "-", full[:8], "untraceable"


_PIDS: dict[tuple[str, str], dict[str, str]] = {}


def _patch_ids(revs: str, repo: Path) -> dict[str, str]:
    """{commit: stable patch id} for one commit, or for every commit of a range."""
    key = (str(repo), revs)
    if key not in _PIDS:
        args = ["log", "-p", "--format=commit %H", "--no-merges"]
        args += [revs] if ".." in revs else ["-1", revs]
        log = git(*args, repo=repo).stdout
        out = subprocess.run(["git", "-C", str(repo), "patch-id", "--stable"], input=log,
                             capture_output=True, text=True).stdout
        _PIDS[key] = {c: p for p, c in (ln.split() for ln in out.splitlines() if ln.strip())}
    return _PIDS[key]


def resolve(rows: list[dict[str, str]], design: str, source: Path, repo: Path = REPO,
            main: str = "main") -> list[dict[str, str]]:
    """Give each candidate row the commit main has, or say it has none."""
    cache: dict[str, tuple[str, str, str]] = {}
    for r in rows:
        if r["run"] == "-":
            r.update(commit="-", trace="untraceable")
            continue
        meta = read_kv(run_dir(source, design, r) / "meta.tsv")
        specs = inputs(design, first(meta, "design_hdl", "pycircuit"))
        key = r["commit"]
        if key not in cache:
            cache[key] = map_commit(key, specs, main, repo)
        commit, measured, trace = cache[key]
        if r["patch"] != "-":
            files = patch_files(source / first(meta, "patch", "-"))
            if files is not None and not touches(files, specs):
                r["patch"] = f"{r['patch']}:outside-inputs"
            elif trace != "untraceable":
                trace = "dirty"
        r.update(commit=commit, measured_at=measured, trace=trace)
    return rows


def merge(old: list[dict[str, str]], new: list[dict[str, str]]) -> list[dict[str, str]]:
    """A row changes only when its figure does — or when the new measurement is
    traceable and the old one was not."""
    key = lambda r: (r["figure"], r["variant"], r["corner"])  # noqa: E731
    out = {key(r): r for r in old}
    for r in new:
        k = key(r)
        prev = out.get(k)
        if prev is None or prev["value"] != r["value"]:
            out[k] = r
        elif prev["trace"] not in PUBLISHABLE and r["trace"] in PUBLISHABLE:
            out[k] = r
    return list(out.values())


def main_checkout() -> Path:
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()
    return Path(common).parent if common else REPO


def tracked_designs(repo: Path = REPO) -> list[str]:
    out = git("ls-files", "designs/*/design.yaml", repo=repo).stdout.split()
    return sorted(p.split("/")[1] for p in out)


# ── check ────────────────────────────────────────────────────────────────────

def check(repo: Path = REPO) -> list[str]:
    errs = []
    for rel in ledger_paths(repo):
        path = repo / rel
        if tuple(ledger_columns(path)) != COLUMNS:
            errs.append(f"{rel}: columns are not {' '.join(COLUMNS)}")
            continue
        for n, r in enumerate(read_ledger(path), 1):
            where = f"{rel} row {n} ({r.get('figure')}, {r.get('variant')})"
            if r.get("trace") not in TRACES:
                errs.append(f"{where}: trace {r.get('trace')!r} is not one of {', '.join(TRACES)}")
            if not r.get("value") or r["value"] == "-":
                errs.append(f"{where}: no value")
            if any(HOST_PATH.search(v or "") for v in r.values()):
                errs.append(f"{where}: a host path")
            if r.get("trace") in PUBLISHABLE:
                c = r.get("commit", "-")
                if c == "-" or git("merge-base", "--is-ancestor", c, "HEAD",
                                   repo=repo).returncode != 0:
                    errs.append(f"{where}: commit {c} is not on this branch's history")
                if r.get("command", "-") == "-":
                    errs.append(f"{where}: no command")
    return errs


# ── the README tables ────────────────────────────────────────────────────────

LABELS = {
    "clock_period": "Clock period", "setup_slack": "Setup slack (WNS)",
    "setup_tns": "Setup TNS", "closure": "Closes outside the noise floor",
    "setup_slack_ss": "Setup slack, slow corner (reported)",
    "setup_tns_ss": "Setup TNS, slow corner (reported)",
    "hold_violations": "Hold violations",
    "area": "Area", "utilization": "Utilization", "drc_router": "DRC in the router",
    "power_total": "Power, total", "power_leakage": "Power, leakage",
    "drc_own": "KLayout DRC, the design's own cells",
    "drc_library": "KLayout DRC, library cells and generated vias",
    "lvs": "LVS", "glsim": "Gate-level simulation", "signoff": "Signoff verdict",
}
UNITS = {"um2": "µm²", "count": "", "verdict": "", "-": ""}
REGION = re.compile(r"(<!-- results(?:: ([\w-]+))? -->\n)(.*?)(<!-- /results -->)", re.S)


def fmt(r: dict[str, str]) -> str:
    v, u = r["value"], r["unit"]
    if u == "W":
        try:
            w = float(v)
            return f"{w * 1e3:.3g} mW" if w >= 1e-3 else f"{w * 1e6:.3g} µW"
        except ValueError:
            pass
    if u == "ns" and r["figure"].startswith("setup"):
        try:
            ps = round(float(v) * 1000)
            return f"{ps:+d} ps" if ps else "0 ps"
        except ValueError:
            pass
    unit = UNITS.get(u, u)
    return f"{v} {unit}".strip() if unit != "%" else f"{v} %"


def _cite(r: dict[str, str]) -> str:
    return f"`{r['commit']}` · `{r['run']}`"


def design_table(design: str, rows: list[dict[str, str]]) -> str:
    base = [r for r in rows if r["variant"] == "base"]
    by: dict[str, dict[str, str]] = {}
    for r in base:
        by.setdefault(r["figure"], r)
    lines = ["| Measure | Value | Corner | Measured at · run |", "| --- | --- | --- | --- |"]
    for fig in LABELS:
        r = by.get(fig)
        if r is None:
            continue
        if r["trace"] in PUBLISHABLE:
            extra = " (simulated activity)" if fig == "power_total" and (
                by.get("power_activity", {}).get("value") == "simulated") else ""
            lines.append(f"| {LABELS[fig]} | {fmt(r)}{extra} | {r['corner']} | {_cite(r)} |")
        else:
            lines.append(f"| {LABELS[fig]} | withheld — {r['trace']} | {r['corner']} | "
                         f"`{r.get('measured_at') or '-'}` · `{r['run']}` |")
    cmds = sorted({r["command"] for r in base if r["trace"] in PUBLISHABLE})
    note = (f"\nEach row is a line of [`designs/{design}/RESULTS.tsv`](designs/{design}/RESULTS.tsv),"
            " generated by `scripts/results_ledger.py tables`; to reproduce one, check out its"
            " commit and run " + (", ".join(f"`{c}`" for c in cmds) or "its command") + ".\n")
    return "\n".join(lines) + "\n" + note


# What the summary prints beside a slack for each closure verdict
# (scripts/noise.py closure). `violated` needs no word: the slack's sign says it.
CLOSURE_WORDS = {"closes": "outside noise", "inside-noise": "inside noise",
                 "floor-unmeasured": "floor unmeasured"}


def closure_word(verdict: str, slack: str) -> str:
    """The closure word for a summary cell: the ledger's verdict, or, for a slack
    that meets the clock with no verdict recorded (or one withheld), that none is."""
    if verdict in CLOSURE_WORDS:
        return CLOSURE_WORDS[verdict]
    try:
        met = float(slack) >= 0
    except ValueError:
        met = False
    if not met:
        return ""
    return "closure withheld" if verdict == "withheld" else "no closure verdict"


def summary_table(ledgers: dict[str, list[dict[str, str]]]) -> str:
    cols = ("clock_period", "setup_slack", "area", "power_total", "drc_own", "drc_library",
            "signoff")
    lines = ["| Design | Clock period | Setup slack | Area | Power | DRC own / library "
             "| Signoff | Measured at |",
             "| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |"]
    for design, rows in sorted(ledgers.items()):
        by = {r["figure"]: r for r in rows if r["variant"] == "base"}
        if not by:
            continue

        def cell(f: str) -> str:
            r = by.get(f)
            if r is None:
                return "—"
            return fmt(r) if r["trace"] in PUBLISHABLE else "withheld"
        commits = sorted({by[f]["commit"] for f in cols if f in by
                          and by[f]["trace"] in PUBLISHABLE})
        own = by.get("drc_own")
        drc = (f"{cell('drc_own')} / {cell('drc_library')}" if own else "—")
        slack = cell("setup_slack")
        if "setup_slack" in by and slack != "withheld":
            # A slack that meets the clock always says whether it is a closure
            # (HAR-NOISE-006): outside the design's noise floor, inside it, or
            # with no floor measured. A cell that prints only +10 ps lets it
            # read as one either way. A violated slack says so by its sign.
            verdict = cell("closure")
            said = closure_word(verdict, by["setup_slack"]["value"])
            slack += f" ({by['setup_slack']['corner']}{', ' + said if said else ''})"
            if verdict in CLOSURE_WORDS:
                commits = sorted(set(commits) | {by["closure"]["commit"]})
        lines.append(f"| [`{design}`]({design}/RESULTS.tsv) | {cell('clock_period')} | {slack} | "
                     f"{cell('area')} | {cell('power_total')} | {drc} | {cell('signoff')} | "
                     f"{', '.join(f'`{c}`' for c in commits) or '—'} |")
    return "\n".join(lines) + "\n"


def all_ledgers(repo: Path = REPO) -> dict[str, list[dict[str, str]]]:
    return {rel.split("/")[1]: read_ledger(repo / rel) for rel in ledger_paths(repo)}


def ledger_paths(repo: Path = REPO) -> list[str]:
    """The ledger of every design git tracks: an untracked tree under designs/ (a
    nested clone) is not this repository's to publish."""
    return [f"designs/{d}/RESULTS.tsv" for d in tracked_designs(repo)
            if (repo / "designs" / d / "RESULTS.tsv").exists()]


def render(text: str, ledgers: dict[str, list[dict[str, str]]]) -> str:
    """`<!-- results: <d> -->` holds one design's table (links from the top level),
    `<!-- results -->` the summary of every design (links from designs/)."""
    def sub(m: re.Match) -> str:
        design = m.group(2)
        body = (design_table(design, ledgers.get(design, [])) if design
                else summary_table(ledgers))
        return m.group(1) + body + m.group(4)
    return REGION.sub(sub, text)


TABLE_FILES = ("README.md", "designs/README.md")


def tables(repo: Path = REPO, write: bool = True) -> list[str]:
    ledgers = all_ledgers(repo)
    stale = []
    for rel in TABLE_FILES:
        path = repo / rel
        text = path.read_text()
        new = render(text, ledgers)
        if new != text:
            stale.append(rel)
            if write:
                path.write_text(new)
    return stale


# ── gate ─────────────────────────────────────────────────────────────────────

GATED = ("README.md", "designs/README.md", "designs/*/hw/README.md",
         "designs/*/ITERATIONS.md", "designs/*/experiments/README.md",
         "designs/*/report/*.md")
MEASURE = re.compile(
    r"(?<![\w.])[-+−]?\d[\d  ,.]*\s?(?:ps|ns|MHz|GHz|µm²|um2|mm²|mW|µW|uW|W)\b"
    r"|\b\d[\d  ,]*\s+(?:DRC\s+)?violations\b")
HEADING = re.compile(r"#{1,6}\s")
CITED = re.compile(r"`[0-9a-f]{7,40}`|RESULTS\.tsv|<!-- (?:target|not measured) -->")
COMMIT = re.compile(r"`([0-9a-f]{7,40})`")
# A commit of another repository, named as such in the words before the id (since
# the previous id on the line): a submodule's or a vendored tree's pin, pyCircuit's
# or Spire's own history, or a clone's "own repository" (a PDK that is not a
# submodule yet). Such an id is not this repository's to resolve.
FOREIGN = re.compile(r"pyCircuit|Spire|submodule|upstream|Nested|Bender|\bpin(?:s|ned)?\b"
                     r"|\bown repositor", re.I)


class Commits:
    """Whether a cited id is a commit `main` has: one of main's commits, or a
    submodule pin main's tree records. Ids are abbreviations, so a prefix match."""

    def __init__(self, repo: Path = REPO, main: str = "main"):
        ref = main if git("rev-parse", "--verify", "-q", main, repo=repo).returncode == 0 \
            else "HEAD"
        self.shas = git("rev-list", ref, repo=repo).stdout.split()
        self.shas += [ln.split()[2] for ln in git("ls-tree", "-r", ref, repo=repo
                                                  ).stdout.splitlines()
                      if ln.split()[1:2] == ["commit"]]
        self._seen: dict[str, bool] = {}

    def has(self, cid: str) -> bool:
        if cid not in self._seen:
            self._seen[cid] = any(s.startswith(cid) for s in self.shas)
        return self._seen[cid]

    def unresolved(self, text: str) -> list[str]:
        """The ids `text` cites that main does not have, other repositories' aside."""
        out, prev, foreign = [], 0, False
        for m in COMMIT.finditer(text):
            before, prev = text[prev:m.start()][-80:], m.end()
            # `a2df1a42` / `52768c97`: a list of ids carries the name before its first.
            foreign = bool(FOREIGN.search(before)) or (
                foreign and before.strip(" */,") in ("", "and", "or"))
            if not foreign and not self.has(m.group(1)):
                out.append(m.group(1))
        return out


def gate(base: str, repo: Path = REPO, main: str = "main") -> list[str]:
    """Added lines in a gated report that state a measured figure with no citation,
    or cite a commit main does not have."""
    diff = git("diff", "-U0", f"{base}", "HEAD", "--", *GATED, repo=repo).stdout
    hits, path, in_region = [], "", False
    regions = _generated_lines(repo)
    commits = Commits(repo, main)
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else ""
            continue
        m = re.match(r"@@ -\S+ \+(\d+)", line)
        if m:
            lineno = int(m.group(1))
            continue
        if not line.startswith("+") or line.startswith("+++"):
            continue
        text = line[1:]
        in_region = lineno in regions.get(path, set())
        lineno += 1
        bad = commits.unresolved(text)
        if bad:
            hits.append(f"{path}:{lineno - 1}: cites {', '.join(bad)}, which main does not "
                        f"have — {text.strip()[:100]}")
            continue
        if in_region or not MEASURE.search(text) or CITED.search(text):
            continue
        hits.append(f"{path}:{lineno - 1}: {text.strip()[:120]}")
    return hits


def _generated_lines(repo: Path) -> dict[str, set[int]]:
    out: dict[str, set[int]] = {}
    for rel in TABLE_FILES:
        try:
            text = (repo / rel).read_text()
        except OSError:
            continue
        for m in REGION.finditer(text):
            start = text.count("\n", 0, m.start()) + 1
            end = text.count("\n", 0, m.end()) + 1
            out.setdefault(rel, set()).update(range(start, end + 1))
    return out


VERDICTS = ("unresolved", "uncited", "section", "cited", "generated")


def audit(paths: list[Path], repo: Path = REPO,
          main: str = "main") -> list[tuple[str, int, str, str]]:
    """(file, line, text, verdict) for every line of `paths` stating a measured
    figure: `generated` (inside a results region), `cited` (the line names a
    commit or a ledger), `section` (its Markdown section does, as a log that
    states its commit once per entry does) or `uncited` — and for every line,
    figure or not, that cites a commit main does not have: `unresolved` (a
    branch commit `land` rebased away, or one a history rewrite renamed; another
    repository's id, named as such, is not one)."""
    regions = _generated_lines(repo)
    commits = Commits(repo, main)
    out = []
    for path in paths:
        try:
            lines = path.read_text(errors="replace").splitlines()
        except OSError:
            continue
        try:
            rel = str(path.resolve().relative_to(repo.resolve()))
        except ValueError:
            rel = str(path)
        section, cited_sections = [], set()
        sec, fence = 0, False
        for text in lines:
            if text.startswith("```"):
                fence = not fence
            # A Markdown heading is one to six `#` and a space, outside a code block;
            # prose that wraps onto `#130d's steps` does not start a section.
            if not fence and HEADING.match(text):
                sec += 1
            section.append(sec)
            if CITED.search(text) and not commits.unresolved(text):
                cited_sections.add(sec)
        for n, text in enumerate(lines, 1):
            if commits.unresolved(text):
                out.append((rel, n, text.strip(), "unresolved"))
                continue
            if not MEASURE.search(text):
                continue
            verdict = ("generated" if n in regions.get(rel, set())
                       else "cited" if CITED.search(text)
                       else "section" if section[n - 1] in cited_sections else "uncited")
            out.append((rel, n, text.strip(), verdict))
    return out


# ── moves: a DRC count that changes says why ─────────────────────────────────

# Figures whose every change a commit message must explain. A DRC count moved by
# a re-route, a deck change or a recount reads the same in a table, and three did
# move with no word (917 → 794 own cells in a subject-only commit); the rule the
# user set on 2026-12-14 is that each one says old → new and why.
EXPLAINED = ("drc_own", "drc_library")
ARROW = r"\s*(?:→|->|=>|⟶)\s*"
# Digit groups a person writes: `1 238`, `1,238`, `1 238` (narrow or thin space).
GROUPED = re.compile(r"(?<=\d)[ ,\u2009\u202f\u00a0](?=\d{3}(?!\d))")
REASON_WORDS = 3
_NOT_REASON = {"drc", "own", "library", "base", "count", "cells", "violations", "the", "to",
               "from", "a", "an", "of", "and"}


def _ledger_rows(spec: str, repo: Path) -> dict[tuple[str, str, str], str] | None:
    """`(figure, variant, corner) -> value` of the explained figures in a blob
    (`HEAD:<path>`, `:<path>` for the index); None when the blob does not exist."""
    got = git("show", spec, repo=repo)
    if got.returncode != 0:
        return None
    rows, cols = {}, None
    for line in got.stdout.splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if cols is None:
            cols = parts
            continue
        r = dict(zip(cols, parts))
        if r.get("figure") in EXPLAINED:
            rows[(r["figure"], r.get("variant", ""), r.get("corner", ""))] = r.get("value", "")
    return rows


def staged_moves(repo: Path = REPO) -> list[tuple[str, str, str, str, str]]:
    """Every explained figure the index changes or removes against HEAD, as
    (design, figure, variant, old, new); new is "" for a removed row. A row
    added where none was is a first measurement, not a move."""
    paths = git("diff", "--cached", "--name-only", "--", "designs/*/RESULTS.tsv",
                repo=repo).stdout.split()
    out = []
    for rel in paths:
        old = _ledger_rows(f"HEAD:{rel}", repo) or {}
        new = _ledger_rows(f":{rel}", repo) or {}
        for key, was in old.items():
            now = new.get(key, "")
            if now != was:
                out.append((rel.split("/")[1], key[0], key[1], was, now))
    return out


def _paragraphs(text: str) -> list[str]:
    lines = [ln for ln in text.splitlines() if not ln.startswith("#")]
    return [p for p in re.split(r"\n\s*\n", "\n".join(lines)) if p.strip()]


def explained(message: str, design: str, figure: str, old: str, new: str) -> bool:
    """Whether a commit message explains one move: a paragraph that gives
    `<old> → <new>` (`->` too; digit groups may be spaced or comma'd) and at
    least REASON_WORDS words besides the numbers and the figure's own name."""
    want = re.compile(r"(?<![\d.])" + re.escape(old) + ARROW
                      + (re.escape(new) if new else r"\S+") + r"(?![\d.])")
    for para in _paragraphs(message):
        flat = GROUPED.sub("", para)
        if not want.search(flat):
            continue
        rest = want.sub(" ", flat)
        words = [w for w in re.findall(r"[A-Za-z][A-Za-z'-]+", rest)
                 if w.lower() not in _NOT_REASON and w.lower() not in (design.lower(), figure)
                 and not w.startswith(("drc_", "DRC_"))]
        if len(words) >= REASON_WORDS:
            return True
    return False


def unexplained(message: str, repo: Path = REPO) -> list[str]:
    """The staged DRC moves `message` does not explain, one line each."""
    out = []
    for design, figure, variant, old, new in staged_moves(repo):
        if not explained(message, design, figure, old, new):
            out.append(f"designs/{design}/RESULTS.tsv: {figure} ({variant}) "
                       f"{old} → {new or 'removed'}")
    return out


# ── CLI ──────────────────────────────────────────────────────────────────────

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--design", required=True)
    c.add_argument("--root", type=Path, default=REPO, help="the checkout whose board to read")
    c.add_argument("--out", type=Path)
    r = sub.add_parser("record")
    g = r.add_mutually_exclusive_group(required=True)
    g.add_argument("--design")
    g.add_argument("--all", action="store_true")
    r.add_argument("--source", type=Path, help="the checkout whose board to read "
                   "(default: the main checkout)")
    sub.add_parser("check")
    t = sub.add_parser("tables")
    t.add_argument("--check", action="store_true")
    au = sub.add_parser("audit")
    au.add_argument("paths", nargs="*", type=Path,
                    help="reports to read (default: the gated ones)")
    au.add_argument("--summary", action="store_true", help="one line per file")
    gt = sub.add_parser("gate")
    gt.add_argument("--base", required=True)
    mv = sub.add_parser("moves")
    mv.add_argument("message", type=Path, help="the commit message file")
    a = ap.parse_args(argv)

    if a.cmd == "collect":
        rows = collect(a.design, a.root)
        out = a.out or a.root / "designs" / a.design / "reports" / "status" / "RESULTS.tsv"
        write_ledger(out, a.design, rows)
        print(f"results: {len(rows)} figure(s) of {a.design} -> {out}")
        return 0
    if a.cmd == "record":
        source = a.source or main_checkout()
        designs = tracked_designs() if a.all else [a.design]
        for d in designs:
            rows = resolve(collect(d, source), d, source)
            path = REPO / "designs" / d / "RESULTS.tsv"
            if not rows and not path.exists():
                continue
            old = read_ledger(path) if path.exists() else []
            merged = merge(old, rows)
            before = path.read_text() if path.exists() else ""
            after = write_ledger(path, d, merged)
            withheld = sum(1 for x in merged if x["trace"] not in PUBLISHABLE)
            print(f"results: {d}: {len(merged)} row(s), {withheld} withheld"
                  f"{'' if before != after else ', unchanged'}")
        return 0
    if a.cmd == "check":
        errs = check()
        for e in errs:
            print(f"results: {e}", file=sys.stderr)
        return 1 if errs else 0
    if a.cmd == "tables":
        stale = tables(write=not a.check)
        for s in stale:
            print(f"results: {s} {'is stale' if a.check else 'rewritten'} — "
                  "its result tables disagree with the ledgers")
        return 1 if (stale and a.check) else 0
    if a.cmd == "audit":
        paths = a.paths or [REPO / p for p in git("ls-files", *GATED).stdout.split()]
        rows = audit(paths)
        if a.summary:
            per: dict[str, dict[str, int]] = {}
            for f, _, _, v in rows:
                per.setdefault(f, dict.fromkeys(VERDICTS, 0))[v] += 1
            for f, c in per.items():
                print(f + "".join(f"\t{n} {k}" for k, n in c.items()))
        else:
            for f, n, text, v in rows:
                print(f"{f}:{n}\t{v}\t{text[:160]}")
        return 0
    if a.cmd == "gate":
        hits = gate(a.base)
        for h in hits:
            what = "a citation main cannot resolve" if ": cites " in h else "an uncited figure"
            print(f"results: {what} — {h}", file=sys.stderr)
        if hits:
            print("results: cite the commit on main it was measured at (`abc1234`), link "
                  "the design's RESULTS.tsv, or mark a non-measurement `<!-- target -->`; "
                  "another repository's id is named as such (`pyCircuit <id>`, a "
                  "submodule's pin)", file=sys.stderr)
        return 1 if hits else 0
    if a.cmd == "moves":
        bad = unexplained(a.message.read_text(errors="replace"))
        for b in bad:
            print(f"results: a DRC count moved with no explanation — {b}", file=sys.stderr)
        if bad:
            print("results: say in the message what moved it, as `<design> <figure> "
                  "<old> → <new>: <why>` (a re-route, a deck change, a recount); every "
                  "DRC count that changes says why", file=sys.stderr)
        return 1 if bad else 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
