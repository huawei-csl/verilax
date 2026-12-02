#!/usr/bin/env python3
r"""Draw every figure and write every table and number of the paper from the records.

Reads data/runs.json (measure.py), data/tile.json (collect_tile.py) and
data/net.json (tests/mempool_net.py, the network study of Figs. 4 and 5); writes
figures/*.pdf, generated/*.tex and derived.json. With data/axi.json (axi_study.py,
TODO #141m) also §V-E's figure and tables. With data/runs256.json (measure.py
--configs g4t16c4, TODO #141p) it also writes Table I and Figs. 13-15 on the full
256-core cluster: *_256.pdf, *_256.tex and derived256.json. With data/dma.json (measure_dma.py, the 256-core model per DMA backend count, TODO #141n)
it draws Fig. 10. With data/power_tile.json and power_tile_breakdown.json (TODO #141q,
D-0041, D-0042) it writes Table I's power columns and Fig. 17 for one routed tile. The architecture diagrams (Figs. 1,
2, 3, 8, 9) are draw_diagrams.py's, from the RTL's parameters and the NDF. The paper itself (TODO #R9: the
original's text, the TC 2023 article doi:10.1109/TC.2023.3307796 from its arXiv
source, with these results put in) is not published here; its private build runs
this script with --out into its own build directory. A number in the paper's text is a macro
from generated/macros.tex, never typed in. The fragments need nothing from the
paper's source: macros.tex provides the marking macros (\verbatimtext,
\adapted, \different) as plain text unless the document defines them first.

tab1_paper.tex is Table I in the paper's own layout, ours only. The other tables
set ours beside the paper's values (tc23), in a column labelled as the paper's,
scaled from 256 to the reduced cluster's core count where the quantity is per
core; DIFFERENCES.md reads those.

    python3 designs/mempool/reports/paper/scripts/make_figures.py [--out DIR]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import draw_diagrams  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
PAPER = HERE.parent
FIG = PAPER / "figures"
GEN = PAPER / "generated"
DERIVED = PAPER / "data" / "derived.json"

KERNELS = ("matmul", "conv2d", "dct", "axpy", "dotp")
LABEL = {"matmul": "matmul", "conv2d": "2dconv", "dct": "dct", "axpy": "axpy", "dotp": "dotp"}
CONFIGS = ("g4t2c2", "g1t4c4", "g2t2c4")
FULL = "g4t16c4"          # the paper's 256-core cluster, data/runs256.json (TODO #141p)
CFG_TEX = {"g4t2c2": "4\\,g $\\times$ 2\\,t $\\times$ 2\\,c", "g1t4c4": "1\\,g $\\times$ 4\\,t $\\times$ 4\\,c",
           "g2t2c4": "2\\,g $\\times$ 2\\,t $\\times$ 4\\,c"}
# each reduced cluster in words, for a panel's title
CFG_WORDS = {c: f"{c}: " + " \u00d7 ".join(f"{n} {w}{'s' if n != '1' else ''}" for n, w in
                                          zip(re.fullmatch(r"g(\d+)t(\d+)c(\d+)", c).groups(), ("group", "tile", "core")))
             for c in CONFIGS + (FULL,)}
APPS = ("raytrace", "bfs", "histeq")
APP_LABEL = {"raytrace": "ray tracing", "bfs": "BFS", "histeq": "histogram eq."}

# The paper's values (tc23), for the comparison columns only; acceptance.md
# restates each (VER-KERN-001, VER-SCALE-001, VER-DBUF-001, VER-APP-001).
P_TAB1 = {"matmul": (0.88, 285), "conv2d": (0.87, 336), "dct": (0.93, 168), "axpy": (0.76, 90), "dotp": (0.74, 92)}
P_FIG13 = {"matmul": (225, 231), "conv2d": (234, 256), "dct": (235, 256), "axpy": (195, 256), "dotp": (190, 245)}
P_DBUF = {"matmul": (0.94, 306), "dct": (0.99, 178), "conv2d": (0.98, 381)}
P_DBUF_REWORDED = {"matmul"}  # the paper prints this IPC as "94%"
P_APP = {"raytrace": 0.91, "bfs": 0.51, "histeq": 0.40}

# validated default categorical palette, slots in fixed order (dataviz skill)
C1, C2, C3, C4, C5, C6 = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"
INK, INK2, GRID = "#0b0b0b", "#52514e", "#d9d8d4"

plt.rcParams.update({
    "font.family": "serif", "font.size": 7, "axes.titlesize": 7, "axes.labelsize": 7,
    "xtick.labelsize": 6.5, "ytick.labelsize": 6.5, "legend.fontsize": 6.5,
    "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.5, "axes.axisbelow": True, "legend.frameon": False,
    "pdf.fonttype": 42, "savefig.bbox": "tight", "savefig.pad_inches": 0.02,
})
SAVE = {"metadata": {"CreationDate": None}}  # byte-identical on a re-run
COL = 3.45      # IEEEtran column width, inches


def load():
    runs = json.loads((PAPER / "data" / "runs.json").read_text())
    tile = json.loads((PAPER / "data" / "tile.json").read_text())
    by = {(r["config"], r["program"]): r for r in runs["runs"]}
    return runs, tile, by


def kernel_metrics(by, configs=CONFIGS):
    m = {}
    for c in configs:
        for k in KERNELS:
            p, s = by[(c, k)], by[(c, f"{k}_solo")]
            n = p["cores"]
            fin_mean = p["fin_sum"] / n
            ipc = p["instret"] / (n * p["cycles"])
            sync = 1 - fin_mean / p["cycles"]
            m[(c, k)] = {
                "cores": n, "cycles": p["cycles"], "ops": p["ops"], "opc": p["ops"] / p["cycles"],
                "ipc": ipc, "sync": sync, "stall": max(0.0, 1 - ipc - sync),
                "solo": s["cycles"], "speed_bar": n * s["cycles"] / p["cycles"],
                "speed_nobar": n * s["cycles"] / fin_mean,
            }
            if "classes" in p:   # VER-CNT-001's six classes from the core's counters (D-0035)
                tot = sum(p["classes"].values())   # n x cycles, give or take a few per core
                m[(c, k)].update({f"cls_{x}": v / tot for x, v in p["classes"].items()})
    return m


def dbuf_metrics(by, configs=CONFIGS):
    m = {}
    for c in configs:
        for k in KERNELS:
            r = by[(c, f"{k}_db")]
            n, db = r["cores"], r["db"]
            starts = [db["start"]] + [x["wake"] for x in db["rounds"][:-1]]
            rounds = []
            for i, x in enumerate(db["rounds"]):
                s = starts[i]
                rounds.append({"start": s, "mean_end": x["arr_sum"] / n, "last": x["last"], "wake": x["wake"],
                               "compute_share": (x["last"] - s) / (x["wake"] - s)})
            steady = [1, 2]
            span = rounds[2]["wake"] - rounds[0]["wake"]
            m[(c, k)] = {"cores": n, "cycles": r["cycles"], "opc": r["ops"] / r["cycles"],
                         "ipc": r["instret"] / (n * r["cycles"]),
                         "steady_opc": (r["ops"] / 4) * len(steady) / span,
                         "steady_compute_share": sum(rounds[i]["last"] - rounds[i]["start"] for i in steady) / span,
                         "initial": db["start"], "rounds": rounds}
    return m


def app_metrics(by, configs=("g4t2c2", "g1t4c4")):
    m = {}
    for c in configs:
        for a in APPS:
            r = by[(c, a)]
            sp = r["serial"] / r["parallel"]
            m[(c, a)] = {"cores": r["cores"], "parallel": r["parallel"], "serial": r["serial"],
                         "speedup": sp, "of_ideal": sp / r["cores"]}
    return m


# --- figures -------------------------------------------------------------------

# --- the network study (Figs. 4 and 5, VER-NET-001, VER-HYB-001, D-0032) ----------

TOPOS = (("toph", "TopH", C1), ("top4", "Top4", C2), ("top1", "Top1", C3))
TEX_TOPO = {"toph": "TopH", "top4": "TopFour", "top1": "TopOne"}     # macro names take no digits
TEX_PLOCAL = {"0.00": "Zero", "0.25": "TwentyFive", "0.50": "Fifty", "0.75": "SeventyFive", "1.00": "Hundred"}
PLOCAL = ("0.00", "0.25", "0.50", "0.75", "1.00")
# the paper's saturation throughputs (tc23 §3.3.1, Fig. 5), restated in VER-NET-001 / VER-HYB-001
P_NET_SAT = {"top1": 0.10, "top4": 0.37, "toph": 0.40}
P_HYB_SAT = {"0.00": 0.40, "0.25": 0.52, "0.50": 0.65, "0.75": 0.77, "1.00": 0.92}


def saturation(curve) -> float:
    """Accepted throughput on the plateau: the mean of the five highest loads."""
    return sum(p["throughput"] for p in curve[-5:]) / 5


def net_metrics(net):
    m = {"cycles": net["fig4"]["cycles"], "warmup": net["fig4"]["warmup"], "vehicle": net["vehicle"]}
    for t, _, _ in TOPOS:
        c = net["fig4"]["curves"][t]
        at = {round(p["lambda"], 3): p for p in c}
        m[t] = {"sat": saturation(c), "zero": c[0]["latency"],
                "lat35": at[0.35]["latency"], "lat35_issue": at[0.35]["latency_issue"],
                # the load where the generation-counted latency first exceeds 20 cycles
                "knee": next((p["lambda"] for p in c if p["latency"] > 20), None)}
    for q in PLOCAL:
        c = net["fig5"]["curves"][q]
        m[f"p{q}"] = {"sat": saturation(c), "zero": c[0]["latency"]}
    m["gain25"] = m["p0.25"]["sat"] / m["p0.00"]["sat"] - 1
    return m


def fig_network(net):
    fig, (a, b) = plt.subplots(1, 2, figsize=(COL, 1.45))
    for t, name, col in TOPOS:
        c = net["fig4"]["curves"][t]
        x = [p["lambda"] for p in c]
        a.plot(x, [p["throughput"] for p in c], color=col, lw=1.2, label=name)
        b.plot(x, [p["latency"] for p in c], color=col, lw=1.2)
    for ax in (a, b):
        ax.set_xlim(0, 0.5)
        ax.set_xlabel("injected load (req/core/cycle)")
    a.set_ylim(0, 0.5)
    a.set_ylabel("throughput (req/core/cycle)")
    b.set_ylim(0, 20)
    b.set_ylabel("average latency (cycles)")
    a.legend(loc="upper left")
    fig.tight_layout(w_pad=1.0)
    fig.savefig(FIG / "fig04_network.pdf", **SAVE)
    plt.close(fig)


def fig_hybrid(net):
    fig, (a, b) = plt.subplots(1, 2, figsize=(COL, 1.45))
    cols = (C1, C2, C3, C4, INK2)
    for q, col in zip(PLOCAL, cols):
        c = net["fig5"]["curves"][q]
        x = [p["lambda"] for p in c]
        lab = f"{float(q) * 100:.0f} %"
        a.plot(x, [p["throughput"] for p in c], color=col, lw=1.2, label=lab)
        b.plot(x, [p["latency"] for p in c], color=col, lw=1.2)
    for ax in (a, b):
        ax.set_xlim(0, 1)
        ax.set_xlabel("injected load (req/core/cycle)")
    a.set_ylim(0, 1)
    a.set_ylabel("throughput (req/core/cycle)")
    b.set_ylim(0, 20)
    b.set_ylabel("average latency (cycles)")
    h, l = a.get_legend_handles_labels()
    fig.tight_layout(w_pad=1.0)
    fig.legend(h, l, loc="lower center", bbox_to_anchor=(0.5, 0.97), ncol=5, handlelength=1.2,
               columnspacing=0.9, title="$p_{local}$", title_fontsize=6.5)
    fig.savefig(FIG / "fig05_hybrid.pdf", **SAVE)
    plt.close(fig)


def write_net(nm, mac):
    """Ours beside the paper's saturation throughputs; the macros of §3.3."""
    lines = ["% written by scripts/make_figures.py from data/net.json -- do not edit",
             "topology & \\multicolumn{2}{c}{saturation (req/core/cycle)} & zero-load latency & latency at 0.35 \\\\",
             " & paper & ours & (cycles) & (cycles) \\\\"]
    for t, name, _ in TOPOS:
        x = nm[t]
        lines.append(f"{name} & {tc23(f(P_NET_SAT[t]))} & {ours(f(x['sat'], 3))} & {ours(f(x['zero']))} & "
                     f"{ours(f(x['lat35'], 1) if x['lat35'] < 100 else '$>$100')} \\\\")
    lines.append("\\midrule")
    lines.append("$p_{local}$ & & & & \\\\")
    for q in PLOCAL:
        x = nm[f"p{q}"]
        lines.append(f"{float(q) * 100:.0f}\\,\\% & {tc23(f(P_HYB_SAT[q]))} & {ours(f(x['sat'], 3))} & "
                     f"{ours(f(x['zero']))} & \\\\")
    (GEN / "tab_network.tex").write_text("\n".join(lines) + "\n")
    for t, _, _ in TOPOS:
        mac[f"Net{TEX_TOPO[t]}Sat"] = f(nm[t]["sat"], 3)
        mac[f"Net{TEX_TOPO[t]}Zero"] = f(nm[t]["zero"], 2)
    mac["NetTopHLatThirtyFive"] = f(nm["toph"]["lat35"], 1)
    mac["NetTopHLatThirtyFiveIssue"] = f(nm["toph"]["lat35_issue"], 1)
    for q in PLOCAL:
        mac[f"Hyb{TEX_PLOCAL[q]}Sat"] = f(nm[f"p{q}"]["sat"], 3)
    mac["HybGainTwentyFive"] = f(nm["gain25"] * 100, 0)
    mac["NetCycles"] = str(nm["cycles"])


