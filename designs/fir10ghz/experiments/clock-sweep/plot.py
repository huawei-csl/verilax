#!/usr/bin/env python3
"""The curves a clock-period sweep exists to draw, from `sweep.tsv`.

    designs/fir10ghz/experiments/clock-sweep/plot.py --tsv <sweep.tsv> --out <dir>

`run.sh` calls this at the end of a sweep; it is separate so that a figure can
be redrawn from a measurement that took an hour without repeating the hour.

**Every x axis is the ACHIEVED period**, not the one P&R was asked for. A layout
that closed at 500 ps with 15 ps to spare is a 485 ps design and a layout that
missed by 40 ps is a 540 ps one; plotting either against its request would put a
point where no silicon runs. `closure` is the one figure that shows both, because
the gap between them is its subject.

Energy is per sample and follows from the pair: this block retires one sample per
clock, so E = P x T, and in these units 1 W x 1 ps is exactly 1 pJ.

**The figures are the readable form of `sweep.tsv`, never the evidence.** The TSV
is beside them with every number and its provenance header, which is also the
table view the two sub-3:1 series colors below oblige.

Colours, marks and forms follow the `dataviz` skill's reference palette: three
categorical slots (blue / orange / aqua, validated all-pairs in light mode),
the fixed status pair for closed-vs-not, recessive grid and axes, a legend
wherever more than one series is on the plot, and no dual-axis anywhere — where
two measures of different scale belong side by side they are two panels.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ModuleNotFoundError:                          # pragma: no cover - host setup
    sys.exit("plot.py: no matplotlib — `.venv/bin/pip install matplotlib`, or rerun "
             "the sweep with --no-plots and draw from sweep.tsv by hand")

# ── the reference palette, light surface ───────────────────────────────────
SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
AXIS = "#c3c2b7"
SERIES = ("#2a78d6", "#eb6834", "#1baf7a")           # slots 1-3: blue, orange, aqua
GOOD, CRITICAL = "#0ca30c", "#d03b3b"                # status, never a series colour

plt.rcParams.update({
    "font.size": 9,
    "figure.facecolor": SURFACE,
    "axes.facecolor": SURFACE,
    "savefig.facecolor": SURFACE,
    "axes.edgecolor": AXIS,
    "axes.labelcolor": INK2,
    "text.color": INK,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "grid.color": GRID,
    "grid.linewidth": 0.6,
    "axes.grid": True,
    "axes.axisbelow": True,
    "legend.frameon": False,
    "lines.linewidth": 2.0,
    "lines.markersize": 7,
    "lines.markeredgewidth": 1.0,
})


def read(tsv: Path) -> list[dict]:
    """`sweep.tsv`, numbers parsed, sorted by the period each point runs at."""
    with tsv.open() as handle:
        rows = list(csv.DictReader(
            (line for line in handle if not line.startswith("#")), delimiter="\t"))
    out = []
    for row in rows:
        try:
            point = {
                "target_ps": float(row["target_ps"]),
                "achieved_ps": float(row["achieved_ps"]),
                "slack_ps": float(row["slack_ps"]),
                "closed": row["closed"] == "yes",
                "area": float(row["area_um2"]),
                "cells": float(row["cells"]) if row.get("cells") else None,
                "cell_area": float(row["cell_area_um2"]) if row.get("cell_area_um2") else None,
                "drc": row.get("drc", ""),
            }
        except (KeyError, ValueError):
            continue
        for key, column in (("internal", "internal_w"), ("switching", "switching_w"),
                            ("leakage", "leakage_w"), ("total", "total_w"),
                            ("total_default", "total_default_w"),
                            ("pins", "annotated_pins"), ("pins_total", "pins_total"),
                            ("coverage", "coverage_pct")):
            try:
                point[key] = float(row[column])
            except (KeyError, TypeError, ValueError):
                point[key] = None
        point["energy_pj"] = (point["total"] * point["achieved_ps"]
                              if point["total"] is not None else None)
        point["energy_default_pj"] = (point["total_default"] * point["achieved_ps"]
                                      if point["total_default"] is not None else None)
        out.append(point)
    return sorted(out, key=lambda p: p["achieved_ps"])


def _save(fig, out: Path, name: str) -> str:
    out.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    for suffix, dpi in ((".png", 150), (".pdf", None)):
        fig.savefig(out / f"{name}{suffix}", dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    return f"{name}.png"


def _closure_marks(ax, xs, ys, points, label_closed="closed", label_missed="did not close"):
    """One series, two states — colour AND shape, so neither carries it alone."""
    ok = [(x, y) for x, y, p in zip(xs, ys, points) if p["closed"]]
    no = [(x, y) for x, y, p in zip(xs, ys, points) if not p["closed"]]
    if ok:
        ax.plot(*zip(*ok), "o", color=GOOD, markeredgecolor=SURFACE,
                linestyle="none", label=label_closed, zorder=3)
    if no:
        ax.plot(*zip(*no), "X", color=CRITICAL, markeredgecolor=SURFACE,
                markersize=9, linestyle="none", label=label_missed, zorder=3)


def _target_line(ax, target_ps: float | None):
    if target_ps is None:
        return
    ax.axvline(target_ps, color=MUTED, linewidth=1.0, linestyle=(0, (4, 3)), zorder=1)
    ax.annotate(f"target {target_ps:.0f} ps", xy=(target_ps, 1.0),
                xycoords=("data", "axes fraction"), xytext=(4, -11),
                textcoords="offset points", color=MUTED, fontsize=8)


def _min_marker(ax, xs, ys, unit: str):
    """The minimum of a product curve, direct-labelled — the point of the curve."""
    i = min(range(len(ys)), key=lambda k: ys[k])
    ax.plot([xs[i]], [ys[i]], "o", color=SERIES[0], markeredgecolor=SURFACE,
            markersize=9, zorder=4)
    ax.annotate(f"min {ys[i]:.3g} {unit}\nat {xs[i]:.0f} ps", xy=(xs[i], ys[i]),
                xytext=(0, -26), textcoords="offset points", ha="center",
                color=INK2, fontsize=8)
    ax.margins(y=0.24)


# ── the figures ────────────────────────────────────────────────────────────

def fig_area_vs_delay(points, out: Path, target_ps):
    fig, ax = plt.subplots(figsize=(5.4, 3.6))
    xs = [p["achieved_ps"] for p in points]
    ys = [p["area"] for p in points]
    ax.plot(xs, ys, color=SERIES[0], zorder=2)
    _closure_marks(ax, xs, ys, points)
    _target_line(ax, target_ps)
    ax.set_xlabel("achieved clock period  (ps)")
    ax.set_ylabel("die area  (µm²)")
    ax.set_title("Area against delay — what frequency costs in silicon", color=INK)
    ax.legend(loc="upper right")
    return _save(fig, out, "area-vs-delay")


def fig_at_product(points, out: Path, target_ps):
    fig, ax = plt.subplots(figsize=(5.4, 3.6))
    xs = [p["achieved_ps"] for p in points]
    ys = [p["area"] * p["achieved_ps"] / 1000.0 for p in points]     # µm²·ns
    ax.plot(xs, ys, color=SERIES[0], marker="o", markeredgecolor=SURFACE, zorder=2)
    _min_marker(ax, xs, ys, "µm²·ns")
    _target_line(ax, target_ps)
    ax.set_xlabel("achieved clock period  (ps)")
    ax.set_ylabel("area × delay  (µm²·ns)")
    ax.set_title("The AT product — one number for the geometry trade", color=INK)
    return _save(fig, out, "at-product")


def fig_power_vs_frequency(points, out: Path):
    have = [p for p in points if p["total"] is not None]
    if len(have) < 2:
        return None
    fig, ax = plt.subplots(figsize=(5.4, 3.6))
    ghz = [1000.0 / p["achieved_ps"] for p in have]
    internal = [p["internal"] * 1e3 for p in have]                   # mW
    switching = [p["switching"] * 1e3 for p in have]
    leakage = [p["leakage"] * 1e3 for p in have]
    ax.stackplot(ghz, internal, switching, leakage,
                 labels=("internal", "switching", "leakage"),
                 colors=SERIES, edgecolor=SURFACE, linewidth=1.0)
    total = [p["total"] * 1e3 for p in have]
    ax.plot(ghz, total, color=INK2, linewidth=1.2, linestyle=(0, (3, 2)), label="total")
    ax.set_xlabel("clock frequency  (GHz)")
    ax.set_ylabel("power  (mW)")
    ax.set_title("Power against frequency, at the period each layout achieved", color=INK)
    ax.legend(loc="upper left", ncols=2)
    return _save(fig, out, "power-vs-frequency")


def fig_energy_vs_delay(points, out: Path, target_ps):
    """The ET curve.

    Plotted as two lines and NOT as a dynamic/leakage stack: leakage is under
    1 % of the energy per sample here, so stacking it from zero spends the whole
    y range on a constant and leaves the 5 % the curve actually moves invisible.
    The split is in `sweep.tsv` and in power-vs-frequency, where the three
    components are comparable.
    """
    have = [p for p in points if p["energy_pj"] is not None]
    if len(have) < 2:
        return None
    fig, ax = plt.subplots(figsize=(5.4, 3.6))
    xs = [p["achieved_ps"] for p in have]
    total = [p["energy_pj"] for p in have]
    ax.plot(xs, total, color=SERIES[0], marker="o", markeredgecolor=SURFACE,
            label="annotated from the trace", zorder=3)
    ref = [(p["achieved_ps"], p["energy_default_pj"]) for p in have
           if p["energy_default_pj"] is not None]
    if len(ref) > 1:
        # The uniformly-modelled curve. It is a worse estimate at every point and
        # a comparable one across them, which is the only thing asked of it.
        ax.plot(*zip(*ref), color=SERIES[1], marker="s", markersize=5,
                markeredgecolor=SURFACE, linewidth=1.6, linestyle=(0, (3, 2)),
                label="default activity (uniform model)", zorder=2)
    i = min(range(len(total)), key=lambda k: total[k])
    ax.plot([xs[i]], [total[i]], "o", color=SERIES[0], markeredgecolor=SURFACE,
            markersize=10, zorder=4)
    ax.annotate(f"cheapest sample: {total[i]:.3g} pJ at {xs[i]:.0f} ps",
                xy=(xs[i], total[i]), xytext=(0, -22), textcoords="offset points",
                ha="center", color=INK2, fontsize=8)
    _target_line(ax, target_ps)
    ax.margins(y=0.22)
    ax.set_xlabel("achieved clock period  (ps)")
    ax.set_ylabel("energy per sample  (pJ)")
    ax.set_title("Energy per sample against delay — the ET curve", color=INK)
    # `best` and not a fixed corner: the two curves sit 2x apart in level, so
    # which corner is free depends on the data. The direct label below the
    # minimum is what a fixed `lower right` collided with.
    ax.legend(loc="best", fontsize=8)
    return _save(fig, out, "energy-vs-delay")


def fig_edp(points, out: Path, target_ps):
    have = [p for p in points if p["energy_pj"] is not None]
    if len(have) < 2:
        return None
    fig, ax = plt.subplots(figsize=(5.4, 3.6))
    xs = [p["achieved_ps"] for p in have]
    ys = [p["energy_pj"] * p["achieved_ps"] / 1000.0 for p in have]   # pJ·ns
    ax.plot(xs, ys, color=SERIES[0], marker="o", markeredgecolor=SURFACE, zorder=2)
    _min_marker(ax, xs, ys, "pJ·ns")
    _target_line(ax, target_ps)
    ax.set_xlabel("achieved clock period  (ps)")
    ax.set_ylabel("energy × delay  (pJ·ns)")
    ax.set_title("The energy-delay product, and where it bottoms out", color=INK)
    return _save(fig, out, "energy-delay-product")


def fig_pareto(points, out: Path):
    have = [p for p in points if p["energy_pj"] is not None]
    if len(have) < 2:
        return None
    fig, ax = plt.subplots(figsize=(5.4, 3.8))
    xs = [p["achieved_ps"] for p in have]
    ys = [p["energy_pj"] for p in have]
    # Constant-EDP hyperbolas, recessive: the contour a point sits on IS its EDP,
    # which is what makes this plot say something the two curves above do not.
    lo, hi = min(ys) * min(xs), max(ys) * max(xs)
    for k in (lo, (lo * hi) ** 0.5, hi):
        ax.plot(sorted(xs), [k / x for x in sorted(xs)], color=GRID,
                linewidth=1.0, zorder=1)
    ax.plot(xs, ys, color=SERIES[0], zorder=2)
    _closure_marks(ax, xs, ys, have)
    for p, x, y in zip(have, xs, ys):
        ax.annotate(f"{p['target_ps']:.0f}", xy=(x, y), xytext=(5, -10),
                    textcoords="offset points", color=MUTED, fontsize=7)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("achieved clock period  (ps, log)")
    ax.set_ylabel("energy per sample  (pJ, log)")
    ax.set_title("Energy against delay, labelled by the period asked for\n"
                 "(grey contours are constant energy×delay)", color=INK, fontsize=9)
    ax.legend(loc="upper right")
    return _save(fig, out, "energy-delay-pareto")


def fig_closure(points, out: Path):
    """Two panels and not two y-axes: the scales have nothing to do with each other."""
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(5.4, 4.6), sharex=True,
                                      gridspec_kw={"height_ratios": (2, 1)})
    xs = [p["target_ps"] for p in points]
    ys = [p["achieved_ps"] for p in points]
    top.plot(sorted(xs), sorted(xs), color=MUTED, linewidth=1.0,
             linestyle=(0, (4, 3)), label="asked = achieved", zorder=1)
    top.plot(xs, ys, color=SERIES[0], zorder=2)
    _closure_marks(top, xs, ys, points)
    top.set_ylabel("achieved period  (ps)")
    top.set_title("What P&R was asked for, and what it delivered", color=INK)
    top.legend(loc="upper left")

    slack = [p["slack_ps"] for p in points]
    colors = [GOOD if p["closed"] else CRITICAL for p in points]
    bottom.bar(xs, slack, width=[max(8.0, x * 0.035) for x in xs], color=colors,
               edgecolor=SURFACE, linewidth=1.0)
    bottom.axhline(0, color=AXIS, linewidth=1.0)
    bottom.set_xlabel("target clock period  (ps)")
    bottom.set_ylabel("setup slack  (ps)")
    return _save(fig, out, "closure")


def fig_cells(points, out: Path, target_ps):
    have = [p for p in points if p["cells"] is not None]
    if len(have) < 2:
        return None
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(5.4, 4.6), sharex=True)
    xs = [p["achieved_ps"] for p in have]
    top.plot(xs, [p["cells"] for p in have], color=SERIES[0], marker="o",
             markeredgecolor=SURFACE)
    top.set_ylabel("cells  (count)")
    top.set_title("How the netlist changes to make the period — cells, then their area",
                  color=INK, fontsize=9)
    bottom.plot(xs, [p["cell_area"] for p in have], color=SERIES[1], marker="o",
                markeredgecolor=SURFACE)
    bottom.set_ylabel("cell area  (µm²)")
    bottom.set_xlabel("achieved clock period  (ps)")
    for ax in (top, bottom):
        _target_line(ax, target_ps)
    return _save(fig, out, "cells-vs-delay")


def fig_coverage(points, out: Path, target_ps):
    """How much of each point's power was seeded rather than propagated.

    Not a figure about the design — a figure about the instrument, and the one
    that says how far the ET curve above may be trusted point to point. A flat
    line at 100 % is the answer TODO #108 landed; a line that slopes is the
    defect it was about, and the slope is the reason to distrust the ET curve
    rather than a property of the design.
    """
    have = [p for p in points if p.get("coverage")]
    if len(have) < 2:
        return None
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(5.4, 4.6), sharex=True)
    xs = [p["achieved_ps"] for p in have]
    top.plot(xs, [p["coverage"] for p in have], color=SERIES[2], marker="o",
             markeredgecolor=SURFACE)
    top.set_ylabel("pins seeded  (%)")
    top.set_ylim(0, 100)
    top.set_title("How much of each point was seeded, and what the rest cost",
                  color=INK, fontsize=9)
    gap = [(p["achieved_ps"], 100.0 * (p["total_default"] - p["total"]) / p["total"])
           for p in have if p["total"] and p["total_default"]]
    if gap:
        bottom.plot(*zip(*gap), color=SERIES[1], marker="o", markeredgecolor=SURFACE)
    bottom.axhline(0, color=AXIS, linewidth=1.0)
    bottom.set_ylabel("default over annotated  (%)")
    bottom.set_xlabel("achieved clock period  (ps)")
    for ax in (top, bottom):
        _target_line(ax, target_ps)
    return _save(fig, out, "annotation-coverage")


def fig_summary(points, out: Path, target_ps):
    """One sheet: the four curves a reader asks for first, side by side."""
    have = [p for p in points if p["energy_pj"] is not None]
    fig, axes = plt.subplots(2, 2, figsize=(9.6, 6.4))
    (a, b), (c, d) = axes

    xs = [p["achieved_ps"] for p in points]
    a.plot(xs, [p["area"] for p in points], color=SERIES[0])
    _closure_marks(a, xs, [p["area"] for p in points], points)
    a.set_xlabel("achieved period (ps)"); a.set_ylabel("die area (µm²)")
    a.set_title("area vs delay", color=INK, fontsize=9)
    a.legend(loc="upper right", fontsize=8)

    at = [p["area"] * p["achieved_ps"] / 1000.0 for p in points]
    b.plot(xs, at, color=SERIES[0], marker="o", markeredgecolor=SURFACE, markersize=5)
    b.set_xlabel("achieved period (ps)"); b.set_ylabel("area × delay (µm²·ns)")
    b.set_title("AT product", color=INK, fontsize=9)

    if have:
        hx = [p["achieved_ps"] for p in have]
        c.plot(hx, [p["energy_pj"] for p in have], color=SERIES[0], marker="o",
               markeredgecolor=SURFACE, markersize=5)
        c.set_xlabel("achieved period (ps)"); c.set_ylabel("energy/sample (pJ)")
        c.set_title("ET curve", color=INK, fontsize=9)

        ghz = [1000.0 / p["achieved_ps"] for p in have]
        d.stackplot(ghz, [p["internal"] * 1e3 for p in have],
                    [p["switching"] * 1e3 for p in have],
                    [p["leakage"] * 1e3 for p in have],
                    labels=("internal", "switching", "leakage"),
                    colors=SERIES, edgecolor=SURFACE, linewidth=1.0)
        d.set_xlabel("frequency (GHz)"); d.set_ylabel("power (mW)")
        d.set_title("power vs frequency", color=INK, fontsize=9)
        d.legend(loc="upper left", fontsize=8, ncols=3)
    for ax in (a, b, c):
        _target_line(ax, target_ps)
    return _save(fig, out, "summary")


def write_table(points, out: Path) -> str:
    """The same numbers as Markdown — what gets pasted back into the README.

    A result transcribed by hand is a result that can disagree with the TSV, and
    the README is the only part of an experiment that survives the next run.
    """
    out.mkdir(parents=True, exist_ok=True)
    lines = [
        "| Target | Achieved | Slack | Area | Cells | Power | Energy/sample | "
        "Default-activity | Seeded |",
        "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for p in sorted(points, key=lambda q: -q["target_ps"]):
        power = f"{p['total'] * 1e3:.2f} mW" if p["total"] is not None else "—"
        energy = f"{p['energy_pj']:.2f} pJ" if p["energy_pj"] is not None else "—"
        default = (f"{p['total_default'] * 1e3:.2f} mW"
                   if p["total_default"] is not None else "—")
        cover = f"{p['coverage']:.0f} %" if p["coverage"] is not None else "—"
        lines.append(
            f"| {p['target_ps']:.0f} ps | {p['achieved_ps']:.0f} ps | "
            f"{p['slack_ps']:+.0f} ps{'' if p['closed'] else ' ✗'} | "
            f"{p['area']:.0f} µm² | {p['cells']:.0f} | {power} | {energy} | "
            f"{default} | {cover} |")
    (out / "table.md").write_text("\n".join(lines) + "\n")
    return "table.md"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tsv", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--target-ps", type=float, default=600.0,
                    help="the design's own period, drawn as a reference — "
                         "CON-TIME-001, 600 ps since D-0013 (2026-09-28)")
    args = ap.parse_args(argv)

    points = read(args.tsv)
    if len(points) < 2:
        print(f"plot.py: {len(points)} point(s) in {args.tsv} — a curve needs two")
        return 1

    drawn = [
        fig_area_vs_delay(points, args.out, args.target_ps),
        fig_at_product(points, args.out, args.target_ps),
        fig_power_vs_frequency(points, args.out),
        fig_energy_vs_delay(points, args.out, args.target_ps),
        fig_edp(points, args.out, args.target_ps),
        fig_pareto(points, args.out),
        fig_closure(points, args.out),
        fig_cells(points, args.out, args.target_ps),
        fig_coverage(points, args.out, args.target_ps),
        fig_summary(points, args.out, args.target_ps),
    ]
    drawn = [one for one in drawn if one]
    drawn.append(write_table(points, args.out))
    print(f"plot.py: {len(drawn)} figure(s) over {len(points)} point(s) → {args.out}")
    for one in drawn:
        print(f"  {one}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
