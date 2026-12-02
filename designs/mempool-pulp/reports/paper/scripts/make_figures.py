#!/usr/bin/env python3
"""Draw every figure and write every table and number of the paper from the records.

TODO #R9, variant `mempool-pulp`. Reads data/runs.json (measure.py, this
tree's own RTL on the reduced clusters), data/mempool_runs.json and
data/mempool_net.json (the mempool variant's records, snapshot by
import_records.py) and data/isa_delta.json (isa_delta.py); writes
figures/*.pdf and generated/*.tex, here or with --out into a build directory. The paper itself, the original's
text with these put in, is in the private repo
(docs/reports-internal/mempool-paper/mempool-pulp/), whose Makefile runs this
script with --out: a number in its text is a macro from generated/macros.tex,
never typed in.

Since edition two (2026-11-03) every run is this tree's own: its RTL (forked
at 482f34d, #148a) carries the early-exit divider, Xpulpimg and the iDMA-style
DMA (#148b-d). The mempool variant's numbers appear only where TRANSFER says
so: its kernel runs beside ours, as the paper-only tree's, and its network
study (Figs. 4 and 5), whose traffic generators replace the cores on the
interconnect this variant inherits. The figure code that both papers share
(the network, double-buffering and application metrics and plots) is the
mempool paper's make_figures.py, imported read-only as `mp`; facts flow from
the mempool tree to this one, never back.

The paper's own values appear only where a table or figure sets ours beside
them, always in a column labelled as the paper's (tc23), and scaled from 256
to the reduced cluster's core count where the quantity is per core.

    python3 designs/mempool-pulp/reports/paper/scripts/make_figures.py [--out DIR]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import importlib.util

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
PAPER = HERE.parent
FIG = PAPER / "figures"
GEN = PAPER / "generated"

# the mempool paper's figure code, read only (its FIG and GEN are pointed at ours in main())
_MP = PAPER.parents[2] / "mempool" / "reports" / "paper" / "scripts" / "make_figures.py"
_spec = importlib.util.spec_from_file_location("mempool_make_figures", _MP)
mp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mp)

KERNELS = ("matmul", "conv2d", "dct", "axpy", "dotp")
LABEL = {"matmul": "matmul", "conv2d": "2dconv", "dct": "dct", "axpy": "axpy", "dotp": "dotp"}
CONFIGS = ("g4t2c2", "g1t4c4", "g2t2c4")
# each reduced cluster in words, for a panel's title
CFG_WORDS = {c: f"{c}: " + " \u00d7 ".join(f"{n} {w}{'s' if n != '1' else ''}" for n, w in
                                          zip(re.fullmatch(r"g(\d+)t(\d+)c(\d+)", c).groups(), ("group", "tile", "core")))
             for c in CONFIGS}
APPS = ("raytrace", "bfs", "histeq")
APP_CONFIGS = ("g4t2c2", "g1t4c4")   # the reduced clusters measure.py runs the applications on
mby_ = {}                            # the mempool variant's runs, by (config, program)

# The paper's values (tc23), for the comparison columns only; the mempool
# tree's acceptance.md restates each (VER-KERN-001, VER-SCALE-001).
P_TAB1 = {"matmul": (0.88, 285), "conv2d": (0.87, 336), "dct": (0.93, 168), "axpy": (0.76, 90), "dotp": (0.74, 92)}
P_FIG13 = {"matmul": (225, 231), "conv2d": (234, 256), "dct": (235, 256), "axpy": (195, 256), "dotp": (190, 245)}

# What is drawn from the mempool variant's records, and why.
TRANSFER = {
    "network": "Figs. 4 and 5: traffic generators replace the cores on the tile, group and "
               "cluster interconnect, which this variant inherits unchanged at the design point "
               "(its mp_tile and mp_group differ from mempool's only by the study's parameters, "
               "added after the fork, at their defaults)",
    "mempool_kernels": "beside ours only, as the paper-only tree's: what this variant's deltas change",
}
NOT_YET = {
    "tile": "CORE-OPEN-001 and ISA-XPULP-001: the IPU gains the 16x16 MAC, ALU and clip groups and "
            "an early-exit divider, so the tile's area and paths change (#148e)",
}
if not (PAPER / "data" / "dma.json").exists():
    NOT_YET["fig10"] = "DMA-BE-001: this variant's backends differ; the AXI-utilisation sweep is #148f's"
if not (PAPER / "data" / "axi.json").exists():
    NOT_YET["axi"] = "\u00a7V-E's radix and RO-cache study is #148f's"
if not (PAPER / "data" / "runs256.json").exists():
    NOT_YET["256"] = "the 256-core runs (as mempool's #141p) are not yet run on this tree (#148f)"

# validated default categorical palette, slots in fixed order (dataviz skill)
C1, C2, C3, C4 = "#2a78d6", "#eb6834", "#1baf7a", "#eda100"
INK, INK2, GRID = "#0b0b0b", "#52514e", "#d9d8d4"

plt.rcParams.update({
    "font.family": "serif", "font.size": 7, "axes.titlesize": 7, "axes.labelsize": 7,
    "xtick.labelsize": 6.5, "ytick.labelsize": 6.5, "legend.fontsize": 6.5,
    "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.5, "axes.axisbelow": True, "legend.frameon": False,
    "pdf.fonttype": 42, "savefig.bbox": "tight", "savefig.pad_inches": 0.02,
})
COL = 3.45      # IEEEtran column width, inches


def load():
    runs = json.loads((PAPER / "data" / "runs.json").read_text())
    mpr = json.loads((PAPER / "data" / "mempool_runs.json").read_text())
    net = json.loads((PAPER / "data" / "mempool_net.json").read_text())
    isa = json.loads((PAPER / "data" / "isa_delta.json").read_text())
    by = {(r["config"], r["program"]): r for r in runs["runs"]}
    mby = {(r["config"], r["program"]): r for r in mpr["runs"]}
    return runs, mpr, net, isa, by, mby


def kernel_metrics(by):
    m = {}
    for c in CONFIGS:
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
    return m


# --- figures -------------------------------------------------------------------

def fig_scaling(km):
    fig, axes = plt.subplots(1, 3, figsize=(COL * 2.05, 1.55), sharey=True)
    w = 0.38
    for ax, c in zip(axes, CONFIGS):
        xs = range(len(KERNELS))
        a = [km[(c, k)]["speed_bar"] for k in KERNELS]
        b = [km[(c, k)]["speed_nobar"] for k in KERNELS]
        ax.bar([x - w / 2 - 0.01 for x in xs], a, w, color=C1, label="with final barrier")
        ax.bar([x + w / 2 + 0.01 for x in xs], b, w, color=C2, label="without final barrier")
        n = km[(c, KERNELS[0])]["cores"]
        ax.axhline(n, color=INK2, lw=0.8, ls="--")
        ax.text(-0.5, n + 0.3, f"ideal = {n}", ha="left", va="bottom", color=INK2, fontsize=6)
        ax.set_xticks(list(xs), [LABEL[k] for k in KERNELS], rotation=35, ha="right")
        ax.set_title(CFG_WORDS[c], color=INK)
        ax.set_ylim(0, 18.5)
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel(f"speed-up over one core ({n} cores)")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", bbox_to_anchor=(0.5, 1.12), ncol=2)
    fig.savefig(FIG / "fig13_scaling.pdf", metadata={"CreationDate": None})
    plt.close(fig)


def fig_breakdown(km):
    rows = [(c, k) for k in KERNELS for c in CONFIGS]
    fig, ax = plt.subplots(figsize=(COL, 2.6))
    ys = []
    y = 0
    for i, (c, k) in enumerate(rows):
        if i and rows[i - 1][1] != k:
            y += 0.6
        ys.append(y)
        y += 1
    parts = (("ipc", "issuing (IPC)", C1), ("stall", "stalled (I$, LSU, RAW together)", C4),
             ("sync", "asleep at the final barrier", C3))
    for j, (key, lab, col) in enumerate(parts):
        left = [sum(km[r][p[0]] for p in parts[:j]) * 100 for r in rows]
        ax.barh(ys, [km[r][key] * 100 for r in rows], 0.8, left=left, color=col, label=lab,
                edgecolor="white", linewidth=0.6)
    ax.set_yticks(ys, [f"{LABEL[k]}  {c}" for c, k in rows], fontsize=6)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("share of the timed region's core-cycles (%)")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.18), ncol=2)
    fig.savefig(FIG / "fig14_breakdown.pdf", metadata={"CreationDate": None})
    plt.close(fig)


# --- tables and macros -------------------------------------------------------------

def tex_name(k: str) -> str:
    """A kernel's name as part of a TeX macro name, which takes letters only."""
    return k.capitalize().replace("2", "Two")