def paper_dma():
    """Fig. 10 as VER-DMA-001 restates it: {backends: [% per size]}, and the sizes in KiB."""
    text = (PAPER.parents[1] / "ndf" / "50-verification" / "acceptance.md").read_text()
    body = text.split("{#VER-DMA-001}", 1)[1].split("```text ndf:normative", 1)[1].split("```", 1)[0]
    lines = [l for l in body.splitlines() if l.strip()]
    sizes = [int(x) for x in lines[0].split()[1:-1]]
    rows = {}
    for l in lines[1:]:
        who, vals = re.match(r"\s*([\d, ]+?)\s{2,}(.*)", l).groups()
        pct = [float(v.strip("≈%")) for v in vals.split() if v != "%"]
        for b in who.split(","):
            rows[int(b)] = pct
    return sizes, rows


def fig_dma(dma):
    """Fig. 10: group-port utilization per backend count and transfer size, both directions."""
    sizes, paper = paper_dma()
    cols = dict(zip((1, 2, 4, 8, 16), (C1, C2, C3, C4, C5)))
    fig, axes = plt.subplots(1, 2, figsize=(COL * 2.05, 1.75), sharey=True)
    for ax, d, title in zip(axes, ("in", "out"), ("L2 \u2192 SPM", "SPM \u2192 L2")):
        for p in dma["points"]:
            t = sorted((x for x in p["transfers"] if x["dir"] == d), key=lambda x: x["bytes"])
            ax.plot([x["bytes"] // 1024 for x in t], [100 * x["util"] for x in t], marker="o", ms=2.5,
                    lw=1.1, color=cols[p["backends"]], label=f"{p['backends']} backend{'s' if p['backends'] > 1 else ''}")
        for b in (4, 16):
            ax.plot(sizes, paper[b], ls="--", lw=0.8, marker="x", ms=3, color=cols[b], alpha=0.7,
                    label=f"paper, {'1/2/4' if b == 4 else b}")
        ax.set_xscale("log", base=2)
        ax.set_xticks(sizes, [str(s) for s in sizes])
        ax.minorticks_off()
        ax.set_xlabel("transfer size (KiB)")
        ax.set_title(title, color=INK)
        ax.set_ylim(0, 105)
    axes[0].set_ylabel("group AXI port utilization (%)")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", bbox_to_anchor=(0.5, 1.14), ncol=7)
    fig.savefig(FIG / "fig10_dma.pdf", **SAVE)
    plt.close(fig)


def fig_scaling(km, configs=CONFIGS, name="fig13_scaling.pdf"):
    fig, axes = plt.subplots(1, len(configs), figsize=(COL * 2.05 / 3 * max(len(configs), 1.5), 1.55), sharey=True,
                             squeeze=False)
    axes = axes[0]
    w = 0.38
    for ax, c in zip(axes, configs):
        xs = range(len(KERNELS))
        a = [km[(c, k)]["speed_bar"] for k in KERNELS]
        b = [km[(c, k)]["speed_nobar"] for k in KERNELS]
        ax.bar([x - w / 2 - 0.01 for x in xs], a, w, color=C1, label="with final barrier")
        ax.bar([x + w / 2 + 0.01 for x in xs], b, w, color=C2, label="without final barrier")
        n = km[(c, KERNELS[0])]["cores"]
        ax.axhline(n, color=INK2, lw=0.8, ls="--")
        ax.text(-0.5, n + 0.3 * n / 16, f"ideal = {n}", ha="left", va="bottom", color=INK2, fontsize=6)
        if n == 256:   # the full cluster: the paper's bars (tc23 Fig. 13) as markers on ours
            for dx, j, lab in ((-w / 2 - 0.01, 0, "paper"), (w / 2 + 0.01, 1, None)):
                ax.scatter([x + dx for x in xs], [P_FIG13[k][j] for k in KERNELS], marker="_", s=90,
                           linewidths=1.6, color=INK, zorder=3, label=lab)
        ax.set_xticks(list(xs), [LABEL[k] for k in KERNELS], rotation=35, ha="right")
        ax.set_title(CFG_WORDS[c], color=INK)
        ax.set_ylim(0, 18.5 * n / 16)
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel(f"speed-up over one core ({n} cores)")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", bbox_to_anchor=(0.5, 1.12 if len(configs) > 1 else 1.2), ncol=len(l))
    fig.savefig(FIG / name, **SAVE)
    plt.close(fig)


def fig_breakdown(km, configs=CONFIGS, name="fig14_breakdown.pdf"):
    rows = [(c, k) for k in KERNELS for c in configs]
    height = max(1.6, 2.6 * len(rows) / 15)
    fig, ax = plt.subplots(figsize=(COL, height))
    ys = []
    y = 0
    for i, (c, k) in enumerate(rows):
        if i and rows[i - 1][1] != k:
            y += 0.6
        ys.append(y)
        y += 1
    if all("cls_compute" in km[r] for r in rows):   # the paper's six classes, from the counters
        parts = (("cls_compute", "compute", C1), ("cls_control", "control", C2),
                 ("cls_sync", "synchronization", C3), ("cls_icache", "I$", C4), ("cls_lsu", "LSU", C5),
                 ("cls_raw", "RAW", C6))
    else:   # a record from before the counters: three parts, from instret and the finish times
        parts = (("ipc", "issuing (IPC)", C1), ("stall", "stalled (I$, LSU, RAW together)", C4),
                 ("sync", "asleep at the final barrier", C3))
    for i, (key, lab, col) in enumerate(parts):
        left = [sum(km[r][q[0]] for q in parts[:i]) * 100 for r in rows]
        ax.barh(ys, [km[r][key] * 100 for r in rows], 0.8, left=left, color=col, label=lab,
                edgecolor="white", linewidth=0.6)
    ax.set_yticks(ys, [f"{LABEL[k]}  {c}" for c, k in rows], fontsize=6)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("share of the timed region's core-cycles (%)")
    ax.grid(axis="y", visible=False)
    # below the x label, at a fixed distance whatever the figure's height
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.42 / (0.77 * height)), ncol=3 if len(parts) == 6 else 2)
    fig.savefig(FIG / name, **SAVE)
    plt.close(fig)


