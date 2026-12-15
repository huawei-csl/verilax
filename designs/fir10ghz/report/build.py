#!/usr/bin/env python3
"""The fir10ghz report, regenerated from the iteration log (TODO #130g).

    designs/fir10ghz/report/build.py                 # REPORT.md + figures/ beside this file
    designs/fir10ghz/report/build.py --check         # exit 1 if REPORT.md is not what the log says
    designs/fir10ghz/report/build.py --private \\
        --out <reports-internal>/fir10ghz-report.md \\
        --figures <reports-internal>/assets/fir10ghz-report   # the private rendering

**The log is the only source.** Every table and every plotted value is read from
the table at the top of `designs/fir10ghz/ITERATIONS.md`; the prose around them is
`report.template`, written by hand and quoting the log and the records it names. So
the report cannot disagree with the log: change a row and the next build changes
the report, and `--check` (run by `scripts/tests/test_fir10ghz_report.py`, and so
by `wt.sh verify`) fails until it has been rebuilt.

**Nothing is computed** — with one exception, named here: throughput. The block
accepts one sample and produces one result per cycle (FIR-RATE-001), so a step
that closes its target at TT delivers 1 / target samples per second; the
throughput-vs-area figure and its table divide 1000 by the target cell's number
(GS/s from ps) and say so. Everything else: a plotted value is a number that appears, as written, in
the log cell it was taken from — the first number of the cell unless `RULES` names
another pattern for that row, and every rule asserts it still matches, so a log
edit that moves a figure fails loudly instead of plotting the wrong one. A cell
that gives no number (`not recorded`, `unmeasured`, `—`, a sweep's range) plots
nothing. The same check runs over the hand-written prose: every number in
`report.template` must occur, as written, in the log or in one of the records it
cites (`SOURCES`), or `--check` names it.

**Every figure names its commit.** Each table row carries the commit its log row
cites first (a row reading *the same* takes the one above it), and the prose names
a step's commit with `{{c:<id>}}`, filled from the same cell; a row that cites none
stops the build. `scripts/results_ledger.py audit` then checks that every commit the
report cites is one `main` has.

Figures follow the `dataviz` skill's reference palette, as the clock sweep's
`plot.py` does: blue / orange / aqua in that fixed order (validated all-pairs in
light mode; aqua is under 3:1 against the surface, which the data table beside the
figures answers), filled marks for kept steps and hollow ones for probes and
instruments so the verdict is never colour alone, one y-scale per panel, and
recessive grid and axes.
"""
from __future__ import annotations

import argparse
import difflib
import importlib.util
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DESIGN = HERE.parent
REPO = DESIGN.parents[1]
LOG = DESIGN / "ITERATIONS.md"
TEMPLATE = HERE / "report.template"
OUT = HERE / "REPORT.md"
FIGURES = HERE / "figures"

# The records the prose may quote, beside the log.
SOURCES = [
    LOG,
    *sorted((DESIGN / "ndf" / "decisions").glob("D-001[6-9].md")),
    *sorted((DESIGN / "ndf" / "open").glob("Q-012.md")),
    *sorted((REPO / "designs" / "fir" / "ndf" / "decisions").glob("D-00*.md")),
    *sorted((REPO / "designs" / "fir" / "experiments").glob("*/README.md")),
    *sorted((DESIGN / "experiments").glob("*/README.md")),
]

# The steps the plots run along: fir's history, then this design's own steps.
# Lettered rows (I2a, I3p, ...) are probes of one step and are in the full table,
# not on the plots.
MAIN = re.compile(r"^[FI]\d+$")

COLUMNS = ["id", "date", "commit", "change", "target", "achieved", "area", "flops",
           "L", "power", "drc", "hold", "verdict", "record",
           "core_h", "peak_gib", "tokens", "money", "turns"]

NUM = r"(\d+(?:\.\d+)?)"