def f(x, d=2):
    """x to d places; a value that rounds to zero is printed unsigned, never -0.0."""
    t = f"{x:.{d}f}"
    return t[1:] if t.startswith("-") and float(t) == 0 else t


def problem_size(k: str, cfg: str) -> str:
    """A kernel's weak-scaled problem size on a cluster named g<G>t<T>c<C>
    (mempool D-0027; the binaries are the mempool variant's)."""
    g, t, c = (int(x) for x in re.fullmatch(r"g(\d+)t(\d+)c(\d+)", cfg).groups())
    cores, line = g * t * c, g * t * 16  # 16 banks per tile; a line is one word per bank
    if k == "matmul":
        n = {16: 64, 64: 128, 256: 256}[cores]
        return f"{n} $\\times$ {n}"
    if k in ("axpy", "dotp"):
        return f"{384 * cores:,}".replace(",", "\\,")
    rows = 96 * 4 // (16 // c) if k == "conv2d" else 48 * c
    return f"{rows} $\\times$ {line}"


def ours(x):
    """A cell of the paper's own table with our value in it (#R9's marking)."""
    return f"\\adapted{{{x}}}"


def write_tables(runs, mpr, isa, prog, by, km, mkm, dm, am, nm, out):
    GEN.mkdir(parents=True, exist_ok=True)
    mac = {}

    # Table I in the paper's own layout; power and GOPS/W not yet reproduced (n/r)
    lines = []
    for k in KERNELS:
        for j, c in enumerate(CONFIGS):
            x = km[(c, k)]
            first = f"\\multirow{{3}}{{*}}{{{LABEL[k]}}}" if j == 0 else ""
            lines.append(f"{first} & {ours(problem_size(k, c))} & {c} & {ours(f(x['ipc']))} & n/r & "
                         f"{ours(f(x['opc'], 1))} & n/r \\\\")
        lines.append("\\midrule" if k != KERNELS[-1] else "")
    (GEN / "tab1_paper.tex").write_text("\n".join(lines) + "\n")

    # Table I, reduced: IPC and OP/cycle; power and GOPS/W not run
    lines = []
    for k in KERNELS:
        for j, c in enumerate(CONFIGS):
            x = km[(c, k)]
            pi, po = P_TAB1[k]
            first = f"\\multirow{{3}}{{*}}{{{LABEL[k]}}}" if j == 0 else ""
            paper = (f"\\multirow{{3}}{{*}}{{{f(pi)}}} & \\multirow{{3}}{{*}}{{{f(po / 256, 3)}}}" if j == 0
                     else " & ")
            lines.append(f"{first} & {c} & {x['cycles']:,} & {f(x['ipc'])} & {f(x['opc'], 1)} & "
                         f"{f(x['opc'] / x['cores'], 3)} & {paper} \\\\")
        lines.append("\\midrule" if k != KERNELS[-1] else "")
    (GEN / "tab1_kernels.tex").write_text("\n".join(lines).replace(",", "\\,") + "\n")

    # Fig. 13 as a table, beside the paper's fraction of ideal
    lines = []
    for k in KERNELS:
        pb, pn = P_FIG13[k]
        cells = " & ".join(f"{f(km[(c, k)]['speed_bar'], 1)} / {f(km[(c, k)]['speed_nobar'], 1)}" for c in CONFIGS)
        lines.append(f"{LABEL[k]} & {cells} & {f(pb / 256 * 16, 1)} / {f(pn / 256 * 16, 1)} \\\\")
    (GEN / "tab_scaling.tex").write_text("\n".join(lines) + "\n")

    # zero-load latency
    lines = []
    for c in CONFIGS:
        lat = by[(c, "latency")]["latency"]
        cells = " & ".join(str(lat.get(x, "--")) for x in ("local", "group", "remote-group"))
        lines.append(f"{c} & {cells} \\\\")
    (GEN / "tab_latency.tex").write_text("\n".join(lines) + "\n")

    # this variant's own analysis: what its ISA deltas do to each binary; the
    # last column, which of its deltas can move the binary's timing
    lines = []
    rows = [(k, None) for k in KERNELS] + [(f"{k}_db", "DMA") for k in KERNELS] + [(a, None) for a in APPS]
    for name, dma in rows:
        p, c = prog[name], prog[name]["counts"]
        why = ", ".join(x for x, on in (("divider", p["divides_timed"] > 0), ("DMA", bool(dma))) if on) or "--"
        tname = name.replace("_", "\\_")
        lines.append(f"{tname} & {p['instructions']:,} & {c.get('p.mac', 0)} & {p['divides']} & "
                     f"{p['divides_timed']} & {why} \\\\")
    (GEN / "tab_isa.tex").write_text("\n".join(lines).replace(",", "\\,") + "\n")

    # what an upstream compiler emits with this variant's Xpulpimg
    lines = []
    for k in KERNELS:
        x = isa["xcv_kernels"][k]
        lines.append(f"{LABEL[k]} & {x['as_built']['instructions']} & {x['as_built']['mul']} & "
                     f"{x['xcv']['instructions']} & {x['xcv']['mul']} & {sum(x['xcv']['cv'].values())} \\\\")
    (GEN / "tab_xcv.tex").write_text("\n".join(lines) + "\n")

    # macros used in the text
    g = km[("g4t2c2", "matmul")]
    used = [r for r in runs["runs"] if r["program"] == "latency" or r["program"].replace("_solo", "") in KERNELS]
    mac.update({
        "RunDate": runs["date"], "RunCommit": runs["commit"], "RunCount": str(len(runs["runs"])),
        "RunsOk": str(sum(r["ok"] for r in runs["runs"])), "RunsUsed": str(len(used)),
        "ImportDate": mpr["import"]["imported_on"], "ImportCommit": mpr["import"]["imported_at_commit"],
        "MpRunDate": mpr["date"], "MpRunCommit": mpr["commit"], "Simulator": runs["simulator"],
        "IsaDate": isa["date"], "IsaCommit": isa["commit"], "IsaCompiler": isa["compiler"],
        "MatmulIPC": f(g["ipc"]), "MatmulOPCcore": f(g["opc"] / 16, 2),
        "MatmulOPCHi": f(max(km[(c, "matmul")]["opc"] for c in CONFIGS), 1),
        "XcvTotal": str(sum(sum(isa["xcv_kernels"][k]["xcv"]["cv"].values()) for k in KERNELS)),
    })
    for a in APPS:
        mac[f"Div{a.capitalize()}"] = str(prog[a]["divides_timed"])
        v = [am[(c, a)]["of_ideal"] * 100 for c in APP_CONFIGS]
        mac[f"App{a.capitalize()}Lo"], mac[f"App{a.capitalize()}Hi"] = f(min(v), 0), f(max(v), 0)
        # against the paper-only tree's: the same application, this tree's divider
        v = [(by[(c, a)]["parallel"] / mby_[(c, a)]["parallel"] - 1) * 100 for c in APP_CONFIGS]
        mac[f"AppPar{a.capitalize()}Lo"], mac[f"AppPar{a.capitalize()}Hi"] = f(min(v), 1), f(max(v), 1)
        v = [(by[(c, a)]["serial"] / mby_[(c, a)]["serial"] - 1) * 100 for c in APP_CONFIGS]
        mac[f"AppSer{a.capitalize()}Lo"], mac[f"AppSer{a.capitalize()}Hi"] = f(min(v), 1), f(max(v), 1)
    for k in KERNELS:
        n = tex_name(k)
        v = [(km[(c, k)]["cycles"] / mkm[(c, k)]["cycles"] - 1) * 100 for c in CONFIGS]
        mac[f"Vs{n}Lo"], mac[f"Vs{n}Hi"] = f(min(v), 1), f(max(v), 1)
        v = [dm[(c, k)]["steady_compute_share"] * 100 for c in CONFIGS]
        mac[f"Db{n}ShareLo"], mac[f"Db{n}ShareHi"] = f(min(v), 0), f(max(v), 0)
        v = [dm[(c, k)]["ipc"] for c in CONFIGS]
        mac[f"Db{n}IPCLo"], mac[f"Db{n}IPCHi"] = f(min(v)), f(max(v))
        v = [dm[(c, k)]["steady_opc"] for c in CONFIGS]
        mac[f"Db{n}OPCLo"], mac[f"Db{n}OPCHi"] = f(min(v), 1), f(max(v), 1)
        v = [(dm[(c, k)]["cycles"] / mby_[(c, f"{k}_db")]["cycles"] - 1) * 100 for c in CONFIGS]
        mac[f"DbVs{n}Lo"], mac[f"DbVs{n}Hi"] = f(min(v), 1), f(max(v), 1)
    mp.GEN = GEN
    mp.write_net(nm, mac)
    ipcs = [km[(c, k)]["ipc"] for c in CONFIGS for k in KERNELS]
    mac["IPCmin"], mac["IPCmax"] = f(min(ipcs)), f(max(ipcs))
    fr_bar = [km[(c, k)]["speed_bar"] / 16 for c in CONFIGS for k in KERNELS]
    mac["ScaleMin"], mac["ScaleMax"] = f(min(fr_bar) * 100, 0), f(max(fr_bar) * 100, 0)
    syncs = [km[(c, k)]["sync"] for c in CONFIGS for k in KERNELS]
    mac["SyncMax"] = f(max(syncs) * 100, 1)
    stalls = [km[(c, k)]["stall"] for c in CONFIGS for k in KERNELS]
    mac["StallMin"], mac["StallMax"] = f(min(stalls) * 100, 0), f(max(stalls) * 100, 0)
    lat = {x: sorted({by[(c, "latency")]["latency"][x] for c in CONFIGS if x in by[(c, "latency")]["latency"]})
           for x in ("local", "group", "remote-group")}
    if any(len(v) != 1 for v in lat.values()):
        raise SystemExit(f"make_figures: the clusters disagree on zero-load latency {lat}; say so in the text")
    mac["LatLocal"], mac["LatGroup"], mac["LatRemote"] = (str(lat[x][0]) for x in ("local", "group", "remote-group"))
    for k in KERNELS:
        n = tex_name(k)
        for key, name, scale, d in (("ipc", "IPC", 1, 2), ("speed_bar", "Scale", 100 / 16, 0),
                                    ("speed_nobar", "ScaleNb", 100 / 16, 0), ("stall", "Stall", 100, 0),
                                    ("sync", "Sync", 100, 1)):
            v = [km[(c, k)][key] * scale for c in CONFIGS]
            mac[f"{name}{n}Lo"], mac[f"{name}{n}Hi"] = f(min(v), d), f(max(v), d)
    (GEN / "macros.tex").write_text(
        "% written by scripts/make_figures.py from data/runs.json, data/mempool_runs.json, data/mempool_net.json "
        "and data/isa_delta.json -- do not edit\n"
        "% #R9's marking macros, for a document that does not colour them itself\n"
        + "".join(f"\\providecommand{{\\{m}}}[1]{{#1}}\n" for m in ("verbatimtext", "adapted", "different"))
        + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in sorted(mac.items())))

    # a plain summary for DIFFERENCES.md's author and reviewer
    summ = {"transferred": TRANSFER, "not_yet": NOT_YET,
            "kernels": {f"{c}/{k}": v for (c, k), v in km.items()},
            "kernels_mempool": {f"{c}/{k}": v for (c, k), v in mkm.items()},
            "dbuf": {f"{c}/{k}": {x: y for x, y in v.items() if x != "rounds"} for (c, k), v in dm.items()},
            "apps": {f"{c}/{a}": v for (c, a), v in am.items()}, "network": nm,
            "latency": {c: by[(c, "latency")]["latency"] for c in CONFIGS}, "macros": mac}
    (out / "derived.json" if out != PAPER else PAPER / "data" / "derived.json").write_text(json.dumps(summ, indent=1, default=float) + "\n")