def fig_dbuf(dm, cfg="g4t2c2", name="fig15_dbuf.pdf"):
    fig, ax = plt.subplots(figsize=(COL, 1.9))
    for i, k in enumerate(KERNELS):
        d = dm[(cfg, k)]
        tot = d["rounds"][-1]["wake"]
        ax.broken_barh([(0, d["initial"] / tot * 100)], (i - 0.35, 0.7), color=C2)
        for r in d["rounds"]:
            ax.broken_barh([(r["start"] / tot * 100, (r["last"] - r["start"]) / tot * 100)], (i - 0.35, 0.7),
                           color=C1, edgecolor="white", linewidth=0.6)
            ax.broken_barh([(r["last"] / tot * 100, (r["wake"] - r["last"]) / tot * 100)], (i - 0.35, 0.7),
                           color=C2, edgecolor="white", linewidth=0.6)
        ax.text(101, i, f"{tot:,} cyc", va="center", fontsize=6, color=INK2)
    ax.set_yticks(range(len(KERNELS)), [LABEL[k] + "_db" for k in KERNELS])
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel(f"time, % of the run ({cfg}); four rounds")
    ax.grid(axis="y", visible=False)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=C1, label="compute (until the last core arrives)"),
                       Patch(color=C2, label="DMA only (cores wait for the transfer)")],
              loc="upper center", bbox_to_anchor=(0.45, -0.3), ncol=2)
    fig.savefig(FIG / name, **SAVE)
    plt.close(fig)


# --- tables and macros -------------------------------------------------------------

def tex_name(k: str) -> str:
    """A kernel's name as part of a TeX macro name, which takes letters only."""
    return k.capitalize().replace("2", "Two")


def problem_size(k: str, cfg: str) -> str:
    """A kernel's weak-scaled problem size on a cluster named g<G>t<T>c<C> (D-0027)."""
    g, t, c = (int(x) for x in re.fullmatch(r"g(\d+)t(\d+)c(\d+)", cfg).groups())
    cores, line = g * t * c, g * t * 16  # 16 banks per tile; a line is one word per bank
    if k == "matmul":
        n = {16: 64, 64: 128, 256: 256}[cores]
        return f"{n} $\\times$ {n}"
    if k in ("axpy", "dotp"):
        return f"{384 * cores:,}".replace(",", "\\,")
    rows = 96 * 4 // (16 // c) if k == "conv2d" else 48 * c
    return f"{rows} $\\times$ {line}"


def thin(n: int) -> str:
    """An integer with TeX thin spaces between its thousands."""
    return f"{n:,}".replace(",", "\\,")


def f(x, d=2):
    return f"{x:.{d}f}"


# The marking of a cell by its relation to the paper (#R9; macros.tex provides
# the three macros, the paper's source may colour them):
# ours, in the paper's table, orange; the paper's own value as printed, green;
# the paper's value rescaled (per core, or to 16 cores) or reworded, orange.
PCT = "\\,\\%"


def ours(x):
    return f"\\adapted{{{x}}}"


def tc23(x):
    return f"\\verbatimtext{{{x}}}"


def tc23_restated(x):
    return f"\\adapted{{{x}}}"