# Per-row extraction where a cell's first number is not the figure. Each entry is
# (column, regex); group 1 is the value (group 2, if present, the top of a range).
RULES: dict[tuple[str, str], tuple[str, str]] = {
    # I2's achieved cell leads with the SDC's 250 ps before the period reached there.
    ("I2", "achieved"): ("achieved", r"^250: " + NUM),
    # arith-routes' cell gives a wall for `fused` first; the route taken was `cs`.
    ("F10", "wall"): ("achieved", r"cs@400.*?wall ~" + NUM + r"–" + NUM),
    # I4..I7 explore several periods in one cell; the plot takes the one the
    # row is about: I4 its SDC (181.8), I5..I7 the 166 ps bracket of 166.7.
    ("I4", "achieved"): ("achieved", r"^181\.8: " + NUM),
    ("I5", "achieved"): ("achieved", r"166: " + NUM),
    ("I6", "achieved"): ("achieved", r"166: " + NUM),
    ("I7", "achieved"): ("achieved", r"166: " + NUM),
}

GOALS = [  # (period ps as the log writes it, label, the record that set it)
    ("250", "4 GHz (D-0015)"),
    ("181.8", "5.5 GHz (D-0018)"),
    ("166.7", "6 GHz (D-0020)"),
    ("153.8", "6.5 GHz (D-0027)"),
    ("140", "7.14 GHz (D-0029)"),
    ("113", "8.85 GHz (D-0031)"),
    ("100", "10 GHz (D-0016)"),
]


# ── reading the log ────────────────────────────────────────────────────────
def read_log(path: Path = LOG) -> tuple[list[dict], dict]:
    text = path.read_text(encoding="utf-8")
    rows, inside = [], False
    for line in text.splitlines():
        if line.startswith("| id |"):
            inside = True
            continue
        if inside:
            if not line.startswith("|"):
                break
            if set(line.replace("|", "").strip()) <= set("-: "):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
            if len(cells) != len(COLUMNS):
                sys.exit(f"build.py: a log row has {len(cells)} cells, not "
                         f"{len(COLUMNS)}: {line[:80]}")
            rows.append(dict(zip(COLUMNS, cells)))
    if not rows:
        sys.exit(f"build.py: no iteration table in {path}")
    m = re.search(r"Read (F\d+)–(F\d+) with one caveat", text)
    ff = set()
    if m:
        lo, hi = int(m.group(1)[1:]), int(m.group(2)[1:])
        ff = {f"F{i}" for i in range(lo, hi + 1)}
    return rows, {"ff": ff}


COMMIT = re.compile(r"`([0-9a-f]{7,40})`")


def row_commits(rows: list[dict]) -> dict[str, str]:
    """{row id: the commit its log cell cites first}; `the same` takes the row above's."""
    out, prev = {}, None
    for r in rows:
        m = COMMIT.search(r["commit"])
        if m:
            prev = m.group(1)
        elif plain(r["commit"]).strip() != "the same" or prev is None:
            sys.exit(f"build.py: the log's row {r['id']} cites no commit: {r['commit']!r}")
        out[r["id"]] = prev
    return out


def cite(commits: dict[str, str], rid: str) -> str:
    return f"`{commits[rid]}`"


def plain(cell: str) -> str:
    """A cell without emphasis or code marks, for matching numbers in it."""
    return cell.replace("**", "").replace("`", "")


def verdict_class(cell: str) -> str:
    v = plain(cell)
    if v.startswith("kept (instrument"):
        return "instrument"
    if v.startswith("kept"):
        return "kept"
    if "reproduction" in v:
        return "reproduction"
    return "probe"


def _rule(row: dict, metric: str, column: str, default: str):
    key = (row["id"], metric)
    column, pattern = RULES.get(key, (column, default))
    m = re.search(pattern, plain(row[column]))
    if key in RULES and not m:
        sys.exit(f"build.py: rule {key} no longer matches the log's "
                 f"{column!r} cell for {row['id']}: {row[column]!r}")
    return m


def _value(m, group: int = 1):
    return None if m is None or m.lastindex is None or m.lastindex < group else m.group(group)