# --- the full 256-core cluster (as the mempool tree's #141p; TODO #148f) -------------

def db_phases(r) -> tuple[int, int, int]:
    """A double-buffered run's setup before its first round, its compute (each
    round's start to its last core's arrival) and its copy and sync (that arrival
    to the wake), in cycles."""
    db, compute, copy = r["db"], 0, 0
    s = db["start"]
    for x in db["rounds"]:
        compute += x["last"] - s
        copy += x["wake"] - x["last"]
        s = x["wake"]
    return db["start"], compute, copy


# What a record cannot show: traced in the binaries, ../DIFFERENCES.md "256 cores".
TRACED = {"matmul_db": "L0 placement"}


def gap_deltas(name: str, x, y) -> str:
    """Which of this tree's deltas moved a program, read from the two runs (x ours, y
    the mempool tree's), not from what the binary could do: Xpulpimg where fewer
    instructions retire, the divider where an application's cycles differ, the DMA
    where setup and copy together move by 1 % of the run."""
    if name in APPS:
        return "divider" if (x["parallel"], x["serial"]) != (y["parallel"], y["serial"]) else "--"
    on = [("Xpulpimg", x["instret"] < 0.995 * y["instret"])]
    if name.endswith("_db"):
        (xs, _, xc), (ys, _, yc) = db_phases(x), db_phases(y)
        on.append(("DMA", abs(xs + xc - ys - yc) >= 0.01 * y["cycles"]))
    return ", ".join([n for n, o in on if o] + ([TRACED[name]] if name in TRACED else [])) or "--"