def write_tables(runs, tile, by, km, dm, am, nm):
    GEN.mkdir(exist_ok=True)
    mac = {}

    # Table I, reduced: IPC and OP/cycle; power and GOPS/W not run
    lines = []
    for k in KERNELS:
        for j, c in enumerate(CONFIGS):
            x = km[(c, k)]
            pi, po = P_TAB1[k]
            first = f"\\multirow{{3}}{{*}}{{{LABEL[k]}}}" if j == 0 else ""
            paper = (f"\\multirow{{3}}{{*}}{{{tc23(f(pi))}}} & \\multirow{{3}}{{*}}{{{tc23_restated(f(po / 256, 3))}}}"
                     if j == 0 else " & ")
            lines.append(f"{first} & {c} & {ours(format(x['cycles'], ','))} & {ours(f(x['ipc']))} & {ours(f(x['opc'], 1))} & "
                         f"{ours(f(x['opc'] / x['cores'], 3))} & {paper} \\\\")
        lines.append("\\midrule" if k != KERNELS[-1] else "")
    (GEN / "tab1_kernels.tex").write_text("\n".join(lines).replace(",", "\\,") + "\n")

    # Table I in the paper's own layout (Kernel, Size, Util, Power, OP/cycle,
    # GOPS/W), ours only, a row per reduced cluster; power is not run yet
    lines = []
    for k in KERNELS:
        for j, c in enumerate(CONFIGS):
            x = km[(c, k)]
            first = f"\\multirow{{3}}{{*}}{{{LABEL[k]}}}" if j == 0 else ""
            lines.append(f"{first} & {ours(problem_size(k, c))} & {c} & {ours(f(x['ipc']))} & n/r & "
                         f"{ours(f(x['opc'], 1))} & n/r \\\\")
        lines.append("\\midrule" if k != KERNELS[-1] else "")
    (GEN / "tab1_paper.tex").write_text("\n".join(lines) + "\n")

    # Fig. 13 as a table, beside the paper's fraction of ideal
    lines = []
    for k in KERNELS:
        pb, pn = P_FIG13[k]
        cells = " & ".join(ours(f"{f(km[(c, k)]['speed_bar'], 1)} / {f(km[(c, k)]['speed_nobar'], 1)}") for c in CONFIGS)
        lines.append(f"{LABEL[k]} & {cells} & {tc23_restated(f'{f(pb / 256 * 16, 1)} / {f(pn / 256 * 16, 1)}')} \\\\")
    (GEN / "tab_scaling.tex").write_text("\n".join(lines) + "\n")

    # double-buffered
    lines = []
    for k in KERNELS:
        for j, c in enumerate(CONFIGS):
            d = dm[(c, k)]
            first = f"\\multirow{{3}}{{*}}{{{LABEL[k]}}}" if j == 0 else ""
            if k in P_DBUF:
                ipc = (tc23_restated if k in P_DBUF_REWORDED else tc23)(f(P_DBUF[k][0]))
                pp = (f"\\multirow{{3}}{{*}}{{{ipc}}} & \\multirow{{3}}{{*}}{{{tc23_restated(f(P_DBUF[k][1] / 256, 3))}}}"
                      if j == 0 else " & ")
            else:
                pp = "\\multirow{3}{*}{--} & \\multirow{3}{*}{--}" if j == 0 else " & "
            lines.append(f"{first} & {c} & {ours(format(d['cycles'], ','))} & {ours(f(d['ipc']))} & "
                         f"{ours(f(d['steady_opc'] / d['cores'], 3))} & {ours(f(d['steady_compute_share'] * 100, 0) + PCT)} & "
                         f"{pp} \\\\")
        lines.append("\\midrule" if k != KERNELS[-1] else "")
    (GEN / "tab_dbuf.tex").write_text("\n".join(lines).replace(",", "\\,").replace("\\\\,", "\\,") + "\n")

    # applications
    lines = []
    for a in APPS:
        cells = " & ".join(ours(f"{f(am[(c, a)]['speedup'], 1)}$\\times$ ({f(am[(c, a)]['of_ideal'] * 100, 0)}\\,\\%)")
                           for c in ("g4t2c2", "g1t4c4"))
        lines.append(f"{APP_LABEL[a]} & {cells} & {tc23(f(P_APP[a] * 100, 0) + PCT)} \\\\")
    (GEN / "tab_apps.tex").write_text("\n".join(lines) + "\n")

    # zero-load latency
    lines = []
    for c in CONFIGS:
        lat = by[(c, "latency")]["latency"]
        cells = " & ".join(ours(lat[x]) if x in lat else "--" for x in ("local", "group", "remote-group"))
        lines.append(f"{c} & {cells} \\\\")
    (GEN / "tab_latency.tex").write_text("\n".join(lines) + "\n")

    # macros used in the text
    g = km[("g4t2c2", "matmul")]
    mac.update({
        "RunDate": runs["date"], "RunCommit": runs["commit"], "RunCount": str(len(runs["runs"])),
        "RunsOk": str(sum(r["ok"] for r in runs["runs"])), "Simulator": runs["simulator"],
        "TileFmax": f(tile["fmax_MHz"], 0), "TileAreaUm": f"{tile['area_um2']:,.0f}".replace(",", "\\,"),
        "TileStdKGE": f(tile["stdcell_kGE"], 0), "TileTotalKGE": f(tile["total_kGE_macros_included"], 0),
        "TileMacroUm": f"{tile['macro_area_um2']:,.0f}".replace(",", "\\,"), "TileMacros": str(tile["macro_count"]),
        "FOFour": f(tile["gate_delay"]["fo4_ps"], 1), "TilePeriodFO": f(tile["period_in_fo4_at_fmax"], 0),
        "TileTargetFO": f(tile["period_in_fo4_at_target"], 0),
        "MatmulIPC": f(g["ipc"]), "MatmulOPCcore": f(g["opc"] / 16, 2),
    })
    ipcs = [km[(c, k)]["ipc"] for c in CONFIGS for k in KERNELS]
    mac["IPCmin"], mac["IPCmax"] = f(min(ipcs)), f(max(ipcs))
    fr_bar = [km[(c, k)]["speed_bar"] / 16 for c in CONFIGS for k in KERNELS]
    mac["ScaleMin"], mac["ScaleMax"] = f(min(fr_bar) * 100, 0), f(max(fr_bar) * 100, 0)
    syncs = [km[(c, k)]["sync"] for c in CONFIGS for k in KERNELS]
    mac["SyncMax"] = f(max(syncs) * 100, 1)
    stalls = [km[(c, k)]["stall"] for c in CONFIGS for k in KERNELS]
    mac["StallMin"], mac["StallMax"] = f(min(stalls) * 100, 0), f(max(stalls) * 100, 0)
    for a in APPS:
        v = [am[(c, a)]["of_ideal"] * 100 for c in ("g4t2c2", "g1t4c4")]
        mac[f"App{a.capitalize()}Lo"], mac[f"App{a.capitalize()}Hi"] = f(min(v), 0), f(max(v), 0)
    for k in KERNELS:
        v = [dm[(c, k)]["steady_compute_share"] * 100 for c in CONFIGS]
        mac[f"Db{tex_name(k)}ShareLo"], mac[f"Db{tex_name(k)}ShareHi"] = f(min(v), 0), f(max(v), 0)
        v = [dm[(c, k)]["ipc"] for c in CONFIGS]
        mac[f"Db{tex_name(k)}IPCLo"], mac[f"Db{tex_name(k)}IPCHi"] = f(min(v)), f(max(v))
        v = [km[(c, k)]["ipc"] for c in CONFIGS]
        mac[f"{tex_name(k)}IPCLo"], mac[f"{tex_name(k)}IPCHi"] = f(min(v)), f(max(v))
        v = [km[(c, k)]["speed_bar"] / km[(c, k)]["cores"] * 100 for c in CONFIGS]
        mac[f"Scale{tex_name(k)}Lo"], mac[f"Scale{tex_name(k)}Hi"] = f(min(v), 0), f(max(v), 0)
        v = [km[(c, k)]["speed_nobar"] / km[(c, k)]["cores"] * 100 for c in CONFIGS]
        mac[f"Scale{tex_name(k)}NbLo"], mac[f"Scale{tex_name(k)}NbHi"] = f(min(v), 0), f(max(v), 0)
        v = [km[(c, k)]["sync"] * 100 for c in CONFIGS]
        mac[f"Sync{tex_name(k)}Lo"], mac[f"Sync{tex_name(k)}Hi"] = f(min(v), 1), f(max(v), 1)
        v = [km[(c, k)]["stall"] * 100 for c in CONFIGS]
        mac[f"Stall{tex_name(k)}Lo"], mac[f"Stall{tex_name(k)}Hi"] = f(min(v), 0), f(max(v), 0)
        v = [km[(c, k)]["opc"] for c in CONFIGS]
        mac[f"{tex_name(k)}OPCLo"], mac[f"{tex_name(k)}OPCHi"] = f(min(v), 1), f(max(v), 1)
        v = [dm[(c, k)]["steady_opc"] for c in CONFIGS]
        mac[f"Db{tex_name(k)}OPCLo"], mac[f"Db{tex_name(k)}OPCHi"] = f(min(v), 1), f(max(v), 1)
    mac["CoresReduced"] = str(km[(CONFIGS[0], KERNELS[0])]["cores"])
    write_net(nm, mac)
    lat = {x: sorted({by[(c, "latency")]["latency"][x] for c in CONFIGS if x in by[(c, "latency")]["latency"]})
           for x in ("local", "group", "remote-group")}
    mac["LatLocal"], mac["LatGroup"], mac["LatRemote"] = (
        "--".join(str(v) for v in lat[x]) for x in ("local", "group", "remote-group"))
    (GEN / "macros.tex").write_text(
        "% written by scripts/make_figures.py from data/runs.json and data/tile.json -- do not edit\n"
        "% The marking of #R9, plain unless the document defines it before this file\n"
        "\\providecommand{\\verbatimtext}[1]{#1}\n\\providecommand{\\adapted}[1]{#1}\n"
        "\\providecommand{\\different}[1]{#1}\n"
        + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in sorted(mac.items())))

    # a plain summary for DIFFERENCES.md's author and reviewer
    summ = {"kernels": {f"{c}/{k}": v for (c, k), v in km.items()},
            "dbuf": {f"{c}/{k}": {x: y for x, y in v.items() if x != "rounds"} for (c, k), v in dm.items()},
            "apps": {f"{c}/{a}": v for (c, a), v in am.items()}, "network": nm, "macros": mac}
    DERIVED.write_text(json.dumps(summ, indent=1, default=float) + "\n")


