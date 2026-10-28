#!/usr/bin/env python3
"""Draw every figure and write every table and number of the paper from the records.

TODO #R9, variant `mempool-pulp`. Reads data/mempool_runs.json (the mempool
variant's reduced-cluster record, snapshot by import_records.py) and
data/isa_delta.json (isa_delta.py); writes figures/*.pdf and generated/*.tex,
here or with --out into a build directory. The paper itself, the original's
text with these put in, is in the private repo
(docs/reports-internal/mempool-paper/mempool-pulp/), whose Makefile runs this
script with --out: a number in its text is a macro from generated/macros.tex,
never typed in.

This variant has no RTL of its own. A mempool measurement is drawn here only
where TRANSFER says this variant's deltas leave it unchanged, and that is
checked against isa_delta.json, not assumed: a kernel's cycles transfer only
if its binary divides nowhere in timed code (CORE-OPEN-001's early-exit
divider is the one core delta that changes timing), and nothing timed by the
DMA transfers (DMA-BE-001's backend differs). Everything else is a
placeholder in the paper.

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

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
PAPER = HERE.parent
FIG = PAPER / "figures"
GEN = PAPER / "generated"

KERNELS = ("matmul", "conv2d", "dct", "axpy", "dotp")
LABEL = {"matmul": "matmul", "conv2d": "2dconv", "dct": "dct", "axpy": "axpy", "dotp": "dotp"}
CONFIGS = ("g4t2c2", "g1t4c4", "g2t2c4")
# each reduced cluster in words, for a panel's title
CFG_WORDS = {c: f"{c}: " + " \u00d7 ".join(f"{n} {w}{'s' if n != '1' else ''}" for n, w in
                                          zip(re.fullmatch(r"g(\d+)t(\d+)c(\d+)", c).groups(), ("group", "tile", "core")))
             for c in CONFIGS}
APPS = ("raytrace", "bfs", "histeq")

# The paper's values (tc23), for the comparison columns only; the mempool
# tree's acceptance.md restates each (VER-KERN-001, VER-SCALE-001).
P_TAB1 = {"matmul": (0.88, 285), "conv2d": (0.87, 336), "dct": (0.93, 168), "axpy": (0.76, 90), "dotp": (0.74, 92)}
P_FIG13 = {"matmul": (225, 231), "conv2d": (234, 256), "dct": (235, 256), "axpy": (195, 256), "dotp": (190, 245)}

# What transfers from the mempool variant's record, and why (checked in check_transfer()).
TRANSFER = {
    "latency": "the interconnect, address map and banks are inherited unchanged",
    "kernels": "same core timing for these binaries: the MAC differs only in its encoding "
               "(2 pipelined stages in both trees), and no timed code divides (isa_delta.json)",
}
NOT_TRANSFERRED = {
    "dbuf": "DMA-BE-001: two outstanding transactions and a realigning backend, against "
            "the mempool variant's four bursts; every round's transfer time changes",
    "apps": "CORE-OPEN-001: the timed code divides, and this variant's divider exits early",
    "tile": "CORE-OPEN-001 and ISA-XPULP-001: the IPU gains the 16x16 MAC, ALU and clip groups and "
            "an early-exit divider, so the tile's area and paths change",
}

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
    runs = json.loads((PAPER / "data" / "mempool_runs.json").read_text())
    isa = json.loads((PAPER / "data" / "isa_delta.json").read_text())
    by = {(r["config"], r["program"]): r for r in runs["runs"]}
    return runs, isa, by


def check_transfer(isa) -> dict:
    """isa_delta.json's per-program record, after refusing to draw a kernel that
    divides in timed code, or to keep a placeholder over an application that
    no longer does."""
    prog = {p["program"]: p for p in isa["programs"]}
    bad = [k for k in KERNELS if prog[k]["divides_timed"]]
    if bad:
        raise SystemExit(f"make_figures: {bad} divide in timed code; their cycles do not transfer")
    if any(prog[a]["divides_timed"] == 0 for a in APPS):
        raise SystemExit("make_figures: an application no longer divides in timed code; it transfers now, "
                         "so draw it (and update the paper in the private repo) rather than keep its placeholder")
    return prog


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
    return f"{x:.{d}f}"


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


def write_tables(runs, isa, prog, by, km, out):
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

    # this variant's own analysis: what its ISA deltas do to each binary
    lines = []
    rows = [(k, None) for k in KERNELS] + [(f"{k}_db", "DMA") for k in KERNELS] + [(a, None) for a in APPS]
    for name, dma in rows:
        p, c = prog[name], prog[name]["counts"]
        if dma:
            why = "no (DMA)"
        else:
            why = "yes" if p["divides_timed"] == 0 else "no (divides)"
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
        "ImportDate": runs["import"]["imported_on"], "ImportCommit": runs["import"]["imported_at_commit"],
        "IsaDate": isa["date"], "IsaCommit": isa["commit"], "IsaCompiler": isa["compiler"],
        "MatmulIPC": f(g["ipc"]), "MatmulOPCcore": f(g["opc"] / 16, 2),
        "MatmulOPCHi": f(max(km[(c, "matmul")]["opc"] for c in CONFIGS), 1),
        "XcvTotal": str(sum(sum(isa["xcv_kernels"][k]["xcv"]["cv"].values()) for k in KERNELS)),
    })
    for a in APPS:
        mac[f"Div{a.capitalize()}"] = str(prog[a]["divides_timed"])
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
        "% written by scripts/make_figures.py from data/mempool_runs.json and data/isa_delta.json -- do not edit\n"
        "% #R9's marking macros, for a document that does not colour them itself\n"
        + "".join(f"\\providecommand{{\\{m}}}[1]{{#1}}\n" for m in ("verbatimtext", "adapted", "different"))
        + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in sorted(mac.items())))

    # a plain summary for DIFFERENCES.md's author and reviewer
    summ = {"transferred": TRANSFER, "not_transferred": NOT_TRANSFERRED,
            "kernels": {f"{c}/{k}": v for (c, k), v in km.items()},
            "latency": {c: by[(c, "latency")]["latency"] for c in CONFIGS}, "macros": mac}
    (out / "derived.json" if out != PAPER else PAPER / "data" / "derived.json").write_text(json.dumps(summ, indent=1, default=float) + "\n")


def main() -> int:
    global FIG, GEN
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=PAPER,
                    help="write figures/, generated/ and derived.json here (default: this paper directory, "
                         "derived.json then in data/)")
    out = ap.parse_args().out.resolve()
    FIG, GEN = out / "figures", out / "generated"
    runs, isa, by = load()
    prog = check_transfer(isa)
    bad = [r for r in runs["runs"] if not r["ok"]]
    if bad:
        raise SystemExit(f"make_figures: {len(bad)} runs in the record did not pass; refusing to draw them")
    FIG.mkdir(parents=True, exist_ok=True)
    km = kernel_metrics(by)
    fig_scaling(km)
    fig_breakdown(km)
    write_tables(runs, isa, prog, by, km, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