def write_full_vs(runs, mpr, current, out):
    """Table I and Figs. 13-15 at 256 cores from data/runs256.json, drawn by the
    mempool paper's own write_full, and this tree's numbers beside the mempool
    tree's: tab_vs_256.tex and macros_vs_256.tex. `mpr` is its record before #141s's
    class counters (data/mempool_runs256_precounter.json), instrumented as ours is;
    `current` is its latest, whose gap goes in derived256.json only."""
    c = mp.FULL
    by = {(r["config"], r["program"]): r for r in runs["runs"]}
    mby = {(r["config"], r["program"]): r for r in mpr["runs"]}
    cur = {r["program"]: r for r in current["runs"]}
    mp.DERIVED = out / "derived.json" if out != PAPER else PAPER / "data" / "derived.json"
    mp.write_full(runs, by)
    km, mkm = mp.kernel_metrics(by, (c,)), mp.kernel_metrics(mby, (c,))
    dm, mdm = mp.dbuf_metrics(by, (c,)), mp.dbuf_metrics(mby, (c,))
    am, mam = mp.app_metrics(by, (c,)), mp.app_metrics(mby, (c,))

    def pct(a, b):
        return (a / b - 1) * 100

    lines, mac, rows = [], {}, []
    for k in KERNELS:
        x, y, n = km[(c, k)], mkm[(c, k)], tex_name(k)
        rows.append((k, y["cycles"], x["cycles"], y["ipc"], x["ipc"], y["speed_bar"], x["speed_bar"]))
        mac[f"FullVs{n}"] = f(pct(x["cycles"], y["cycles"]), 1)
        mac[f"FullVsSpeed{n}"] = f(pct(x["speed_bar"], y["speed_bar"]), 1)
    for k in KERNELS:
        x, y, n = dm[(c, k)], mdm[(c, k)], tex_name(k)
        rows.append((f"{k}_db", y["cycles"], x["cycles"], y["ipc"], x["ipc"], None, None))
        mac[f"FullDbVs{n}"] = f(pct(x["cycles"], y["cycles"]), 1)
    for a in APPS:
        x, y, n = am[(c, a)], mam[(c, a)], a.capitalize()
        rows.append((a, y["parallel"], x["parallel"], None, None, y["speedup"], x["speedup"]))
        mac[f"FullAppPar{n}"] = f(pct(x["parallel"], y["parallel"]), 1)
        mac[f"FullAppSer{n}"] = f(pct(x["serial"], y["serial"]), 1)
        mac[f"FullAppIdeal{n}"], mac[f"FullAppIdealMp{n}"] = f(x["of_ideal"] * 100, 0), f(y["of_ideal"] * 100, 0)
    vs = {}
    for name, mc, pc, mi, pi, ms, ps in rows:
        x, y = by[(c, name)], mby[(c, name)]
        why = gap_deltas(name, x, y)
        vs[name] = {"cycles_mempool": mc, "cycles_pulp": pc, "cycles_delta_pct": pct(pc, mc),
                    "ipc_mempool": mi, "ipc_pulp": pi, "speedup_mempool": ms, "speedup_pulp": ps,
                    "deltas": why}
        if name not in APPS:
            vs[name]["cycles_delta_vs_current_pct"] = pct(x["cycles"], cur[name]["cycles"])
            vs[name]["instret_delta_pct"] = pct(x["instret"], y["instret"])
        if name.endswith("_db"):
            vs[name]["phases_pulp"], vs[name]["phases_mempool"] = db_phases(x), db_phases(y)
        ipc = f"{f(mi)} & {f(pi)}" if mi is not None else "-- & --"
        sp = f"{f(ms, 1 if ms < 100 else 0)} & {f(ps, 1 if ps < 100 else 0)}" if ms is not None else "-- & --"
        lines.append(f"{name.replace('_', chr(92) + '_')} & {mp.thin(mc)} & {mp.thin(pc)} & "
                     f"{f(pct(pc, mc), 1)} & {ipc} & {sp} & {why} \\\\")
    (GEN / "tab_vs_256.tex").write_text("\n".join(lines) + "\n")
    mac["FullRunDateMp"], mac["FullRunCommitMp"] = mpr["date"], mpr["commit"]
    (GEN / "macros_vs_256.tex").write_text(
        "% written by scripts/make_figures.py from data/runs256.json and data/mempool_runs256_precounter.json -- do not edit\n"
        + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in sorted(mac.items())))
    d = mp.DERIVED.with_name("derived256.json")
    summ = json.loads(d.read_text())
    summ["vs_mempool"] = {"record": {k: mpr[k] for k in ("date", "commit")}, "programs": vs}
    d.write_text(json.dumps(summ, indent=1, default=float) + "\n")