def write_full(runs, by):
    """Table I and Figs. 13-15 on the full 256-core cluster (TODO #141p), from
    data/runs256.json: the paper's values beside ours as printed, no rescaling."""
    c = FULL
    km, dm = kernel_metrics(by, (c,)), dbuf_metrics(by, (c,))
    am = app_metrics(by, (c,)) if all((c, a) in by for a in APPS) else {}
    fig_scaling(km, (c,), "fig13_scaling_256.pdf")
    fig_breakdown(km, (c,), "fig14_breakdown_256.pdf")
    fig_dbuf(dm, c, "fig15_dbuf_256.pdf")

    # Table I: cycles, IPC, OP/cycle, ours then the paper's
    lines = []
    for k in KERNELS:
        x, (pi, po) = km[(c, k)], P_TAB1[k]
        lines.append(f"{LABEL[k]} & {ours(problem_size(k, c))} & {ours(thin(x['cycles']))} & "
                     f"{ours(f(x['ipc']))} & {tc23(f(pi))} & {ours(f(x['opc'], 0))} & {tc23(str(po))} \\\\")
    (GEN / "tab1_256.tex").write_text("\n".join(lines) + "\n")

    # Fig. 13: speed-up over the idealised single core, with / without the final barrier
    lines = []
    for k in KERNELS:
        x, (pb, pn) = km[(c, k)], P_FIG13[k]
        lines.append(f"{LABEL[k]} & {ours(f(x['speed_bar'], 0))} & {ours(f(x['speed_nobar'], 0))} & "
                     f"{tc23(str(pb))} & {tc23(str(pn))} \\\\")
    (GEN / "tab_scaling_256.tex").write_text("\n".join(lines) + "\n")

    # double-buffered
    lines = []
    for k in KERNELS:
        d = dm[(c, k)]
        if k in P_DBUF:
            ipc = (tc23_restated if k in P_DBUF_REWORDED else tc23)(f(P_DBUF[k][0]))
            pp = f"{ipc} & {tc23(str(P_DBUF[k][1]))}"
        else:
            pp = "-- & --"
        lines.append(f"{LABEL[k]} & {ours(thin(d['cycles']))} & {ours(f(d['ipc']))} & "
                     f"{ours(f(d['steady_opc'], 0))} & {ours(f(d['steady_compute_share'] * 100, 0) + PCT)} & {pp} \\\\")
    (GEN / "tab_dbuf_256.tex").write_text("\n".join(lines) + "\n")

    if am:
        lines = [f"{APP_LABEL[a]} & {ours(f(am[(c, a)]['speedup'], 1) + '$\\times$')} & "
                 f"{ours(f(am[(c, a)]['of_ideal'] * 100, 0) + PCT)} & {tc23(f(P_APP[a] * 100, 0) + PCT)} \\\\"
                 for a in APPS]
        (GEN / "tab_apps_256.tex").write_text("\n".join(lines) + "\n")

    write_macros_full(runs, km, dm, am)

    lat = by[(c, "latency")]["latency"]
    summ = {"record": {k: runs[k] for k in ("date", "commit", "simulator")}, "latency": lat,
            "kernels": {k: km[(c, k)] for k in KERNELS},
            "dbuf": {k: {x: y for x, y in dm[(c, k)].items() if x != "rounds"} for k in KERNELS},
            "apps": {a: am[(c, a)] for a in APPS} if am else "not run"}
    DERIVED.with_name("derived256.json").write_text(json.dumps(summ, indent=1, default=float) + "\n")


def write_macros_full(runs, km, dm, am):
    """generated/macros_256.tex: the 256-core numbers the paper's text quotes, each
    prefixed `Full` (TODO #R9), beside macros.tex's reduced-cluster ones."""
    c, mac = FULL, {}
    for k in KERNELS:
        x, n = km[(c, k)], tex_name(k)
        mac[f"Full{n}IPC"] = f(x["ipc"])
        mac[f"Full{n}OPC"] = f(x["opc"], 0)
        mac[f"Full{n}Scale"] = f(x["speed_bar"] / x["cores"] * 100, 0)
        mac[f"Full{n}ScaleNb"] = f(x["speed_nobar"] / x["cores"] * 100, 0)
        mac[f"Full{n}Speed"] = f(x["speed_bar"], 0)
        mac[f"Full{n}Sync"] = f(x["sync"] * 100, 1)
        mac[f"Full{n}Stall"] = f(x["stall"] * 100, 0)
        # VER-CNT-001's six classes (D-0035), present once the record has the counters
        for cls in ("compute", "control", "sync", "icache", "lsu", "raw"):
            if f"cls_{cls}" in x:
                mac[f"Full{n}Cls{cls.capitalize()}"] = f(x[f"cls_{cls}"] * 100, 0)
        d = dm[(c, k)]
        mac[f"FullDb{n}IPC"] = f(d["ipc"])
        mac[f"FullDb{n}OPC"] = f(d["steady_opc"], 0)
        mac[f"FullDb{n}Share"] = f(d["steady_compute_share"] * 100, 0)
    ipc = [km[(c, k)]["ipc"] for k in KERNELS]
    scale = [km[(c, k)]["speed_bar"] / km[(c, k)]["cores"] * 100 for k in KERNELS]
    sync = [km[(c, k)]["sync"] * 100 for k in KERNELS]
    stall = [km[(c, k)]["stall"] * 100 for k in KERNELS]
    mac["FullIPCmin"], mac["FullIPCmax"] = f(min(ipc)), f(max(ipc))
    mac["FullScaleMin"], mac["FullScaleMax"] = f(min(scale), 0), f(max(scale), 0)
    mac["FullSyncMax"] = f(max(sync), 1)
    mac["FullStallMin"], mac["FullStallMax"] = f(min(stall), 0), f(max(stall), 0)
    if all("cls_raw" in km[(c, k)] for k in KERNELS):
        raw = [km[(c, k)]["cls_raw"] * 100 for k in KERNELS]
        mac["FullRawMin"], mac["FullRawMax"] = f(min(raw), 0), f(max(raw), 0)
        ctl = [km[(c, k)]["cls_control"] * 100 for k in KERNELS]
        mac["FullControlMin"], mac["FullControlMax"] = f(min(ctl), 0), f(max(ctl), 0)
    mac["FullOPCmax"] = f(max(km[(c, k)]["opc"] for k in KERNELS), 0)
    mac["FullCores"] = str(km[(c, KERNELS[0])]["cores"])
    for a, x in am.items():
        mac[f"FullApp{tex_name(a[1])}"] = f(x["of_ideal"] * 100, 0)
        mac[f"FullApp{tex_name(a[1])}Speed"] = f(x["speedup"], 1)
    mac["FullRunDate"], mac["FullRunCommit"] = runs["date"], runs["commit"]
    (GEN / "macros_256.tex").write_text(
        "% written by scripts/make_figures.py from data/runs256.json -- do not edit\n"
        + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in sorted(mac.items())))