def extract(row: dict) -> dict:
    """The plotted figures of one main row, each as the string the log wrote."""
    out = {"id": row["id"], "verdict": verdict_class(row["verdict"])}
    target = _value(_rule(row, "target", "target", r"^" + NUM + r"(?![\d…,]| /)"))
    sweep = target is None and re.match(r"^\d", plain(row["target"])) is not None
    out["sweep"] = sweep
    out["target"] = target
    if plain(row["achieved"]).strip() == "—" or sweep:
        for k in ("achieved", "area", "flops", "L", "power", "energy"):
            out[k] = None
    else:
        out["achieved"] = _value(_rule(row, "achieved", "achieved", r"^" + NUM))
        out["area"] = _value(_rule(row, "area", "area", r"^" + NUM))
        m = _rule(row, "flops", "flops", NUM + r" routed")
        out["flops_routed"] = m is not None
        out["flops"] = _value(m) or _value(_rule(row, "flops", "flops", r"^" + NUM))
        out["L"] = _value(_rule(row, "L", "L", r"^" + NUM))
        p = plain(row["power"])
        m = re.search(NUM + r" mW = " + NUM + r" pJ", p) or re.match(NUM + r" / " + NUM + r"$", p)
        if m:
            out["power"], out["energy"] = m.group(1), m.group(2)
        else:
            m = re.match(NUM + r" mW", p)
            out["power"], out["energy"] = (m.group(1) if m else None), None
    # The wall: the fastest any target reached, where a record states it.
    key = (row["id"], "wall")
    if key in RULES:
        m = _rule(row, "wall", "achieved", "")
        out["wall"], out["wall_hi"] = m.group(1), _value(m, 2)
        out["wall_as"] = f"~{m.group(1)}–{m.group(2)}" if out["wall_hi"] else m.group(1)
    else:
        out["wall"] = out["wall_hi"] = None
        for column in ("achieved", "change", "record"):
            m = re.search(r"wall (~|<)?" + NUM + r"(?:–" + NUM + r")?", plain(row[column]))
            if m:
                out["wall_as"] = m.group(0)[len("wall "):]
                out["wall"], out["wall_hi"] = m.group(2), m.group(3)
                break
    # Closes: the sign of the setup slack the cell states, `(+9.66 ps; …` or `WNS −239 ps`.
    m = re.search(r"(?:WNS |\()([+−]\d+(?:\.\d+)?)", plain(row["achieved"]))
    out["closes"] = None if sweep or m is None else m.group(1).startswith("+")
    return out


def points(rows: list[dict]) -> list[dict]:
    commits = row_commits(rows)
    return [{**extract(r), "commit": commits[r["id"]]} for r in rows if MAIN.match(r["id"])]


def f(v):
    return None if v is None else float(v)


# ── the figures ────────────────────────────────────────────────────────────
SURFACE, INK, INK2, MUTED = "#fcfcfb", "#0b0b0b", "#52514e", "#898781"
GRID, AXIS, BAND = "#e1e0d9", "#c3c2b7", "#efeee9"
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"


def _plt():
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ModuleNotFoundError:                      # pragma: no cover - host setup
        sys.exit("build.py: no matplotlib — `.venv/bin/pip install matplotlib`")
    plt.rcParams.update({
        "font.size": 9, "font.family": "DejaVu Sans",
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
        "savefig.facecolor": SURFACE, "axes.edgecolor": AXIS,
        "axes.labelcolor": INK2, "text.color": INK,
        "xtick.color": MUTED, "ytick.color": MUTED,
        "grid.color": GRID, "grid.linewidth": 0.6, "axes.grid": True,
        "axes.axisbelow": True, "legend.frameon": False,
        "lines.linewidth": 2.0, "lines.markersize": 7,
        "svg.fonttype": "none", "svg.hashsalt": "fir10ghz-report",
    })
    return plt


def _frame(ax, pts, ff):
    xs = list(range(len(pts)))
    ax.set_xticks(xs, [p["id"] for p in pts], fontsize=7.5)
    ax.set_xlim(-0.6, len(pts) - 0.4)
    ffx = [i for i, p in enumerate(pts) if p["id"] in ff]
    if ffx:
        ax.axvspan(min(ffx) - 0.5, max(ffx) + 0.5, color=BAND, zorder=0, linewidth=0)
    fork = next((i for i, p in enumerate(pts) if p["id"] == "I0"), None)
    if fork is not None:
        ax.axvline(fork - 0.5, color=AXIS, linewidth=1.0, zorder=1)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    return xs