def write_dma_vs(dma, mdma):
    """Fig. 10 on this tree, drawn by the mempool paper's code (fig10_dma.pdf,
    macros_dma.tex), and its utilisation beside the mempool tree's: tab_vs_dma.tex."""
    if not all(p["ok"] for p in dma["points"]):
        raise SystemExit("make_figures: a DMA sweep in data/dma.json did not pass; refusing to draw it")
    mp.fig_dma(dma)
    mp.write_macros_dma(dma)
    other = {p["backends"]: {(x["dir"], x["bytes"]): x for x in p["transfers"]} for p in mdma["points"]}
    rows, vs = [], {}
    for p in dma["points"]:
        b = p["backends"]
        for d in ("in", "out"):
            t = sorted((x for x in p["transfers"] if x["dir"] == d), key=lambda x: x["bytes"])
            pulp = [100 * x["util"] for x in t]
            mem = [100 * other[b][(d, x["bytes"])]["util"] for x in t]
            vs[f"{b}/{d}"] = {"sizes": [x["bytes"] for x in t], "pulp": pulp, "mempool": mem}
            cells = " & ".join(f"{f(m, 0)} / {f(q, 0)}" for m, q in zip(mem, pulp))
            rows.append(f"{b} & {'L2$\\to$SPM' if d == 'in' else 'SPM$\\to$L2'} & {cells} \\\\")
    (GEN / "tab_vs_dma.tex").write_text("\n".join(rows) + "\n")
    # the paper's Fig. 10 sentence on the mempool tree: the largest gap, in points, and
    # the size from which the two trees agree to within one point in every series
    gaps = [abs(m - q) for v in vs.values() for m, q in zip(v["mempool"], v["pulp"])]
    sizes = next(iter(vs.values()))["sizes"]
    agree = next(s for i, s in enumerate(sizes)
                 if all(abs(m - q) < 1 for v in vs.values() for m, q in zip(v["mempool"][i:], v["pulp"][i:])))
    mac = {"DmaVsGapMax": f(max(gaps), 1), "DmaVsAgreeKiB": agree // 1024}
    (GEN / "macros_vs_dma.tex").write_text(
        "% written by scripts/make_figures.py from data/dma.json and data/mempool_dma.json -- do not edit\n"
        + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in sorted(mac.items())))
    return vs