# The paper's power (tc23 Table I, Fig. 17; restated in CON-POW-001): the cluster's
# W and GOPS/W per kernel, and matmul's tile and core rows as shares of their parent
P_POW = {"matmul": (1.67, 103), "conv2d": (1.27, 159), "dct": (1.09, 92), "axpy": (1.51, 36), "dotp": (1.50, 37)}
P_TILE_SHARE = {"cores": 61, "spm_ic": 26, "spm": 8, "icache": 4, "axi": 1}
P_TILE_MW = 23.7
P_CORE_SHARE = {"snitch": 75, "ipu": 25}   # the paper's Snitch 61 % + rest 14 %; ours has no rest row
POW_ROWS = (("cores", "cores ($\\times$4)"), ("spm_ic", "SPM interconnect"), ("spm", "SPM banks"),
            ("icache", "instruction cache"), ("axi", "AXI"))


def power_shares(run):
    """matmul's tile and core shares from power_tile_breakdown.json (D-0042), with the
    clock tree shared out by each component's clock sinks: the paper has no clock row."""
    w = dict(run["by_component_clock_shared_w"])
    w["cores"] = w["snitch"] + w["ipu"]
    tot = run["total_w"]
    tile = {c: w[c] / tot * 100 for c, _ in POW_ROWS}
    core = {c: w[c] / w["cores"] * 100 for c in ("snitch", "ipu")}
    return w, tile, core


def fig_power(run, total_w, name="fig17_power_tile.pdf"):
    """Fig. 17 for one tile (TODO #141q): matmul's tile power by component, and the
    cores' by part, as shares beside the paper's tile and core rows."""
    w, tile, core = power_shares(run)
    fig, (a, b) = plt.subplots(1, 2, figsize=(COL, 1.75), gridspec_kw={"width_ratios": [5, 2.2]})
    h = 0.38
    for ax, rows, ours_, paper, title in (
            (a, [(c, l.replace("$\\times$", "×")) for c, l in POW_ROWS], tile, P_TILE_SHARE,
             f"tile: {total_w * 1e3:.1f} mW (paper {P_TILE_MW} mW)"),
            (b, [("snitch", "Snitch\n+ rest"), ("ipu", "IPU")], core, P_CORE_SHARE, "one core")):
        ys = range(len(rows))
        ax.barh([y - h / 2 - 0.01 for y in ys], [ours_[c] for c, _ in rows], h, color=C1, label="ours (ASAP7)")
        ax.barh([y + h / 2 + 0.01 for y in ys], [paper[c] for c, _ in rows], h, color=GRID, edgecolor=INK2,
                linewidth=0.4, label="paper (22FDX)")
        for y, (c, _) in zip(ys, rows):
            ax.text(ours_[c] + 1.5, y - h / 2 - 0.01, f"{ours_[c]:.0f} %", va="center", fontsize=5.5, color=INK)
        ax.set_yticks(list(ys), [l for _, l in rows])
        ax.invert_yaxis()
        ax.set_xlim(0, 100)
        ax.set_xlabel("share of parent (%)")
        ax.set_title(title, color=INK)
        ax.grid(axis="y", visible=False)
    hd, lb = a.get_legend_handles_labels()
    fig.legend(hd, lb, loc="upper center", bbox_to_anchor=(0.5, 1.1), ncol=2)
    fig.tight_layout(w_pad=0.6)
    fig.savefig(FIG / name, **SAVE)
    plt.close(fig)


def write_power(pt, br, km):
    """Table I's power columns and Fig. 17, for one routed tile (TODO #141q, D-0041,
    D-0042): generated/tab_power_256.tex, generated/macros_power.tex and
    figures/fig17_power_tile.pdf. The tile's GOPS/W counts its 1/64 of the cluster's
    operations (the kernels split work evenly over the tiles) against the tile's
    power alone: no group, cluster or L2 power, so it bounds the cluster's from above."""
    c, period = FULL, pt["clock_period_ps"] * 1e-12
    runs = {r["workload"]: r for r in pt["runs"]}
    bd = {r["workload"]: r for r in br["runs"]}
    tiles = km[(c, KERNELS[0])]["cores"] // 4
    mac, lines = {}, []
    eff = {}
    for k in KERNELS:
        r, x, n = runs[k], km[(c, k)], tex_name(k)
        if r["coverage_pct"] < 99.0:
            raise SystemExit(f"make_figures: power_tile.json's {k} run covers {r['coverage_pct']} % of the cells")
        gops = x["ops"] / tiles / (x["cycles"] * period) / 1e9
        eff[k] = gops / r["total_w"]
        mac[f"Pow{n}"] = f(r["total_w"] * 1e3, 1)
        mac[f"Pow{n}Gopsw"] = f(eff[k], 0)
        pw, pe = P_POW[k]
        lines.append(f"{LABEL[k]} & {ours(f(r['total_w'] * 1e3, 1))} & {tc23(f(pw))} & "
                     f"{ours(f(eff[k], 0))} & {tc23(str(pe))} \\\\")
    (GEN / "tab_power_256.tex").write_text("\n".join(lines) + "\n")
    tot = [runs[k]["total_w"] * 1e3 for k in KERNELS]
    mac["PowMin"], mac["PowMax"] = f(min(tot), 1), f(max(tot), 1)
    mac["PowGopswMin"], mac["PowGopswMax"] = f(min(eff.values()), 0), f(max(eff.values()), 0)
    mac["PowTiles"] = str(tiles)
    mac["PowSixtyFour"] = f(runs["matmul"]["total_w"] * tiles, 2)
    mac["PowFreq"] = f(1e-6 / period, 0)
    g = runs["matmul"]["groups_w"]
    mac["PowMacro"] = f(g["macro"]["total"] * 1e3, 1)
    mac["PowMacroShare"] = f(g["macro"]["total"] / runs["matmul"]["total_w"] * 100, 0)
    mac["PowClock"] = f(g["clock"]["total"] * 1e3, 1)
    mac["PowClockShare"] = f(g["clock"]["total"] / runs["matmul"]["total_w"] * 100, 0)
    m = bd["matmul"]
    w, tile, core = power_shares(m)
    for comp, key in (("cores", "Cores"), ("spm_ic", "SpmIc"), ("spm", "Spm"), ("icache", "Icache"), ("axi", "Axi")):
        mac[f"PowSh{key}"] = f(tile[comp], 0)
        mac[f"PowMw{key}"] = f(w[comp] * 1e3, 1)
    mac["PowShSnitch"], mac["PowShIpu"] = f(core["snitch"], 0), f(core["ipu"], 0)
    mac["PowCoreMw"] = f(w["cores"] / 4 * 1e3, 1)
    unc = sum(m["by_rule_w"].get(r, 0.0) for r in ("3", "4", "5"))
    mac["PowUncertain"] = f(unc / m["total_w"] * 100, 1)
    unc_all = [sum(x["by_rule_w"].get(r, 0.0) for r in ("3", "4", "5")) / x["total_w"] * 100 for x in br["runs"]]
    mac["PowUncertainMin"], mac["PowUncertainMax"] = f(min(unc_all), 0), f(max(unc_all), 0)
    mac["PowRunDate"], mac["PowRunCommit"] = pt["date"].split()[0], pt["commit"]
    fig_power(m, runs["matmul"]["total_w"])
    (GEN / "macros_power.tex").write_text(
        "% written by scripts/make_figures.py from data/power_tile.json and data/power_tile_breakdown.json"
        " -- do not edit\n" + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in sorted(mac.items())))