def _series(ax, pts, key, color, label, marker="o", size=7):
    kept = [(i, f(p[key])) for i, p in enumerate(pts) if p.get(key) and p["verdict"] == "kept"]
    other = [(i, f(p[key])) for i, p in enumerate(pts) if p.get(key) and p["verdict"] != "kept"]
    if kept:
        ax.plot(*zip(*kept), marker, color=color, markeredgecolor=SURFACE, markersize=size,
                linestyle="none", label=f"{label}, kept step", zorder=3)
    if other:
        ax.plot(*zip(*other), marker, color=SURFACE, markeredgecolor=color, markersize=size,
                markeredgewidth=1.6, linestyle="none",
                label=f"{label}, probe / instrument / reproduction", zorder=3)


def _save(fig, out: Path, name: str, png: bool = False):
    out.mkdir(parents=True, exist_ok=True)
    # The private rendering takes PNG: its LaTeX cannot include an SVG without Inkscape.
    if not png:
        fig.savefig(out / f"{name}.svg", bbox_inches="tight", metadata={"Date": None})
    else:
        fig.savefig(out / f"{name}.png", bbox_inches="tight", dpi=200)


def figures(pts: list[dict], meta: dict, out: Path, png: bool = False) -> None:
    plt = _plt()
    ff = meta["ff"]

    # 1 — the period: what was asked, what was reached, and the wall.
    fig, ax = plt.subplots(figsize=(8.6, 4.4))
    _frame(ax, pts, ff)
    ax.set_yscale("log")
    for value, label in GOALS:
        ax.axhline(float(value), color=MUTED, linewidth=1.0, linestyle=(0, (4, 3)), zorder=1)
        # 181.8, 166.7, 153.8 and 140 lie about one label-height apart: the first
        # three labels sit just above their lines, 166.7's further right so that
        # it touches neither neighbour's, and 140's under its own, right too.
        below = value == "140"
        x0 = 7 if value in ("166.7", "140") else 0
        ax.annotate(f"{label}: {value} ps", xy=(x0, float(value)), xytext=(2, -9 if below else 1.5),
                    textcoords="offset points", color=INK2, fontsize=7.5)
    tgt = [(i, f(p["target"])) for i, p in enumerate(pts) if p["target"]]
    ax.plot(*zip(*tgt), "_", color=ORANGE, markersize=14, markeredgewidth=2.4,
            linestyle="none", label="target (the step's constraint)", zorder=2)
    _series(ax, pts, "achieved", BLUE, "achieved at the target")
    walls = [(i, p) for i, p in enumerate(pts) if p["wall"]]
    for i, p in walls:
        if p["wall_hi"]:
            ax.plot([i, i], [f(p["wall"]), f(p["wall_hi"])], color=AQUA, linewidth=2.0, zorder=2)
    ax.plot([i for i, _ in walls], [f(p["wall"]) for _, p in walls], "D", color=AQUA,
            markeredgecolor=SURFACE, markersize=6.5, linestyle="none",
            label="wall (fastest any target reached)", zorder=3)
    ax.set_ylabel("period, ps (log scale)")
    ax.set_yticks([100, 150, 200, 250, 300, 400, 500, 600, 800, 1000, 1500, 2000],
                  ["100", "150", "200", "250", "300", "400", "500", "600", "800",
                   "1000", "1500", "2000"])
    ax.minorticks_off()
    ax.set_ylim(90, 2300)
    ax.text(-0.4, 1250, "shaded: P&R at the\nFF corner (D-0012)", fontsize=7.5,
            color=INK2, va="center")
    ax.legend(loc="upper right", fontsize=7.5)
    fig.tight_layout()
    _save(fig, out, "period", png)
    plt.close(fig)

    # 2 — what it cost: four panels, one scale each.
    fig, axes = plt.subplots(2, 2, figsize=(8.6, 5.6), sharex=True)
    for ax, key, color, ylabel in (
            (axes[0][0], "area", BLUE, "area, µm²"),
            (axes[0][1], "flops", BLUE, "flip-flops"),
            (axes[1][0], "L", BLUE, "latency L, cycles"),
            (axes[1][1], "energy", BLUE, "energy, pJ per sample")):
        _frame(ax, pts, ff)
        _series(ax, pts, key, color, ylabel.split(",")[0])
        ax.set_ylabel(ylabel)
        ax.tick_params(axis="x", labelrotation=90)
    axes[1][0].set_yticks([1, 2, 3, 4, 5])
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, ["kept step", "probe / instrument / reproduction"], loc="upper center",
               ncol=2, fontsize=8, bbox_to_anchor=(0.5, 1.02))
    fig.text(0.5, -0.01, "shaded: P&R at the FF corner (D-0012). Flip-flops: routed where "
             "the log gives both counts, else the one count it gives.", ha="center",
             fontsize=7.5, color=INK2)
    fig.tight_layout(rect=(0, 0.01, 1, 0.96))
    _save(fig, out, "cost", png)
    plt.close(fig)