def write_axi_vs(axi, maxi):
    """§V-E on this tree, drawn by the mempool paper's code (secVE_axi.pdf,
    tab_axi*.tex, macros_axi.tex), and each tree's speed-up over its own
    cacheless tree beside the mempool tree's: tab_vs_axi.tex."""
    bad = [f"{r['variant']}/{r['program']}" for r in axi["runs"] if not r["ok"]]
    if bad:
        raise SystemExit(f"make_figures: axi.json has runs that did not pass: {bad}")
    mp.write_axi(axi)
    am, mam = mp.axi_metrics(axi), mp.axi_metrics(maxi)
    rows, vs = [], {}
    for v, m in am.items():
        y = mam[v]
        vs[v] = {"region_mempool": y["region"], "region_pulp": m["region"],
                 "speed_mempool": y["speed_region"], "speed_pulp": m["speed_region"],
                 "cold_cost_mempool": y["cold_cost"], "cold_cost_pulp": m["cold_cost"],
                 "dma_mempool": y["dma"], "dma_pulp": m["dma"]}
        rows.append(f"{v} & {mp.thin(y['region'])} & {mp.thin(m['region'])} & "
                    f"{f(y['speed_region'])} & {f(m['speed_region'])} \\\\")
    (GEN / "tab_vs_axi.tex").write_text("\n".join(rows) + "\n")
    # the paper's §V-E sentence on this tree, with the mempool tree's beside it
    names = {4: "Four", 8: "Eight", 16: "Sixteen"}
    mac = {"AxiVsFlatCut": f((1 - am["flat"]["region"] / mam["flat"]["region"]) * 100, 1),
           "AxiVsColdCostFlatMempool": mp.thin(mam["flat"]["cold_cost"])}
    for v, m in am.items():
        if m["roc"] and m["line_bits"] == 512 and m["radix"] in names:
            mac[f"AxiVsSpeed{names[m['radix']]}Mempool"] = f(mam[v]["speed_region"])
    (GEN / "macros_vs_axi.tex").write_text(
        "% written by scripts/make_figures.py from data/axi.json and data/mempool_axi.json -- do not edit\n"
        + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in sorted(mac.items())))
    return vs