def write_macros_dma(dma):
    """generated/macros_dma.tex: Fig. 10's numbers for the paper's text (TODO #R9):
    per direction, the utilisation at the smallest and largest transfer, the spread
    over backend counts 1-8, and the 16-backend curve on its own."""
    mac = {}
    word = {1: "One", 2: "Two", 4: "Four", 8: "Eight", 16: "Sixteen"}
    for d, name in (("in", "In"), ("out", "Out")):
        per = {p["backends"]: sorted((x for x in p["transfers"] if x["dir"] == d), key=lambda x: x["bytes"])
               for p in dma["points"]}
        for b, t in per.items():
            mac[f"Dma{name}{word[b]}Small"] = f(100 * t[0]["util"], 0)
            mac[f"Dma{name}{word[b]}Large"] = f(100 * t[-1]["util"], 0)
        few = [per[b] for b in per if b <= 8]
        mac[f"Dma{name}SmallLo"] = f(min(100 * t[0]["util"] for t in few), 0)
        mac[f"Dma{name}SmallHi"] = f(max(100 * t[0]["util"] for t in few), 0)
        mac[f"Dma{name}LargeLo"] = f(min(100 * t[-1]["util"] for t in few), 0)
        mac[f"Dma{name}LargeHi"] = f(max(100 * t[-1]["util"] for t in few), 0)
    sizes = sorted({x["bytes"] for p in dma["points"] for x in p["transfers"]})
    mac["DmaSizeMin"], mac["DmaSizeMax"] = str(sizes[0] // 1024), str(sizes[-1] // 1024)
    (GEN / "macros_dma.tex").write_text(
        "% written by scripts/make_figures.py from data/dma.json -- do not edit\n"
        + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in sorted(mac.items())))


P_AXI = {8: 1.59, 16: 1.54}    # tc23 §V-E: cold-cache matmul, speed-up over the flat cacheless tree


def axi_metrics(rec):
    """data/axi.json (axi_study.py, TODO #141m): per variant, the cold matmul's
    speed-up over the cacheless tree, by its timed region and by the whole
    program, and the cold start's own cost (matmul_x2's cold pass minus its warm).
    On the cacheless tree that cost bounds what any tree can gain; per variant it
    is noise, since the warm pass alone moves by several % between variants."""
    by = {(r["variant"], r["program"]): r for r in rec["runs"]}
    base = rec["baseline"]
    b, bx = by[(base, "matmul")], by[(base, "matmul_x2")]
    out = {}
    for (v, p), r in by.items():
        if p != "matmul":
            continue
        x = by[(v, "matmul_x2")]
        out[v] = {"radix": r["radix"], "roc": r["roc"], "line_bits": r["line_bits"],
                  "region": r["region_cycles"], "total": r["total_cycles"],
                  "speed_region": b["region_cycles"] / r["region_cycles"],
                  "speed_total": b["total_cycles"] / r["total_cycles"],
                  "cold_cost": x["cold_cycles"] - x["warm_cycles"],
                  "cold_cost_share": (x["cold_cycles"] - x["warm_cycles"]) / x["cold_cycles"],
                  "dma": by[(v, "axi_dma")]["dma"]}
    return out


def write_axi(rec):
    """§V-E (VER-AXI-001): the AXI tree's radix and the RO cache's line, from
    data/axi.json. figures/secVE_axi.pdf: (a) the cold matmul's speed-up over
    the cacheless tree per radix, the paper's two values beside; (b) the same
    over the RO cache's line. generated/tab_axi.tex and tab_axi_dma.tex, and
    macros_axi.tex."""
    am = axi_metrics(rec)
    lines_ = sorted({m["line_bits"] for m in am.values()})
    radices = sorted({m["radix"] for m in am.values() if m["roc"]})
    at = lambda r, l: next((v for v, m in am.items() if m["roc"] and m["radix"] == r and m["line_bits"] == l), None)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(COL * 2.05, 1.6), gridspec_kw={"width_ratios": [1, 1.3]})
    xs = list(range(len(radices)))
    w = 0.38
    ours_ = [am[at(r, 512)]["speed_region"] for r in radices]
    ax1.bar([x - w / 2 - 0.01 for x in xs], ours_, w, color=C1, label="ours (timed region)")
    ax1.bar([x + w / 2 + 0.01 for x in xs], [P_AXI.get(r, 0) for r in radices], w, color=C2, label="tc23")
    for x, v in zip(xs, ours_):
        ax1.text(x - w / 2, v + 0.03, f(v), ha="center", va="bottom", color=INK, fontsize=6)
    for x, r in zip(xs, radices):
        if r in P_AXI:
            ax1.text(x + w / 2, P_AXI[r] + 0.03, f(P_AXI[r]), ha="center", va="bottom", color=INK, fontsize=6)
    ax1.axhline(1, color=INK2, lw=0.8, ls="--")
    ncache = lambda r: 1 if r >= 16 else 16 // r + 1          # per group of 16 tiles
    ax1.set_xticks(xs, [f"radix {r}\n{ncache(r)} RO cache{'s' if ncache(r) > 1 else ''}" for r in radices])
    ax1.set_ylabel("speed-up over cacheless tree")
    ax1.set_ylim(0, 2.0)
    ax1.grid(axis="x", visible=False)
    ax1.set_title("(a) radix, 512-bit lines", color=INK)
    ax1.legend(loc="upper left", ncol=2)
    for i, r in enumerate(radices):
        pts = [(l, am[v]["speed_region"]) for l in lines_ if (v := at(r, l))]
        if len(pts) < 2:
            continue
        col = {16: C1, 8: C3}.get(r, INK2)     # not C2: panel (a)'s tc23
        ax2.plot([p[0] for p in pts], [p[1] for p in pts], color=col, lw=2, marker="o", ms=4,
                 label=f"radix {r}")
    ax2.axhline(1, color=INK2, lw=0.8, ls="--")
    ax2.axvline(256, color=INK2, lw=0.6, ls=":")
    ax2.text(256, 0.02, " tile I$ line", ha="left", va="bottom", color=INK2, fontsize=6,
             transform=ax2.get_xaxis_transform())
    ax2.set_xscale("log", base=2)
    ax2.set_xticks(lines_, [str(l) for l in lines_])
    ax2.minorticks_off()
    ax2.set_xlabel("RO-cache line (bit)")
    ax2.set_title("(b) line width", color=INK)
    ax2.set_ylabel("speed-up")
    ax2.legend(loc="lower right")
    lo = min(m["speed_region"] for m in am.values())
    hi = max(m["speed_region"] for m in am.values())
    ax2.set_ylim(min(0.9, lo - 0.02), max(1.1, hi + 0.02))
    fig.savefig(FIG / "secVE_axi.pdf", **SAVE)
    plt.close(fig)

    rows = []
    order = ["flat"] + sorted((v for v in am if v != "flat"),
                              key=lambda v: (-am[v]["radix"], am[v]["line_bits"]))
    for v in order:
        m = am[v]
        tree = (f"radix {m['radix']}, " + (f"{m['line_bits']}-bit lines" if m["roc"] else "no cache"))
        p = tc23(f(P_AXI[m["radix"]])) if m["roc"] and m["line_bits"] == 512 and m["radix"] in P_AXI else "--"
        rows.append(f"{tree} & {ours(thin(m['region']))} & {ours(f(m['speed_region']))} & "
                    f"{ours(thin(m['total']))} & {ours(f(m['speed_total']))} & {p} \\\\")
    (GEN / "tab_axi.tex").write_text("\n".join(rows) + "\n")
    sizes = sorted({int(k) for m in am.values() for k in m["dma"]})
    rows = []
    for r in sorted({m["radix"] for m in am.values()}, reverse=True):
        for v in [v for v in order if am[v]["radix"] == r and am[v]["line_bits"] == 512]:
            m = am[v]
            tree = f"radix {r}" + ("" if m["roc"] else ", no cache")
            cells = " & ".join(f"{ours(thin(m['dma'][str(s)]['in']))} & {ours(thin(m['dma'][str(s)]['out']))}"
                               for s in sizes)
            rows.append(f"{tree} & {cells} \\\\")
    (GEN / "tab_axi_dma.tex").write_text("\n".join(rows) + "\n")
    dma_spread = max((max(m["dma"][str(s)][d] for m in am.values()) / min(m["dma"][str(s)][d] for m in am.values())
                      - 1) for s in sizes for d in ("in", "out"))
    mac = {"AxiCores": str(256 if rec["config"] == "g4t16c4" else rec["config"]),
           "AxiDmaSpread": f(dma_spread * 100, 1),
           "AxiColdShareFlat": f(am["flat"]["cold_cost_share"] * 100, 1),
           "AxiColdCostFlat": thin(am["flat"]["cold_cost"])}
    names = {4: "Four", 8: "Eight", 16: "Sixteen"}
    for r in radices:
        v = at(r, 512)
        mac[f"AxiSpeed{names[r]}"] = f(am[v]["speed_region"])
        mac[f"AxiSpeedTotal{names[r]}"] = f(am[v]["speed_total"])
    (GEN / "macros_axi.tex").write_text(
        "% written by scripts/make_figures.py from data/axi.json -- do not edit\n"
        + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in sorted(mac.items())))
    summ = {"record": {k: rec[k] for k in ("date", "commit", "simulator", "config")}, "variants": am}
    DERIVED.with_name("derived_axi.json").write_text(json.dumps(summ, indent=1, default=float) + "\n")