def throughput_points(pts: list[dict], ff: set) -> list[dict]:
    """The steps that closed their target at TT, with the rate that delivers.

    One sample per cycle (FIR-RATE-001): throughput = 1 / target. A step that
    missed its target has no rate it is known to run at, and an FF-corner step
    (D-0012) none at TT, so neither is on the curve.
    """
    out = []
    for p in pts:
        if p["closes"] and p["target"] and p.get("area") and p["id"] not in ff:
            out.append({**p, "gsps": 1000.0 / float(p["target"])})
    return out


def figure_throughput(pts: list[dict], meta: dict, out: Path, png: bool = False) -> None:
    plt = _plt()
    tp = throughput_points(pts, meta["ff"])
    fig, ax = plt.subplots(figsize=(8.6, 4.6))
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    kept = [p for p in tp if p["verdict"] == "kept"]
    other = [p for p in tp if p["verdict"] != "kept"]
    # The kept steps in order: the path the design took through the plane.
    ax.plot([f(p["area"]) for p in kept], [p["gsps"] for p in kept], "-", color=BLUE,
            linewidth=1.0, alpha=0.45, zorder=2)
    ax.plot([f(p["area"]) for p in kept], [p["gsps"] for p in kept], "o", color=BLUE,
            markeredgecolor=SURFACE, markersize=8, linestyle="none",
            label="kept step, closes its target at TT", zorder=3)
    if other:
        ax.plot([f(p["area"]) for p in other], [p["gsps"] for p in other], "o", color=SURFACE,
                markeredgecolor=BLUE, markeredgewidth=1.6, markersize=8, linestyle="none",
                label="reproduction", zorder=3)
    # Labels: steps that share a point (F13, F14, I0 at 250 ps / 454 µm²) share a label.
    groups: dict[tuple, list[str]] = {}
    for p in tp:
        groups.setdefault((p["area"], p["target"]), []).append(p["id"])
    # I12 sits just below and left of I13: its label goes to the left.
    left = {"I12"}
    for (area, target), ids in groups.items():
        y = 1000.0 / float(target)
        on_left = left & set(ids)
        ax.annotate(f"{', '.join(ids)}  {target} ps", xy=(float(area), y),
                    xytext=(-7 if on_left else 7, -3), textcoords="offset points",
                    ha="right" if on_left else "left", fontsize=7.5, color=INK2)
    # Iso-efficiency lines: constant throughput per area, through the plot's span,
    # each labelled near its left end, where no step sits, below the rising line.
    xs, ytop = [300.0, 900.0], 10.0
    for eff, xl in ((5, 470.0), (10, 400.0), (15, 330.0)):   # GS/s per 1000 µm²
        ax.plot(xs, [eff * x / 1000.0 for x in xs], color=MUTED, linewidth=0.8,
                linestyle=(0, (4, 3)), zorder=1)
        ax.annotate(f"{eff} GS/s per 1000 µm²", xy=(xl, eff * xl / 1000.0),
                    xytext=(2, -11), textcoords="offset points", ha="left",
                    rotation_mode="anchor", fontsize=7, color=MUTED)
    ax.set_xlim(300, 900)
    ax.set_ylim(0, ytop)
    ax.set_xlabel("area, µm² (post-route)")
    ax.set_ylabel("throughput, G samples / s (= 1 / target)")
    ax.legend(loc="upper left", fontsize=7.5)
    fig.tight_layout()
    _save(fig, out, "throughput", png)
    plt.close(fig)