def main() -> int:
    global FIG, GEN
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=PAPER,
                    help="write figures/, generated/ and derived.json here (default: this paper directory, "
                         "derived.json then in data/)")
    out = ap.parse_args().out.resolve()
    FIG, GEN = out / "figures", out / "generated"
    global mby_
    runs, mpr, net, isa, by, mby_ = load()
    prog = {p["program"]: p for p in isa["programs"]}
    bad = [r for r in runs["runs"] if not r["ok"]]
    if bad:
        raise SystemExit(f"make_figures: {len(bad)} runs in the record did not pass; refusing to draw them")
    FIG.mkdir(parents=True, exist_ok=True)
    GEN.mkdir(parents=True, exist_ok=True)
    mp.FIG, mp.GEN = FIG, GEN
    km = kernel_metrics(by)
    mkm = kernel_metrics(mby_)
    dm = mp.dbuf_metrics(by, CONFIGS)
    am = mp.app_metrics(by, APP_CONFIGS)
    nm = mp.net_metrics(net)
    fig_scaling(km)
    fig_breakdown(km)
    mp.fig_dbuf(dm, "g4t2c2", "fig15_dbuf.pdf")
    mp.fig_network(net)
    mp.fig_hybrid(net)
    write_tables(runs, mpr, isa, prog, by, km, mkm, dm, am, nm, out)
    full = PAPER / "data" / "runs256.json"
    if full.exists():
        runs256 = json.loads(full.read_text())
        bad = [r["program"] for r in runs256["runs"] if not r["ok"]]
        if bad:
            raise SystemExit(f"make_figures: runs256.json has runs that did not pass: {bad}")
        pre = json.loads((PAPER / "data" / "mempool_runs256_precounter.json").read_text())
        cur = json.loads((PAPER / "data" / "mempool_runs256.json").read_text())
        write_full_vs(runs256, pre, cur, out)
    # the two studies of #148f: Fig. 10 and §V-E, each beside the mempool tree's
    mp.DERIVED = out / "derived.json" if out != PAPER else PAPER / "data" / "derived.json"
    data = PAPER / "data"
    studies = {}
    if (data / "dma.json").exists():
        studies["dma"] = write_dma_vs(json.loads((data / "dma.json").read_text()),
                                      json.loads((data / "mempool_dma.json").read_text()))
    if (data / "axi.json").exists():
        studies["axi"] = write_axi_vs(json.loads((data / "axi.json").read_text()),
                                      json.loads((data / "mempool_axi.json").read_text()))
    if studies:
        mp.DERIVED.with_name("derived_studies.json").write_text(json.dumps(studies, indent=1, default=float) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