def write_macros_gaps(rec):
    """generated/macros_gaps.tex: the 256-core all-pairs latency sweep and the applications'
    losses (TODO #141h, D-0037), from data/gaps256.json; the text's sentences quote them."""
    lat, loss = rec["latency_all"], rec["losses"]
    rt, bfs = loss["raytrace"], loss["bfs"]
    pct = lambda x, d=1: f(x * 100, d).replace("-", "$-$")
    thin = lambda n: f"{n:,}".replace(",", "\\,")
    mac = {
        "SweepLatLocal": lat["local"]["max"], "SweepLatGroup": lat["group"]["max"],
        "SweepLatRemote": lat["remote-group"]["max"],
        "SweepLatLoads": thin(sum(lat[c]["loads"] for c in ("local", "group", "remote-group"))),
        "LossRaytraceIdeal": pct(rt["of_ideal"], 0),
        "LossRaytraceImbalance": pct(rt["imbalance"]),
        "LossRaytraceSched": pct(rt["scheduling"]),
        "LossRaytraceWork": pct(rt["work_excess"], 0),
        "LossBfsIdeal": pct(bfs["of_ideal"], 0),
        "LossBfsImbalance": pct(bfs["imbalance"]),
        "LossBfsSched": pct(bfs["scheduling"]),
        "LossBfsAlone": pct(bfs["alone"], 0),
        "LossBfsExtra": pct(bfs["extra_instructions"]),
        "LossBfsSlower": pct(bfs["slower_instructions"], 0),
        "LossBfsInsPar": thin(bfs["instructions_par"]),
        "LossBfsInsSer": thin(bfs["instructions_ser"]),
        "GapsRunDate": rec["date"], "GapsRunCommit": rec["commit"],
    }
    (GEN / "macros_gaps.tex").write_text(
        "% written by scripts/make_figures.py from data/gaps256.json -- do not edit\n"
        + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in sorted(mac.items())))


def main() -> int:
    global FIG, GEN, DERIVED
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, help="write figures/, generated/ and derived.json here "
                    "instead of beside this script (the private paper's build directory)")
    args = ap.parse_args()
    if args.out:
        FIG, GEN, DERIVED = args.out / "figures", args.out / "generated", args.out / "derived.json"
        GEN.mkdir(parents=True, exist_ok=True)
    runs, tile, by = load()
    bad = [r for r in runs["runs"] if not r["ok"]]
    if bad:
        raise SystemExit(f"make_figures: {len(bad)} runs in the record did not pass; refusing to draw them")
    FIG.mkdir(parents=True, exist_ok=True)
    km, dm, am = kernel_metrics(by), dbuf_metrics(by), app_metrics(by)
    fig_scaling(km)
    fig_breakdown(km)
    fig_dbuf(dm)
    net = json.loads((PAPER / "data" / "net.json").read_text())
    nm = net_metrics(net)
    fig_network(net)
    fig_hybrid(net)
    dma_path = PAPER / "data" / "dma.json"
    if dma_path.exists():
        dma = json.loads(dma_path.read_text())
        if not all(p["ok"] for p in dma["points"]):
            raise SystemExit("make_figures: a DMA sweep in data/dma.json did not pass; refusing to draw it")
        fig_dma(dma)
        write_macros_dma(dma)
    write_tables(runs, tile, by, km, dm, am, nm)
    draw_diagrams.draw(FIG, GEN)
    full = PAPER / "data" / "runs256.json"
    if full.exists():
        runs256 = json.loads(full.read_text())
        bad = [r["program"] for r in runs256["runs"] if not r["ok"]]
        if bad:
            raise SystemExit(f"make_figures: runs256.json has runs that did not pass: {bad}")
        by256 = {(r["config"], r["program"]): r for r in runs256["runs"]}
        write_full(runs256, by256)
        pw, pb = PAPER / "data" / "power_tile.json", PAPER / "data" / "power_tile_breakdown.json"
        if pw.exists() and pb.exists():   # Table I's power and Fig. 17, one tile (TODO #141q)
            write_power(json.loads(pw.read_text()), json.loads(pb.read_text()), kernel_metrics(by256, (FULL,)))
    axi = PAPER / "data" / "axi.json"
    if axi.exists():
        rec = json.loads(axi.read_text())
        bad = [f"{r['variant']}/{r['program']}" for r in rec["runs"] if not r["ok"]]
        if bad:
            raise SystemExit(f"make_figures: axi.json has runs that did not pass: {bad}")
        write_axi(rec)
    gaps = PAPER / "data" / "gaps256.json"
    if gaps.exists():
        rec = json.loads(gaps.read_text())
        lat, counts = rec["latency_all"], rec["app_counts"].values()
        if lat["wrong_data_cores"] or lat["reach"]["wrong"] or any(c["smashed"] for c in counts):
            raise SystemExit("make_figures: gaps256.json holds a failed sweep; refusing to quote it")
        write_macros_gaps(rec)
    return 0


if __name__ == "__main__":
    sys.exit(main())