def table_throughput(pts: list[dict], meta: dict) -> str:
    head = ["step", "commit", "verdict", "target ps", "throughput GS/s", "area µm²",
            "GS/s per 1000 µm²", "L", "energy pJ"]
    out = ["| " + " | ".join(head) + " |",
           "| --- | --- | --- | " + " | ".join(["---:"] * (len(head) - 3)) + " |"]
    for p in throughput_points(pts, meta["ff"]):
        out.append("| " + " | ".join([
            p["id"], f"`{p['commit']}`", p["verdict"], p["target"], f"{p['gsps']:.2f}", p["area"],
            f"{1000.0 * p['gsps'] / float(p['area']):.2f}", p.get("L") or "—",
            p.get("energy") or "—"]) + " |")
    return "\n".join(out)


# ── the tables ─────────────────────────────────────────────────────────────
def _link_fix(cell: str, private: bool) -> str:
    """Log links are relative to designs/fir10ghz/; re-aim them, or drop them."""
    def repl(m):
        text, target = m.group(1), m.group(2)
        if private or re.match(r"^[a-z]+:", target):
            return text if private else m.group(0)
        return f"[{text}](../{target})"
    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", repl, cell)


def table_steps(rows: list[dict], private: bool) -> str:
    # (heading, log column, relative width). The dash counts are pandoc's column
    # widths for the LaTeX rendering; Markdown viewers ignore them.
    cols = [("id", "id", 3), ("commit", "commit", 5), ("change", "change", 20),
            ("target ps", "target", 5),
            ("achieved ps (WNS)", "achieved", 12), ("area µm²", "area", 5),
            ("flops", "flops", 6), ("L", "L", 2), ("power mW / pJ per sample", "power", 9),
            ("verdict", "verdict", 7), ("record", "record", 9)]
    out = ["| " + " | ".join(h for h, _, _ in cols) + " |",
           "|" + "|".join("-" * w + (":" if k in ("target", "area", "flops", "L") else "-")
                          for _, k, w in cols) + "|"]
    commits = row_commits(rows)
    for r in rows:
        cells = [_link_fix(r[k], private) if k != "commit" else cite(commits, r["id"])
                 for _, k, _ in cols]
        if MAIN.match(r["id"]):
            cells[0] = f"**{cells[0]}**"
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out)


def table_points(pts: list[dict], meta: dict, floors: dict | None = None) -> str:
    head = ["step", "commit", "verdict", "corner", "target ps", "achieved ps", "closes",
            "wall ps", "area µm²", "flops", "L", "power mW", "energy pJ",
            "Δ vs the step before"]
    out = ["| " + " | ".join(head) + " |",
           "| --- | --- | --- | --- | " + " | ".join(["---:"] * (len(head) - 5)) + " | --- |"]
    deltas = step_deltas(pts, floors or {})
    for p in pts:
        wall = p.get("wall_as")
        closes = {True: "yes", False: "no", None: "—"}[p["closes"]]
        flops = p.get("flops")
        out.append("| " + " | ".join([
            p["id"], f"`{p['commit']}`", p["verdict"], "FF" if p["id"] in meta["ff"] else "TT",
            p["target"] or ("sweep" if p["sweep"] else "—"),
            p.get("achieved") or "—", closes, wall or "—", p.get("area") or "—",
            flops or "—", p.get("L") or "—", p.get("power") or "—",
            p.get("energy") or "—", deltas.get(p["id"], "—")]) + " |")
    return "\n".join(out)


# ── the noise floor (docs/ndf-harness HAR-NOISE-004) ──────────────────────
# A step's change against the one before it is marked within noise when it is no
# larger than this design's measured floor: the spread of setup slack (which is
# what moves the achieved period, target minus slack) and of routed area over
# name permutations of identical logic, read from designs/fir10ghz/noise.yaml.
def _noise() -> dict:
    spec = importlib.util.spec_from_file_location("fir10ghz_noise", REPO / "scripts" / "noise.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod.load_noise(DESIGN)


def noise_floors(noise: dict) -> dict:
    """{"ps": setup-slack floor in ps, "area": routed-area floor in µm²}, or {}."""
    try:
        pnr = noise["pnr"]
        return {"ps": 1000.0 * float(pnr["setup_slack_ns"]["floor"]),
                "area": float(pnr["design_area_um2"]["floor"]),
                "n": len(pnr["seeds"]), "commit": pnr["commit"], "measured": pnr["measured"]}
    except (KeyError, TypeError, ValueError):
        return {}


def _signed(x: float, unit: str) -> str:
    v = f"{x:+.2f}".rstrip("0").rstrip(".")
    return ("±0" if v in ("+0", "-0") else v.replace("-", "−")) + f" {unit}"


def step_deltas(pts: list[dict], floors: dict) -> dict[str, str]:
    """Each point's change against the step before it that has both figures."""
    out, prev = {}, None
    for p in pts:
        try:
            ach, area = float(p["achieved"]), float(p["area"])
        except (TypeError, ValueError, KeyError):
            continue
        if prev is not None:
            d_ach, d_area = ach - prev[0], area - prev[1]
            bits = []
            for d, unit, key in ((d_ach, "ps", "ps"), (d_area, "µm²", "area")):
                cell = _signed(d, unit)
                if floors and abs(d) <= floors[key] + 1e-9:
                    cell += " (within noise)"
                bits.append(cell)
            out[p["id"]] = ", ".join(bits)
        prev = (ach, area)
    return out


def noise_note(floors: dict) -> str:
    if not floors:
        return ("The last column is each step's change against the step before it. "
                "This design has no measured noise floor yet (`scripts/noise.py measure`, "
                "then `record`), so none of those changes can be told from the tools' own "
                "noise.")
    return (f"The last column is each step's change against the step before it, marked "
            f"*within noise* where it is no larger than this design's measured floor: "
            f"±{floors['ps']:g} ps of setup slack and ±{floors['area']:g} µm² of routed "
            f"area, the spread over {floors['n']} name permutations of identical logic at "
            f"`{floors['commit']}` ({floors['measured']}, [`noise.yaml`](../noise.yaml)). The "
            f"floor was measured on the RTL of that commit; for the earlier structures it "
            f"stands for the same tools' motion, not a measurement of theirs, and a spread "
            f"of a few samples is a lower bound on the noise.")


def table_cost(rows: list[dict]) -> str:
    by = {r["id"]: extract(r) for r in rows if MAIN.match(r["id"])}
    a, b, c, d = by["I0"], by["I3"], by["I8"], by["I10"]
    cs = row_commits(rows)
    out = [f"| | I0 — `fir` as forked, 4 GHz, {cite(cs, 'I0')} | I3 — closed at 5.5 GHz, "
           f"{cite(cs, 'I3')} | I8 — closed at 6 GHz, {cite(cs, 'I8')} "
           f"| I10 — closed at 6.5 GHz, {cite(cs, 'I10')} |",
           "| --- | ---: | ---: | ---: | ---: |"]
    for label, key in (("target ps", "target"), ("achieved ps", "achieved"),
                       ("area µm²", "area"), ("flip-flops (routed)", "flops"),
                       ("latency L, cycles", "L"), ("power mW", "power"),
                       ("energy pJ per sample", "energy")):
        out.append(f"| {label} | {a[key]} | {b[key]} | {c[key]} | {d[key]} |")
    return "\n".join(out)


def _figure(name: str, href: str, caption: str, private: bool) -> str:
    return f"![{caption}]({href}/{name}.{'png' if private else 'svg'})"


def render(private: bool, fig_href: str) -> str:
    rows, meta = read_log()
    pts = points(rows)
    floors = noise_floors(_noise())
    text = TEMPLATE.read_text(encoding="utf-8")
    text = re.sub(r"^<!--.*?-->\n", "", text, count=1, flags=re.S)   # the template's own note
    last = max(r["date"][:10] for r in rows if re.match(r"\d{4}-\d{2}-\d{2}", r["date"]))
    subs = {
        "{{steps}}": table_steps(rows, private),
        "{{points}}": table_points(pts, meta, floors),
        "{{noise}}": noise_note(floors),
        "{{cost}}": table_cost(rows),
        "{{throughput}}": table_throughput(pts, meta),
        "{{fig:throughput}}": _figure("throughput", fig_href,
                                      "Throughput (one sample per cycle) against area, every "
                                      "step that closed its target at TT", private),
        "{{fig:period}}": _figure("period", fig_href,
                                  "Period per step: target, achieved, wall (log scale)", private),
        "{{fig:cost}}": _figure("cost", fig_href,
                                "Area, flip-flops, latency and energy per sample, per step", private),
        "{{date}}": last,
    }
    for k, v in subs.items():
        text = text.replace(k, v)
    commits = row_commits(rows)

    def commit_of(m: re.Match) -> str:
        if m.group(1) not in commits:
            sys.exit(f"build.py: {m.group(0)} names no row of the log")
        return cite(commits, m.group(1))
    text = re.sub(r"\{\{c:([^}]+)\}\}", commit_of, text)
    if private:
        text = re.sub(r"(?<!!)\[([^\]]+)\]\((?![a-z]+:)([^)\s]+)\)", r"\1", text)
        # The title is the template's own heading, so it moves with the target.
        h1 = re.search(r"^# (.+)$", text, re.M)
        title = h1.group(1).replace('"', "'") if h1 else "fir10ghz"
        front = (f"---\ntitle: \"{title}\"\nsubtitle: \"every step of `fir` and "
                 "`fir10ghz`, regenerated from the iteration log\"\nauthor:\n  - Renzo Andri\n"
                 f"date: {last}\nlang: en\n---\n\n")
        text = front + text
    leftover = re.findall(r"\{\{[^}]+\}\}", text)
    if leftover:
        sys.exit(f"build.py: unknown placeholders in the template: {leftover}")
    return text


# ── the provenance check over the prose ────────────────────────────────────
IDS = re.compile(r"[A-Z]{2,}(?:-[A-Z]+)*-\d+|[DQ]-\d+|\b[FI]\d+[a-z]?(?:–[a-z])?\b|#\d+\w*"
                 r"|\b\d{4}-\d{2}-\d{2}\b|\b[0-9a-f]{7}\b|`[^`]*`|\]\([^)]*\)|\{\{[^}]*\}\}"
                 r"|\bW\s*/\s*\d|\b\d+:\d\b|\bD-\d+")


def unquoted_numbers() -> list[str]:
    corpus = "\n".join(p.read_text(encoding="utf-8") for p in SOURCES if p.exists())
    corpus = corpus.replace("−", "-")
    prose = IDS.sub(" ", TEMPLATE.read_text(encoding="utf-8")).replace("−", "-")
    bad = []
    for m in re.finditer(r"(?<![\w.])\d+(?:[.,]\d+)?(?![\w])", prose):
        n = m.group(0)
        if len(n.replace(".", "")) < 2 and "." not in n:
            continue                                  # single digits: counts, L, layers
        if not re.search(r"(?<![\d.])" + re.escape(n) + r"(?![\d])", corpus) and n not in bad:
            bad.append(n)
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--figures", type=Path, default=None,
                    help="where the SVGs go (default: figures/ beside --out)")
    ap.add_argument("--private", action="store_true",
                    help="the docs/reports-internal rendering: front matter, no links into "
                         "the public tree")
    ap.add_argument("--check", action="store_true",
                    help="rebuild in memory; fail if --out differs or the prose quotes a "
                         "number no record states")
    args = ap.parse_args(argv)
    figdir = args.figures or args.out.parent / "figures"
    try:
        href = figdir.resolve().relative_to(args.out.parent.resolve()).as_posix()
    except ValueError:
        sys.exit("build.py: --figures must be under the directory of --out")
    text = render(args.private, href)
    if args.check:
        rc = 0
        have = args.out.read_text(encoding="utf-8") if args.out.exists() else ""
        if have != text:
            sys.stdout.writelines(difflib.unified_diff(
                have.splitlines(True), text.splitlines(True), str(args.out), "rebuilt", n=1))
            print(f"\n{args.out} is not what the log says; rebuild it with "
                  f"`{Path(__file__).relative_to(REPO)}`")
            rc = 1
        bad = unquoted_numbers()
        if bad:
            print(f"report.template quotes numbers no source states: {', '.join(bad)}")
            rc = 1
        return rc
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    rows, meta = read_log()
    figures(points(rows), meta, figdir, png=args.private)
    figure_throughput(points(rows), meta, figdir, png=args.private)
    print(f"wrote {args.out} and the figures in {figdir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
