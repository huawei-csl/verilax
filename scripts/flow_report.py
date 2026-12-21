#!/usr/bin/env python3
"""Render one design's flow run as a self-contained HTML report.

    scripts/flow_report.py --run-dir <dir> [--out-dir <where>]

`scripts/flow.sh` writes a run record into <run-dir> — `meta.tsv` (provenance),
`run.tsv` (stage, status, wall seconds, reason, CPU seconds, peak RSS KiB) and one `<stage>.log` per stage — and then
calls this. Keeping it separate means a run can be re-rendered without being
re-run, which matters when the interesting runs are the slow ones.

Output is `<out-dir>/status_<design>_<sha>[_dirty<patchid>].md` plus the same
file built through `scripts/build_report.py`, so every report in this
repository shares one theme and one build path. `<out-dir>` defaults to the
board flow.sh wrote the run into: `designs/<design>/reports/status/`, or for a
run built under another root (`--hdl spire`, `--build`) that root's own
`reports/status/` -- both gitignored: a run's record is an artifact of the tree,
not a change to it.

The run record names its design (`meta.tsv`), and every path in the figure is a
template resolved against that design's build root and top module — nineteen
hardcoded paths were what made two designs at one commit render the same
report (TODO #64). A stage the design does not have carries the verdict `n/a`,
and its nodes and edges are dropped from the figure rather than drawn as holes:
a hole means the repository owes this design that file, and `n/a` means it does
not.
"""
from __future__ import annotations

import argparse
import html
import importlib.util
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

ANSI = re.compile(r"\x1b\[[0-9;]*m")

# Lines worth quoting back from a stage log: results, counts and complaints.
EVIDENCE = re.compile(
    r"(PASS|FAIL|\d+ passed|\d+ failed|error|warn:|identical|mismatch|"
    r"multi-driven|multiply-driven|drivers |Number of (cells|processes)|"
    r"toggling|UNION|stats:|records=|wrote |built |elaboration|verilator|"
    r"relax\s|closed at|does NOT meet|"
    r"pyCircuit|pycc|sv2v|python |isa )",
    re.I,
)

# The one line that answers "what did this stage establish?".
HEADLINE = {
    "deps": r"(?:pyCircuit|spire)\s",
    # The lint counts, not the PASS/FAIL line: the status column already carries
    # the verdict, so the useful thing here is the numbers behind it — and there
    # are three of them, because an error and an owed clause are different
    # findings. Under flow.sh's --strict the error count is the debt the gate
    # refused over and the owed count is the debt it recorded as PARTIAL; under
    # the pre-commit budget both are debt it passed with. The whole matched line
    # is returned, so the cell reads "1 error(s), 29 owed, 44 warning(s)".
    # See designs/<design>/ndf-lint-budget.tsv.
    "spec": r"^\d+ error\(s\)",
    "synth": r"cells, .* sequential",     # overridden by synth_block() when area.txt is readable
    "pnr": r"reached 6_final.gds",        # overridden by pnr_block() when pnr.txt is readable
    "signoff": r"SIGNED OFF",             # overridden by signoff_block() when signoff.txt is readable
    "power": r"W total",                  # overridden by power_block() when power.txt is readable
    "lec": r"^\[lec\] PROVEN",
    # The three program stages, each answering its own question rather than
    # falling through to the generic pattern — which matched verilator's
    # "Built from 0.000 MB sources in 0 modules" for `rtlsim`, a line that is
    # true, about nothing a reader wants, and reads like the model is empty.
    "fw": r"\d+ program\(s\) built",
    # `cpp` is the prefix rtlsim.sh printed as cppsim.sh, still in older logs.
    "rtlsim": r"^\[(?:rtl|cpp)sim\] model\s",
    "params": r"mapped facts",
    "unit": r"\d+ passed",
    "impl": r"source ",
    "rtl": r"elaboration ok",
    # The counts behind the verdict, the `vlx_` attributes read back last:
    # "22 slang (3 rules) · 1 latch · 0 loop · 0 multi-drv · 0 undriven · 4 FSM · 0 vlx_".
    "lint": r"^\[lint\] \d+ slang \(",
    "backends": r"multi-driven nets",
    "check-pycc": r"^(PASS|FAIL)",
    "check-backends": r"(PASS|FAIL) —",
    "sweep": r"^PASS \d+",
    "coverage": r"UNION",
    "isa": r"^\[verify-isa\] (PASS|FAIL)",
    # Each leg's own verdict line, as a fallback: the table prefers the row
    # conform.sh recorded (see conform_head in main), and falls back to this
    # when the build tree has been cleaned out from under an old run.
    "conform-rtl": r"(satisfies|DISAGREES|reusing the verdict|could not)",
    "conform-synth": r"(satisfies|DISAGREES|reusing the verdict|could not)",
    "conform-pnr": r"(satisfies|DISAGREES|reusing the verdict|could not)",
    "esl": r"\d+ passed",
    "model": r"\d+ passed",
    "perf": r"^\[perf\] (\d+ of|no trace)",
}


# ------------------------------------------------------------------ the figure
# Nodes are files (or directories of them); edges are the stage that reads the
# left and writes the right. Both come from `harness.yaml`'s `artifacts:` block —
# every file the flow makes, what it was made `from` and the stage that wrote it
# `by` — which is this figure's own sentence stated as data (TODO #91). They used
# to be two hand-written tables here, at coordinates chosen so the router below
# would not draw an arrow through a box.
#
# Colour comes from this run's stage results, and a dashed box means the file does
# not exist — which is how the physical tail of the flow shows up as the hole it
# is. `{ndf}`, `{src}`, `{build}`, `{top}` and `{variant}` are filled from the
# run's design before anything is drawn; see `graph_for`. Nothing here names a
# design.
HARNESS_PY = Path(__file__).resolve().parent / "harness.py"

# What every report has in common -- what a verdict claims, what each column and
# each box of the figure mean -- written once, in a tracked document, and linked
# from the top of every report. A report carries only what is true of its design.
GUIDE_DOC = Path("docs") / "reading-status-reports.md"


def _load_harness():
    """`scripts/harness.py` as a module — the manifest's reader, not a second one."""
    spec = importlib.util.spec_from_file_location("harness_manifest", HARNESS_PY)
    if spec is None or spec.loader is None:      # pragma: no cover - install error
        raise SystemExit(f"flow_report: cannot load {HARNESS_PY}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


HM = _load_harness()

BOUNDS_PY = Path(__file__).resolve().parent / "bounds.py"


def _load_bounds():
    """`scripts/bounds.py` as a module: the physical bounds every quoted figure is
    checked against (docs/ndf-harness HAR-BND-*)."""
    spec = importlib.util.spec_from_file_location("flow_bounds", BOUNDS_PY)
    if spec is None or spec.loader is None:      # pragma: no cover - install error
        raise SystemExit(f"flow_report: cannot load {BOUNDS_PY}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


BND = _load_bounds()

NOISE_PY = Path(__file__).resolve().parent / "noise.py"


def _load_noise():
    """`scripts/noise.py` as a module: a design's measured noise floor, the spread
    its figures show over name permutations of identical logic (HAR-NOISE-*)."""
    spec = importlib.util.spec_from_file_location("flow_noise", NOISE_PY)
    if spec is None or spec.loader is None:      # pragma: no cover - install error
        raise SystemExit(f"flow_report: cannot load {NOISE_PY}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


NOISE = _load_noise()


def objective_rows(design: str, meta: dict, pnr: dict, power: dict) -> list[tuple[str, str, str, str]]:
    """The run's one score on its tree's `kind=objective` (HAR-OBJ-001).

    Rows of the area/timing/power table: the score in % of area against the
    clause's reference, and each figure's term. A run outside the caps, or one
    missing a rated figure, is not scored, and the row says why: a score made
    of the figures that happened to be measured would rank a different
    objective. A tree with no objective gets no row.
    """
    nd = NOISE._ndf()
    # The tree as the run read it: its frozen copy while it is kept, else the
    # checkout (scripts/src_copy.sh prunes a copy after 30 days).
    src = Path(meta.get("src") or "")
    root = src if meta.get("src") and src.is_dir() else Path(meta.get("repo") or ".")
    try:
        obj = nd.read_objective(design, root)
    except nd.NdfError as exc:
        return [("**Objective**", "unreadable", str(exc), "")]
    if obj is None:
        return []
    src = "power" if "energy" in obj.rates else "pnr"
    figures, why = NOISE.objective_figures(pnr, power)
    gaps = [f"{m}: {why[m]}" for m in obj.rates if m in why]
    if gaps:
        return [("**Objective**", "not scored", "; ".join(gaps), src)]
    outside = NOISE.infeasible(pnr)
    if outside:
        return [("**Objective**", "not scored", f"outside the caps — {outside}", src)]
    score, terms, _ = obj.score(figures)
    parts = ", ".join(f"{m} {terms[m]:+.1f}" for m in obj.rates)
    rows = [("**Objective**", f"{score:+.2f} % of area",
             f"`{obj.clause}`'s rates against its reference; lower is better — {parts}", src)]
    return rows


def noise_row(noise: dict, stage: str, design: str) -> str:
    """The `Noise floor` row of a stage's table (HAR-NOISE-003).

    Always present, because its absence is the claim the item was raised over:
    a figure quoted with no floor beside it reads as exact, and a delta between
    two runs of it reads as a gain whatever its size. `unmeasured` says what is
    missing and the command that measures it.
    """
    line = NOISE.describe(noise, stage)
    if line:
        return (f"| **Noise floor** | {line}. A change smaller than this is within noise, "
                f"not a gain |")
    return (f"| **Noise floor** | unmeasured — `scripts/noise.py measure --design {design} "
            f"--stage {stage}`, then `record`; until then no delta in this figure can be "
            f"told from the tool's own noise |")


# The vocabulary an artifact's path, title and note may be written in. Keyed and
# not a wildcard: this file's own prose is full of `<code>` and `<em>`, and a
# regex over `<...>` would template those into a KeyError.
FIGURE_KEYS = ("ndf", "src", "build", "top", "variant", "gdsnote", "signoffdir", "hdl")

# What `<hdl>` reads as in a box: the front end the run built from (`meta.tsv`'s
# `design_hdl`, `flow.sh --hdl`). A record from before that row existed was
# pyCircuit's, and so is every run without `--hdl`.
HDL_NAMES = {"spire": "Spire"}


def _template(text: str) -> str:
    """`<build>` to `{build}`. The manifest writes a path the way `bound-by:`
    already writes `<name>`; this figure has always filled `{}`, and one of the
    two had to give."""
    for key in FIGURE_KEYS:
        text = (text or "").replace(f"<{key}>", "{" + key + "}")
    return text or ""


def _graph_tables() -> tuple[dict, list]:
    """The manifest's artifacts as this file's two structures.

    `(col, row, title, path, kind, note)` per drawn node and `(from, to, stage)`
    per edge — the shape the router, the lane passes and `_detail` were written
    against, so none of them had to change. Placement is `harness.py:graph()`'s:
    the `at:` a manifest states, or the artifact's depth in the `from` graph when
    it states none.
    """
    manifest = HM.load()
    place, edges = HM.graph(manifest)
    arts = HM.artifacts(manifest)
    nodes = {}
    for key, (col, row) in place.items():
        art = arts[key]
        nodes[key] = (col, row, _template(art.get("title", key)),
                      _template(art["path"]), art["kind"],
                      _template(art.get("note", "")))
    return nodes, edges


GRAPH_NODES, GRAPH_EDGES = _graph_tables()

# The one thing the figure's caption says about a particular box: where the GDS
# came from. Which of these is TRUE depends on which path the design's `synth`
# took, and they are opposite claims about the same box -- a caption that states
# one unconditionally is wrong for half the designs. Everything else a box means
# is the same for every design and is the reading guide's (GUIDE_DOC).
GDS_PATH = {
    "pycircuit":
        "<code>6_final.gds</code> does not descend from the measured netlist: "
        "<code>synth</code> and ORFS each run their own yosys over <code>{top}.v</code>, "
        "so the two report different areas.",
    "vendored":
        "<code>6_final.gds</code> descends from the netlist beside it: <code>synth</code> "
        "here is ORFS's own front end, one yosys run and one area.",
}

# Which stage wrote each box, for the one question the edge list cannot answer
# about a node: whether to draw it at all when its producer is not in this run.
GRAPH_BY = {key: art.get("by", "")
            for key, art in HM.artifacts(HM.load()).items()}

# Which kind of design writes each box, for the one stage that runs over two
# paths. Empty means every design does; see `harness.yaml`'s artifacts header.
GRAPH_WHEN = {key: art.get("when", "")
              for key, art in HM.artifacts(HM.load()).items()}

# Which FRONT END writes each box, among designs whose `rtl` runs: `<top>.ir`
# is pyCircuit's linked design, and a `--hdl spire` run puts none on disk.
GRAPH_HDL = {key: art.get("hdl", "")
             for key, art in HM.artifacts(HM.load()).items()}

# Which KIND OF ORACLE writes each box, for the conform legs' logs: a golden
# suite's `pytest.log` or a firmware run's `run.log` (`Design.oracle`).
GRAPH_ORACLE = {key: art.get("oracle", "")
                for key, art in HM.artifacts(HM.load()).items()}


def gds_clock_note(meta: dict) -> str:
    """What clock the layout in the GDS box was routed at.

    Three cases, and they make three different claims. `base` is the clock the
    design is FOR. A `--clock-ns` run is an exploration the caller chose. A
    `--relax-clock` run that had to relax is neither: the clock is the one the
    DESIGN turned out to need, so the note has to carry the target it missed as
    well -- a bare "8 ns" in that box reads as the target to anyone skimming,
    which is the one thing it is not.
    """
    variant = meta.get("pnr_variant") or "base"
    if variant == "base":
        return "the target"
    relax = meta.get("relax_verdict")
    if relax in ("relaxed", "none"):
        target = meta.get("clock_target_ps") or ""
        target_ns = f"{int(target) / 1000:g}" if target.isdigit() else "?"
        got = meta.get("clock_ns", "?")
        return (f"{got} ns, still unmet — target {target_ns} ns" if relax == "none"
                else f"{got} ns, NOT the {target_ns} ns target")
    return f"{meta.get('clock_ns', '?')} ns exploration"


def moved_paths_cell(meta: dict, budget: int = 88) -> str:
    """What the working tree changed into, as one line of Markdown.

    A run whose two provenance snapshots disagree withdraws every number it
    measured, and the first thing its reader needs is which files moved: the
    flow rewriting something under itself and a parallel session editing a
    script beside it are the same two patch ids and completely different
    findings. Reading that out of `patches/` means diffing two patch files,
    which is a diff, not a read (TODO #98).

    `flow.sh` records every path; a table cell holds a handful. So this names
    as many as fit and then says how many it did not name -- "(+37 more)" is a
    reader's cue to open the patches, and its absence is the assurance that
    there is nothing else to open. An empty list is not an empty cell: two
    patch ids can differ over trees that do not, and a blank there reads as
    "not recorded" rather than "nothing".
    """
    n, raw = meta.get("moved_paths_n", ""), meta.get("moved_paths", "")
    if not n and not raw:
        return ""
    paths = [p for p in raw.split(", ") if p]
    total = int(n) if n.isdigit() else len(paths)
    if total == 0:
        return "none — the two snapshots differ by patch id, not by path"
    shown, used = [], 0
    for p in paths:
        if shown and used + len(p) + 2 > budget:
            break
        used += len(p) + 2
        shown.append(p)
    cell = ", ".join(f"`{p}`" for p in shown)
    if len(shown) < total:
        cell += f" (+{total - len(shown)} more)"
    return cell


def graph_for(meta: dict, statuses: dict) -> tuple[dict, list]:
    """This design's nodes and edges: templates filled, `n/a` stages removed.

    Dropping is not cosmetic. `fir` has no ISA, no PTO trace and no area
    workbook, and drawing those boxes as dashed holes would say the repository
    owes `fir` an ISA conformance report — which is the opposite of what
    `CHR-SCOPE-002` says. Rows and columns are then re-indexed so the figure
    closes up instead of leaving the gaps where the dropped boxes were.
    """
    # A design with no implementation still gets these boxes, drawn as the holes
    # they are — so the placeholder has to read as one. ⟨…⟩ is the NDF's own
    # marker for a fact nothing states yet, and it does not need XML escaping.
    fill = {
        "ndf": meta.get("design_ndf") or "⟨no NDF tree⟩",
        "src": meta.get("design_rtl") or "⟨no HDL source⟩",
        "build": meta.get("design_build") or "⟨no build root⟩",
        "top": meta.get("design_top") or "⟨top⟩",
        # `base` for a run at the design's stated clock, clk<ps>ps for an
        # exploration — flow.sh writes the row, pnr.sh made the directory.
        "variant": meta.get("pnr_variant") or "base",
        # "the target" is a claim, and it is false for an exploration: the box
        # would then label a 10 ns route as the clock the design is for.
        "gdsnote": gds_clock_note(meta),
        # signoff.sh keeps the base run at the top of signoff/ and gives an
        # exploration a subdirectory, the same split `pnr` makes — so the box
        # has to follow it or a `--clock-ns` run draws a solid box over the
        # base run's verdict while the table reports the exploration's.
        "signoffdir": ("signoff" if (meta.get("pnr_variant") or "base") == "base"
                       else f"signoff/{meta.get('pnr_variant')}"),
        # The source box says which language it counted: a Spire run's source is
        # not "the pyCircuit DSL".
        "hdl": HDL_NAMES.get(meta.get("design_hdl") or "", "pyCircuit"),
    }

    def sub(text):
        return text.format(**fill) if isinstance(text, str) else text

    # Two reasons to drop an edge, and they are different claims.
    #
    #   n/a          the design does not have this stage. Drawing its files as
    #                dashed holes would say the repository owes them.
    #   unserved     it is owed, and no stage here serves it. Left out too: the
    #                files are the paths the repository's stage WOULD write, and
    #                the design is owed what the stage does, not those paths. The
    #                caption and the bottom line name the gap instead.
    #   not selected the RUN did not ask for it -- `--to synth`, or a stage list.
    #                The run says nothing about those files, so neither should
    #                the figure; a `--to synth` report was drawing the area
    #                workbook and the floorplan, and for `fir` that workbook
    #                describes a different design entirely.
    #
    # A stage that WAS selected and did not get reached keeps its box, dashed:
    # that is how a run stopped by a failure shows how far it got.
    #
    # "Not selected" means not selected AND not on the board. `statuses` is the
    # design's status board -- every stage's latest row, from whichever run
    # wrote it -- so a `--from conform-rtl --to conform-rtl` run still has a
    # row for `synth`, `pnr` and the rest, and the figure was drawing one box
    # under a table of twenty-seven. A board row answers for its files whether
    # or not this run asked about them; only a stage no run has reached is left
    # out, and a `not-run` row is not a result.
    selected = (meta.get("stages_selected") or "").split()

    def in_run(stage: str) -> bool:
        st = statuses.get(stage, "not-run")
        return (st not in ("n/a", "unserved")
                and (not selected or stage in selected or st != "not-run"))

    # A third reason, and it is about the DESIGN rather than about the run: one
    # stage can write different files for different kinds of design. `synth` maps
    # `<top>.v` with its own yosys where this repository emits that Verilog, and
    # delegates to ORFS's slang front-end where it does not, so `mapped` and
    # `synthv` are the same claim over two paths and only one of them is this
    # design's. `harness.yaml`'s `when:` says which; the question it asks is
    # whether `rtl` is a stage this design runs.
    gen_rtl = in_run("rtl")

    # And a fourth, about the front end: among designs whose `rtl` runs, an
    # artifact with `hdl:` is written by that front end only.
    hdl = meta.get("design_hdl") or "pycircuit"

    def other_hdl(key: str) -> bool:
        return bool(GRAPH_HDL.get(key)) and GRAPH_HDL[key] != hdl

    # And a fifth, about the conform legs: which log each writes is the design's
    # kind of oracle, not its kind of RTL (`mempool` is hand-written RTL with a
    # golden suite), as the run recorded it. A record from before that row was
    # drawn by the RTL split, which every design then answered the same way.
    oracle = meta.get("design_oracle") or ("golden" if gen_rtl else "firmware")

    def is_ours(key: str) -> bool:
        when = GRAPH_WHEN.get(key, "")
        return (not other_hdl(key)
                and (not GRAPH_ORACLE.get(key) or GRAPH_ORACLE[key] == oracle)
                and (not when or when == ("pycircuit" if gen_rtl else "vendored")))

    # Asked of the WRITER, not of the edge. `gds` and `finalv` are `pnr`'s, and
    # for a design whose `pnr` is n/a they used to survive as the tail of
    # `signoff`'s two arrows — two dashed boxes with no stage named above them,
    # which is the claim this filter exists to refuse.
    drawn = {k for k in GRAPH_NODES
             if is_ours(k) and (not GRAPH_BY.get(k) or in_run(GRAPH_BY[k]))}
    # A box another front end writes is a step this one skips, not a hole:
    # Spire goes from its source to `<top>.v` with no IR between. So its arrows
    # are spliced through rather than dropped -- each input to each output,
    # under the output arrow's stage -- or `<top>.v` would hang unconnected.
    edges = list(GRAPH_EDGES)
    for skipped in [k for k in GRAPH_NODES if other_hdl(k)]:
        into = [e for e in edges if e[1] == skipped]
        out_of = [e for e in edges if e[0] == skipped]
        edges = [e for e in edges if skipped not in (e[0], e[1])]
        edges += [(a[0], b[1], b[2]) for a in into for b in out_of
                  if (a[0], b[1], b[2]) not in edges]
    keep_edges = [e for e in edges
                  if in_run(e[2]) and e[0] in drawn and e[1] in drawn]

    # A BOX IS ITS STAGE'S, NOT ITS ARROWS'. Selecting nodes by the edges that
    # survived drops a file whose own stage ran and whose INPUT was dropped —
    # and an edge dies on its source as readily as on its target. cva6-ara's RTL
    # is vendored, so `verilog` is `rtl`'s and `rtl` is n/a there; every arrow
    # into the `synth` and `pnr` boxes started at that node, so all three boxes
    # went with it and the figure showed five stages for a run whose `synth` and
    # `pnr` had just spent 18 098 of its 18 104 seconds. A stage that ran is owed
    # its box whether or not this repository has a node for what it read: drawn
    # with no arrow into it, which says exactly that.
    nodes = {k: v for k, v in GRAPH_NODES.items() if k in drawn}

    # Close up the grid: an empty column or row is a dropped stage, not a gap.
    cols = sorted({v[0] for v in nodes.values()})
    rows = sorted({v[1] for v in nodes.values()})
    cmap = {c: i for i, c in enumerate(cols)}
    rmap = {r: i for i, r in enumerate(rows)}

    out = {}
    for key, (col, row, title, path, kind, note) in nodes.items():
        out[key] = (cmap[col], rmap[row], sub(title), sub(path), kind, sub(note))
    return out, keep_edges
NW, NH, CPITCH, RPITCH, MARGIN = 186, 46, 244, 82, 24
# The note line: the size it is drawn at, the room it has between the box's two
# 8 px gutters, the leading between two lines of it, and the point past which a
# box stops growing and starts eliding.
#
# `NH` is what a box needs for a title and ONE note line, and it used to be what
# every box got. An SVG `<text>` does not wrap, so a note that did not fit was
# simply drawn through the side of its box and on across the figure — `signoff`'s
# verdict is the one that does it every run, because that box has three legs to
# report and 170 px to do it in. A box now takes DLINE more height per extra
# line, downward, and the rows below it move down with it: the channel between
# two rows stays RPITCH − NH px wide whatever the boxes above it had to say.
DETAIL_SIZE, DETAIL_W, DLINE, DETAIL_MAX = 9.5, NW - 16, 13, 3
# How far apart two arrows sharing a gutter, a channel or a box edge are placed.
# Wide enough that they read as two lines at figure scale, and capped by the span
# they are spread across, so crowding narrows the lanes instead of overflowing.
LANE_STEP = 11
# The bottom of a row channel is not routing space: it is where the label of the
# box BELOW the channel sits, and a stage name with an arrow drawn through it is
# the one thing this figure cannot afford to be. `lec` was struck through by the
# RTL-to-lec.tsv run. Channel lanes get the rest.
LABEL_BAND = 15
GRAPH_ALT = "File dependencies between the flow stages"
# The verdicts under which a file at an artifact's path is one THIS report
# describes, and may therefore be opened and quoted. `ok` and `FAIL` were spelled
# out at eight call sites; `reused` joins them because that is exactly what
# `--reuse` claims — the stage did not run and this run measured the file it
# would have written against everything the manifest says it was made from
# (TODO #104). `not-run` is the case this tuple exists to exclude: the paths are
# fixed, so an earlier run's artifact is still on disk when this run never
# reached the stage, and reading it would put another run's numbers here.
STOOD_BEHIND = ("ok", "FAIL", "reused")
COLOUR = {"ok": "#1f8a3b", "MISSING": "#b8860b", "FAIL": "#C7000B",
          # A stage this run did not re-measure, and vouched for by date rather
          # than by running. Blue-green: not the green of a stage that ran, and
          # emphatically not the grey of one that did not happen, because the
          # file it stands for is real and the report quotes it.
          "reused": "#0b8281",
          "PARTIAL": "#a35b00", "not-run": "#9aa0a6", "n/a": "#c4c7c5", "unserved": "#c4c7c5",
          # A stage this run has not reached YET, and the one it is in. Grey like
          # not-run because neither has a result; the table and the bottom line
          # are where the difference is stated.
          "pending": "#9aa0a6", "running": "#1a73e8",
          # A stage the manifest says applies and no run has recorded: no
          # result, so the grey of the other stages without one.
          "never-ran": "#9aa0a6",
          # A signalled run records KILLED, and the arrow used to ask for
          # `url(#a-KILLED)` — a marker nothing had generated, so it lost its
          # head. Grey for `not-run`'s reason: the stage did not answer.
          "KILLED": "#9aa0a6",
          # An arrow whose source changed after the stage it feeds last ran --
          # red like FAIL and always dashed, so it reads as a warning about the
          # arrow and not as a verdict on the stage.
          "stale": "#d93025"}


def marker(status: str) -> str:
    """The arrowhead id for a status. Sanitised because `n/a` is a status and
    `a-n/a` is not a legal XML name — every figure this file has ever written
    carries that id in its `<defs>`."""
    return "a-" + re.sub(r"[^A-Za-z0-9_-]", "-", status)
# The wash behind a box whose writer did not stand behind it, per verdict. Only
# these two exist: `ok` is the plain box, and a stage that never ran wrote no
# file for the figure to qualify.
BOX_FILL = {"FAIL": "#fdeded", "PARTIAL": "#fdf3e7"}
# FAIL outranks PARTIAL where a box has more than one writer: the stronger claim
# about the same file is the one a reader has to see.
BOX_RANK = {"PARTIAL": 1, "FAIL": 2}


def _xt(text: str) -> str:
    """Escape one run of SVG `<text>` content.

    The figure used to be inline HTML, where a stray `&` in a file note only
    ever produced a mangled character. It is now a standalone `.svg` — an XML
    document — and there the same `&` is a parse error that costs the whole
    figure, so every measured string goes through here.
    """
    return html.escape(str(text), quote=False)


# Advance widths for the note line, in thousandths of the font size. An SVG
# `<text>` does not wrap and nothing in this figure is laid out by a browser, so
# the only thing standing between a forty-character note and a line drawn out
# through the side of its own box is knowing how wide that note will be before
# it is written. These are Helvetica's advances — the metrics Arial and
# Liberation Sans were drawn to match, which is what a renderer resolves
# `sans-serif` to — so the measurement is a glyph table rather than an average
# character width. It has to be: `NOT SIGNED OFF` and `no lvs (accepted)` are
# both seventeen characters and differ by a fifth of the box.
_ADV = {c: 556 for c in "0123456789"}
_ADV.update(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                (667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833,
                 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611)))
_ADV.update(zip("abcdefghijklmnopqrstuvwxyz",
                (556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833,
                 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500)))
_ADV.update({" ": 278, "!": 278, '"': 355, "#": 556, "$": 556, "%": 889,
             "&": 667, "'": 191, "(": 333, ")": 333, "*": 389, "+": 584,
             ",": 278, "-": 333, ".": 278, "/": 278, ":": 278, ";": 278,
             "<": 584, "=": 584, ">": 584, "?": 556, "@": 1015, "[": 278,
             "\\": 278, "]": 278, "^": 469, "_": 556, "`": 333, "{": 334,
             "|": 260, "}": 334, "~": 584,
             # The glyphs this repository's own notes are actually written with:
             # an em dash leading a verdict, `·` between two facts, µm², and the
             # thin space `thin()` groups digits with.
             "—": 1000, "–": 556, "·": 333, "…": 1000, "×": 584, "≡": 584,
             "≥": 549, "≤": 549, "µ": 556, "²": 333, "³": 333, "⟨": 333,
             "⟩": 333, "✓": 604, "\u2009": 200, "\u00a0": 278})
# A glyph the table does not carry is measured as a lowercase letter, which errs
# toward breaking a line early rather than letting it run out of the box.
_ADV_DEFAULT = 556
# Every face a renderer picks for `font-family="monospace"` — DejaVu Sans Mono,
# Liberation Mono, Courier — advances 0.6 em, and the title line is drawn in one.
_MONO_ADV = 600


def _tw(text: str, size: float, mono: bool = False) -> float:
    """How wide `text` comes out, in px, at `size`."""
    if mono:
        return len(text) * size * _MONO_ADV / 1000
    return sum(_ADV.get(c, _ADV_DEFAULT) for c in text) * size / 1000


def _wrap(text: str, width: float, size: float, maxlines: int) -> list[str]:
    """`text` as the lines it will be drawn on: greedy, broken on spaces.

    On U+0020 and nothing else. `thin()` groups digits with a thin space, and a
    break there would leave `19 497` on one line and `077` on the next — a
    different number, drawn as two.

    A separator stays with the text before it: a line that begins `· 386 µm²`
    reads as a fragment of something, and one that ends `4877 cells ·` reads as
    what it is.
    """
    words: list[str] = []
    for word in text.split(" "):
        if words and word in ("·", "—", "–", "-"):
            words[-1] += " " + word
        else:
            words.append(word)

    lines: list[str] = []
    cur = ""
    for word in words:
        trial = f"{cur} {word}" if cur else word
        if cur and _tw(trial, size) > width:
            lines.append(cur)
            cur = word
        else:
            cur = trial
        # A single token wider than the box — a path, a long module name — has no
        # space to break at, so it is broken between characters instead. Without
        # this the loop above would hand it back untouched and the box would
        # overflow exactly as it did before anything here was measured.
        while _tw(cur, size) > width and len(cur) > 1:
            keep = len(cur)
            while keep > 1 and _tw(cur[:keep], size) > width:
                keep -= 1
            lines.append(cur[:keep])
            cur = cur[keep:]
    if cur:
        lines.append(cur)
    if len(lines) <= maxlines:
        return lines or [""]
    # Past the cap the box would start crowding the row beneath it, so the note
    # is elided — and says so. A note that simply stops reads as the whole note,
    # and these notes are verdicts.
    last = lines[maxlines - 1]
    while last and _tw(last + " …", size) > width:
        last = last[:-1]
    return lines[:maxlines - 1] + [last.rstrip() + " …"]


def _human(n: int) -> str:
    for unit, div in (("GB", 1 << 30), ("MB", 1 << 20), ("kB", 1 << 10)):
        if n >= div:
            return f"{n / div:.1f} {unit}"
    return f"{n} B"


def _detail(path, kind, note, repo: Path):
    """Second line of a node: what is actually on disk, or why nothing is."""
    if kind == "none":
        return note or "not produced", False
    p = repo / path
    if kind == "file":
        if p.is_file():
            return f"{_human(p.stat().st_size)}{' · ' + note if note else ''}", True
        return note or "not produced", False
    if kind == "report":
        # A report's value is what it says, not how big it is. Existence still
        # decides solid-vs-dashed, so an absent report is still drawn as a hole.
        if p.is_file():
            return note or f"{_human(p.stat().st_size)}", True
        return note or "not produced", False
    if kind == "measured":
        # Same idea for an artifact whose point is a NUMBER. Nobody reads a
        # figure to learn that a gate netlist is 108 kB; they read it to learn
        # how big and how fast the design came out. `graph_notes` supplies the
        # measurement, and the byte count is the fallback when this run did not
        # produce one.
        if p.is_file():
            return note or f"{_human(p.stat().st_size)}", True
        return note or "not produced", False
    if kind == "dir":
        n = sum(1 for _ in p.rglob("*") if _.is_file()) if p.is_dir() else 0
        # A note here is a MEASUREMENT of what the directory holds -- "1/1 passed
        # · 15 473 cycles" -- and it answers the question the file count was
        # standing in for. So it replaces the count rather than following it:
        # "516 files · verilated · 49.4 MB" put the least useful number first,
        # and "1 files" is not even grammatical.
        return (note or f"{n} files", n > 0) if n else (note or "not produced", False)
    if kind == "clauses":
        files = list(p.rglob("*.md")) if p.is_dir() else []
        ids = set()
        for f in files:
            ids.update(re.findall(r"\{#([A-Z][A-Z0-9-]*)\}", f.read_text(errors="ignore")))
        return f"{len(files)} .md · {len(ids)} clauses", bool(files)
    if kind == "pyloc":
        files = list(p.rglob("*.py")) if p.is_dir() else []
        loc = sum(len(f.read_text(errors="ignore").splitlines()) for f in files)
        return f"{loc} lines{' · ' + note if note else ''}", bool(files)
    if kind.startswith("glob:"):
        pat = kind.split(":", 1)[1]
        n = len(list(p.glob(pat))) if p.is_dir() else 0
        return (f"{n} × {pat}" + (f" · {note}" if note else ""), n > 0)
    return note, True


def artifact_graph(statuses: dict, repo: Path, meta: dict | None = None,
                   notes: dict | None = None, sync: dict | None = None) -> str | None:
    """`notes` overrides a node's static note with something measured this run.

    A static note can only describe what a file *is*; the useful thing about the
    lint report is what it *says*, and that changes every run.
    """
    notes = notes or {}
    nodes, edges = graph_for(meta or {}, statuses)
    if not nodes:
        return None
    # OUT OF SYNC: an arrow whose source file was rewritten after the stage at
    # its head last wrote its own output. stage1 -> stage2 -> stage3 with stage2
    # re-run and stage3 not yet: the arrow from stage2's file into stage3's is
    # drawn dashed red, because stage3's box describes a stage2 that no longer
    # exists. Only for a stage out_of_sync_now() names, so a touch that left the
    # bytes alone (it compares fingerprints) is not drawn as one.
    sync = sync or {}
    _ages: dict[str, float | None] = {}

    def _age(path: str) -> float | None:
        if path not in _ages:
            a_ = HM.age(repo / path) if path and not path.startswith("⟨") else None
            _ages[path] = a_["mtime"] if a_ else None
        return _ages[path]

    stale_edges = set()
    for src, dst, stage in edges:
        row_ = sync.get(stage) or {}
        if not row_.get("out_time"):
            continue
        t_ = _age(nodes[src][3])
        if t_ is not None and t_ > row_["out_time"]:
            stale_edges.add((src, dst, stage))
    cols = max(c for c, *_ in nodes.values()) + 1
    rows = max(r for _, r, *_ in nodes.values()) + 1
    W = MARGIN * 2 + (cols - 1) * CPITCH + NW

    # Every box is measured before any of them is placed: a note that needs two
    # lines makes its own box taller, and a taller box moves the rows below it
    # down. `_detail` reads the disk, so it is called once per box here and the
    # answer carried to the drawing pass rather than asked for twice.
    detail: dict[str, tuple[list[str], bool]] = {}
    for key, (_c, _r, _title, path, kind, note) in nodes.items():
        text, exists = _detail(path, kind, notes.get(key, note), repo)
        detail[key] = (_wrap(text, DETAIL_W, DETAIL_SIZE, DETAIL_MAX), exists)
    node_h = {key: NH + (len(lines) - 1) * DLINE for key, (lines, _e) in detail.items()}

    # A row is as tall as its tallest box, and the white space between two rows
    # is the constant the router counts on — see the channel comment below.
    row_h = [NH] * rows
    for key, (_c, r, *_rest) in nodes.items():
        row_h[r] = max(row_h[r], node_h[key])
    row_y, _y = [], MARGIN
    for r in range(rows):
        row_y.append(_y)
        _y += row_h[r] + (RPITCH - NH)
    H = row_y[-1] + row_h[-1] + MARGIN + 34                 # +34 for the legend

    def box(key):
        col, row, *_ = nodes[key]
        return MARGIN + col * CPITCH, row_y[row]

    s = ['<?xml version="1.0" encoding="UTF-8"?>',
         f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
         f'viewBox="0 0 {W} {H}" role="img" aria-label="{GRAPH_ALT}">',
         f'<title>{GRAPH_ALT}</title>',
         '<defs>']
    for st, c in COLOUR.items():
        s.append(f'<marker id="{marker(st)}" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" '
                 f'markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="{c}"/></marker>')
    s.append('</defs>')
    s.append(f'<rect width="{W}" height="{H}" fill="#ffffff"/>')

    # Edges first, so boxes sit on top of them. A horizontal run stays on its
    # source's row and the turn happens in the gutter immediately left of the
    # target column, which is the one vertical channel guaranteed to be empty —
    # so a long edge crosses white space instead of somebody else's box.
    #
    # That holds only while the source's own row is empty between the two columns.
    # `lec` reads the RTL as well as the netlist, and the arrow saying so runs from
    # row 0's RTL box to the last column with the GDS box in between. Such an edge
    # drops into the horizontal channel BETWEEN two rows first — RPITCH − NH = 36 px
    # of guaranteed white space, the dual of the gutter — and travels there instead.
    # Only forward edges are steered: nothing in the flow reads leftwards, and
    # inventing a route for an edge that does not exist would be untested code.
    #
    # Every route is built from runs in four shared places — the stub off the
    # source box's right edge, a vertical in the gutter between two columns, a
    # horizontal in the channel between two rows, and the stub into the target's
    # left edge — and each of those used to hand every edge the same midpoint.
    # One figure drew `lec` and `pnr` on 732 px of shared line and `synth`
    # and `pnr` on 517 px: two claims about two different files, drawn as one
    # arrow, and a reader counting dependencies out of the RTL box counted one.
    #
    # **A lane belongs to a SOURCE, not to an edge.** Everything leaving one box
    # is one file being read, and drawing it as one trunk that branches is what
    # that is — five separate lines out of one `{top}.v` box say five things where
    # there is one. So edges from the same box share a lane and may overlap for
    # as long as they have the same thing to say; they part company at the turn
    # toward their own target. What may never share a lane is two DIFFERENT
    # sources, because there the shared line is a claim about the wrong file.
    occupied = {(c, r) for c, r, *_ in nodes.values()}

    def route_of(src, dst):
        """Which shared places this edge needs — decided before any lane is given.

        Laning has to know the whole population of a gutter or channel before it
        can spread anybody across it, so the shape of every route is settled in
        this pass and the coordinates in the next one.
        """
        scol, srow = nodes[src][0], nodes[src][1]
        dcol, drow = nodes[dst][0], nodes[dst][1]
        if scol == dcol:
            return ("vertical", scol, None, None)
        # A gutter is named by the column it sits right of, so the source's is
        # `scol` and the target's is `dcol - 1`. When a route needs both they are
        # always distinct: `blocked` requires a column in between, which is
        # exactly what makes dcol ≥ scol + 2.
        blocked = dcol > scol and any((c, srow) in occupied
                                      for c in range(scol + 1, dcol))
        if not blocked:
            return ("direct", None, None, dcol - 1)
        # The channel is named by the row it sits below, and it is taken on the
        # target's side so the edge turns toward where it is going.
        return ("channel", None, srow if drow >= srow else srow - 1, dcol - 1)

    routes = {e: route_of(e[0], e[1]) for e in edges}
    sharing: dict = defaultdict(list)      # a place -> the sources that run in it
    for e in edges:
        kind, vcol, chan, gut = routes[e]
        # A stub is keyed by the gutter and row it RUNS in, not by the box it
        # touches, and the two are not the same pool. `mapped` departs into
        # gutter 4 and `lecrep`, its neighbour on the same row, is arrived at
        # through gutter 4 as well; keyed per box those two got separate lane
        # sets, both centred on the same height, and one box's exit was drawn on
        # top of the next box's entrance. Keyed per (gutter, row) they are the
        # one crowd they are — and `mapped`'s own exit and its own arrival at
        # `lecrep` are then the same source in the same place, which is how that
        # edge stays the single straight line it is.
        places = ({("vcol", vcol)} if kind == "vertical" else
                  {("hstub", nodes[e[0]][0], nodes[e[0]][1]),
                   ("hstub", gut, nodes[e[1]][1]), ("gut", gut)})
        if kind == "channel":
            places |= {("gut", nodes[e[0]][0]), ("chan", chan)}
        for place in sorted(places):
            if e[0] not in sharing[place]:
                sharing[place].append(e[0])
    lane_of = {(place, src): (k, len(group))
               for place, group in sharing.items() for k, src in enumerate(group)}

    def lane(place, src, span):
        """Where in `span` px of shared white space this source's lines run.

        Centred on `span / 2` — the midpoint every edge used to get — so a place
        used by one source is drawn exactly where it always was, and a crowd is
        spread rather than moved. The step shrinks to fit, so a lane never leaves
        the span it was given: a stub stays on its box's edge and a turn stays in
        its gutter.
        """
        k, n = lane_of.get((place, src), (0, 1))
        if n < 2:
            return span / 2
        return span / 2 + (k - (n - 1) / 2) * min(LANE_STEP, span / (n + 1))

    labelled: dict = {}        # target box -> the stages already named above it
    for src, dst, stage in edges:
        st = statuses.get(stage, "not-run")
        c = COLOUR.get(st, COLOUR["not-run"])
        dash = ' stroke-dasharray="5 3"' if st not in ("ok", "reused") else ""
        if (src, dst, stage) in stale_edges:
            st, c, dash = "stale", COLOUR["stale"], ' stroke-dasharray="6 3"'
        x1, y1 = box(src)
        x2, y2 = box(dst)
        e = (src, dst, stage)
        kind, vcol, chan, gut = routes[e]
        if kind == "vertical":                                    # same column
            lx0 = lane(("vcol", vcol), src, NW)
            sx, sy, tx, ty = x1 + lx0, y1 + node_h[src], x2 + lx0, y2
            path = f"M{sx},{sy} L{tx},{ty}"
        else:
            sx = x1 + NW
            sy = y1 + lane(("hstub", nodes[src][0], nodes[src][1]), src, NH)
            tx = x2
            ty = y2 + lane(("hstub", gut, nodes[dst][1]), src, NH)
            mx = tx - CPITCH + NW + lane(("gut", gut), src, CPITCH - NW)
            if kind == "channel":
                gx = x1 + NW + lane(("gut", nodes[src][0]), src, CPITCH - NW)
                # The channel below row `chan`, entered on the target's side,
                # and above the band that row's labels are written in.
                chy = row_y[chan] + row_h[chan] + lane(
                    ("chan", chan), src, RPITCH - NH - LABEL_BAND)
                path = f"M{sx},{sy} H{gx} V{chy} H{mx} V{ty} H{tx}"
            else:
                path = f"M{sx},{sy} H{mx} V{ty} H{tx}"
        # The label names the stage that WROTE this box's file, and it sits above
        # that box — never on the arrow. A label on a line answers "what is this
        # line", which is a question about the figure; above the box it answers
        # "what made this file", which is the question a reader actually brings.
        # `conform-rtl` was already drawn this way, for the accidental reason
        # that its hop was too short to write on, and it is the one label in the
        # old figure nobody had to trace a line to read.
        #
        # One per box, because in this flow one stage writes one file: three
        # arrows into `sys/*.dump` are all `check-backends`, and `lec` reads two
        # files to write one table. A second DISTINCT stage over the same box
        # would stack above the first rather than replace it, so the invariant is
        # visible in the figure if it ever stops holding.
        seen = labelled.setdefault(dst, [])
        if stage in seen:
            lx = ly = None
        else:
            seen.append(stage)
            lx, ly = x2 + 6, y2 - 7 - 11 * (len(seen) - 1)
        s.append(f'<path d="{path}" fill="none" stroke="{c}" stroke-width="1.6"{dash} '
                 f'marker-end="url(#{marker(st)})"/>')
        if lx is not None:
            # The label sits on top of its own arrow, so it needs a white halo to stay
            # readable. That used to be one `<text>` with `paint-order="stroke"`, which
            # browsers honour and most other SVG renderers silently ignore -- and when
            # it is ignored the 3px white stroke paints OVER the fill and every stage
            # label on the figure disappears. Two elements, halo first, is the same
            # picture with no feature to support.
            for extra in ('fill="none" stroke="#ffffff" stroke-width="3" '
                          'stroke-linejoin="round"', f'fill="{c}"'):
                s.append(f'<text x="{lx:.0f}" y="{ly:.0f}" font-size="10" '
                         f'font-family="monospace" {extra}>{_xt(stage)}</text>')

    # `drawn` and its filters live in graph_for(); here the survivors are the keys
    # of `nodes`, and a box with no incoming arrow is one no edge could label.
    targets = {dst for _, dst, _ in edges}
    for node in nodes:
        writer = GRAPH_BY.get(node)
        if not writer or node in targets:
            continue
        nx, ny = nodes[node][0], nodes[node][1]
        bx = MARGIN + nx * CPITCH
        by = row_y[ny]
        for extra in ('fill="none" stroke="#ffffff" stroke-width="3" '
                      'stroke-linejoin="round"', f'fill="{COLOUR.get(statuses.get(writer, "not-run"), COLOUR["not-run"])}"'):
            s.append(f'<text x="{bx + NW:.0f}" y="{by - 7:.0f}" font-size="10" '
                     f'text-anchor="end" font-family="monospace" {extra}>{_xt(writer)}</text>')

    # A file is worth exactly what the stage that wrote it will say about it, and
    # two verdicts are worth less than the plain box. FAIL: the file exists and
    # what it contains is the record of a refusal — <build>/ndf-lint.txt is
    # written on every run, including the runs where the gate refused the tree.
    # PARTIAL: the file is real and the stage stood behind only part of it —
    # 6_final.gds is a routed design `pnr` could not close, and a plain box
    # carrying "17134 µm² · DRC 0" reads as a result nobody has to qualify.
    # Colouring only the arrow says the step went badly; colouring the box says
    # the artifact carries that, which is the load-bearing half.
    verdict: dict[str, str] = {}
    for _, dst, stage in edges:
        st = statuses.get(stage)
        if st in BOX_RANK and BOX_RANK[st] > BOX_RANK.get(verdict.get(dst, ""), 0):
            verdict[dst] = st

    for key, (col, row, title, path, kind, note) in nodes.items():
        x, y = box(key)
        lines, exists = detail[key]
        bad = verdict.get(key)
        stroke = COLOUR[bad] if bad else ("#3c4043" if exists else COLOUR["MISSING"])
        dash = "" if exists else ' stroke-dasharray="5 3"'
        fill = BOX_FILL[bad] if bad else ("#f8f9fa" if exists else "#fffbe6")
        s.append(f'<rect x="{x}" y="{y}" width="{NW}" height="{node_h[key]}" rx="3" '
                 f'fill="{fill}" stroke="{stroke}" '
                 f'stroke-width="{1.8 if bad else 1.2}"{dash}/>')
        s.append(f'<text x="{x + 8}" y="{y + 19}" font-size="11" font-family="monospace" '
                 f'fill="{COLOUR[bad] if bad else "#202124"}">{_xt(title)}</text>')
        for i, line in enumerate(lines):
            s.append(f'<text x="{x + 8}" y="{y + 34 + i * DLINE}" font-size="{DETAIL_SIZE}" '
                     f'font-family="sans-serif" '
                     f'fill="{COLOUR[bad] if bad else "#5f6368"}">{_xt(line)}</text>')

    ly = H - 12
    lx = MARGIN
    # PARTIAL only when this run has one. The legend describes THIS figure, and an
    # extra entry costs 132 px of a width that comes from the column count -- a
    # design with few stages has a narrow figure and the legend already crowds it.
    legend = [("stage ran", "ok"), ("stage missing", "MISSING")]
    # Same rule as PARTIAL below: only where this run has one. A figure whose
    # arrows are half a different colour has to say what that colour means, and
    # one whose arrows are all one colour must not spend 132 px saying so.
    if "reused" in statuses.values():
        legend.append(("reused, not re-run", "reused"))
    if "PARTIAL" in statuses.values():
        legend.append(("stage incomplete", "PARTIAL"))
    legend += [("stage failed", "FAIL"), ("not run", "not-run")]
    if stale_edges:
        legend.append(("out of sync", "stale"))
    for label, st in legend:
        _d = ' stroke-dasharray="6 3"' if st == "stale" else ""
        s.append(f'<line x1="{lx}" y1="{ly - 4}" x2="{lx + 22}" y2="{ly - 4}" '
                 f'stroke="{COLOUR[st]}" stroke-width="1.6"{_d}/>')
        s.append(f'<text x="{lx + 28}" y="{ly}" font-size="10" font-family="sans-serif" '
                 f'fill="#5f6368">{_xt(label)}</text>')
        lx += 132
    s.append(f'<rect x="{lx}" y="{ly - 12}" width="18" height="11" rx="2" fill="#fffbe6" '
             f'stroke="{COLOUR["MISSING"]}" stroke-width="1.2" stroke-dasharray="4 2"/>')
    s.append(f'<text x="{lx + 24}" y="{ly}" font-size="10" font-family="sans-serif" '
             f'fill="#5f6368">file does not exist</text>')
    # Same rule as the PARTIAL line above: a swatch for a box this figure does not
    # draw is 132 px spent describing nothing. FAIL first, so the two read in the
    # order they outrank each other.
    for st, label in (("FAIL", "written by a failed stage"),
                      ("PARTIAL", "written by an incomplete stage")):
        if st not in verdict.values():
            continue
        lx += 132
        s.append(f'<rect x="{lx}" y="{ly - 12}" width="18" height="11" rx="2" '
                 f'fill="{BOX_FILL[st]}" stroke="{COLOUR[st]}" stroke-width="1.8"/>')
        s.append(f'<text x="{lx + 24}" y="{ly}" font-size="10" font-family="sans-serif" '
                 f'fill="#5f6368">{label}</text>')
    s.append('</svg>')
    return "\n".join(s)


def clean(text: str) -> str:
    return ANSI.sub("", text)


def read_tsv(path: Path) -> list[list[str]]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text().splitlines():
        if line.strip():
            rows.append(line.split("\t"))
    return rows


# ── what a verification stage drove ─────────────────────────────────────────
#
# A stage with an oracle writes a `stimulus.tsv` — `key<TAB>value` per line, the
# shape `hdl/scripts/conform.sh` documents. Two fields are the contract:
# `compared`, comparisons made against an INDEPENDENT oracle, and `matched`,
# those of them that agreed. The rest is that stage's own context.
#
# This is here because "ok" is the same word for a stage that compared sixteen
# cycles and one that compared six and a half million, and a status table that
# prints only the word answers a question nobody asked. A stage that recorded no
# tally is absent from the table rather than shown as zero: silence means it did
# not record what it drove, and zero would mean it drove nothing.
STIMULUS_STAGES = {
    "check-pycc":    "check-pycc/stimulus.tsv",
    "conform-rtl":   "conform/rtl/stimulus.tsv",
    "conform-synth": "conform/synth/stimulus.tsv",
    "conform-pnr":   "conform/pnr/stimulus.tsv",
    # check-backends and sweep share one working directory, so their tallies are
    # named for the stage rather than both being stimulus.tsv. The file keeps the
    # stage's old name, `verify-sys`, because the design's harness writes it.
    "check-backends": "backends/sys/stimulus-verify-sys.tsv",
    "sweep":         "backends/sys/stimulus-sweep.tsv",
    "perf":          "perf/stimulus.tsv",
    "drift":         "drift/stimulus.tsv",
}
# Printed as context after the pass rate, in this order, when a tally carries them.
STIMULUS_CONTEXT = ("streams", "traces", "cycles", "samples", "ports")

# What a comparison was made against, and the reason this is a field rather than
# an assumption. `independent` means a model written separately from the design —
# `fir`'s golden model, `verify_rtl.py`'s Python reference (`check-pycc`) — and a disagreement
# there is a finding about the design. `co-generated` means two lowerings of one
# MLIR checked against each other: real, worth running, and unable in principle
# to disagree with the source they were both generated from. Adding the two into
# one number would let 1.4 million co-generated cycles read as 1.4 million
# checks of the design, which is the overclaim `sim/verif/README.md` exists to
# prevent. A tally with no `oracle` field is `independent` — every writer that
# predates the field is one.
#
# `unbanded` is the third, and it is a reference with no verdict: a ratio that is
# recorded and not judged. Its tally carries `compared` (traces timed) and no
# `matched`, and every place below that prints a pass rate prints "no band"
# for it instead — 14 ratios must never read as 14 agreements. `perf` wrote it
# until its band was agreed (D-0041 of the harness tree).
#
# `banded` and `limits` are an estimate held to a measurement with a stated
# error limit (docs/ndf-harness HAR-DRIFT-*): `perf`'s ESL cycle counts against
# the RTL's, per trace, and `drift`'s synthesis figures against the routed
# ones. `matched` is what landed inside its limit. They are subtotalled apart
# from the conformance kinds, because a ratio within a factor of four is not
# the evidence an equal output is.
ORACLE_KINDS = {
    "independent":  "an independently written model",
    "co-generated": "the other backend from the same MLIR",
    "unbanded":     "an ESL model, with no agreed band (report-only)",
    "banded":       "an ESL model, held to a per-trace band (report-only)",
    "limits":       "the routed figures, a limit on synthesis's error (report-only)",
}


def read_stimulus(path: Path) -> dict:
    """A stage's tally, or `{}` — for an absent file or one with nothing compared.

    Every field is an integer except `subject`, which names *what* was compared.
    That one exists because two stages in this flow compare against an oracle and
    they do not compare the same thing: `conform-*` compares the design, and
    `check-pycc` compares the code generator that produced it. Summing both into
    one total is right — they are comparisons this run made — but a table that
    does not say which is which invites the reader to attribute all of them to
    the design.
    """
    if not path.is_file():
        return {}
    out: dict = {"oracle": "independent"}
    for line in path.read_text().splitlines():
        k, _, v = line.partition("\t")
        k, v = k.strip(), v.strip()
        if k in ("subject", "oracle"):
            out[k] = v
            continue
        try:
            out[k] = int(v)
        except ValueError:
            continue
    return out if out.get("compared", 0) > 0 else {}


def stimulus_said(t: dict) -> str:
    """"N compared, P % matched" for a tally, or what an unbanded one can say."""
    if t["oracle"] == "unbanded":
        return f"{thin(t['compared'])} timed, no band"
    return f"{thin(t['compared'])} compared, {stimulus_pct(t['compared'], t['matched'])} % matched"


def stimulus_pct(compared: int, matched: int) -> str:
    """Three decimals, never rounded UP to 100.000 from below it.

    One mismatch in six and a half million is the finding the whole leg exists
    to catch. A report that prints it as `100 %` has thrown that finding away,
    which is the one rounding error this file must not make.
    """
    pct = 100.0 * matched / compared
    if matched < compared and pct > 99.999:
        pct = 99.999
    return f"{pct:.3f}"


def thin(n: int) -> str:
    """A grouped integer, thin-space separated.

    A comma would be read as prose punctuation in the sentences these numbers sit
    in — "6,499,015 comparisons, over 1 stage" has two kinds of comma in it — and
    a blanket comma substitution over the whole sentence eats the real ones. So
    the grouping is applied per number and never to the text around it.
    """
    return f"{n:,}".replace(",", "\u2009")


def read_all_stimulus(build: Path, statuses: dict | None) -> list[tuple[str, dict]]:
    """(stage, tally) for every stage of THIS run that recorded one.

    Gated on the stage's status for the reason `collect_run` gates its artifact
    list: these paths are fixed, so an earlier run's tally is still on disk when
    this run did not reach the stage that writes it, and reading it anyway would
    put another run's six million comparisons in this run's report.
    """
    out = []
    for stage, rel in STIMULUS_STAGES.items():
        if (statuses or {}).get(stage) not in STOOD_BEHIND:
            continue
        tally = read_stimulus(build / rel)
        if tally:
            out.append((stage, tally))
    return out


def graph_notes(run_dir: Path, statuses: dict | None = None,
                meta: dict | None = None) -> dict[str, str]:
    """Node notes measured from this run, not hardcoded.

    `lint`: its count of errors and warnings is the one thing a reader wants off
    that box, and it is different every run. When the gate failed, say so on the
    box -- `spec` is a soft-fail stage in flow.sh, so the run carries on and the
    figure is the place a reader will notice.

    `mapped`: fmax, worst slack and area. The question a reader brings to a gate
    netlist is how big and how fast, and the box used to answer "108 kB, ASAP7
    cells" -- true, and not what anyone came for.
    """
    out: dict[str, str] = {}
    meta = meta or {}
    build = Path(meta.get("design_build", "")) if meta.get("design_build") else None

    # The three program boxes. A directory's file count is not what a reader
    # came for either: what they want off `fw` is how many programs and how big,
    # off the model that it is a model, and off the run WHETHER THE HARDWARE RAN
    # THE PROGRAM and for how long. Measured from this run's own artifacts.
    if build is not None:
        elves = sorted(build.glob("fw/*/*.elf"))
        if elves:
            total = sum(e.stat().st_size for e in elves)
            out["fwelf"] = (f"{len(elves)} program(s) · {_human(total)}"
                            if len(elves) > 1 else
                            f"{elves[0].stem} · {_human(elves[0].stat().st_size)}")
        pkg = sorted(build.glob("soc/variants/*/cva6ara_soc_pkg.sv"))
        if pkg:
            blocks = len(sorted(build.glob("soc/blocks/*_reg_top.sv")))
            out["socpkg"] = f"{pkg[0].parent.name} · {blocks} register block(s)"
        model = next(iter(sorted(build.glob("sim/V*"))), None)
        if model is not None and model.is_file():
            out["simmodel"] = f"verilated · {_human(model.stat().st_size)}"
        logs = sorted(build.glob("fwsim/*.run.log"))
        if logs:
            # The program's own end-of-test marker is the verdict -- the same
            # string `rtlsim.sh --run` gates on, read from the same file, so the
            # figure cannot disagree with the stage. Cycles come off the model's
            # own statistics line and are the one number worth a reader's eye.
            passed = sum(1 for l in logs
                         if "exit code = 0" in l.read_text(errors="replace"))
            cycles = ""
            for l in logs:
                m = re.search(r"Executed cycles:\s*([0-9a-f]+)", l.read_text(errors="replace"))
                if m:
                    cycles = f" · {int(m.group(1), 16):,} cycles".replace(",", " ")
                    break
            out["fwrun"] = f"{passed}/{len(logs)} passed{cycles}"

    if (statuses or {}).get("synth") in STOOD_BEHIND:
        area = (Path(meta.get("repo", ".")) / meta.get("design_build", "build")
                / "synth" / "area.txt")
        facts, _, _ = read_area(area)
        bits = []
        wns = facts.get("wns_ns")
        if facts.get("fmax_mhz"):
            # No decimal above 100 MHz: the box is 186 px wide and the tenth of a
            # megahertz is well inside the error bar of a pre-layout STA anyway.
            try:
                f = float(facts["fmax_mhz"])
                bits.append(f"{f:,.0f} MHz" if f >= 100 else f"{f:,.1f} MHz")
            except ValueError:
                bits.append(f"{facts['fmax_mhz']} MHz")
        if wns and wns not in ("—", ""):
            bits.append(f"WNS {wns} ns" if wns.startswith("-") else f"WNS +{wns} ns")
        if facts.get("area_um2"):
            try:
                bits.append(f"{float(facts['area_um2']):,.0f} µm²")
            except ValueError:
                bits.append(f"{facts['area_um2']} µm²")
        # An fmax the stage itself has declared unreadable does not get to stand
        # in the box as a bare number (TODO #94). `synth` buffers nothing, so a
        # broadcast net's whole cone lands on one hop, and the figure that comes
        # back is then a statement about fanout rather than about logic depth --
        # 250x off what P&R measures for the same netlist. The tag is short
        # because the box is 186 px wide; the `synth` stage detail carries the
        # load count and the hop it is on.
        if facts.get("timing_limited_by") == "fanout":
            bits.append("fanout, not depth")
        if bits:
            out["mapped"] = " · ".join(bits)
        elif facts.get("cells"):
            # Mapped, but nothing measured its speed — say which half is missing
            # rather than falling back to a byte count that answers neither.
            out["mapped"] = f"{facts['cells']} cells · timing not measured"

        # The vendored path's own box. `synth` there is ORFS's slang front-end
        # (`pnr.sh --to synth`), so there is no `area.txt` and no OpenSTA run of
        # this stage's own — what it leaves is yosys's `stat`, and the cell count
        # and chip area on it are the two facts a reader comes to the box for.
        # No fmax, and the box must not imply one: nothing measured this netlist's
        # speed before placement, and `pnr`'s own box is where speed is answered.
        stat = (Path(meta.get("repo", ".")) / meta.get("design_build", "build")
                / "pnr" / "reports" / "asap7" / (meta.get("design_top") or "top")
                / (meta.get("pnr_variant") or "base") / "synth_stat.txt")
        if not out.get("mapped") and stat.is_file():
            text = stat.read_text(errors="replace")
            bits = []
            m = re.search(r"^\s*(\d+)\s+\S+\s+cells\s*$", text, re.M)
            if m:
                bits.append(f"{int(m.group(1)):,} cells".replace(",", " "))
            m = re.search(r"Chip area for module .*?:\s*([0-9.]+)", text)
            if m:
                bits.append(f"{float(m.group(1)):,.0f} µm²".replace(",", " "))
            if bits:
                out["synthv"] = " · ".join(bits)

    if (statuses or {}).get("pnr") in (*STOOD_BEHIND, "PARTIAL"):
        _variant = meta.get("pnr_variant") or "base"
        facts, _, _ = read_area(
            Path(meta.get("repo", ".")) / meta.get("design_build", "build") / "pnr"
            / ("pnr.txt" if _variant == "base" else f"pnr-{_variant}.txt"))
        bits = []
        if facts.get("fmax_mhz"):
            try:
                f = float(facts["fmax_mhz"])
                bits.append(f"{f:,.0f} MHz" if f >= 100 else f"{f:,.1f} MHz")
            except ValueError:
                bits.append(f"{facts['fmax_mhz']} MHz")
        if facts.get("design_area_um2"):
            bits.append(f"{facts['design_area_um2']} µm²")
        # A clean DRC count is worth saying on a GDS the stage closed. On one it
        # did not, the verdict takes that room -- the box is 186 px wide, and
        # "DRC 0" is not the news about a design missing its clock. A DRC count
        # that is NOT zero stays: then it is part of why the stage said PARTIAL.
        drc = facts.get("drc_violations")
        if drc is not None and (drc.strip() != "0"
                                or (statuses or {}).get("pnr") != "PARTIAL"):
            bits.append(f"DRC {drc}")
        if bits:
            # `pnr` records PARTIAL for a design it routed and could not close, and
            # the numbers alone read as a result nobody has to qualify. Lead with the
            # verdict, as the `lint` box does for a failed gate.
            # PARTIAL has two shapes now that --relax-clock exists, and one
            # word for both would be wrong in opposite directions: a relaxed
            # run DID close, and a reader told otherwise goes hunting for
            # violations that are not there.
            lead = ""
            if (statuses or {}).get("pnr") == "PARTIAL":
                _got = meta.get("clock_ns")
                lead = {"relaxed": f"OFF TARGET {_got} ns — ",
                        "none": "NEVER CLOSED — "}.get(
                            meta.get("relax_verdict"), "NOT CLOSED — ")
            out["gds"] = lead + " · ".join(bits)

    # `lecrep`: the verdict, not the size of the table. A reader's question at that
    # box is whether the netlist is proven, and the answer is a conjunction over
    # the module tree that only `lec_transitive` can state.
    if (statuses or {}).get("lec") in (*STOOD_BEHIND, "PARTIAL"):
        top = meta.get("design_top") or "top"
        rows = read_lec(Path(meta.get("repo", ".")) / meta.get("design_build", "build")
                        / "lec" / "lec.tsv")
        if rows:
            tv, tw = lec_transitive(rows, top)
            n_ok = sum(1 for r in rows if r.get("verdict") == "PROVEN")
            out["lecrep"] = (f"{top} ≡ mapped · {len(rows)} modules" if tv == "PROVEN"
                             else f"{n_ok} of {len(rows)} proven · {tw} {tv}")

    # The three conformance legs. Each box's news is the verdict its own run
    # wrote down — how many of the suite passed against THAT artifact — and not
    # how big a pytest log is. conform.sh records it as a row rather than
    # leaving it to be re-grepped here, for the reason `synth` writes area.txt:
    # the stage that made the measurement is the one that gets to state it.
    build = Path(meta.get("repo", ".")) / meta.get("design_build", "build")
    for leg, key in (("rtl", "confrtl"), ("synth", "confsyn"), ("pnr", "confpnr")):
        if (statuses or {}).get(f"conform-{leg}") not in STOOD_BEHIND:
            continue
        row = (build / "conform" / leg / "verdict.tsv")
        if not row.is_file():
            continue
        cols = row.read_text().strip().split("\n")[-1].split("\t")
        if len(cols) < 5:
            continue
        status, headline = cols[1], cols[4]
        # Drop pytest's timing tail: the stage table already carries the seconds,
        # and the box is 186 px wide.
        headline = re.sub(r"\s+in \d.*$", "", headline)
        out[key] = headline if status == "pass" else f"{status.upper()} — {headline}"

    # `signoff`: the three legs' verdict. This is the one box in the figure that
    # answers the question a routed design is actually asked — would this GDS
    # survive a mask shop — and a byte count in its place would be the report
    # declining to answer it at the one place it can. The stage records PARTIAL
    # whenever a leg was not made, so the box leads with that word: two passes
    # and a hole reads as a signoff to anyone skimming.
    if (statuses or {}).get("signoff") in (*STOOD_BEHIND, "PARTIAL"):
        _variant = meta.get("pnr_variant") or "base"
        legs, facts = read_signoff(build / "signoff"
                                   / ("" if _variant == "base" else _variant)
                                   / "signoff.txt")
        if legs:
            if legs.get("glsim", ("", ""))[0] == "disagrees":
                # Not a missing answer — a wrong one. It outranks the other two
                # legs because nothing downstream of it is worth reading.
                out["signoff"] = "DISPROVEN — the routed netlist disagrees"
            elif facts.get("verdict", "").startswith("SIGNED OFF ("):
                # The user's bar (2026-12-14, hdl/README.md), as the gate judged it
                # and wrote it down: the vendored count rides along, because a
                # signoff that hides what it excused is not one.
                lib = facts.get("drc_violations_library", "")
                out["signoff"] = ("SIGNED OFF — own cells, bar 2026-12-14"
                                  + (f"; {lib} DRC in vendored cells" if lib not in ("", "0") else ""))
            elif len(legs) == 3 and all(v == "pass" for v, _ in legs.values()):
                out["signoff"] = "SIGNED OFF — drc, lvs, glsim"
            else:
                bits = []
                for leg in ("drc", "lvs", "glsim"):
                    v = legs.get(leg, ("skipped", ""))[0]
                    short = SIGNOFF_SHORT[leg]
                    if v == "pass":
                        continue
                    if leg == "drc" and v == "violations" and facts.get("drc_violations_total"):
                        # The count is the news, and it is what tells a reader
                        # whether this is a floorplan to fix or a deck to argue
                        # with. Every other leg has no number to give.
                        bits.append(f"{facts['drc_violations_total']} {short}")
                    elif leg == "lvs" and v == "unsupported":
                        # "no LVS" alone reads as an omission. It is a decision
                        # (TODO #75): ASAP7 ships no deck, and this repository
                        # carries the gap rather than writing one. Eleven
                        # characters is what that costs in a 186 px box.
                        bits.append(f"no {short} (accepted)")
                    elif v in SIGNOFF_NOT_MADE:
                        bits.append(f"no {short}")
                    else:
                        bits.append(f"{short} {v}")
                out["signoff"] = "NOT SIGNED OFF — " + ", ".join(bits)

    # `power`: the watts, and the two things that decide what they are worth.
    # A byte count here answers nothing — power.txt is a kilobyte whatever the
    # design draws — and the number a reader comes to this box for is the total.
    # It never travels alone. A figure annotated from a trace and one taken from
    # the tool's DEFAULT toggle rate print in the same units and differ by more
    # than 2x on `fir` (2.42 mW against 5.29 mW), and a trace that seeded 12 %
    # of the pins is part measurement and part OpenSTA's model of the design.
    # So the corner and the coverage ride with the watts or none of them does
    # (TODO #108, D-0011 in the `fir` tree) — which is the same rule the stage
    # block and the area/timing table already follow, stated in 186 px.
    if (statuses or {}).get("power") in STOOD_BEHIND:
        facts, _, _ = read_area(build / "power" / "power.txt")
        if facts.get("total_w"):
            bits = [_watts(facts["total_w"])]
            if facts.get("leakage_w"):
                bits.append(f"{_watts(facts['leakage_w'])} leakage")
            if facts.get("clock_period_ps"):
                bits.append(f"{facts['clock_period_ps']} ps "
                            f"{facts.get('corner', '?')}/{facts.get('vt', '?')}")
            if facts.get("activity") != "simulated":
                # The one lead this box exists to prevent: a default-activity
                # number wearing the same units as a measured one. It takes the
                # room the coverage would have had, because there is no trace to
                # state a coverage of.
                out["power"] = "TOOL DEFAULT ACTIVITY — " + " · ".join(bits)
            else:
                cov = _coverage(facts)
                if cov is None:
                    # A power.txt from before the denominator was recorded: the
                    # annotation count is not a fraction of anything, so it is
                    # said as the count it is rather than dressed as coverage.
                    if facts.get("activity_pins"):
                        bits.append(f"{thin(int(facts['activity_pins']))} pins seeded")
                elif cov[3] is not None and cov[0] < cov[3]:
                    # Below the floor the stage itself set. "12 %" alone reads as
                    # a statistic; what a reader has to take away is that most of
                    # the figure above it came from the tool and not the trace.
                    bits.append(f"only {cov[0]:.0f} % of pins seeded — part model")
                else:
                    bits.append(f"{cov[0]:.0f} % of pins seeded")
                out["power"] = " · ".join(bits)

    # Three counts, and the box says all three: `owed` is the one a reader most
    # needs off this box, because it is the only number here that is not a
    # defect. `(?:, (\d+) owed)?` keeps the older two-part summary readable, so a
    # re-render of a run recorded before the severity split still gets a note.
    for line in stage_log(run_dir, "spec"):
        m = re.match(r"^(\d+) error\(s\)(?:, (\d+) owed)?, (\d+) warning\(s\)",
                     line.strip())
        if m:
            bits = [f"{m.group(1)} errors"]
            if m.group(2) is not None:
                bits.append(f"{m.group(2)} owed")
            bits.append(f"{m.group(3)} warnings")
            out["lint"] = " · ".join(bits)
            break
    status = (statuses or {}).get("spec")
    if status == "FAIL":
        out["lint"] = "FAILED — " + out.get("lint", "lint gate refused this tree")
    elif status == "PARTIAL":
        # Amber, not red, and the note has to say why or the colour is a riddle:
        # nothing in this tree is wrong, and some of it is not written yet.
        out["lint"] = ("OWED — " + out.get("lint", "clauses the tree does not have yet")
                       + "; no errors, so the gate did not refuse this tree")
    return out


def read_area(path: Path) -> tuple[dict[str, str], list[tuple[str, str]], list[str]]:
    """`synth/area.txt` as (facts, per-module rows, header comments).

    Parsed rather than grepped out of the stage log, for the reason the file
    exists: `synth.sh` already decided what the numbers ARE and wrote them down
    with their caveats attached. Re-deriving them from console output would give
    the report a second, quieter opinion about the same run.
    """
    facts: dict[str, str] = {}
    rows: list[tuple[str, str]] = []
    notes: list[str] = []
    if not path.is_file():
        return facts, rows, notes
    in_modules = False
    for line in path.read_text(errors="replace").splitlines():
        if line.startswith("#"):
            # A `#` line starts a section. Only the per-module one is a table;
            # anything else ends it, so a section written after the modules is
            # read as facts and not as six more modules with odd names.
            in_modules = "per-module area" in line
            if not in_modules and line.strip() != "#":
                notes.append(line.lstrip("# ").rstrip())
            continue
        if "\t" not in line:
            continue
        key, _, rest = line.partition("\t")
        if in_modules:
            rows.append((key, rest.split("\t")[0]))
        else:
            facts[key] = rest.split("\t")[0]
    return facts, rows, notes


def synth_block(area: Path, noise: str = "") -> tuple[str, list[str]]:
    """(headline, markdown lines) for the `synth` stage, from area.txt.

    Two questions, answered in one table: how big is it, and how fast does it
    go. Before this the report said "ok" and quoted whichever console lines a
    generic evidence regex happened to match — which for `fir` was a warning
    about a missing SDC and a line saying the CHECK pass was clean. The size was
    in the summary row and the speed was nowhere, because nothing measured it.
    """
    facts, modules, notes = read_area(area)
    if not facts:
        return "", []

    def num(key, unit="", fmt=None):
        v = facts.get(key)
        if v in (None, "", "—"):
            return "—"
        try:
            return f"{float(v):{fmt}}{unit}" if fmt else f"{v}{unit}"
        except ValueError:
            return f"{v}{unit}"

    L = ["| | |", "| --- | --- |",
         f"| **Cells** | {num('cells')} "
         f"({num('sequential_cells')} sequential, {facts.get('sequential_share', '—')}) |",
         f"| **Area** | {num('area_um2', ' µm²', ',.2f')} "
         f"— {num('sequential_area_um2', ' µm²', ',.2f')} of it sequential |"]
    # P-0017: the same RTL mapped flattened first, the figure front ends are
    # compared on (a hierarchical pyCircuit netlist keeps constant flops).
    if facts.get("flat_area_um2"):
        L.append(f"| **Area, flat-mapped** | {num('flat_area_um2', ' µm²', ',.2f')} — "
                 f"{num('flat_cells')} cells, {num('flat_sequential_cells')} sequential; "
                 f"the RTL flattened before mapping, for comparing front ends |")
    if library_row(tech_of(facts, notes)):
        L.append(library_row(tech_of(facts, notes)))

    period = facts.get("clock_period_ps")
    if period:
        try:
            ns = f"{float(period) / 1000:.2f} ns"
        except ValueError:
            ns = f"{period} ps"
        L.append(f"| **Clock target** | {ns} — from `{facts.get('clock_period_from', '?')}`; "
                 f"`abc -D {facts.get('abc_target_ps', '?')}` ps, honoured: "
                 f"{facts.get('abc_target_honoured', '?')} |")
    wns = facts.get("wns_ns")
    limited_by = facts.get("timing_limited_by", "")
    if wns and wns != "—":
        met = "MET" if not wns.startswith("-") else "**VIOLATED**"
        L.append(f"| **Worst slack** | {wns} ns ({met}), TNS {facts.get('tns_ns', '—')} ns |")
        L.append(f"| **fmax** | {facts.get('fmax_mhz', '—')} MHz — {fmax_said(facts, 'synth')} |")
        L.append(f"| **Critical path** | `{facts.get('critical_path', '—')}` |")
        # What the slack is made of, not just what it is (TODO #94). Nothing in
        # this stage buffers, so a single hop can carry almost the whole path and
        # the WNS then says more about one net's load count than about the logic.
        # The two rows below are how a reader tells those apart without opening
        # sta.log; they are measured in the same OpenSTA run as the slack itself.
        if facts.get("critical_hop"):
            L.append(f"| **Dominant hop** | `{facts['critical_hop']}` — "
                     f"{facts.get('critical_hop_ns', '?')} ns, "
                     f"{facts.get('critical_hop_share', '?')} of the "
                     f"{facts.get('arrival_ns', '?')} ns arrival, driving "
                     f"{facts.get('critical_hop_fanout', '?')} loads |")
        if facts.get("worst_fanout_pin"):
            cap = ""
            if facts.get("worst_cap_pin"):
                cap = (f"; worst drive overload `{facts['worst_cap_pin']}` at "
                       f"{facts.get('worst_cap_pf', '?')} pF against a "
                       f"{facts.get('worst_cap_limit_pf', '?')} pF library limit")
            L.append(f"| **Worst fanout** | {facts.get('worst_fanout_loads', '?')} loads on "
                     f"`{facts['worst_fanout_pin']}` — nothing in this stage buffers{cap} |")
        headline = (f"{facts.get('cells', '?')} cells, "
                    f"{num('area_um2', ' µm²', ',.0f')}, "
                    f"WNS {wns} ns, fmax {facts.get('fmax_mhz', '?')} MHz "
                    f"({facts.get('fmax_clock') or 'clk'}, target − slack)")
        if limited_by == "fanout":
            headline += (f" — fanout, not depth: {facts.get('critical_hop_share', '?')} of the "
                         f"path is one hop driving {facts.get('critical_hop_fanout', '?')} loads")
    else:
        L.append("| **Timing** | not measured |")
        headline = f"{facts.get('cells', '?')} cells, {num('area_um2', ' µm²', ',.0f')}, timing not measured"
    if noise:
        L.append(noise)

    L.append("")
    if limited_by == "fanout":
        L.append(f"**This WNS is a fanout number, not a logic one.** "
                 f"{facts.get('critical_hop_share', '?')} of the critical path is one hop, "
                 f"`{facts.get('critical_hop', '?')}`, driving "
                 f"{facts.get('critical_hop_fanout', '?')} loads. This stage sets no "
                 f"`max_fanout` and inserts no buffers; P&R does both, so the two fmax "
                 f"figures are not comparable and this one is not a bound on that one.")
        L.append("")
    for n in notes:
        if n.lower().startswith(("timing", "yosys:", "fir6")) or "mapped to" in n:
            continue
        # The `>>>` block is area.txt's own loud version of the callout above,
        # already rendered — echoing it as blockquote prose would say it twice.
        if n.startswith(">>>"):
            continue
        L.append(f"> {n}")
    if notes:
        L.append("")
    if modules:
        L.append("Per-module area before the flatten, largest first:")
        L.append("")
        L.append("| Module | µm² |")
        L.append("| --- | --: |")
        for name, val in modules[:8]:
            try:
                val = f"{float(val):,.2f}"
            except ValueError:
                pass
            L.append(f"| `{name.lstrip(chr(92))}` | {val} |")
        L.append("")
    return headline, L


def _period_ns(period_ps: str | None) -> str:
    """A clock period as the reader thinks of it, from the picoseconds pnr.txt keeps."""
    try:
        return f"{float(period_ps) / 1000:.2f} ns"
    except (TypeError, ValueError):
        return "its target"


def _late_factor(wns_ns: str, period_ps: str | None) -> str:
    """"7.75x the clock" -- how late the worst path arrives, as a multiple of the period.

    A slack of -6.755 ns means nothing on its own; against a 1 ns clock it means the
    design is nowhere near, and against a 100 ns clock it would mean it is close. The
    multiple is the number that makes the slack legible, and it is what TODO #71's own
    title quotes.
    """
    try:
        period_ns = float(period_ps) / 1000.0
        arrival = period_ns - float(wns_ns)          # wns is negative when violated
        if period_ns <= 0:
            return "unmeasurable — the period is zero"
        return f"{arrival / period_ns:.2f}x the clock"
    except (TypeError, ValueError, ZeroDivisionError):
        return "a multiple of the clock this file cannot compute"


# The verdicts signoff.sh can record for a leg, split by what they mean. A leg
# that was NOT MADE and a leg that ran and failed are different news, and the
# figure's box has room for one word about each — so the split lives here rather
# than being re-spelled at every reader.
SIGNOFF_NOT_MADE = ("skipped", "unsupported", "n/a", "dry", "blocked")
SIGNOFF_FAILED = ("violations", "stale", "error", "disagrees")
SIGNOFF_SHORT = {"drc": "DRC", "lvs": "LVS", "glsim": "sim"}


def read_signoff(path: Path) -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    """`signoff/signoff.txt` as (legs, facts).

    Parsed rather than grepped out of the stage log, for the reason `read_area`
    gives: `signoff.sh` already decided what each leg found and wrote it down.
    Both the stage-detail table and the figure's box read this, so there is one
    opinion about the three verdicts and not two that can drift apart.
    """
    legs: dict[str, tuple[str, str]] = {}
    facts: dict[str, str] = {}
    if not path.is_file():
        return legs, facts
    for line in path.read_text(errors="replace").splitlines():
        if line.startswith("#") or "\t" not in line:
            continue
        cols = line.split("\t")
        if cols[0] in ("drc", "lvs", "glsim") and len(cols) >= 4:
            legs[cols[0]] = (cols[1], cols[3])
        else:
            facts[cols[0]] = cols[1]
    return legs, facts


def read_gates(path: Path) -> str:
    """`ndf2rtl/gates.tsv` as the one line the `impl-gate` row needs.

    From the file the stage wrote, for the reason `read_signoff` gives: the
    script already decided each gate's verdict, and the console table it prints
    is that decision formatted. The gates are ordered and each is blocked by the
    one before, so the useful thing when they do not all pass is WHICH one
    stopped -- a count alone would read as five independent checks.
    """
    if not path.is_file():
        return ""
    rows = [line.split("\t") for line in path.read_text().splitlines()
            if line and not line.startswith("#")]
    gates = [(cols[0], cols[1]) for cols in rows if len(cols) >= 2]
    if not gates:
        return ""
    tally: dict[str, int] = {}
    for _, verdict in gates:
        tally[verdict] = tally.get(verdict, 0) + 1
    if tally.get("ok") == len(gates):
        return (f"{len(gates)} of {len(gates)} gates ok — "
                + " → ".join(name for name, _ in gates))
    stopped = next((name for name, verdict in gates if verdict == "fail"), "")
    bits = [f"{n} {verdict}" for verdict, n in sorted(tally.items()) if verdict != "ok"]
    lead = f"FAILED at {stopped}" if stopped else "did not pass"
    return f"{lead} — {tally.get('ok', 0)} ok, " + ", ".join(bits)


def signoff_block(path: Path) -> tuple[str, list[str]]:
    """(headline, markdown lines) for the `signoff` stage, from signoff.txt.

    Three legs and three verdicts, rendered from the file `signoff.sh` wrote
    rather than from its console, for the reason `pnr_block` gives. The one thing
    this adds on top of the file: it says out loud which of the three checks was
    NOT made, because a signoff report that lists two passes reads as a signoff.
    """
    legs, facts = read_signoff(path)
    if not legs:
        return "", []

    WHAT = {
        "drc": "**DRC** — KLayout, ASAP7's own deck, over the drawn shapes",
        "lvs": "**LVS** — layout vs schematic",
        "glsim": "**Gate-level sim** — the routed netlist against this design's oracle",
    }
    MARK = {"pass": "✅ pass", "violations": "❌ violations", "unsupported": "⚠️ unsupported",
            "stale": "❌ stale", "skipped": "— not run", "disagrees": "❌ DISAGREES",
            "blocked": "⚠️ blocked", "error": "❌ error", "n/a": "— n/a", "dry": "— dry run"}
    L = ["| check | | what it found |", "| --- | :-: | --- |"]
    for leg in ("drc", "lvs", "glsim"):
        if leg not in legs:
            continue
        verdict, note = legs[leg]
        L.append(f"| {WHAT[leg]} | {MARK.get(verdict, verdict)} | {note.replace('|', chr(92) + '|')} |")
    L.append("")

    passed = [k for k, (v, _) in legs.items() if v == "pass"]
    # The gate's own verdict row, where the record has one (signoff.sh writes it
    # since the user's bar, 2026-12-14): this block renders it, never re-judges it.
    bar_met = facts.get("verdict", "").startswith("SIGNED OFF (")
    if legs.get("glsim", ("", ""))[0] == "disagrees":
        L.append("**The routed netlist does not compute what the model says.** Nothing "
                 "downstream of this is worth reading; every other number on this page "
                 "describes a design that has been disproven.")
    elif len(passed) == 3:
        L.append("**Signed off.** All three checks were made and all three passed.")
    elif bar_met:
        lvs_note = legs.get("lvs", ("", ""))[1]
        L.append("**Signed off by the user's bar of 2026-12-14** (`hdl/README.md`): zero KLayout "
                 "DRC violations in this design's own cells, the ones inside vendored ASAP7 "
                 "cells listed below; LVS stated n/a — " + lvs_note.replace("|", "\\|")
                 + "; the routed netlist passes gate-level simulation; and `pnr` closes outside "
                 "its noise floor (" + facts.get("pnr_closure_said", "closes") + "). It is not "
                 "the three-leg signoff: with no LVS deck, **the connectivity in this GDS is "
                 "taken on trust from the tool that wrote it** (`hdl/README.md`).")
    else:
        # The LVS leg is pulled out of `notmade` because it is not the same
        # kind of fact. The other two are "this run did not answer it"; this one
        # is "nothing on this platform can, and we decided to live with that"
        # (TODO #75). Listing them together would make a standing decision look
        # like a run that came up short.
        lvs_gap = legs.get("lvs", ("", ""))[0] == "unsupported"
        notmade = [k for k, (v, _) in legs.items()
                   if v in SIGNOFF_NOT_MADE and not (k == "lvs" and lvs_gap)]
        failed = [k for k, (v, _) in legs.items() if v in SIGNOFF_FAILED and v != "disagrees"]
        say = "**Not signed off.** "
        if failed:
            say += ("`" + "`, `".join(failed) + "` ran and did not pass. ")
        if notmade:
            say += ("`" + "`, `".join(notmade) + "` "
                    + ("was" if len(notmade) == 1 else "were") + " not made at all. ")
        if lvs_gap:
            say += ("`lvs` could not be made by anything: ASAP7 as vendored in ORFS ships "
                    "no LVS deck and no cell CDL, so **the connectivity in this GDS is "
                    "taken on trust from the tool that wrote it**. That gap is accepted "
                    "rather than open — `hdl/README.md` says what it costs and what would "
                    "close it — so the three legs never all pass on this platform, and "
                    "the user's bar of 2026-12-14 (`hdl/README.md`) is what signs a design off "
                    "here. ")
        if facts.get("verdict") == "NOT SIGNED OFF" and facts.get("verdict_said"):
            say += ("It is not signed off " + facts["verdict_said"].rstrip(".")
                    + ", so this stage records **PARTIAL**.")
        else:
            say += ("A GDS with two of three answers is not a signed-off GDS, which is why "
                    "this stage records **PARTIAL** however clean the answers it did get.")
        L.append(say)
    L.append("")
    if facts.get("drc_violations_total"):
        L.append(f"DRC: **{facts['drc_violations_total']}** violations in total — "
                 f"**{facts.get('drc_violations_design', '?')}** in this design's own routing and "
                 f"{facts.get('drc_violations_library', '?')} inside vendored ASAP7 geometry. "
                 "This is a different question from `pnr`'s `drc_violations`, which is "
                 "TritonRoute grading its own routing against the abstract LEF; these are the "
                 "shapes that would go to a mask. Per-rule breakdown in `signoff/drc.tsv`.")
        L.append("")
        # Whose they are. Without this the count reads as a floorplan defect, and
        # for every family ORFS's own reference design also violates it is not
        # one -- the deck asks for more than the LEF the router routes against
        # (TODO #76). Rendered only when the control has actually been run.
        ref = facts.get("drc_control_reference")
        if ref:
            plat = facts.get("drc_families_platform", "-")
            unm = facts.get("drc_families_unmatched", "-")
            say = (f"Attributed against `{ref}`, the platform's own reference design, under "
                   f"this same deck (`hdl/scripts/drc-control.sh`). ")
            if plat not in ("", "-"):
                say += (f"**Platform**, i.e. `{ref}` violates them too and no `config.mk` here "
                        f"can close the gap: `{plat}`. ")
            if unm in ("", "-"):
                say += ("Nothing is left over: every family in this design's routing is one the "
                        "reference shows as well.")
            else:
                say += (f"**Unmatched**: `{unm}` — the reference does not show these, which is "
                        "not the same as their being this floorplan's, since it is far smaller. "
                        "`hdl/scripts/drc-bracket.drc` brackets each family between the LEF "
                        "number the router was given and the number the deck asks for.")
            L.append(say)
            L.append("")

    made = ", ".join(f"{k} {v}" for k, (v, _) in legs.items())
    head = ("SIGNED OFF — all three checks made and passed" if len(passed) == 3
            else f"{facts['verdict']} — {facts.get('verdict_said', made)}" if bar_met
            else f"NOT SIGNED OFF — {made}")
    return head, L


CORNER_ORDER = ("ss", "tt", "ff")


def _deciding(facts: dict) -> str:
    """The corner setup was decided at: `deciding_corner`, else the record's `corner`."""
    return facts.get("deciding_corner") or facts.get("corner", "")


def corner_row(facts: dict) -> str:
    """The `Per corner` row: each corner's setup slack and TNS, and hold, as pnr.sh
    measured them on the finished layout (hdl/scripts/corner-sta.tcl), with the
    deciding corner marked and a corner only reported beside it (SS) said to be
    so, with its slack floor where one is measured. A record without them says
    what it has instead."""
    reported = set(facts.get("reported_corners", "").split())
    cells = []
    for c in CORNER_ORDER:
        s = facts.get(f"setup_slack_ns_{c}")
        h = facts.get(f"hold_slack_ns_{c}")
        if s is None and h is None:
            continue
        bits = []
        if s is not None:
            fl = facts.get(f"slack_floor_ns_{c}")
            bits.append(f"setup {s} ns" + (f" (±{fl} ns floor)" if fl else "")
                        + f" (TNS {facts.get(f'tns_ns_{c}', '—')})")
        if h is not None:
            bits.append(f"hold {h} ns")
        mark = (" **deciding**" if c.upper() == facts.get("deciding_corner")
                else " (reported, decides nothing)" if c.upper() in reported else "")
        cells.append(f"{c.upper()}{mark}: {', '.join(bits)}")
    if cells:
        return "| **Per corner** | " + " · ".join(cells) + " |"
    corners = facts.get("orfs_corners", "")
    return ("| **Per corner** | not measured — the figures above are the worst over "
            f"`{corners or facts.get('corner', '?')}`; no slow-corner slack is reported "
            "beside them |")


def pnr_block(pnr: Path, noise: str = "") -> tuple[str, list[str]]:
    """(headline, markdown lines) for the `pnr` stage, from pnr.txt.

    Same shape as `synth_block` and for the same reason: `pnr.sh` already read
    ORFS's reports and wrote the numbers down with the caveats attached, so this
    renders that file rather than forming a second opinion from the console.

    The numbers here supersede synthesis's, and the table says so: these are
    post-route, with a real clock tree and real wires, where `synth`'s were a
    pre-layout bound.
    """
    facts, _, notes = read_area(pnr)
    if not facts:
        return "", []

    L = ["| | |", "| --- | --- |"]
    if facts.get("design_area_um2"):
        L.append(f"| **Area** | {facts['design_area_um2']} µm²"
                 f"{' at ' + facts['utilization_pct'] + '% utilisation' if facts.get('utilization_pct') else ''} |")
    if library_row(tech_of(facts, notes)):
        L.append(library_row(tech_of(facts, notes)))
    period = facts.get("clock_period_ps")
    if period:
        try:
            L.append(f"| **Clock** | {float(period) / 1000:.2f} ns |")
        except ValueError:
            L.append(f"| **Clock** | {period} ps |")
    if facts.get("setup_slack_ns"):
        wns = facts["setup_slack_ns"]
        met = "MET" if not wns.startswith("-") else "**VIOLATED**"
        L.append(f"| **Setup slack** | {wns} ns ({met}), TNS {facts.get('tns_ns', '—')} ns"
                 f"{' at ' + _deciding(facts) if _deciding(facts) else ''} |")
        L.append(corner_row(facts))
    if facts.get("hold_slack_ns"):
        L.append(f"| **Hold slack** | {facts['hold_slack_ns']} ns |")
    if facts.get("fmax_mhz"):
        L.append(f"| **fmax** | {facts['fmax_mhz']} MHz — {fmax_said(facts, 'pnr')} |")
        if facts.get("fmax_clocks"):
            L.append(f"| **fmax per clock** | {facts['fmax_clocks'].replace(' ', ', ')} (MHz) |")
    checks = [(k[:-len("_violations")].replace("_", " "), v)
              for k, v in facts.items() if k.endswith("_violations")]
    if checks:
        bad = [f"**{n} {v}**" for n, v in checks if v not in ("0", "")]
        L.append("| **Violations** | "
                 + (", ".join(bad) if bad
                    else f"none — {', '.join(n for n, _ in checks)} all zero") + " |")
    if facts.get("gds"):
        size = ""
        if facts.get("gds_bytes"):
            try:
                size = f" ({_human(int(facts['gds_bytes']))})"
            except ValueError:
                pass
        L.append(f"| **GDS** | `{facts['gds']}`{size} |")
    if facts.get("seconds"):
        L.append(f"| **Wall clock** | {facts['seconds']} s to `{facts.get('orfs_target', '?')}` |")
    if noise:
        L.append(noise)

    L.append("")

    # The verdict in a sentence, under the numbers it rests on. `pnr.sh` gates its
    # exit code on exactly these keys (TODO #71), so this paragraph and the stage's
    # status column are two renderings of one fact, not two opinions about it.
    _unmet = [(n, v) for n, v in checks if v not in ("0", "")]
    _wns = facts.get("setup_slack_ns", "")
    # Inside the noise floor is not closed (pnr.sh's gate, scripts/noise.py closure):
    # the record carries the verdict, and this renders it rather than re-judging.
    _inside = facts.get("closure") == "inside-noise"
    _closed = not _unmet and not _wns.startswith("-") and not _inside
    # An exploration says so in its own header, so this is read out of the file
    # rather than passed in: the paragraph and the caveat then rest on the same
    # bytes, and a pnr-<variant>.txt cannot be rendered as if it were the target.
    # "its target clock" is FALSE on a --clock-ns run and false in the direction
    # that matters -- it would report a 10 ns route as the design meeting 1 ns.
    _explore = any("EXPLORATORY CLOCK" in n for n in notes)
    _this_clock = ("this exploratory clock" if _explore else "its target clock")
    if facts.get("gds"):
        if _closed:
            L.append(f"**Routed and closed** at {_period_ns(period)}: every constraint ORFS "
                     f"measured — {', '.join(n for n, _ in checks)} — is met"
                     + (f", setup at {_deciding(facts)}" if _deciding(facts) else "") + ". "
                     + (f"{facts['closure_said'][0].upper()}{facts['closure_said'][1:]}."
                        if facts.get("closure_said") else
                        "Whether the setup margin is outside the noise floor was not judged "
                        "(a record from before that check).")
                     + (" That is a clock this run CHOSE, not the one the design is for — "
                        "closing at it says where the design stands, not that it meets its "
                        "target. " if _explore else " ")
                     + "Closed is still "
                     "not **signed off**, and this stage cannot say which: an independent DRC, "
                     "LVS and a gate-level simulation of the routed netlist are the `signoff` "
                     "stage's three checks (TODO #28), and its row below is where they land.")
        else:
            L.append(f"**Routed, not closed.** The GDS is real; the design does not meet "
                     f"{_period_ns(period)}. "
                     + (", ".join(f"{v} {n} violation(s)" for n, v in _unmet) + ". "
                        if _unmet else "")
                     + (f"Worst setup slack {_wns} ns against a "
                        f"{_period_ns(period)} target — arrival is "
                        f"{_late_factor(_wns, period)}. " if _wns.startswith("-") else "")
                     + (f"It meets the clock only inside noise: {facts.get('closure_said', '')}. "
                        if _inside else "")
                     + "`pnr` therefore records **PARTIAL**, not `ok`: the stage delivered "
                       "a GDS and a measurement, and cannot say this is the design at "
                     + _this_clock + ".")
        L.append("")
    for n in notes:
        if "placed and routed on" in n:
            continue
        L.append(f"> {n}")
    L.append("")

    # The one line a reader skims, and the whole of TODO #71: the stage row used to
    # open with the area of a design that misses its clock by 7.75x. The verdict now
    # comes FIRST and the measurements after it, computed from the same `*_violations`
    # keys pnr.sh gates on — so the row, the exit code and the table cannot disagree.
    unmet = [n for n, v in checks if v not in ("0", "")]
    wns = facts.get("setup_slack_ns", "")
    if wns.startswith("-") and "setup" not in unmet:
        unmet.append("setup")
    head = []
    if facts.get("gds"):
        if unmet:
            head.append("ROUTED, NOT CLOSED — " + ", ".join(unmet) + " unmet")
        elif _inside:
            head.append(f"ROUTED, INSIDE NOISE — setup within the ±{facts.get('slack_floor_ns', '?')} ns "
                        "floor, not a closure")
        elif facts.get("closure") == "floor-unmeasured":
            head.append("closed on every axis ORFS measured, noise floor unmeasured")
        else:
            head.append("closed on every axis ORFS measured")
    if wns:
        head.append(f"setup {wns} ns" + (f" at {_deciding(facts)}" if _deciding(facts) else ""))
    if facts.get("fmax_mhz"):
        head.append(f"fmax {facts['fmax_mhz']} MHz ({facts.get('fmax_clock') or 'clock not recorded'}, "
                    "target − slack)")
    if facts.get("design_area_um2"):
        head.append(f"{facts['design_area_um2']} µm²")
    return " · ".join(head), L


def _watts(v: str) -> str:
    """`2.48e-03` as `2.48 mW`. Engineering units, because a column of
    exponents is a column nobody compares at a glance — and power spans six
    decades across the groups of one small design."""
    try:
        w = float(v)
    except (TypeError, ValueError):
        return v or "—"
    for scale, unit in ((1.0, "W"), (1e-3, "mW"), (1e-6, "µW"), (1e-9, "nW")):
        if abs(w) >= scale:
            return f"{w / scale:.3g} {unit}"
    return f"{w:.3g} W"


def read_power_groups(path: Path) -> list[tuple[str, str, str, str, str]]:
    """The `group_*` rows of power.txt, which `read_area` flattens to one field."""
    out = []
    if not path.is_file():
        return out
    for line in path.read_text(errors="replace").splitlines():
        if not line.startswith("group_"):
            continue
        key, _, rest = line.partition("\t")
        cols = rest.split("\t")
        if len(cols) == 4:
            out.append((key[len("group_"):], *cols))
    return out


def _coverage(facts: dict[str, str]) -> tuple[float, int, int, float | None] | None:
    """(percent, seeded pins, total pins, floor) from a power.txt, or None.

    `power.sh` writes the percent as well as the two counts, and this recomputes
    it from the counts rather than trusting the string, for the same reason the
    stage reads the denominator out of `report_activity_annotation` instead of
    grepping wires: the two disagreed by 2.7x the last time anyone assumed.
    """
    try:
        pins = int(facts["activity_pins_total"])
        seeded = int(facts["activity_pins"])
    except (KeyError, TypeError, ValueError):
        return None
    if pins <= 0:
        return None
    try:
        floor: float | None = float(facts["activity_coverage_floor_pct"])
    except (KeyError, TypeError, ValueError):
        floor = None
    return 100.0 * seeded / pins, seeded, pins, floor


def power_block(power: Path) -> tuple[str, list[str]]:
    """(headline, markdown lines) for the `power` stage, from power.txt.

    Same shape and same reason as `synth_block` and `pnr_block`: `power.sh`
    already decided what the numbers are and wrote down what they rest on, so
    this renders that file rather than forming a second opinion.

    The one thing this block insists on saying is where the ACTIVITY came from.
    A power figure annotated from a simulated trace and one taken from the
    tool's default toggle rate are different numbers of the same name — on
    `fir`, 2.42 mW against 5.29 mW — and a table that prints either without
    saying which is inviting the reader to compare two designs' guesses.

    "Simulated" is not one answer but a range, so the block prints the COVERAGE
    beside it: the fraction of the netlist's pins the trace seeded, which is
    what `power.sh` reads out of `report_activity_annotation`. OpenSTA
    propagates activity to the pins the trace did not reach, so a partly seeded
    figure is part measurement and part the tool's model of the design, in a
    ratio nothing but this number states (TODO #108, where the ratio was 12 %
    and moved with the layout).
    """
    facts, _, notes = read_area(power)
    if not facts:
        return "", []

    total = facts.get("total_w", "")
    measured = facts.get("activity") == "simulated"
    L = ["| | |", "| --- | --- |"]
    L.append(f"| **Total** | {_watts(total)} |")
    for key, label in (("internal_w", "Internal"), ("switching_w", "Switching"),
                       ("leakage_w", "Leakage")):
        if facts.get(key):
            share = ""
            try:
                share = f" ({float(facts[key]) / float(total) * 100:.1f} %)"
            except (TypeError, ValueError, ZeroDivisionError):
                pass
            L.append(f"| **{label}** | {_watts(facts[key])}{share} |")
    if facts.get("clock_period_ps"):
        _t = tech_of(facts, notes)
        L.append(f"| **At** | {facts['clock_period_ps']} ps, "
                 + (", ".join(x for x in (_t.get("vt", "?"), corner_said(
                     _t.get("corner", "?"), _t.get("voltage_v", ""), _t.get("temperature_c", "")))
                     if x)) + " |")
    if measured:
        drove = []
        for key, unit in (("activity_streams", "streams"), ("activity_cycles", "cycles"),
                          ("activity_samples", "samples")):
            if facts.get(key):
                drove.append(f"{thin(int(facts[key]))} {unit}")
        cov = _coverage(facts)
        drove_said = ", ".join(drove) if drove else "a recorded trace"
        if cov is None:
            # A power.txt from before the coverage was recorded: the annotation
            # count is all it has, and it is not a fraction of anything.
            drove_said += (f", {thin(int(facts.get('activity_pins', 0) or 0))} "
                           "pin activities annotated")
        L.append(f"| **Activity** | simulated — {drove_said} |")
        if cov is not None:
            pct, seeded, pins, floor = cov
            short = floor is not None and pct < floor
            said = (f"{pct:.1f} % of the netlist — {thin(seeded)} of {thin(pins)} "
                    f"pins seeded from the trace")
            if short:
                said = (f"**{said}**; OpenSTA propagated the rest, so the figure "
                        f"above is part measurement and part model")
            L.append(f"| **Coverage** | {said} |")
    else:
        L.append("| **Activity** | **the tool's default toggle rate — not a measurement "
                 "of this design** |")

    groups = read_power_groups(power)
    if groups:
        L.append("")
        L.append("| Group | Internal | Switching | Leakage | Total |")
        L.append("| --- | --: | --: | --: | --: |")
        for name, i, s, lk, tot in groups:
            if tot in ("0.00e+00", "0", ""):
                continue
            L.append(f"| {name} | {_watts(i)} | {_watts(s)} | {_watts(lk)} | {_watts(tot)} |")
    if notes:
        L.append("")
        L += [f"> {n}" for n in notes if n]

    head = f"{_watts(total)} total"
    if measured:
        head += f" — {_watts(facts.get('leakage_w', ''))} leakage, from a simulated trace"
        cov = _coverage(facts)
        if cov is not None:
            head += f" seeding {cov[0]:.0f} % of the pins"
    else:
        head += " — from the tool's DEFAULT activity, not a measurement"
    return head, L


# ------------------------------------------------------------------ technology
# What a stage mapped, timed or powered against. synth.sh, pnr.sh and power.sh
# write the same rows (hdl/scripts/tech-keys.sh): platform, cell_library,
# cell_tracks, vt, corner (the liberty's TT/FF/SS), orfs_corner (TC/BC/WC),
# voltage_v and temperature_c as the liberty states them. One reader for all
# three, so the report's corner names are one scheme: "TT (ORFS TC) 0.70 V 25 °C".
ORFS_CORNER = {"TT": "TC", "FF": "BC", "SS": "WC"}
LIB_CORNER = {v: k for k, v in ORFS_CORNER.items()}
# synth/area.txt's first line, which said the corner and Vt before the rows did.
_MAPPED_TO = re.compile(r"mapped to ASAP7 (?P<corner>[A-Za-z]{2})/(?P<vt>[A-Z]+VT)\b")


def tech_of(facts: dict, notes: list[str] | None = None) -> dict:
    """The technology a stage record states, normalised; nothing it does not state.

    A record from before the rows existed still says something: synth's header
    line names corner and Vt, pnr.txt has had `corner` and `hold_corner`, and
    power.txt `corner` and `vt`. What it does not say stays empty -- a Vt the
    reader has to be told was not recorded, rather than one guessed from today's
    config.mk.
    """
    t = {k: (facts.get(k) or "").strip() for k in (
        "platform", "cell_library", "cell_tracks", "vt", "vt_from", "voltage_v",
        "temperature_c", "hold_voltage_v", "hold_temperature_c", "orfs_corners",
        "orfs_temperature", "operating_conditions")}
    for k in ("voltage_v", "temperature_c", "hold_voltage_v", "hold_temperature_c"):
        if t[k] == "?":
            t[k] = ""
    corner = (facts.get("corner") or "").strip().upper()
    if not t["vt"] or not corner:
        for n in notes or []:
            m = _MAPPED_TO.search(n)
            if m:
                corner = corner or m["corner"].upper()
                t["vt"] = t["vt"] or m["vt"]
                t["platform"] = t["platform"] or "asap7"
                break
    t["corner"] = LIB_CORNER.get(corner, corner)
    t["orfs_corner"] = (facts.get("orfs_corner") or ORFS_CORNER.get(t["corner"], "")).strip()
    hold = (facts.get("hold_corner") or "").strip().upper()
    t["hold_corner"] = LIB_CORNER.get(hold, hold)
    # Every record any of the three scripts ever wrote was ASAP7 -- pnr.txt's
    # header says so -- and ASAP7 as ORFS vendors it has one library.
    if not t["platform"] and t["corner"]:
        t["platform"] = "asap7"
    if t["platform"] == "asap7":
        t["cell_library"] = t["cell_library"] or "asap7sc7p5t"
        t["cell_tracks"] = t["cell_tracks"] or "7.5"
    return {k: v for k, v in t.items() if v}


def _volts(v: str) -> str:
    try:
        return f"{float(v):.2f} V"
    except (TypeError, ValueError):
        return ""


def _celsius(t: str) -> str:
    try:
        return f"{float(t):g} °C"
    except (TypeError, ValueError):
        return ""


def corner_said(corner: str, voltage: str = "", temperature: str = "",
                orfs: bool = True) -> str:
    """"TT (ORFS TC) 0.70 V 25 °C" -- the liberty's name, ORFS's, and the conditions."""
    if not corner:
        return ""
    said = corner
    if orfs and ORFS_CORNER.get(corner):
        said += f" (ORFS {ORFS_CORNER[corner]})"
    return " ".join(x for x in (said, _volts(voltage), _celsius(temperature)) if x)


def tech_short(t: dict) -> str:
    """"ASAP7 · asap7sc7p5t 7.5T · SLVT · TT 0.70 V 25 °C", or "" with nothing known."""
    if not t:
        return ""
    lib = t.get("cell_library", "")
    if lib and t.get("cell_tracks"):
        lib += f" {t['cell_tracks']}T"
    parts = [t.get("platform", "").upper(), lib, t.get("vt", ""),
             corner_said(t.get("corner", ""), t.get("voltage_v", ""),
                         t.get("temperature_c", ""), orfs=False)]
    return " · ".join(p_ for p_ in parts if p_)


def tech_tag(t: dict) -> str:
    """"TT/SLVT" -- the short form a row of numbers carries; "?" for what is unrecorded."""
    if not t:
        return ""
    return f"{t.get('corner') or '?'}/{t.get('vt') or 'Vt not recorded'}"


def library_row(t: dict) -> str:
    """A stage table's **Library** cell: cells, Vt, corner -- or "" for a record with none."""
    if not t.get("corner") and not t.get("vt"):
        return ""
    lib = t.get("cell_library", "")
    if lib and t.get("cell_tracks"):
        lib += f", {t['cell_tracks']}-track"
    vt = t.get("vt") or "Vt not recorded"
    if t.get("vt_from"):
        vt += f" ({t['vt_from']})"
    corner = corner_said(t.get("corner", ""), t.get("voltage_v", ""), t.get("temperature_c", ""))
    said = ", ".join(x for x in (lib, vt, corner) if x)
    if t.get("hold_corner") and t["hold_corner"] != t.get("corner"):
        said += (" for setup; hold at "
                 + corner_said(t["hold_corner"], t.get("hold_voltage_v", ""),
                               t.get("hold_temperature_c", "")))
    return f"| **Library** | {said} |"


def technology_line(tech: dict, design_tech: dict, p: dict, s: dict, w: dict,
                    meta: dict, tools: list[dict], record_meta) -> str:
    """Section 2's opening line: PDK and its commit, cells, Vt, corners, clock.

    The platform commit is the one the run that produced the P&R numbers
    recorded (its tools.tsv, else its meta.tsv's ORFS revision), since those are
    the numbers the line introduces.
    """
    t = design_tech
    if not t:
        return ""
    rec_meta, rec_tools = record_meta("pnr" if p else "synth")
    parts = []
    plat = t.get("platform", "")
    pdk = f"{plat.upper()} PDK" if plat else "PDK not recorded"
    asap = next((r for r in rec_tools if r["tool"].endswith("PDK")), None)
    orfs_rev = (asap or {}).get("rev") or (rec_meta.get("orfs", "").split() or [""])[0]
    if plat and orfs_rev and orfs_rev != "?":
        pdk += f" — the ORFS `{plat}` platform at ORFS `{orfs_rev}`"
        m_ = re.search(r"last changed (\S+) (\S+)", (asap or {}).get("version", ""))
        if m_:
            pdk += f" (platform last changed `{m_[1]}`, {m_[2]})"
    parts.append(pdk)
    if t.get("cell_library"):
        parts.append(f"cell library {t['cell_library']}"
                     + (f", {t['cell_tracks']}-track" if t.get("cell_tracks") else ""))
    parts.append(f"Vt {t['vt']}" + (f" ({t['vt_from']})" if t.get("vt_from") else "")
                 if t.get("vt") else "Vt not recorded")
    if t.get("corner"):
        parts.append("setup corner " + corner_said(t["corner"], t.get("voltage_v", ""),
                                                  t.get("temperature_c", "")))
    tp = tech.get("pnr", {})
    if tp.get("hold_corner") and tp["hold_corner"] != tp.get("corner"):
        parts.append("hold also analysed at " + corner_said(
            tp["hold_corner"], tp.get("hold_voltage_v", ""), tp.get("hold_temperature_c", "")))
    elif tp.get("hold_corner"):
        parts.append("hold read at the same corner — no fast corner bounds it")
    per = p.get("clock_period_ps") or s.get("clock_period_ps") or w.get("clock_period_ps")
    if per:
        try:
            _mhz = 1e6 / float(per)
            parts.append(f"clock target {float(per):g} ps ("
                         + (f"{_mhz / 1000:.2f} GHz" if _mhz >= 1000 else f"{_mhz:,.0f} MHz") + ")")
        except (ValueError, ZeroDivisionError):
            parts.append(f"clock target {per} ps")
    said = "**Technology.** " + " · ".join(parts) + "."
    # ORFS's asap7 config.mk gives TC 0C and BC 25C; the liberties say the reverse.
    # pnr.sh hands ORFS the liberty's figures since docs/ndf-harness D-0032, so the
    # two agree on a current run and this fires only on a record from before it.
    # At the pinned ORFS the value is a label: nothing there reads TEMPERATURE.
    o_t, l_t = tp.get("orfs_temperature", ""), tp.get("temperature_c", "")
    if o_t and l_t and _celsius(o_t.rstrip("Cc")) != _celsius(l_t):
        said += (f" The temperature is the liberty's own (`{tp.get('operating_conditions', '?')}`); "
                 f"ORFS's platform config assigned this corner {o_t}, which no cell was "
                 "characterised at — a run from before `pnr.sh` passed ORFS the liberty's "
                 "temperatures. The label was wrong; no ORFS step read it, so no figure moves.")
    return said


def tech_mismatch(tech: dict) -> str:
    """A loud line when synth, P&R and power did not use one library; "" when they did.

    Only what the records state is compared: a record that does not say its Vt
    (written before the row existed) is not a mismatch, and its row in the
    table says the Vt was not recorded.
    """
    legs = [k for k in ("synth", "pnr", "power") if k in tech]
    bad = []
    for what in ("corner", "vt"):
        vals = {k: tech[k].get(what) for k in legs if tech[k].get(what)}
        if len(set(vals.values())) > 1:
            bad.append(what)
    if not bad:
        return ""
    return ("**⚠ These legs did not use the same library** — "
            + " · ".join(f"`{k}` {tech_tag(tech[k])}" for k in legs)
            + f": the {' and the '.join('corner' if b == 'corner' else 'Vt' for b in bad)} "
            "differ, so rows from different stages below are numbers about different cells. "
            "synth and power take the Vt from `vt:` in the design's `design.yaml`, pnr from "
            "`ASAP7_USE_VT` in its `pnr/config.mk`; re-run the leg that is not the design's.")


def source_cell(src: str, state: dict, out_of_sync: dict, tech: dict, run_name: str) -> str:
    """Section 2's *From* cell: the stage, when it last ran, its corner/Vt, out of sync."""
    if not src:
        return ""
    row = state.get(src) or {}
    parts = [f"`{src}`"]
    if row.get("ran_at"):
        parts.append(row["ran_at"] + (" (this run)" if row.get("run") == run_name else ""))
    if tech.get(src):
        parts.append(tech_tag(tech[src]))
    if src in out_of_sync:
        parts.append("**⚠ out of sync**")
    return " · ".join(parts)


def fmax_said(facts: dict, stage: str) -> str:
    """What an fmax figure is, in a few words: its clock, its corner, its basis.

    No stage here searches for a maximum frequency. synth computes 1/(period -
    WNS) on its one clock, `clk`; pnr reads ORFS's report_clock_min_period,
    which is the same arithmetic per clock. So every fmax is the target minus
    the slack, inverted, and says so. A pnr.txt written before pnr.sh named
    the clock (`fmax_clock`) is checked against its own period and slack: on a
    multi-clock design the first clock ORFS printed was taken, and serial-link
    reported 2 333.9 MHz beside a -205 ps slack at a 500 ps target.
    """
    clock = facts.get("fmax_clock") or ("clk" if stage == "synth" else "")
    corner = facts.get("corner", "")
    said = [clock or "clock not recorded"] + ([corner] if corner else []) \
        + ["1/(target − slack), not a searched maximum"]
    if not facts.get("fmax_clock") and stage == "pnr":
        try:
            period = float(facts["clock_period_ps"])
            implied = period - 1000.0 * float(facts["setup_slack_ns"])
            claimed = 1e6 / float(facts["fmax_mhz"])
            if implied > 0 and abs(claimed - implied) > 1.0:
                said.append(f"**not the clock the worst slack is on**: 1/({period:g} ps − "
                            f"slack) = {1e6 / implied:,.1f} MHz".replace(",", " "))
        except (KeyError, ValueError, ZeroDivisionError):
            pass
    return ", ".join(said)


def fmax_note(s: dict, p: dict) -> str:
    """A note under section 2 when the mapped and routed fmax differ by 1.5x or more."""
    try:
        fs, fp = float(s["fmax_mhz"]), float(p["fmax_mhz"])
    except (KeyError, TypeError, ValueError):
        return ""
    if fs <= 0 or fp <= 0 or max(fs, fp) / min(fs, fp) < 1.5:
        return ""
    said = (f"**The two fmax figures differ {max(fs, fp) / min(fs, fp):.1f}×** — "
            f"{fs:,.0f} MHz mapped, {fp:,.0f} MHz routed. ")
    if fs < fp:
        said += ("Synthesis inserts no buffers and sets no `max_fanout`, so a net that drives "
                 "hundreds of loads is one cell, and its whole delay lands on one hop")
        if s.get("timing_limited_by") == "fanout":
            said += (f" — here {s.get('critical_hop_share', '?')} of the critical path, "
                     f"driving {s.get('critical_hop_fanout', '?')} loads")
        said += ("; P&R buffers it. The post-route figure is the one to quote; the `synth` "
                 "stage detail says why the mapped one is not a bound on it.")
    else:
        said += ("The mapped netlist is the faster: wires, the clock tree and the uncertainty "
                 "synthesis budgets at zero are what P&R adds. The `pnr` stage detail has the "
                 "path.")
    return said


# ------------------------------------------------------------------ tools
TOOL_COLS = ("tool", "version", "path", "rev", "pin", "stages")


def read_tools(path: Path) -> list[dict]:
    """A run's `tools.tsv` (hdl/scripts/tool-versions.sh) as row dicts; [] when it has none."""
    rows = []
    for r in read_tsv(path):
        if len(r) < 2 or r[0].startswith("#"):
            continue
        d = dict(zip(TOOL_COLS, [c.strip() for c in r] + [""] * (len(TOOL_COLS) - len(r))))
        for k in ("path", "rev", "pin"):
            if d[k] == "-":
                d[k] = ""
        d["stages"] = d["stages"].split()
        rows.append(d)
    return rows


def tools_table(tools: list[dict], state: dict, run_name: str, meta: dict, record_meta) -> str:
    """The latest run's tools as one Markdown table, with what each is for here.

    *Used by* lists the stages on this design's board that run the tool; a stage
    that does not apply to the design is left out, and so is a tool no applicable
    stage runs. A stage whose board row comes from an earlier run is marked: with
    the version that run recorded when it differs, with † when it recorded none.
    """
    applies = {s_ for s_, r_ in state.items() if r_.get("verdict") not in ("n/a", "unserved")}
    roots = [x for x in (meta.get("repo", ""), meta.get("src", "")) if x]

    def short(path: str) -> str:
        for r_ in roots:
            if path.startswith(r_.rstrip("/") + "/"):
                return path[len(r_.rstrip("/")) + 1:]
        return path

    out = ["| Tool | Version | Path | Pin | Used by |", "| --- | --- | --- | --- | --- |"]
    dagger = hidden = 0
    for t in tools:
        used = []
        for st in t["stages"]:
            if st == "*":
                used.append("every stage")
                continue
            if st == "report":
                used.append("this report")
                continue
            if st not in applies:
                continue
            cell = f"`{st}`"
            rid = (state.get(st) or {}).get("run", "")
            if rid and rid != run_name:
                then = record_meta(st)[1]
                was = next((r_ for r_ in then if r_["tool"] == t["tool"]), None)
                if not then:
                    cell += "†"
                    dagger += 1
                elif was and was["version"] != t["version"]:
                    cell += f" (ran {was['version']})"
            used.append(cell)
        if not used:
            hidden += 1
            continue
        ver = "**not found**" if t["version"] == "not found" else t["version"]
        if t["pin"]:
            pin = (f"`{t['pin']}` ✓" if same_commit(t["rev"], t["pin"])
                   else f"**`{t['pin']}` — this run used `{t['rev'] or '?'}`**")
        else:
            pin = "—"
        path = f"`{short(t['path'])}`" if t["path"] else "—"
        out.append(f"| {t['tool']} | {ver} | {path} | {pin} | {', '.join(used)} |"
                   .replace("\n", " "))
    notes = []
    if dagger:
        notes.append("† the board's row for that stage is from an earlier run, which recorded "
                     "no tool table; what it ran is not known from here.")
    if hidden:
        notes.append(f"{hidden} tool(s) only stages that do not apply to this design run are "
                     "left out.")
    notes.append("Each binary is the one the stage scripts resolve (`YOSYS_EXE`, "
                 "`OPENROAD_EXE`, `klayout-capped.sh --resolve`), not the first on PATH; "
                 "`hdl/scripts/tool-versions.sh` wrote the table.")
    return "\n".join(out) + "\n\n" + " ".join(notes)


def same_commit(a: str, b: str) -> bool:
    """Two abbreviated hashes of possibly different lengths naming one commit."""
    return bool(a) and bool(b) and (a.startswith(b) or b.startswith(a))


def tools_head(rows: list[dict]) -> str:
    """The `deps` row's cell: how many tools, which are absent, which are off their pin."""
    if not rows:
        return ""
    absent = [r["tool"] for r in rows if r["version"] == "not found"]
    off = [r["tool"] for r in rows if r["rev"] and r["pin"] and not same_commit(r["rev"], r["pin"])]
    said = f"{len(rows)} tools recorded"
    said += (f", {len(absent)} not found ({', '.join(absent)})" if absent else ", all found")
    if off:
        said += f" · not at their pin: {', '.join(off)}"
    return said


def read_lec(path: Path) -> list[dict]:
    """`lec/lec.tsv` as a list of row dicts, keyed by its own header.

    Read by header rather than by column index because the table grew two
    columns (`method`, `children`) when the proof became hierarchical, and a
    report that positional-indexed them would mis-read every table written
    before that without saying so.
    """
    rows = read_tsv(path)
    if not rows or rows[0][:1] != ["module"]:
        return []
    hdr = rows[0]
    return [dict(zip(hdr, r + [""] * (len(hdr) - len(r)))) for r in rows[1:]]


def lec_transitive(rows: list[dict], top: str) -> tuple[str, str]:
    """(verdict, the module that decides it) for `top`'s whole subtree.

    A `hier` row proves its module with its children held identical, so
    "mapped(top) implements RTL(top)" is the conjunction over top's subtree and
    not the top row on its own. This computes that conjunction from the table's
    own `children` column, so the report cannot disagree with `lec.sh` about
    which rows a green bottom line rests on.
    """
    by = {r.get("module", ""): r for r in rows}
    seen: set[str] = set()

    def walk(m: str) -> tuple[str, str]:
        r = by.get(m)
        if r is None:
            return "NOT-RUN", m
        if m in seen:                      # a cycle cannot happen in RTL; be safe
            return "PROVEN", m
        seen.add(m)
        if r.get("verdict") != "PROVEN":
            return r.get("verdict") or "NOT-RUN", m
        for c in (r.get("children") or "").replace(",", " ").split():
            if c in ("-", "—", ""):
                continue
            v, w = walk(c)
            if v != "PROVEN":
                return v, w
        return "PROVEN", m

    return walk(top)


_LINT_FINDING = re.compile(
    r"^(?P<where>\S+?): (?P<sev>error|owed|warning)\[(?P<rule>[a-z-]+)\] (?P<rest>.*)$")
_CLAUSE_ID = re.compile(r"^[A-Z][A-Z0-9-]*[A-Z0-9]$")


def read_ndf_lint(path: Path) -> tuple[list[dict], list[dict], list[str]]:
    """`ndf-lint.txt` as (per-rule budget rows, findings, coverage lines).

    Read from the file and not from the console for `synth_block`'s reason:
    `ndf-check.sh` already decided what each rule's verdict IS, against a budget
    this report does not carry and must not second-guess.
    """
    rules: list[dict] = []
    findings: list[dict] = []
    coverage: list[str] = []
    if not path.is_file():
        return rules, findings, coverage
    where = "rules"
    for raw in path.read_text().splitlines():
        line = raw.rstrip()
        if line.startswith("# findings"):
            where = "findings"
            continue
        if line.startswith("# coverage"):
            where = "coverage"
            continue
        if where == "coverage":
            # The section is written through `sed 's/^/# /'`, so every line of it
            # carries a marker that is not part of what it says.
            coverage.append(re.sub(r"^#\s?", "", line))
            continue
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if where == "rules":
            c = line.split("\t")
            if len(c) >= 8:
                rules.append(dict(zip(
                    ("rule", "err", "max_err", "owed", "max_owed",
                     "warn", "max_warn", "verdict"), c)))
            continue
        m = _LINT_FINDING.match(line.strip())
        if m:
            rest = m.group("rest")
            # `Finding.render` puts the clause before the message and omits it
            # entirely when the finding is not about one, so a blind split would
            # promote the first words of a message to an ID.
            head, _, tail = rest.partition(": ")
            clause = head if _CLAUSE_ID.match(head) else ""
            findings.append({"where": m.group("where"), "sev": m.group("sev"),
                             "rule": m.group("rule"), "clause": clause,
                             "message": tail if clause else rest})
    return rules, findings, coverage


def spec_block(path: Path) -> tuple[str, list[str]]:
    """(headline, markdown lines) for the `spec` stage, from ndf-lint.txt.

    The stage used to report one line — `0 error(s), 29 owed, 44 warning(s)` —
    and that is three numbers with no way to act on any of them. It does not say
    which rules produced them, whether each is at its budget or over it, or which
    clause in which file a reader should go and open. All of that was computed;
    none of it was kept.

    This is the SUMMARY: the rules that fired, each against its budget, and the
    clauses owed, by ID. The full finding text — every message, every file and
    line — is in `ndf-lint.txt` and in the stage's own log, because a report that
    inlined 73 findings would bury the three that matter under the seventy that
    are at budget by design.
    """
    rules, findings, coverage = read_ndf_lint(path)
    if not rules and not findings:
        return "", []

    def total(key: str) -> int:
        return sum(int(r[key]) for r in rules if r[key].isdigit())

    err, owed, warn = total("err"), total("owed"), total("warn")
    fired = [r for r in rules if any(r[k] != "0" for k in ("err", "owed", "warn"))]
    off = [r for r in rules if r["verdict"] not in ("at budget", "under")]
    head = f"{err} errors · {owed} owed · {warn} warnings"
    head += f" — {len(fired)} of {len(rules)} rules fired"
    head += f", {len(off)} over budget" if off else ", all at budget"

    L: list[str] = []
    # What the three numbers MEAN, once, above the table that breaks them down.
    # `owed` is the one a reader most needs told: it is the only count here that
    # is not a defect, and a row of three numbers invites reading it as three
    # kinds of the same thing.
    # The PARTIAL clause only where it is true: a tree that owes nothing has a
    # green `spec`, and explaining an amber verdict under a green row sends a
    # reader looking for a finding that is not there.
    owed_why = ("a clause nobody has written yet, which is a gap the tree records "
                "rather than a defect" + (", and the reason this stage reports "
                "PARTIAL rather than green or red" if owed else ""))
    L.append(f"**{err} error(s)** — something the tree says that is wrong. "
             f"**{owed} owed** — {owed_why}. **{warn} warning(s)** — "
             f"within budget and worth tightening.")
    L.append("")
    if fired:
        L.append("| Rule | Errors | Owed | Warnings | Against budget |")
        L.append("| --- | --: | --: | --: | :-- |")
        for r in fired:
            L.append(f"| `{r['rule']}` | {r['err']} / {r['max_err']} "
                     f"| {r['owed']} / {r['max_owed']} "
                     f"| {r['warn']} / {r['max_warn']} | {r['verdict']} |")
        clean = len(rules) - len(fired)
        if clean:
            L.append("")
            L.append(f"{clean} further rule(s) found nothing and are omitted.")
        L.append("")

    # The clauses themselves, by ID, which is the thing a reader leaves with. An
    # error is actionable now and an owed clause is work to schedule, so they are
    # listed and the warnings — at budget by construction — are counted.
    for sev, label in (("error", "Errors"), ("owed", "Clauses owed")):
        rows = [f for f in findings if f["sev"] == sev]
        if not rows:
            continue
        L.append(f"**{label} ({len(rows)})**")
        L.append("")
        by_rule: dict[str, list[dict]] = {}
        for f in rows:
            by_rule.setdefault(f["rule"], []).append(f)
        for rule, group in by_rule.items():
            ids = [f["clause"] or Path(f["where"].split(":")[0]).name for f in group]
            L.append(f"* `{rule}` ({len(group)}) — " + ", ".join(f"`{i}`" for i in ids))
        L.append("")

    gap = [c for c in coverage if c.strip().startswith("gap:")]
    if gap:
        L.append(f"Coverage (VER-COV-001): {gap[0].strip()}")
        L.append("")
    return head, L


def lec_block(lec: Path, top: str) -> tuple[str, list[str]]:
    """(headline, markdown lines) for the `lec` stage, from lec.tsv.

    Rendered from the file rather than grepped out of the console for the reason
    `synth_block` exists -- but there is a second reason here. The console line
    is a count of verdicts, and a count cannot say which rows stand alone and
    which are conditional on a child's row. Before this the report showed `lec
    FAIL` for a run whose own summary said one module had not converged and none
    was disproven, which is the one thing this table must never imply.
    """
    rows = read_lec(lec)
    if not rows:
        return "", []
    timeout = [r for r in rows if r.get("verdict") == "TIMEOUT"]
    tv, tw = lec_transitive(rows, top)

    mark = {"PROVEN": "✅ PROVEN", "TIMEOUT": "⏱ TIMEOUT",
            "UNPROVEN": "❌ UNPROVEN", "ERROR": "❌ ERROR"}
    # A table written before the proof became hierarchical has no `method` column.
    # Rendering "?" there would invent a fact; the honest cell is that nothing
    # recorded it, and the note below says what such a row actually did.
    has_method = any(r.get("method") for r in rows)
    L = ["| Module | Verdict | Points | Gate cells | Method | Time |",
         "| --- | :-: | --: | --: | --- | --: |"]
    for r in rows:
        v = r.get("verdict", "?")
        method = r.get("method") or ""
        try:
            total = int(r.get("proven") or 0) + int(r.get("unproven") or 0)
        except ValueError:
            total = "?"
        # A `-sec` row was decided by ABC on a sequential miter (TODO #69): it has
        # no per-$equiv point count, so "0 of 0" would misread as an empty proof.
        pts = "—" if v == "TIMEOUT" or method.endswith("-sec") \
            else f"{r.get('proven', '?')} of {total}"
        kids = (r.get("children") or "").strip()
        if method.endswith("-sec"):
            how = f"`{method}` — ABC, after reset"
            if method.startswith("hier") and kids and kids != "—":
                how += ", with " + ", ".join(f"`{k}`" for k in kids.split()) \
                       + " from the RTL"
        elif method == "hier" and kids and kids != "—":
            how = "`hier` — with " + ", ".join(f"`{k}`" for k in kids.split()) \
                  + " from the RTL"
        elif method == "flat":
            how = "`flat` — stands alone"
        elif not has_method:
            how = "— not recorded"
        else:
            how = f"`{method or '?'}`"
        L.append(f"| `{r.get('module', '?')}` | {mark.get(v, v)} | {pts} | "
                 f"{r.get('gate_cells', '?')} (gold {r.get('gold_cells', '?')}) | "
                 f"{how} | {r.get('seconds', '?')} s |")
    L.append("")

    if tv == "PROVEN":
        L.append(f"**`{top}`: the mapped netlist implements the RTL**, proven transitively "
                 "— every module in its subtree carries a PROVEN row.")
    elif tv == "NOT-RUN":
        L.append(f"**`{top}`: not proven transitively** — `{tw}` has no row in this run, "
                 "so nothing here covers it.")
    elif tw == top:
        L.append(f"**`{top}`: not proven** — its own row is {tv}.")
    else:
        L.append(f"**`{top}`: not proven transitively** — `{tw}` is {tv}. A `hier` row is "
                 "conditional on its children's rows, so the bottom line is not the top row.")
    L.append("")
    if not has_method:
        L.append("> This table predates the hierarchical proof (TODO #65): every row compared "
                 "its module against the **flattened** mapped netlist, so a parent re-derived "
                 "all of its children — which is why a top module could time out while every "
                 "cell it is built from proved. Re-run `hdl/scripts/lec.sh` for a table that "
                 "says which rows stand alone.")
        L.append("")
        return _lec_head(rows, top, tv, tw), L
    L.append("> A `flat` row is the whole mapped-vs-RTL question for that module and stands on "
             "its own. A `hier` row proves a module's own logic and wiring with its children "
             "taken from the RTL, which is what keeps a parent from re-deriving every "
             "multiplier its children contain — and what makes it conditional. The bottom "
             "line is the conjunction over the subtree, stated above and never averaged into "
             "the table.")
    if any((r.get("method") or "").endswith("-sec") for r in rows):
        L.append(">")
        L.append("> A `-sec` row is a **different claim** (TODO #69): yosys's SAT engine timed "
                 "out, and ABC then proved the two netlists agree from the cycle after reset "
                 "onward, on every input sequence, starting from a defined initial state with "
                 "`rst` forced high in cycle 0 — equivalence after reset, not any-state "
                 "induction. For a design whose reset determines all live state, that is the "
                 "claim silicon exercises; the method column keeps the two apart.")
    if timeout:
        L.append(">")
        L.append("> A TIMEOUT is an **unanswered question, not a finding**: nothing was "
                 "disproven, and the module's own `lec/<module>.log` is where the proof "
                 "stopped. `lec.sh` exits 2 for that and the stage records PARTIAL; exit 1, "
                 "and FAIL, is reserved for a module the checker actually disproved.")
    L.append("")

    return _lec_head(rows, top, tv, tw), L


def _lec_head(rows: list[dict], top: str, tv: str, tw: str) -> str:
    """One line for the summary table: what the whole table amounts to."""
    n = len(rows)
    proven = sum(1 for r in rows if r.get("verdict") == "PROVEN")
    bad = [r for r in rows if r.get("verdict") in ("UNPROVEN", "ERROR")]
    if bad:
        return f"{len(bad)} module(s) DISPROVEN — " + ", ".join(
            f"{r['module']} {r['verdict']}" for r in bad)
    if tv == "PROVEN":
        return f"{proven} of {n} modules proven — {top} ≡ mapped, transitively"
    if tw == top:
        return f"{proven} of {n} modules proven — {top}'s own row is {tv}"
    return f"{proven} of {n} modules proven — {top} not proven transitively ({tw} {tv})"


def stage_log(run_dir: Path, stage: str) -> list[str]:
    p = run_dir / f"{stage}.log"
    if not p.is_file():
        p = run_dir / "logs" / f"{stage}.log"
    return clean(p.read_text()).splitlines() if p.is_file() else []


def commands(lines: list[str]) -> list[str]:
    return [l.strip()[2:].strip() for l in lines if l.strip().startswith("$ ")]


def missing_block(lines: list[str]) -> tuple[str, list[str]]:
    cmd, why = "", []
    for l in lines:
        s = l.strip()
        if s.startswith("# ") and not cmd:
            cmd = s[2:].strip()
        elif s.startswith("↳"):
            why.append(s.lstrip("↳ ").strip())
    return cmd, why


def evidence(lines: list[str], cap: int = 14) -> list[str]:
    out: list[str] = []
    for l in lines:
        s = l.rstrip()
        if not s.strip() or s.strip().startswith(("$", "#", "↳")):
            continue
        if EVIDENCE.search(s) and (not out or out[-1] != s):
            out.append(s)
    if len(out) > cap:
        out = out[: cap - 1] + [f"… {len(out) - cap + 1} further line(s) in the stage log"]
    return out


def headline(stage: str, lines: list[str]) -> str:
    pat = HEADLINE.get(stage)
    if not pat:
        return "—"
    rx = re.compile(pat, re.I)
    for l in lines:
        s = l.strip()
        if rx.search(s):
            s = re.sub(r"^\[[a-z0-9-]+\]\s*", "", s)   # drop the sub-script's own tag
            s = re.sub(r"\s{2,}", " ", s)                # column padding is noise in a table cell
            return s if len(s) <= 90 else s[:87] + "…"
    return "—"


# ------------------------------------------------------------------ status
# One status file per design (and per exploratory clock), not one report per run.
# Each worktree has its own build root and its own reports/status/, so the run
# names and patch ids that once kept concurrent runs' reports apart are no longer
# what a reader needs; what they need is the design's state: every stage's latest
# verdict, whichever run produced it, when it last ran and when what it wrote last
# changed, and which stages are out of sync with what feeds them.
#
#   reports/status/status.md, status.html      the board, rewritten as a run goes
#   reports/status/logs/stages.tsv              the state the board is drawn from
#   reports/status/logs/<stage>.log             that stage's latest log
#   reports/status/logs/runs/<run>/             each run's meta, run.tsv, manifest
#   reports/status/logs/patches/<id>.patch      the diff a dirty run measured
#
# An exploration (`--clock-ns`) keeps a board of its own -- status-<variant>.md,
# stages-<variant>.tsv -- over the base board's rows, so the target run's pnr row
# is never overwritten by a 10 ns experiment.

# A verdict as the stage table, the stage detail and the run grid write it.
MARK = {"ok": "✅ ok", "MISSING": "⚠️ MISSING", "FAIL": "❌ FAIL",
        "PARTIAL": "◐ PARTIAL", "n/a": "— n/a", "unserved": "⊘ unserved",
        # Not a tick. A tick is what this run measured, and the whole point of
        # the word is that this one did not.
        "reused": "♻ reused",
        "KILLED": "⛔ KILLED", "not-run": "· not-run",
        "running": "▶ running", "pending": "· pending", "never-ran": "· never ran"}


def _hm(stamp: str) -> str:
    """"2026-12-08 08:34 UTC" as "2026-12-08 08:34", for a column headed (UTC)."""
    return stamp[:-4] if stamp.endswith(" UTC") else stamp


STATE_COLS = ("stage", "verdict", "secs", "why", "ran_at", "run", "commit", "patchid", "host",
              "cpu_s", "rss_kib")


# What a stage cost, as flow.sh appends it to a row of run.tsv that ran:
# `stage verdict wall_s why cpu_s peak_rss_kib` -- CPU seconds summed over the
# stage's process tree, and the peak resident set of its largest process
# (flow.sh, *what a stage cost*). Rows written before the columns existed, and
# rows of stages that did not run, have neither, and read "" here and "—" in
# the report: unknown, never zero.
def row_cost(r: list[str]) -> dict[str, str]:
    return {"cpu_s": r[4] if len(r) > 5 else "", "rss_kib": r[5] if len(r) > 5 else ""}


def _cpu_cell(cpu_s: str) -> str:
    """CPU seconds as the stage table writes them, beside the wall seconds."""
    try:
        v = float(cpu_s)
    except ValueError:
        return "—"
    return f"{v:,.0f} s".replace(",", " ") if v >= 10 else f"{v:.1f} s"


def _rss_cell(kib: str) -> str:
    try:
        v = int(kib)
    except ValueError:
        return "—"
    return f"{v / 1048576:.1f} GiB" if v >= 1048576 else f"{v / 1024:.0f} MiB"


def _core_h(cpu_s: float) -> str:
    return f"{cpu_s / 3600:.2f}" if cpu_s >= 36 else f"{cpu_s / 3600:.3f}"
# Verdicts that say something about the stage's artifacts and so replace the row.
# `reused` and `not-run` do not: the files are still the ones an earlier run wrote,
# and that run's row is the one that answers for them.
STATE_REPLACES = ("ok", "FAIL", "PARTIAL", "MISSING", "KILLED", "n/a", "unserved")


def run_cost_clause(rows: list[list[str]], ran: list[str]) -> str:
    """", 1.23 core-h CPU, peak RSS 3.1 GiB (`pnr`)" for a run's own rows.

    Summed over the stages that ran and recorded a cost; a run in which some ran
    without one (an older flow.sh, a KILLED stage) says how many, because a total
    over part of the run read as the whole run's would undercount it.
    """
    costs = {r[0]: row_cost(r) for r in rows if r and r[0] in ran}
    have = {s_: c_ for s_, c_ in costs.items() if c_["cpu_s"] and c_["rss_kib"]}
    if not have:
        return ""
    cpu = sum(float(c_["cpu_s"]) for c_ in have.values())
    top = max(have, key=lambda s_: int(have[s_]["rss_kib"]))
    out = f", {_core_h(cpu)} core-h CPU, peak RSS {_rss_cell(have[top]['rss_kib'])} (`{top}`)"
    if len(have) < len(ran):
        out += f" over {len(have)} of the {len(ran)} stages it ran (the rest recorded no cost)"
    return out


def status_tag(meta: dict) -> str:
    v = meta.get("pnr_variant") or "base"
    return "" if v == "base" else f"-{v}"


def read_state(path: Path) -> dict[str, dict]:
    out = {}
    for r in read_tsv(path):
        if r and r[0] and not r[0].startswith("#"):
            out[r[0]] = dict(zip(STATE_COLS, r + [""] * (len(STATE_COLS) - len(r))))
    return out


def write_state(path: Path, state: dict[str, dict], order: list[str]) -> None:
    pos = {s: i for i, s in enumerate(order)}
    lines = ["# " + "\t".join(STATE_COLS)]
    for s in sorted(state, key=lambda k: pos.get(k, 1 << 30)):
        lines.append("\t".join(" ".join(str(state[s].get(c, "")).split()) for c in STATE_COLS))
    tmp = path.with_suffix(".tmp")
    tmp.write_text("\n".join(lines) + "\n")
    tmp.replace(path)


def _utc(ts: float) -> str:
    from datetime import datetime, timezone
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


# Stages renamed on 2026-10-19 (README § "Models and oracle levels"), old -> new.
# A board written before the rename carries rows under the old names; they are
# carried across to the new name, with their log, rather than dropped, so a
# design's board does not lose a verdict merely because the word for it moved.
STAGE_RENAMED = {
    "verify-rtl": "check-pycc",
    "cppsim": "rtlsim",
    "verify-sys": "check-backends",
    "activity": "coverage",
    "cycle": "esl",
}


def unserved_of(design: str) -> dict[str, str]:
    """The design's `unserved` rows, {stage: reason} with the reason on one line."""
    try:
        return {s: " ".join(w.split()) for s, w in HM.DM.load(design).unserved.items()}
    except (SystemExit, Exception):
        return {}


def manifest_rows(design: str, order: list[str]) -> dict[str, tuple[str, str]]:
    """{stage: (run|n/a|unserved, reason)} for every stage, from the manifest NOW.

    The board is the rows runs have written, and a stage the manifest gained
    since -- a new stage in harness.yaml, or one a design moved from `n/a` to
    `run` -- has none. Read without this, the bottom line's "of N applicable"
    counted only the stages some run had recorded, and four boards stated fewer
    than `design.py stages` and the README did (cva6-ara 17 against 19).
    """
    try:
        d = HM.DM.load(design)
    except (SystemExit, Exception):
        return {}
    out = {}
    for stage in order:
        verdict, why = d.stage_verdict(stage)
        if stage in d.unserved:
            verdict = "unserved"
        out[stage] = (verdict, " ".join(why.split()))
    return out


def relabel_unserved(state: dict[str, dict], unserved: dict[str, str]) -> dict[str, dict]:
    """Rows an older flow.sh wrote `n/a` for a stage its manifest declared `unserved`.

    Before TODO #144d the flow recorded both skips as `n/a`, and a board seeded
    from those records put an owed stage under "do not apply ... not gaps". A
    row is relabelled only when its reason is the manifest's `unserved` reason
    word for word, which is what the flow copied into it: a row whose reason
    differs was a real `n/a` under an earlier manifest, and stays one until a
    run replaces it.
    """
    for stage, row in state.items():
        if (row.get("verdict") == "n/a" and stage in unserved
                and " ".join(row.get("why", "").split()) == unserved[stage]):
            row["verdict"] = "unserved"
    return state


def current_stages(state: dict[str, dict], order: list[str], logs: Path, tag: str) -> dict[str, dict]:
    """The board, keyed by the stages the manifest has NOW.

    A row under a renamed stage moves to its new name (with its log), unless the
    new name already has a row of its own, which is newer by construction. A row
    for a stage the manifest no longer has at all -- `area`, removed; `fwsim`,
    folded into `conform-rtl` -- is dropped: a board that kept it would show a
    verdict for a stage no run can produce again, and count it in the bottom line.
    With no manifest to read (`order` empty) the board is left as it is.
    """
    if not order:
        return state
    known = set(order)
    out: dict[str, dict] = {}
    for stage, row in state.items():
        new = STAGE_RENAMED.get(stage, stage)
        if new not in known:
            continue
        if new != stage:
            if new in state:
                continue
            row = dict(row, stage=new)
            old_log, new_log = logs / f"{stage}{tag}.log", logs / f"{new}{tag}.log"
            if old_log.is_file() and not new_log.exists():
                old_log.rename(new_log)
        out[new] = row
    return out


def sync_state(out_dir: Path, run_dir: Path, meta: dict, order: list[str]) -> dict[str, dict]:
    """Fold this run's finished rows into the design's state, and copy their logs.

    Idempotent: called at every render, it rewrites the same rows with the same
    values. A row's `ran_at` is when its stage log was last written, which is when
    the stage finished. Returns the board -- for an exploration, its own rows over
    the base board's.
    """
    tag = status_tag(meta)
    logs = out_dir / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    path = logs / f"stages{tag}.tsv"
    state = read_state(path) if path.is_file() else seed_state(out_dir, tag)
    state = current_stages(state, order, logs, tag)
    for r in read_tsv(run_dir / "run.tsv"):
        if len(r) < 2:
            continue
        stage, verdict = r[0], r[1]
        if verdict not in STATE_REPLACES and stage in state:
            continue
        # A live run's working directory holds <stage>.log; a collected record
        # (logs/runs/<run>/, which is what a pull brings back) holds logs/<stage>.log.
        log = run_dir / f"{stage}.log"
        if not log.is_file():
            log = run_dir / "logs" / f"{stage}.log"
        ran = log.stat().st_mtime if log.is_file() else (run_dir / "run.tsv").stat().st_mtime
        # Never older over newer: a record folded late (pulled from the cluster
        # after a local run moved on) must not take a row back in time. Both
        # sides are "YYYY-MM-DD HH:MM UTC", which sorts as it reads.
        prev = state.get(stage)
        if prev and prev.get("run") != meta.get("name", "") and prev.get("ran_at", "") > _utc(ran):
            continue
        state[stage] = {"stage": stage, "verdict": verdict,
                        "secs": r[2] if len(r) > 2 else "0",
                        "why": r[3] if len(r) > 3 else "",
                        "ran_at": _utc(ran), "run": meta.get("name", ""),
                        "commit": meta.get("commit", ""),
                        "patchid": meta.get("patchid", "") if meta.get("dirty") == "yes" else "",
                        "host": meta.get("host", ""), **row_cost(r)}
        if log.is_file():
            dest = logs / f"{stage}{tag}.log"
            # (only reached when this record's row won, so the log matches the row)
            if not dest.exists() or dest.stat().st_mtime < log.stat().st_mtime:
                import shutil
                shutil.copy2(log, dest)
    relabel_unserved(state, unserved_of(meta.get("design", "")))
    write_state(path, state, order)
    if tag:
        board = current_stages(read_state(logs / "stages.tsv"), order, logs, "")
        board.update(state)
        return board
    return state


BOUND_MARK = {"held": "✅ held", "BROKEN": "❌ BROKEN", "unchecked": "⚠️ unchecked", "n/a": "n/a"}


def bound_rows(rows: dict[str, dict], broken: dict[str, list]) -> bool:
    """Fail each row whose stage wrote a figure outside its physical bound, and
    give a row back its own verdict once its bound holds again (HAR-BND-001).

    The verdict flow.sh gave is kept at the end of the reason, `[flow.sh said
    ok]`, so the restore needs no second record. Returns whether a row changed.
    """
    changed = False
    for stage, row in rows.items():
        why = row.get("why", "")
        ours = row.get("verdict") == "FAIL" and why.startswith(BND.MARK)
        if stage in broken:
            if ours:
                was = BND.WAS.search(why)
                orig = was.group(1) if was else "ok"
            elif row.get("verdict") in ("ok", "reused", "PARTIAL"):
                orig = row["verdict"]
            else:
                continue
            new = (f"{BND.MARK} " + "; ".join(f"{r.clause} {r.figure}: {r.said}"
                                               for r in broken[stage])
                   + f" [flow.sh said {orig}]")
            if row.get("verdict") != "FAIL" or why != new:
                row["verdict"], row["why"] = "FAIL", new
                changed = True
        elif ours:
            was = BND.WAS.search(why)
            row["verdict"], row["why"] = (was.group(1) if was else "ok"), ""
            changed = True
    return changed


def check_bounds(state: dict[str, dict], out_dir: Path, meta: dict, order: list[str]) -> list:
    """Every bound of the design's class against the figures its build holds,
    applied to the board and to this variant's state file. Returns the results."""
    design = meta.get("design", "")
    try:
        cls = HM.DM.load(design).harness_class or ""
    except (SystemExit, Exception):
        cls = ""
    repo = Path(meta.get("repo", "."))
    build = repo / meta.get("design_build", "build")
    variant = meta.get("pnr_variant") or "base"
    statuses = {s: r.get("verdict", "") for s, r in state.items()}
    tallies = {s: (t["compared"], t["matched"]) for s, t in read_all_stimulus(build, statuses)
               if t.get("oracle") != "unbanded"}
    try:
        results = BND.check(build, cls, variant, design_dir=repo / "designs" / design,
                            cache_dir=out_dir / "logs", tallies=tallies)
    except Exception as e:  # a checker that cannot run is reported, never a pass
        results = [BND.Result("HAR-BND-001", "—", "the bound checks", BND.UNCHECKED,
                              f"{type(e).__name__}: {e}")]
    broken = BND.broken_by_stage(results)
    bound_rows(state, broken)
    tag = status_tag(meta)
    path = out_dir / "logs" / f"stages{tag}.tsv"
    if path.is_file():
        own = read_state(path)
        if bound_rows(own, broken):
            write_state(path, own, order)
    return results


def seed_state(out_dir: Path, tag: str) -> dict[str, dict]:
    """The board a design already had, before it had a state file.

    Every run before this layout left a report of its own and a record beside
    it (`<name>/run.tsv`, under archive/ once superseded). Replayed oldest
    first under the same rules as sync_state, they give the board each stage's
    latest verdict and the run that recorded it, so the first status a design
    gets is not one stage long. Their logs are copied as the stage's latest.
    """
    import shutil
    recs = []
    for run_tsv in list(out_dir.glob("*/run.tsv")) + list(out_dir.glob("archive/*/run.tsv")):
        d = run_tsv.parent
        m = {r[0]: (r[1] if len(r) > 1 else "") for r in read_tsv(d / "meta.tsv")}
        if status_tag(m) != tag:
            continue
        recs.append((m.get("date", ""), run_tsv.stat().st_mtime, d, m))
    state: dict[str, dict] = {}
    for date, _mt, d, m in sorted(recs, key=lambda t: (t[0], t[1])):
        for r in read_tsv(d / "run.tsv"):
            if len(r) < 2 or (r[1] not in STATE_REPLACES and r[0] in state):
                continue
            state[r[0]] = {"stage": r[0], "verdict": r[1], "secs": r[2] if len(r) > 2 else "0",
                           "why": r[3] if len(r) > 3 else "", "ran_at": date,
                           "run": m.get("name", d.name), "commit": m.get("commit", ""),
                           "patchid": m.get("patchid", "") if m.get("dirty") == "yes" else "",
                           "host": m.get("host", ""), **row_cost(r)}
            log = d / "logs" / f"{r[0]}.log"
            if log.is_file():
                shutil.copy2(log, out_dir / "logs" / f"{r[0]}{tag}.log")
    return state


def stage_log_of(out_dir: Path, run_dir: Path, meta: dict, stage: str) -> list[str]:
    """A stage's latest log: the copy under logs/, else this run's own."""
    tag = status_tag(meta)
    for p in (out_dir / "logs" / f"{stage}{tag}.log", out_dir / "logs" / f"{stage}.log"):
        if p.is_file():
            return clean(p.read_text()).splitlines()
    return stage_log(run_dir, stage)


def freshness_now(meta: dict) -> dict[str, dict]:
    """What `--freshness` says of every stage now; {} for a design this checkout cannot load."""
    try:
        return HM.freshness(HM.load(), HM.DM.load(meta.get("design", "")),
                            str(Path(meta.get("repo", ".")) / meta.get("design_build", "")),
                            meta.get("pnr_variant") or "base")
    except (SystemExit, Exception):
        return {}


def out_of_sync_now(meta: dict, stages_: list[str]) -> dict[str, dict]:
    """Stages a file they were made from changed after they last wrote.

    stage1 -> stage2 -> stage3, stage2 re-run and stage3 not yet: stage3 is out
    of sync, because its output is older than stage2's new one. Asked directly of
    each stage's own inputs, unlike `--freshness`, which stops at the first
    stale stage upstream and calls everything below it stale by propagation --
    the right answer for "what must --reuse re-run", and the wrong one for "which
    arrow is broken": stage3 would then be blamed for stage1's change, and the
    stage whose input really moved would lose its witness. A newer input whose
    bytes match the stage's stamp (a checkout, a pull) is not a change, and nor
    is an edit to a `fingerprint:` input where no stage reads it (a comment).

    Returns {stage: {"why", "out_time"}}; {} when the design cannot be loaded.
    """
    try:
        manifest = HM.load()
        design = HM.DM.load(meta.get("design", ""))
    except (SystemExit, Exception):
        return {}
    build = str(Path(meta.get("repo", ".")) / meta.get("design_build", ""))
    variant = meta.get("pnr_variant") or "base"
    out: dict[str, dict] = {}
    for name in stages_:
        try:
            io = HM.stage_io(manifest, design, name, build, variant)
        except Exception:
            continue
        outs = [w for w in io["out"] if HM.age(HM.REPO_ROOT / w)]
        if not outs or not io["in"]:
            continue
        oldest = min(HM.age(HM.REPO_ROOT / w)["mtime"] for w in outs)
        stamp = HM.read_stamp(HM.stamp_path(design, name, build))
        for w in io["in"]:
            a = HM.age(HM.REPO_ROOT / w)
            if not a or a["mtime"] <= oldest:
                continue
            was = HM.stamp_input(stamp, w).get("sha256")
            if was and was != "-" and HM.input_digest(io, w) == was:
                continue
            out[name] = {"out_time": oldest, "why": (
                f"{HM._short(HM._rel(a['witness']))} changed {_utc(a['mtime'])}, after "
                f"{name} last wrote {HM._short(outs[0])} ({_utc(oldest)})")}
            break
    return out


def run_history(out_dir: Path, run_dir: Path, meta: dict, cap: int = 20) -> list[dict]:
    """Recent runs of this board, newest first: the collected ones and this one."""
    tag = status_tag(meta)
    seen, out = set(), []
    # This run, the runs of this layout, and the runs from before it, which each
    # kept a report and a record of their own (still at the top or under archive/).
    dirs = ([run_dir] + sorted((out_dir / "logs" / "runs").glob("*/"))
            + [p.parent for p in out_dir.glob("*/run.tsv")]
            + [p.parent for p in out_dir.glob("archive/*/run.tsv")])
    for d in dirs:
        m = {r[0]: (r[1] if len(r) > 1 else "") for r in read_tsv(d / "meta.tsv")}
        if not m or m.get("name") in seen or status_tag(m) != tag:
            continue
        seen.add(m.get("name"))
        rows = [r for r in read_tsv(d / "run.tsv") if len(r) > 1]
        _legacy = next((h_ for h_, p_ in ((f"archive/{d.name}.html", out_dir / "archive" / f"{d.name}.html"),
                                           (f"{d.name}.html", out_dir / f"{d.name}.html")) if p_.is_file()), "")
        out.append({"name": m.get("name", d.name), "date": m.get("date", ""),
                    "href": (f"logs/runs/{d.name}/meta.tsv" if d.parent == out_dir / "logs" / "runs"
                             else _legacy),
                    "invocation": m.get("invocation", ""), "commit": m.get("commit", ""),
                    "patchid": m.get("patchid", "") if m.get("dirty") == "yes" else "",
                    "host": m.get("host", ""), "rows": rows})
    out.sort(key=lambda h: h["date"], reverse=True)
    return out[:cap]


def run_grid(hist: list[dict], order: list[str]) -> list[str]:
    """Recent runs against stages, one verdict glyph per cell, as Markdown lines.

    Stages down the side, runs across (numbered as in the table above it, newest
    first), so the trend of one stage reads along its row and nothing is cut
    short. A stage a run did not select is a blank cell; a stage no run in the
    history gave a verdict -- n/a or unserved throughout -- has no row. Rows
    under a renamed stage count under its new name; a stage the manifest no
    longer has keeps its row, after the others.
    """
    cells: dict[str, dict[int, str]] = {}
    for i_, h in enumerate(hist, 1):
        for r in h["rows"]:
            stage = STAGE_RENAMED.get(r[0], r[0])
            cells.setdefault(stage, {})[i_] = r[1]
    pos = {s_: i_ for i_, s_ in enumerate(order)}
    rows = sorted((s_ for s_, c_ in cells.items()
                   if any(v_ not in ("n/a", "unserved") for v_ in c_.values())),
                  key=lambda s_: pos.get(s_, 1 << 30))
    if not rows:
        return []
    n = len(hist)
    out = ["| Stage | " + " | ".join(str(i_) for i_ in range(1, n + 1)) + " |",
           "| " + "-" * 12 + " | " + " | ".join(":-:" for _ in range(n)) + " |"]
    seen = set()
    for s_ in rows:
        glyphs = []
        for i_ in range(1, n + 1):
            v_ = cells[s_].get(i_, "")
            seen.add(v_)
            glyphs.append(MARK.get(v_, v_).split(" ")[0] if v_ else "")
        out.append(f"| `{s_}` | " + " | ".join(glyphs) + " |")
    legend = ", ".join(MARK[v_] for v_ in MARK if v_ in seen)
    out += ["", f"Columns are the runs above, newest first; a blank cell is a stage that "
                f"run did not select. {legend}."]
    return out


def default_out_dir(meta: dict, repo: Path | None = None) -> Path:
    """The board a record belongs to when no --out-dir names one: where flow.sh put it.

    flow.sh writes a run built under its design's own `build:` root into
    `designs/<design>/reports/status/`, and a run built under any other root --
    a variant's (`--hdl spire`: `designs/<d>/build/spire`) or `--build`'s -- into
    `<that root>/reports/status/`, and records the root as `design_build`. So
    the record answers the question itself. Defaulting to the design's own board
    regardless once folded aes's Spire run over 20 of its pyCircuit rows
    (2026-12-17, P-0027). Relative to `repo` when given, else to the cwd.
    """
    base = repo or Path(".")
    design = meta.get("design", "unknown")
    build = meta.get("design_build", "").rstrip("/")
    try:
        own = HM.DM.load(design, hdl="").build.rstrip("/")
    except SystemExit:           # a design this tree no longer has
        own = ""
    if build and build != (own or f"designs/{design}/build"):
        return base / build / "reports" / "status"
    return base / "designs" / design / "reports" / "status"


def load(run_dir: Path, out_dir: Path | None = None, repo: Path | None = None):
    """Everything a board is made of, read from disk, as a namespace.

    The run's record (meta.tsv, run.tsv, tools.tsv), the design's state file --
    folded with this run here, which is the one write a load makes, and with the
    physical bounds checked against it -- and every file a stage wrote that the
    board quotes. `derive` and `render` read nothing else, apart from the
    accessors at the end (a stage's log, an earlier run's record, the figure),
    which read on demand because most boards ask for a few of them.

    None when the run has no run.tsv and is not live: there is nothing to render.
    """
    meta = {k: v for k, *rest in read_tsv(run_dir / "meta.tsv") for v in [rest[0] if rest else ""]}
    if repo:
        meta["repo"] = str(repo.resolve())
    # Derived from the run rather than defaulted to a fixed path: a report
    # belongs beside the design it measured, and the run record is the only
    # thing here that knows which design that was, and which build root.
    out_dir = out_dir or default_out_dir(meta, repo)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows_ = read_tsv(run_dir / "run.tsv")
    if not rows_ and not meta.get("running"):
        return None
    # The manifest's reason for each stage this design leaves unserved: flow.sh
    # writes an unserved row as n/a with that reason, and `derive` tells them apart.
    unserved_why = unserved_of(meta.get("design", ""))
    try:
        order = list(HM.stages(HM.load()))
    except SystemExit:
        order = []
    manifest = manifest_rows(meta.get("design", ""), order)
    state = sync_state(out_dir, run_dir, meta, order)
    # Before anything counts the board: a figure outside its physical bound fails
    # the stage that wrote it, here and in the state file (HAR-BND-001).
    bounds = check_bounds(state, out_dir, meta, order)
    fresh = freshness_now(meta)
    # A stage is out of sync when a file it was made from changed after it last
    # ran -- freshness's `stale` with a witness, read off the files and not off
    # the run order. Not the propagated kind ("after rtl, which will rewrite
    # <top>.v"): that stage agrees with the files it read, and the one that
    # does not is named on its own row.
    sync = out_of_sync_now(meta, [s_ for s_, r_ in state.items()
                                  if r_["verdict"] not in ("n/a", "unserved", "MISSING")])
    name = meta.get("name", "status")
    tag = status_tag(meta)
    build = Path(meta.get("repo", ".")) / meta.get("design_build", "build")
    # WHICH P&R RUN THIS REPORT IS ABOUT. `base` is the design at its stated clock
    # and every other variant is an exploration flow.sh --clock-ns started; pnr.sh
    # and signoff.sh keep their evidence apart precisely so a report can name one
    # without reading the other's. Reading `pnr.txt` unconditionally is how an
    # exploration would publish the target run's slack under its own name.
    variant = meta.get("pnr_variant") or "base"
    pnr_txt = build / "pnr" / ("pnr.txt" if variant == "base" else f"pnr-{variant}.txt")
    signoff_txt = (build / "signoff" / "signoff.txt" if variant == "base"
                   else build / "signoff" / variant / "signoff.txt")
    spec_head, spec_rows = spec_block(build / "ndf-lint.txt")
    _design_name = meta.get("design") or "?"
    try:
        _noise = NOISE.load_noise(Path(meta.get("repo", ".")) / "designs" / _design_name)
    except ValueError as _exc:        # a malformed noise.yaml is reported, never fatal
        print(f"[flow_report] warn: designs/{_design_name}/noise.yaml unreadable: {_exc}",
              file=sys.stderr)
        _noise = {}
    synth_head, synth_rows = synth_block(build / "synth" / "area.txt",
                                         noise_row(_noise, "synth", _design_name))
    pnr_head, pnr_rows = pnr_block(pnr_txt, noise_row(_noise, "pnr", _design_name))
    lec_head, lec_rows = lec_block(build / "lec" / "lec.tsv",
                                   meta.get("design_top") or "top")
    signoff_head, signoff_rows = signoff_block(signoff_txt)
    power_txt = build / "power" / "power.txt"
    power_head, power_rows = power_block(power_txt)
    # The technology each leg's record states (hdl/scripts/tech-keys.sh), and the
    # design's: P&R's when its record names a Vt, else synthesis's, else power's.
    tech = {}
    for _k, _f in (("synth", build / "synth" / "area.txt"), ("pnr", pnr_txt), ("power", power_txt)):
        _facts, _, _notes = read_area(_f)
        if tech_of(_facts, _notes):
            tech[_k] = tech_of(_facts, _notes)
    design_tech = (next((tech[k] for k in ("pnr", "synth", "power")
                         if k in tech and tech[k].get("vt") and tech[k].get("corner")), None)
                   or next(iter(tech.values()), {}))
    # The run's tool table (hdl/scripts/tool-versions.sh); [] for a run older than it.
    tools = read_tools(run_dir / "tools.tsv")
    _records: dict[str, tuple[dict, list[dict]]] = {}

    def record_meta(stage: str) -> tuple[dict, list[dict]]:
        """(meta, tools) of the run the board's row for `stage` came from; this run's otherwise."""
        rid = (state.get(stage) or {}).get("run", "")
        if not rid or rid == name:
            return meta, tools
        if rid not in _records:
            d_ = out_dir / "logs" / "runs" / rid
            _records[rid] = ({r[0]: (r[1] if len(r) > 1 else "") for r in read_tsv(d_ / "meta.tsv")},
                             read_tools(d_ / "tools.tsv"))
        return _records[rid]
    gate_head = read_gates(build / "ndf2rtl" / "gates.tsv")
    # The three conformance legs, from the row `conform.sh` wrote rather than
    # from its console output: the stage that made the measurement is the one
    # that states it, which is why synth reads area.txt and lec reads lec.tsv.
    conform_head = {}
    for _leg in ("rtl", "synth", "pnr"):
        _row = build / "conform" / _leg / "verdict.tsv"
        if not _row.is_file():
            continue
        _cols = _row.read_text().strip().split("\n")[-1].split("\t")
        if len(_cols) >= 5:
            _status, _artifact, _line = _cols[1], _cols[3], _cols[4]
            _lead = "" if _status == "pass" else f"{_status.upper()} — "
            conform_head[f"conform-{_leg}"] = f"{_lead}{_line} · {Path(_artifact).name}"

    # Every tally on disk; `derive` keeps those of the stages the board stands behind.
    tallies = [(s_, t_) for s_, rel_ in STIMULUS_STAGES.items()
               if (t_ := read_stimulus(build / rel_))]
    p_facts, _, _ = read_area(pnr_txt)
    s_facts, _, _ = read_area(build / "synth" / "area.txt")
    w_facts, _, _ = read_area(power_txt)
    try:
        guide_href = os.path.relpath(Path(meta.get("repo", ".")) / GUIDE_DOC, out_dir.resolve())
    except ValueError:
        guide_href = str(GUIDE_DOC)
    hist = run_history(out_dir, run_dir, meta)
    _logs: dict[str, list[str]] = {}

    def stage_log(stage: str) -> list[str]:
        """The stage's latest log, read once."""
        if stage not in _logs:
            _logs[stage] = stage_log_of(out_dir, run_dir, meta, stage)
        return _logs[stage]

    def log_link(stage: str) -> str:
        """The name of the stage's log beside the board, or "" when there is none."""
        p_ = out_dir / "logs" / f"{stage}{tag}.log"
        return p_.name if p_.is_file() else ""

    def run_href(rid: str) -> str:
        """Where an earlier run's record is, relative to the board, or ""."""
        # A run of this layout has its record under logs/runs/; one from
        # before it has its own report, under archive/ or still at the top.
        return next((h_ for h_, p_ in (
            (f"logs/runs/{rid}/meta.tsv", out_dir / "logs" / "runs" / rid),
            (f"archive/{rid}.html", out_dir / "archive" / f"{rid}.html"),
            (f"{rid}.html", out_dir / f"{rid}.html")) if rid and p_.exists()), "")

    def graph(statuses: dict, sync_: dict) -> str | None:
        """The flow figure's SVG for these statuses, or None when no stage writes a file."""
        return artifact_graph(statuses, Path(meta.get("repo", ".")), meta=meta,
                              notes=graph_notes(out_dir / "logs", statuses, meta), sync=sync_)

    def objective(pnr: dict, power: dict) -> list[tuple[str, str, str, str]]:
        return objective_rows(meta.get("design", "unknown"), meta, pnr, power)

    return SimpleNamespace(
        run_dir=run_dir, out_dir=out_dir, meta=meta, rows=rows_, unserved_why=unserved_why,
        manifest=manifest, order=order, state=state, bounds=bounds, fresh=fresh, sync=sync, name=name, tag=tag,
        build=build, variant=variant, pnr_txt=pnr_txt, signoff_txt=signoff_txt, power_txt=power_txt,
        spec_head=spec_head, spec_rows=spec_rows, synth_head=synth_head, synth_rows=synth_rows,
        pnr_head=pnr_head, pnr_rows=pnr_rows, lec_head=lec_head, lec_rows=lec_rows,
        signoff_head=signoff_head, signoff_rows=signoff_rows,
        power_head=power_head, power_rows=power_rows, tech=tech, design_tech=design_tech,
        tools=tools, gate_head=gate_head, conform_head=conform_head, tallies=tallies,
        p_facts=p_facts, s_facts=s_facts, w_facts=w_facts, guide_href=guide_href, hist=hist,
        stage_log=stage_log, record_meta=record_meta, log_link=log_link, run_href=run_href,
        graph=graph, objective=objective)


def derive(ld) -> SimpleNamespace:
    """What the board says, computed from a `load`: no file is read here.

    The run's rows (n/a told from unserved), the board's rows -- the design's
    state, of which this run is the latest contribution, with a live run's
    running and pending stages laid over it -- each verdict's list, the reasons
    a row carries, and the counts the bottom line quotes.
    """
    meta, state = ld.meta, ld.state
    rows_ = [list(r) for r in ld.rows]
    # flow.sh writes the manifest's reason as a fourth column on an n/a row, and
    # on an unserved one. The two verdicts share this map and nothing else: an
    # n/a reason excuses a stage, an unserved one names a gap.
    _unserved = ld.unserved_why
    for r in rows_:
        if (len(r) > 3 and r[1] == "n/a" and r[0] in _unserved
                and " ".join(r[3].split()) == _unserved[r[0]]):
            r[1] = "unserved"
    stages = [(r[0], r[1], r[2] if len(r) > 2 else "0") for r in rows_]
    na_why = {r[0]: r[3] for r in rows_ if len(r) > 3 and r[1] in ("n/a", "unserved")}
    # It writes one on a KILLED and a not-run row too. Three different causes end
    # up here -- a stage cut off mid-measurement, a stage the run was stopped
    # before, and a stage skipped because the predecessor its manifest names did
    # not stand behind its result -- and the row's own reason is the only thing
    # that tells them apart, which is why it is carried rather than re-derived.
    # Kept apart from na_why because an n/a reason EXCUSES a stage and these do the
    # opposite: they are what the report owes a reader asking why a stage that was
    # selected, and does apply to this design, has no number.
    no_verdict_why = {r[0]: r[3] for r in rows_ if len(r) > 3 and r[1] in ("KILLED", "not-run")}
    # A reused row's fourth column is the evidence it rests on -- when the file
    # was written, and which of the two tests said it was still current. Kept
    # apart from both maps above because it neither excuses a stage nor reports
    # the absence of one: it is the reason a reader is allowed to believe the
    # numbers this report quotes from a file nothing here ran.
    reuse_why = {r[0]: r[3] for r in rows_ if len(r) > 3 and r[1] == "reused"}
    # This run's own rows. The board below is the design's state, of which this
    # run is the latest contribution; the stop, the reuse and the not-run notices
    # are claims about the run and read these.
    run_stages = list(stages)
    run_status = {s_: st_ for s_, st_, _ in run_stages}
    _pos = {s_: i for i, s_ in enumerate(ld.order)}
    sync = ld.sync
    out_of_sync = {s_: v_["why"] for s_, v_ in sync.items()}
    stages = sorted(((s_, r_["verdict"], r_.get("secs") or "0") for s_, r_ in state.items()),
                    key=lambda t: _pos.get(t[0], 1 << 30))
    na_why.update({s_: r_["why"] for s_, r_ in state.items()
                   if r_["verdict"] in ("n/a", "unserved") and r_["why"]})
    no_verdict_why.update({s_: r_["why"] for s_, r_ in state.items()
                           if r_["verdict"] in ("KILLED", "not-run") and r_["why"]})
    # Every stage the manifest has and no run has recorded, so that the bottom
    # line counts what applies to the design and not what has a row. Derived,
    # like pending, and never written to stages.tsv: an n/a or unserved one is
    # the manifest's own claim, and an applicable one says only that nothing
    # has run it -- it becomes a real row the first time a run does.
    _never = {s_: v_ for s_, v_ in getattr(ld, "manifest", {}).items() if s_ not in state}
    if _never:
        for s_, (v_, why_) in _never.items():
            if v_ in ("n/a", "unserved") and why_:
                na_why.setdefault(s_, why_)
        stages = sorted(stages + [(s_, v_ if v_ in ("n/a", "unserved") else "never-ran", "0")
                                  for s_, (v_, _) in _never.items()],
                        key=lambda t: _pos.get(t[0], 1 << 30))
    reuse_why.update({s_: r_["why"] for s_, r_ in state.items()
                      if r_["verdict"] == "reused" and r_["why"] and s_ not in reuse_why})

    ok = [s for s, st, _ in stages if st == "ok"]
    # Stages this run did NOT run, whose artifacts it read anyway because
    # `--reuse` found them current against everything the manifest says they
    # were made from (TODO #104). Counted apart from `ok` on purpose: what the
    # two claims have in common is that the file is good, and what they do not
    # have in common is whether anything measured it today.
    reused = [s for s, st, _ in run_stages if st == "reused"]
    miss = [s for s, st, _ in stages if st == "MISSING"]
    fail = [s for s, st, _ in stages if st == "FAIL"]
    na = [s for s, st, _ in stages if st == "n/a"]
    unserved = [s for s, st, _ in stages if st == "unserved"]
    partial = [s for s, st, _ in stages if st == "PARTIAL"]
    never = [s for s, st, _ in stages if st == "never-ran"]
    killed = [s for s, st, _ in run_stages if st == "KILLED"]
    notrun = [s for s, st, _ in run_stages if st == "not-run"]
    # Set by flow.sh before each stage starts and cleared when the loop ends, so
    # its presence is exactly "this run has not finished". The rows below are
    # DERIVED and never written into run.tsv: they are transient, and each becomes
    # a real row the moment its stage starts. Without them a report rendered eight
    # stages in reads as a design whose flow has eight stages.
    running = meta.get("running", "")
    pending: list[str] = []
    if running:
        _show = dict((s_, (st_, sec_)) for s_, st_, sec_ in stages)
        for s in meta.get("stages_selected", "").split():
            if s in run_status:
                continue
            _show[s] = ("running" if s == running else "pending", "0")
            if s != running:
                pending.append(s)
        stages = sorted(((s_, st_, sec_) for s_, (st_, sec_) in _show.items()),
                        key=lambda t: _pos.get(t[0], 1 << 30))
    # Set by flow.sh only on a run that was signalled or stopped by its own
    # --mem-floor. Its presence is what makes this a report about a PARTIAL run,
    # and every claim below that counts stages has to say so.
    stopped = meta.get("stopped", "")
    stopped_stage = meta.get("stopped_stage", "")
    design = meta.get("design", "unknown")
    # The furthest point the flow GOT TO, which a reused stage is as much as a
    # stage that ran: the artifact is there and the run stands behind it. Taken
    # in the run's own order rather than off the end of `ok`, or a run whose
    # last two stages were reused reports having reached the one before them.
    _got = [s for s, st, _ in run_stages if st in ("ok", "reused")]
    reached = _got[-1] if _got else "nothing"
    dirty = meta.get("dirty", "no") == "yes"
    # Rendered once and used twice — in the verdict that withdraws the numbers
    # and in the provenance row that records them — because a reader who meets
    # the disclaimer and a reader who scrolls to provenance must not be told
    # two different things about what moved.
    moved_cell = moved_paths_cell(meta)
    status_name = f"status{ld.tag}"
    total = sum(int(sec) for _, _, sec in run_stages if sec.isdigit())

    conform_head = dict(ld.conform_head)
    # The pass count and the compare count answer different questions and the
    # table has room for both: "108 passed" is how many clauses this leg was
    # asked, "6 499 015 compared" is how much of the artifact it exercised. For
    # this suite they differ by five orders of magnitude, and only the first of
    # them used to reach the report.
    _statuses = {s_: st_ for s_, st_, _ in stages}
    stimulus_rows = [(s_, t_) for s_, t_ in ld.tallies if _statuses.get(s_) in STOOD_BEHIND]
    stimulus_by_stage = dict(stimulus_rows)
    for _stage, _t in stimulus_rows:
        _add = stimulus_said(_t)
        if _stage in conform_head:
            conform_head[_stage] += f" · {_add}"

    return SimpleNamespace(
        rows=rows_, run_stages=run_stages, run_status=run_status, pos=_pos, stages=stages,
        na_why=na_why, no_verdict_why=no_verdict_why, reuse_why=reuse_why,
        out_of_sync=out_of_sync, ok=ok, reused=reused, miss=miss, fail=fail, na=na,
        unserved=unserved, partial=partial, never=never, killed=killed, notrun=notrun, running=running,
        pending=pending, stopped=stopped, stopped_stage=stopped_stage, design=design,
        reached=reached, dirty=dirty, moved_cell=moved_cell, status_name=status_name,
        total=total, conform_head=conform_head, stimulus_rows=stimulus_rows,
        stimulus_by_stage=stimulus_by_stage)


def render(ld, dv) -> tuple[list[str], dict[str, str]]:
    """The board's Markdown lines, and the files it links that sit beside it.

    From a `load` and its `derive`. Nothing is written; `write_board` does that.
    The files are keyed by their path relative to the board (the flow figure).
    """
    (run_dir, out_dir, meta, state, bounds, fresh, sync, name, tag, build, variant, pnr_txt,
     signoff_txt, power_txt) = (ld.run_dir, ld.out_dir, ld.meta, ld.state, ld.bounds, ld.fresh,
                                ld.sync, ld.name, ld.tag, ld.build, ld.variant, ld.pnr_txt,
                                ld.signoff_txt, ld.power_txt)
    (spec_head, spec_rows, synth_head, synth_rows, pnr_head, pnr_rows, lec_head, lec_rows,
     signoff_head, signoff_rows, power_head, power_rows) = (
        ld.spec_head, ld.spec_rows, ld.synth_head, ld.synth_rows, ld.pnr_head, ld.pnr_rows,
        ld.lec_head, ld.lec_rows, ld.signoff_head, ld.signoff_rows, ld.power_head, ld.power_rows)
    tech, design_tech, tools, gate_head, record_meta = (
        ld.tech, ld.design_tech, ld.tools, ld.gate_head, ld.record_meta)
    (rows_, run_stages, _pos, stages, na_why, no_verdict_why, reuse_why, out_of_sync, ok, reused,
     miss, fail, na, unserved, partial, killed, notrun, running, pending, stopped, stopped_stage,
     design, reached, dirty, moved_cell, total, conform_head, stimulus_rows,
     stimulus_by_stage) = (
        dv.rows, dv.run_stages, dv.pos, dv.stages, dv.na_why, dv.no_verdict_why, dv.reuse_why,
        dv.out_of_sync, dv.ok, dv.reused, dv.miss, dv.fail, dv.na, dv.unserved, dv.partial,
        dv.killed, dv.notrun, dv.running, dv.pending, dv.stopped, dv.stopped_stage, dv.design,
        dv.reached, dv.dirty, dv.moved_cell, dv.total, dv.conform_head, dv.stimulus_rows,
        dv.stimulus_by_stage)
    never = dv.never
    L: list[str] = []
    assets: dict[str, str] = {}
    A = L.append

    subject = f"{meta.get('branch', '?')} @ {meta.get('commit', '?')}"
    if dirty:
        subject += f" + uncommitted changes (patch `{meta.get('patchid', '?')}`)"

    A("---")
    A(f'title: "{design} — Flow Status: NDF → GDS"')
    A("author:")
    # The machine, in the header rather than only in the provenance table a
    # thousand lines down. It qualifies everything under it: yosys and verilator
    # resolve per host, so an area or a cycle count off this report is a claim
    # about this design ON THIS MACHINE, and the two hosts this repository is
    # run on do not agree cell-for-cell (scripts/slurm/README.md).
    _host = meta.get("host", "")
    _on_host = f" on {_host}" if _host else ""
    A(f'  - "Generated by scripts/flow.sh{_on_host}"')
    A(f'  - "Design: {design} — {meta.get("design_title", "")}"')
    # The technology, in the header: every number below is a number about these
    # cells at this corner, and a reader comparing two reports meets it first.
    if tech_short(design_tech):
        A(f'  - "Technology: {tech_short(design_tech)}"')
    # An author line rather than a note in the body: it is the first thing a
    # reader sees, and it is what scripts/status_archive.py keys on to keep an
    # exploration and the target run BOTH at the top of reports/status/.
    if variant != "base":
        A(f'  - "Clock: {meta.get("clock_ns", "?")} ns exploration ({variant}) — '
          f'the design targets {_period_ns(meta.get("clock_target_ps"))}"')
    A(f'  - "Subject: {subject}"')
    A(f'date: "{meta.get("date", "")}"')
    A("lang: en")
    A("---")
    A("")

    # ---------------------------------------------------------------- bluf
    # A handful of facts, one per line, each a finding about THIS design's board.
    # What the words mean -- PARTIAL against FAIL, why an n/a is not a gap, what
    # out of sync means for the figure -- is the same for every design, and lives
    # in the reading guide the line under this box links to (GUIDE_DOC).
    def _ticks(names) -> str:
        return ", ".join(f"`{n_}`" for n_ in names)

    A("::: bluf")
    # The first line names the design, and stands alone: a statement about the
    # technology the numbers below were measured in belongs on it, so it is
    # there too -- library, Vt and corner, before any count.
    A(f"**Bottom line — `{design}`** (`{meta.get('design_ndf', '?')}` → "
      f"`{meta.get('design_build', '?')}`)"
      + (f" · **Technology:** {tech_short(design_tech)}." if tech_short(design_tech) else "."))
    A("")
    B: list[str] = []
    # BEFORE the counts, because these counts are counts of what has happened SO
    # FAR: "none failed" is true of a run that has not yet reached the stage that
    # fails, and a reader who meets it first has already been told the wrong thing.
    if running:
        B.append(f"**NOT FINAL — the run is still going, and `{running}` is running now.** "
                 "Every count is a count of what has happened so far"
                 + (f"; {len(pending)} further stage(s) have not been reached (pending)"
                    if pending else "") + ".")
    # How far the flow got: applicable = every stage on the board but the n/a
    # ones (an `unserved` stage IS owed, so it stays in the denominator).
    _applicable = len(stages) - len(na)
    _rest = [f"{len(partial)} PARTIAL ({_ticks(partial)})" if partial else "",
             f"**{len(fail)} failed** ({_ticks(fail)})" if fail else "none failed",
             f"**{len(miss)} unimplemented** ({_ticks(miss)})" if miss else "",
             f"**{len(never)} never run** — applicable, and no run has recorded them: "
             f"{_ticks(never)}" if never else "",
             f"**{len(unserved)} unserved** — owed and not served, a gap: {_ticks(unserved)}"
             if unserved else ""]
    B.append(f"**Stages:** {len(ok)} ok of {_applicable} applicable — "
             + ", ".join(r_ for r_ in _rest if r_)
             + (f"; {len(na)} n/a (listed under the stage table)" if na else "") + ".")
    _broken = [r_ for r_ in bounds if r_.verdict == BND.BROKEN]
    if _broken:
        B.append(f"**Physical bounds broken ({len(_broken)}):** "
                 + "; ".join(f"`{r_.stage}` {r_.figure} ({r_.said})" for r_ in _broken)
                 + " — impossible figures, so each stage that wrote one is FAIL "
                 "(see *Physical bounds*).")
    _ran =[s_ for s_, st_, _ in run_stages if st_ not in ("n/a", "unserved", "reused", "not-run")]
    B.append(f"**Latest run:** `{meta.get('invocation', 'scripts/flow.sh')}`"
             + (f" on `{_host}`" if _host else "")
             + f", {meta.get('date', '?')} — ran {len(_ran)} stage(s)"
             + (" (" + _ticks(_ran) + ")" if 0 < len(_ran) <= 8 else "")
             + (f", reused {len(reused)}" if reused else "")
             + f", reached `{reached}`, {total} s of tool time"
             + run_cost_clause(rows_, _ran) + ".")
    # Before anything measured: it changes what every number below is ABOUT.
    if stopped:
        B.append(f"**STOPPED, not finished: {stopped}"
                 + (f", during `{stopped_stage}`" if stopped_stage else ", between two stages")
                 + ".** What ran before the stop stands; nothing here is a claim about a "
                 "complete flow."
                 + (f" Never reached (`not-run`): {_ticks(notrun)}." if notrun else "")
                 + (f" Cut off mid-measurement, no verdict: {_ticks(killed)}." if killed else ""))
    elif notrun:
        B.append(f"**Not run:** {_ticks(notrun)} — a stage each depends on did not stand "
                 "behind its result; each row names which.")
    if reused:
        B.append(f"**Reused, not re-measured ({len(reused)}):** {_ticks(reused)} — "
                 "their numbers are as old as each row's date.")
    if out_of_sync:
        B.append(f"**Out of sync ({len(out_of_sync)}):** {_ticks(out_of_sync)} — an input "
                 "changed after each last ran; each row names the file.")
    # Before the sign-off line, because it changes what that line MEANS: a reader
    # who takes "closed on every axis" for "the design meets its clock" has been
    # misled by a report that was accurate line by line.
    if variant != "base":
        B.append(f"**EXPLORATORY clock {meta.get('clock_ns', '?')} ns**, not the "
                 f"{_period_ns(meta.get('clock_target_ps'))} target: `pnr` and `signoff` "
                 f"read and wrote the `{variant}` variant, and what they say about closure is "
                 f"about {meta.get('clock_ns', '?')} ns only. `synth` is still against the SDC.")
    gds_facts = ld.p_facts
    # PARTIAL counts as much as ok here: `pnr` records PARTIAL for a design that
    # routed and did not close (TODO #71), and that design has a GDS. This test
    # decides between "no GDS was produced" and "a GDS exists"; whether it closed
    # is a different question, answered by the `pnr` table below.
    reached_gds = (("pnr" in ok) or ("pnr" in partial)) and bool(gds_facts.get("gds"))
    _sign = ""
    if miss and not reached_gds:
        _sign = (f"**no GDS was produced, and none could be** — {_ticks(miss)} "
                 f"{'has' if len(miss) == 1 else 'have'} no implementation.")
    elif miss:
        _sign = (f"a GDS exists — `{gds_facts['gds']}`, "
                 f"{gds_facts.get('design_area_um2', '?')} µm², "
                 f"{gds_facts.get('drc_violations', '?')} DRC violations — **and nothing has "
                 f"signed it off**: {_ticks(miss)} {'has' if len(miss) == 1 else 'have'} "
                 "no implementation.")
    _st_signoff = next((st_ for s_, st_, _ in stages if s_ == "signoff"), "")
    if _st_signoff in ("ok", "PARTIAL", "FAIL") and signoff_head:
        _sign = (f"{signoff_head}" + (f" ({_st_signoff})" if _st_signoff != "ok" else "")
                 + (f"; {_sign}" if _sign else "."))
    elif _st_signoff == "never-ran" and not _sign:
        _sign = "`signoff` has never run."
    elif _st_signoff and not _sign:
        _sign = f"`signoff` is {_st_signoff}."
    if _sign:
        B.append(f"**Sign-off:** {_sign}")
    # PARTIAL does NOT mean the same thing on every stage. `lec` records it for a
    # proof that never converged -- nothing disproven. `pnr` records it for a
    # design that routed and did not close, which is a finding about the design
    # on a stage that still delivered a GDS. One sentence for all of them said
    # "nothing it checked was disproven" over a `pnr` row reading setup -6.755 ns
    # (TODO #71), so each stage says its own piece. `signoff`'s is the line above.
    PARTIAL_WHY = {
        "lec": "answered part of its question — nothing it checked was disproven; its "
               "table names the modules whose proof did not converge",
        "pnr": "**routed the design and did not close it** — the GDS is real, and the "
               "`pnr` table names the axes that are not met and by how much",
    }
    _part = [s_ for s_ in partial if not (s_ == "signoff" and _sign)]
    if _part:
        B.append("**Partial:** " + "; ".join(
            f"`{s_}` " + PARTIAL_WHY.get(s_, "answered part of its question — its stage "
                                              "detail names what it could not reach")
            for s_ in _part) + ".")
    if fail:
        B.append(f"**Failed:** {_ticks(fail)} — see the stage detail.")
    # How much was put through the design, in the box that says whether it
    # passed: a hundred tests can drive six million comparisons, and a green
    # board can drive none.
    if stimulus_rows:
        def _tot(kind):
            rows_ = [t for _, t in stimulus_rows if t["oracle"] == kind]
            return (sum(t["compared"] for t in rows_), sum(t["matched"] for t in rows_),
                    len(rows_))

        _ind_c, _ind_m, _ind_n = _tot("independent")
        _cog_c, _cog_m, _cog_n = _tot("co-generated")
        _cmp = []
        if _ind_c:
            _cmp.append(f"{thin(_ind_c)} comparisons against an independently written model "
                        f"over {_ind_n} stage{'' if _ind_n == 1 else 's'} — "
                        + ("all matched" if _ind_m == _ind_c else
                           f"**{thin(_ind_c - _ind_m)} disagreed** "
                           f"({stimulus_pct(_ind_c, _ind_m)} % matched)"))
        if _cog_c:
            # Never added to the number above: two lowerings of one MLIR agreeing
            # with each other is backend equivalence, not a check against a model.
            _cmp.append(f"{thin(_cog_c)} cycles between the two generated backends — "
                        + ("identical" if _cog_m == _cog_c else
                           f"**{thin(_cog_c - _cog_m)} differing**")
                        + " (backend equivalence, not a model check)")
        if _cmp:
            B.append("**Compared:** " + "; ".join(_cmp) + ".")
    if meta.get("tree_moved") == "yes":
        # flow.sh snapshots the tree before stage 1 and again after the last;
        # these differ, so no single tree state owns the numbers -- the one claim
        # this file must never make silently, and never without naming what moved
        # (TODO #98). The full list is the provenance row.
        B.append("**Tree:** **The working tree changed while the latest run was measuring it** — "
                 f"`{meta.get('patchid') or 'clean'}` → `{meta.get('patchid_end') or 'clean'}` "
                 "(patches under `logs/patches/`)."
                 + (f" What moved: {moved_cell}." if moved_cell else "")
                 + " No number that run produced can be attributed to a single tree state.")
    elif dirty:
        B.append(f"**Tree:** dirty — `{meta.get('commit', '?')}` plus "
                 f"`logs/patches/{meta.get('patchid', '?')}.patch`; each row's run names its own.")
    else:
        B.append(f"**Tree:** clean, `{meta.get('commit', '?')}`.")
    for b_ in B:
        A(f"- {b_}")
    A(":::")
    A("")
    # One link to what every report shares, near the top and once.
    _guide = ld.guide_href
    A(f"How to read this report — the verdicts, the columns, the figure and what each "
      f"stage establishes: [`{GUIDE_DOC}`]({_guide}).")
    A("")

    # ---------------------------------------------------------------- summary
    A("# Stages")
    A("")
    A("| Stage | Status | Last ran (UTC) | Output written (UTC) | Time | CPU | Peak RSS | What it established |")
    A("| --- | :-: | --- | --- | --: | --: | --: | --- |")
    for s, st, sec in stages:
        # An n/a stage is not a row: the design has no need of it, and one line
        # under the table names them all with their reasons.
        if st == "n/a":
            continue
        row = state.get(s, {})
        # When the stage last ran, and by which run. A row of the latest run says
        # "this run" (its date is the bottom line's, and the stage detail's to the
        # minute); an earlier run's row carries its date and a link to its record.
        if st in ("running", "pending"):
            when_ran = (f"last {row['verdict']} {_hm(row['ran_at'])}" if row else "—")
        elif row.get("run") == name:
            when_ran = "this run"
        elif row:
            _rid = row.get("run", "")
            _href = ld.run_href(_rid)
            when_ran = (f"{_hm(row.get('ran_at', ''))} · [run]({_href})" if _href
                        else _hm(row.get("ran_at", "")))
        else:
            when_ran = "—"
        _f = fresh.get(s) or {}
        when_out = _hm(_utc(_f["out_time"])) if _f.get("out_time") else "—"
        lines = ld.stage_log(s)
        mark = MARK.get(st, st)
        # A failed stage used to read "—", which is the one status where the reader
        # most needs the number: `spec` FAIL with no headline says the lint gate
        # refused the tree but not that it refused it over 30 errors.
        if st == "MISSING":
            hl = "not implemented"
        # Before the per-stage branches below, for the reason KILLED is: those
        # read a stage log for a number, and a reused stage's log is one line
        # saying it was not run. What the row owes a reader is the evidence the
        # skip rested on, which is what flow.sh wrote into the fourth column.
        elif st == "reused":
            hl = reuse_why.get(s, "already current; this run did not re-run it")
        elif st == "n/a":
            hl = na_why.get(s, "does not apply to this design")
        elif st == "unserved":
            hl = na_why.get(s, "owed, and no stage here serves it")
        # Before the per-stage headline branches below, all of which read a log
        # for a number. A KILLED stage's log stops mid-sentence and a not-run
        # stage has no log at all, so those branches would either mine a partial
        # log for a headline the stage never stood behind, or print the "—" that
        # says nothing. What a reader needs in this cell is why there is no
        # number, and flow.sh already wrote it into the row.
        elif st == "KILLED":
            hl = no_verdict_why.get(s) or (f"cut off mid-measurement — {stopped}" if stopped
                                     else "stopped mid-measurement — no verdict")
        elif st == "not-run":
            hl = no_verdict_why.get(s) or (f"never reached — the run was stopped by {stopped}" if stopped
                                     else "the run was stopped before this stage")
        elif st == "running":
            hl = "running now — this report was written as it started"
        elif st == "pending":
            hl = "not reached yet; this run is still going"
        elif st == "never-ran":
            hl = (f"applies to this design and no run has recorded it — "
                  f"`scripts/flow.sh --design {design} {s}`")
        elif s == "deps" and tools_head(record_meta("deps")[1]):
            hl = tools_head(record_meta("deps")[1])
        elif s == "spec" and spec_head:
            hl = spec_head
        elif s == "synth" and synth_head:
            hl = synth_head
        elif s == "pnr" and pnr_head:
            hl = pnr_head
        elif s == "lec" and lec_head:
            hl = lec_head
        elif s == "signoff" and signoff_head:
            hl = signoff_head
        elif s == "power" and power_head:
            hl = power_head
        elif s == "impl-gate" and gate_head:
            hl = gate_head
        elif s in conform_head:
            hl = conform_head[s]
        else:
            hl = headline(s, lines)
            if s in stimulus_by_stage:
                _t = stimulus_by_stage[s]
                _add = stimulus_said(_t)
                hl = _add if hl == "—" else f"{hl} · {_add}"
        if s in out_of_sync and st not in ("running", "pending", "never-ran"):
            mark += " ⚠ out of sync"
            hl = f"**out of sync** — {out_of_sync[s]} · {hl}"
        # The verdict is the link to the log it rests on.
        _log = ld.log_link(s)
        if _log and st not in ("running", "pending", "never-ran"):
            mark = f"[{mark}](logs/{_log})"
        hl = hl.replace("|", "\\|")           # keep a pipe in tool output inside its table cell
        # The cost of the run that wrote this row, which for a running or
        # pending row is not this one: those have none yet.
        _cost = row if st not in ("running", "pending") else {}
        A(f"| `{s}` | {mark} | {when_ran} | {when_out} | {sec} s | {_cpu_cell(_cost.get('cpu_s', ''))} "
          f"| {_rss_cell(_cost.get('rss_kib', ''))} | {hl} |")
    A("")
    # The n/a stages, in one line and a fold. Not gaps -- an `unserved` stage is
    # one, and keeps its row above -- so they get a name and a reason each, and
    # nothing else.
    if na:
        A(f"**Not applicable to `{design}`** ({len(na)}): {', '.join(f'`{n_}`' for n_ in na)}"
          f" — reasons in `designs/{design}/design.yaml`.")
        A("")
        A("<details><summary>Why each does not apply</summary>")
        A("")
        for n_ in na:
            A(f"- `{n_}` — {' '.join(na_why.get(n_, 'see its manifest').split())}")
        A("")
        A("</details>")
        A("")

    # ------------------------------------------------------------------ QoR
    # The three numbers a hardware reader comes for, in one place and against
    # each other. They are spread over three stages and three files otherwise —
    # area in synth and again in pnr, timing in pnr, power in power — and a
    # reader comparing two runs had to open six tables to find six figures.
    #
    # Post-layout wherever there is a post-layout number: synthesis area is a
    # pre-layout estimate of a thing pnr then measures, so the column says which
    # it is rather than letting the larger number win by being first.
    _p_facts, _s_facts, _w_facts = ld.p_facts, ld.s_facts, ld.w_facts
    if _p_facts or _s_facts or _w_facts:
        A("# Area, timing, latency and power")
        A("")
        # What the numbers below are numbers OF: the library, the threshold
        # flavour, the corner and its conditions, the clock. Stated before the
        # table because every figure in it changes with each of them -- SLVT
        # against RVT alone moves fmax by tens of percent -- and a reader comparing
        # two designs' tables needs to know the comparison is like for like.
        _tl = technology_line(tech, design_tech, _p_facts, _s_facts, _w_facts,
                              meta, tools, record_meta)
        if _tl:
            A(_tl)
            A("")
        _mm = tech_mismatch(tech)
        if _mm:
            A(_mm)
            A("")
        # Each row carries where it came from: the stage, when it last ran, the
        # corner and Vt of its record, and whether it is out of sync -- the board's
        # rows are each stage's latest, so a post-route area can be from a run a
        # week older than the synthesis beside it, made from a netlist that has
        # changed since. Stated on the first row of each group, not repeated.
        rows: list[tuple[str, str, str, str]] = []   # (label, value, note, source)
        if _p_facts.get("design_area_um2"):
            _u = _p_facts.get("utilization_pct")
            rows.append(("**Area**", f"{_p_facts['design_area_um2']} µm²"
                         f"{' at ' + _u + ' % utilisation' if _u else ''}", "post-route", "pnr"))
        if _s_facts.get("area_um2"):
            rows.append(("**Area**" if not rows else "",
                         f"{float(_s_facts['area_um2']):.1f} µm² of cells"
                         f"{', ' + _s_facts['cells'] + ' of them' if _s_facts.get('cells') else ''}",
                         "mapped, pre-layout", "synth"))
        if _s_facts.get("sequential_cells"):
            rows.append(("", f"{_s_facts['sequential_cells']} sequential", "flip-flops", "synth"))
        _per = _p_facts.get("clock_period_ps") or _w_facts.get("clock_period_ps")
        _per_src = "pnr" if _p_facts.get("clock_period_ps") else "power"
        _tim = []
        if _per:
            _tim.append((f"{_per} ps target", _period_ns(_per), _per_src))
        if _p_facts.get("setup_slack_ns"):
            _wns = _p_facts["setup_slack_ns"]
            _tim.append((f"{_wns} ns setup slack",
                         f"{'MET' if not _wns.startswith('-') else '**VIOLATED**'}, post-route", "pnr"))
        if _p_facts.get("fmax_mhz"):
            _tim.append((f"{_p_facts['fmax_mhz']} MHz",
                         f"fmax, post-route — {fmax_said(_p_facts, 'pnr')}", "pnr"))
        if _s_facts.get("fmax_mhz") and _s_facts.get("wns_ns") not in (None, "", "—"):
            _tim.append((f"{_s_facts['fmax_mhz']} MHz",
                         "fmax, mapped, pre-layout — nothing buffered; "
                         + fmax_said(_s_facts, "synth"), "synth"))
        for i_, (v_, n_, src_) in enumerate(_tim):
            rows.append(("**Timing**" if i_ == 0 else "", v_, n_, src_))
        # Latency, from whichever artifact measured it last — the routed netlist
        # is the one to quote when it exists, because a latency is a property of
        # the hardware and the later artifact is the more real one. It is the
        # same number on all three today; it would stop being so the moment a
        # retiming or a pipeline stage landed, which is the case this prefers.
        _lat, _lat_from = None, ""
        for _st in ("conform-pnr", "conform-synth", "conform-rtl"):
            _tal = stimulus_by_stage.get(_st) or {}
            if _tal.get("latency_cycles") is not None:
                _lat, _lat_from = _tal["latency_cycles"], _st
                break
        if _lat is not None:
            rows.append(("**Latency**", f"{_lat} cycle{'' if _lat == 1 else 's'}",
                         f"input to output, measured on `{_lat_from}`", _lat_from))
            if _per:
                try:
                    rows.append(("", f"{float(_per) * _lat / 1000:.2f} ns",
                                 f"{_lat} x {_per} ps, at the target period", _lat_from))
                except (TypeError, ValueError):
                    pass
        if _w_facts.get("total_w"):
            _meas = _w_facts.get("activity") == "simulated"
            _cov = _coverage(_w_facts) if _meas else None
            _said = ("from a simulated trace" if _meas
                     else "**tool default activity — not a measurement**")
            if _cov is not None:
                _said += (f" seeding {_cov[0]:.0f} % of the netlist's "
                          f"{thin(_cov[2])} pins")
            rows.append(("**Power**", f"{_watts(_w_facts['total_w'])} total", _said, "power"))
            for _k, _lab in (("internal_w", "internal"), ("switching_w", "switching"),
                             ("leakage_w", "leakage")):
                if _w_facts.get(_k):
                    rows.append(("", f"{_watts(_w_facts[_k])} {_lab}", "", "power"))
        elif "power" in {s_ for s_, _, _ in stages}:
            rows.append(("**Power**", "not measured",
                         "the `power` stage did not produce a figure in this run", ""))
        rows += ld.objective(_p_facts, _w_facts)
        A("| | | | From |")
        A("| --- | --- | --- | --- |")
        _prev = None
        for lab_, v_, n_, src_ in rows:
            _cells = [lab_, v_, n_, source_cell(src_, state, out_of_sync, tech, name)
                      if src_ != _prev else ""]
            A("|" + "|".join(f" {c_} " if c_ else " " for c_ in _cells) + "|")
            _prev = src_
        A("")
        _fn = fmax_note(_s_facts, _p_facts)
        if _fn:
            A(_fn)
            A("")
        A("Area and timing are post-route where a post-route number exists; the mapped "
          "figures beside them are a pre-layout bound, not a second opinion. Latency is "
          "measured out of the block — one sample into an idle chain, counting cycles to "
          "the result — rather than taken from the clause that requires it, so a design "
          "whose latency changed would report the new number here. Power is annotated "
          "from a recorded trace of this design's own stimulus — see the `power` stage "
          "below for what was driven.")
        A("")

    # ---------------------------------------------------------------- stimulus
    # The question the table above cannot answer. Every row of it says whether a
    # stage passed; none of them says how much was put through the design to earn
    # the word. A suite of ninety-six tests and a suite of ninety-six tests that
    # drives six and a half million compared results print the same "✅ ok".
    if stimulus_rows:
        A("# What it was driven with")
        A("")
        A("| Stage | Compared against | Subject | Compared | Matched | Success | What was driven |")
        A("| --- | --- | --- | --: | --: | --: | --- |")
        for _stage, t in stimulus_rows:
            ctx = ", ".join(f"{thin(t[k])} {k}" for k in STIMULUS_CONTEXT if t.get(k))
            if t["oracle"] == "unbanded":
                matched, success = "—", "no band"
            else:
                mark = "" if t["matched"] == t["compared"] else "❌ "
                matched = thin(t["matched"])
                success = f"{mark}{stimulus_pct(t['compared'], t['matched'])} %"
            A(f"| `{_stage}` | {ORACLE_KINDS.get(t['oracle'], t['oracle'])} | "
              f"{t.get('subject', design)} | {thin(t['compared'])} | "
              f"{matched} | {success} | {ctx or '—'} |")
        # One subtotal per oracle kind, never one grand total across them. Two
        # lowerings of one MLIR agreeing is not the same evidence as a design
        # agreeing with a model written apart from it, and a single number would
        # be the report deciding they are.
        for kind, blurb in ORACLE_KINDS.items() if len(stimulus_rows) > 1 else ():
            rows_k = [t for _, t in stimulus_rows if t["oracle"] == kind]
            if not rows_k or kind == "unbanded":
                continue
            c_k = sum(t["compared"] for t in rows_k)
            m_k = sum(t["matched"] for t in rows_k)
            A(f"| **total** | **{blurb}** | | **{thin(c_k)}** | **{thin(m_k)}** | "
              f"**{stimulus_pct(c_k, m_k)} %** | |")
        A("")
        # What "Compared", "Compared against" and "Subject" mean, and why a stage
        # with no tally is absent rather than zero, is the reading guide's.

    # ---------------------------------------------------------------- figure
    # ---------------------------------------------------------------- bounds
    # Every bound of the class, held or not: a bound that is not on the page
    # cannot be told from one nobody checked (HAR-BND-001).
    if bounds:
        A("## Physical bounds")
        A("")
        A("What each quoted figure cannot be, whatever the stage measured: "
          "`docs/ndf-harness/20-behavior/bounds.md`, checked by `scripts/bounds.py`.")
        A("")
        A("| Clause | Stage | Bound | Verdict | What was compared |")
        A("| --- | --- | --- | :-: | --- |")
        for r_ in bounds:
            A(f"| {r_.clause} | `{r_.stage}` | {r_.figure} | {BOUND_MARK.get(r_.verdict, r_.verdict)} "
              f"| {r_.said} |")
        A("")

    # A stage no run has recorded draws no box: the figure is of files, and it
    # wrote none.
    statuses = {s: st for s, st, _ in stages if st != "never-ran"}
    A("## What each stage reads and writes")
    A("")
    # The figure is written as its own `.svg` and referenced, not pasted into the
    # page as inline `<svg>` markup. Inline SVG survives a browser and nothing else:
    # GitHub strips it out of Markdown, and every renderer that is not a browser --
    # a PDF export, an offline viewer, whatever the reader pastes it into -- drops
    # the element and leaves the caption sitting alone under a hole. An `<img>` is
    # the one form all of them treat as a picture, and `build_report.py` inlines it
    # as a `data:` URI, so the HTML stays a single self-contained file either way.
    svg = ld.graph(statuses, sync)
    if svg is None:
        A("<figure>")
        A("<p>No stage in this run produces a file.</p>")
    else:
        A('<figure class="figure-wide">')
        assets[f"logs/flow-graph{tag}.svg"] = svg + "\n"
        # No width attribute: the `.svg` carries its own width/height, so the image
        # has an intrinsic size and the stylesheet's `max-width:100%` scales it down
        # to fit without ever blowing it up past the size it was laid out for.
        A(f'<img src="logs/flow-graph{tag}.svg" alt="{GRAPH_ALT}" />')
    top = meta.get("design_top", "top")
    # Which boxes this run actually drew — the same filter the figure used, asked
    # again so the caption can only describe what is above it.
    drawn_boxes = set(graph_for(meta, statuses)[0])
    # What a box, an arrow, a colour and each box's note mean is the same in
    # every report, and is the reading guide's. The caption keeps what is true of
    # this design: where its files are, which of the two synthesis paths its GDS
    # came from (opposite claims about the same box), and what is left out.
    cap = (f"<figcaption>Figure 1 — File dependencies across <code>{design}</code>'s flow, "
           f"generated files under <code>{meta.get('design_build', 'build')}/</code>: each "
           "box is a file, under the stage that wrote it, with arrows from what that stage "
           "read, coloured by how it went"
           + ("; an input that changed after its reader ran is dashed red" if out_of_sync else "")
           + ".")
    if "gds" in drawn_boxes:
        cap += " " + GDS_PATH["vendored" if "synthv" in drawn_boxes else "pycircuit"]
    _absent = (["n/a"] if na else []) + (["unserved"] if unserved else [])
    if _absent:
        cap += (f" {' and '.join(_absent).capitalize()} stages are absent, not dashed"
                + (" — an unserved one is still owed." if unserved else "."))
    cap = cap.replace("{top}", top)
    A(cap + "</figcaption>")
    A("</figure>")
    A("")

    # ---------------------------------------------------------------- detail
    A("# Stage detail")
    A("")
    for s, st, sec in stages:
        # An n/a stage has nothing to detail; its reason is under the stage table.
        if st == "n/a":
            continue
        lines = ld.stage_log(s)
        _row = state.get(s, {})
        _by = ("" if not _row or st in ("running", "pending") else
               f", {_row.get('ran_at', '')}, "
               + ("this run" if _row.get("run") == name else f"run `{_row.get('run', '?')}`"))
        _c = ("" if not _row or st in ("running", "pending") or not _row.get("cpu_s") else
              f", {_cpu_cell(_row.get('cpu_s', ''))} CPU, peak RSS {_rss_cell(_row.get('rss_kib', ''))}")
        A(f"## `{s}` — {st} ({sec} s{_c}{_by})")
        A("")
        if s in out_of_sync and st not in ("running", "pending", "never-ran"):
            A(f"**Out of sync:** {out_of_sync[s]}. What follows describes the inputs this "
              "stage had when it last ran, not the ones on disk now.")
            A("")
        if st == "unserved":
            A(f"Owed by `{design}` and not served by this repository: "
              f"{na_why.get(s, 'see its manifest')} (`designs/{design}/design.yaml`). "
              "A gap, not an exemption — no harness role it consumes is excused by it.")
            A("")
            continue
        # A stage the run never reached. It has no log, so everything below would
        # find nothing and print "No output captured." -- which is what a stage
        # that ran and said nothing prints, and these two are not the same claim.
        if st == "not-run":
            A(f"Never ran: {no_verdict_why.get(s) or stopped or 'the run was stopped before this stage'}. "
              "This report makes no claim about it in either direction.")
            A("")
            continue
        if st == "never-ran":
            A(f"The manifest says this stage applies to `{design}`, and no run has "
              "recorded it. This report makes no claim about it in either direction. "
              f"To run it: `scripts/flow.sh --design {design} {s}`.")
            A("")
            continue
        # A stage this run skipped because what it writes was already current.
        # Its log is the one line flow.sh wrote saying so, so the branches below
        # would find no numbers in it and print "No output captured." -- which is
        # what a stage that RAN and said nothing prints, and the two are not the
        # same claim. The numbers this report does quote for such a stage come
        # from its artifacts, which are on disk and which `--reuse` measured;
        # this section is where the measurement itself is stated.
        if st == "reused":
            A(f"Not run by this run: {reuse_why.get(s, 'its outputs were already current')}. "
              f"`--reuse` compared what `{s}` writes against every file `harness.yaml` says "
              "it is made from and found nothing newer, so the flow skipped it and read what "
              "was there. Anything quoted from it elsewhere in this report is as old as that "
              f"date. To measure it again: `scripts/flow.sh --design {design} {s}`.")
            A("")
            continue
        # The run has not got here. Its log either does not exist or is being
        # written right now, so quoting it would show a stage mid-sentence and
        # label the fragment a result.
        if st in ("running", "pending"):
            A("Running now — this report was written as this stage started, so its "
              "result is not in it."
              if st == "running" else
              "Not reached yet. This run is still going; re-read this report when "
              "it has finished.")
            A("")
            continue
        if st == "MISSING":
            cmd, why = missing_block(lines)
            A("The call that belongs here:")
            A("")
            A("```text")
            A(cmd or "(no command recorded)")
            A("```")
            A("")
            if why:
                A("Why it cannot be made:")
                A("")
                for w in why:
                    A(f"- {w}")
                A("")
            continue
        cmds = commands(lines)
        if cmds:
            A("```sh")
            for c in cmds:
                A(c)
            A("```")
            A("")
        # `synth` is the one stage whose result is a set of NUMBERS rather than a
        # verdict, and they are already written down with their caveats. Render
        # those; the console lines that survive the evidence filter here are a
        # warning about a missing SDC and a note that a CHECK pass was clean.
        if s == "synth" and synth_rows:
            for row in synth_rows:
                A(row)
            continue
        if s == "pnr" and pnr_rows:
            for row in pnr_rows:
                A(row)
            continue
        # The one line this stage prints is three numbers, and a reader cannot act
        # on any of them: not which rules produced them, not whether each is at
        # its budget, not which clause to go and open. The block says all three
        # from the file the stage already wrote.
        if s == "spec" and spec_rows:
            for row in spec_rows:
                A(row)
            continue
        # Same reason again, plus one of its own: the console prints a count of
        # verdicts, and a count cannot say which rows stand alone and which are
        # conditional on a child's row.
        if s == "lec" and lec_rows:
            for row in lec_rows:
                A(row)
            continue
        # And once more for `signoff`: three independent verdicts, one of which is
        # permanently unavailable on this platform, is not something a console tail
        # can render without dropping one of the three.
        if s == "signoff" and signoff_rows:
            for row in signoff_rows:
                A(row)
            continue
        # And `power`, for `pnr`'s reason plus one of its own: the figure is
        # meaningless without the activity it was annotated from, and a console
        # tail shows the watts and drops the trace.
        if s == "power" and power_rows:
            for row in power_rows:
                A(row)
            continue
        # `deps` resolved the tools, and the table of them is the run's: under
        # *Provenance of the latest run* when this row is the latest run's, in its
        # own record when it is an earlier one's. Its log lines would be the same
        # table again, less legible; only what it warned about is kept here.
        if s == "deps" and record_meta("deps")[1]:
            _rid = _row.get("run", "")
            A("The tools this run resolved — version, path, pin, and the stages that run "
              "each — are the table under **Tools** in *Provenance of the latest run*, below."
              if not _rid or _rid == name else
              f"The tools that run resolved are in its record, `logs/runs/{_rid}/tools.tsv`; "
              "the table under **Tools** in *Provenance of the latest run* is the latest run's.")
            A("")
            _warn = [l_ for l_ in lines if "warn" in l_.lower() or "not found" in l_.lower()]
            if _warn:
                A("```text")
                for l_ in _warn[:14]:
                    A(l_)
                A("```")
                A("")
            continue
        ev = evidence(lines)
        if ev:
            A("```text")
            for e in ev:
                A(e)
            A("```")
            A("")
        # A killed stage is the one a reader of a stopped run came for, and
        # evidence() is the wrong filter for it: it keeps lines that carry a
        # number or a verdict, and a stage cut off mid-measurement has neither --
        # `signoff` announced its GDS, its netlist and the DRC it was about to
        # run, and every one of those lines was dropped, leaving "No output
        # captured." over a log that says exactly how far it got. The tail is the
        # answer to "where did it stop", so print it verbatim.
        elif st == "KILLED":
            A(f"Cut off mid-measurement: {no_verdict_why.get(s) or stopped or 'the run was stopped'}. "
              "No verdict — the stage neither passed nor failed. Its log as far as it got:")
            A("")
            tail = [l.rstrip() for l in lines if l.strip()][-14:]
            if tail:
                A("```text")
                for l in tail:
                    A(l)
                A("```")
            else:
                A("The stage was stopped before it wrote anything.")
            A("")
        # A FAIL is the other stage a reader came for, and evidence() misses it
        # the same way whenever the failing line is a word it has no pattern
        # for: `params` exits 1 on "UNTRIAGED clauses: D-0012" and printed "No
        # output captured." over a log that names the clause. "No output" is a
        # claim about the log, so it is only made when the log is empty. A
        # PARTIAL is the same case: xiangshan's `pnr` printed "No output
        # captured." over the 6 KB block-by-block report that is its whole answer.
        elif st in ("FAIL", "PARTIAL") and (tail := [l.rstrip() for l in lines
                                        if l.strip() and not l.strip().startswith("$ ")][-14:]):
            A("No line matched the report's evidence filter. The end of the stage's log:")
            A("")
            A("```text")
            for l in tail:
                A(l)
            A("```")
            A("")
        else:
            A("No output captured.")
            A("")

    # ---------------------------------------------------------------- gap
    if miss:
        A("# The gap to GDS")
        A("")
        A("In flow order, what is still owed:")
        A("")
        for m in miss:
            cmd, why = missing_block(ld.stage_log(m))
            first = why[0] if why else "not implemented"
            A(f"1. **`{m}`** — `{cmd}`: {first}")
        A("")

    # ---------------------------------------------------------------- provenance
    A("# Provenance of the latest run")
    A("")
    A("| Item | Value |")
    A("| --- | --- |")
    order = [
        ("design", "Design"), ("design_title", "Design title"),
        ("design_ndf", "NDF tree"), ("design_rtl", "HDL source"),
        # Which front end built it: empty in records from before TODO #168b,
        # which were all pyCircuit; `spire` for a `--hdl spire` run.
        ("design_hdl", "Front end"), ("design_reset", "Reset style (Spire)"),
        ("design_top", "Top module"), ("design_build", "Build root"),
        # Between the build root and the commit, because that is what it is: the
        # directory under it these numbers came out of, and the clock they are
        # against. A report whose P&R evidence is not `base` has to say so
        # somewhere a reader checking provenance will look.
        ("pnr_variant", "P&R variant"), ("clock_ns", "Clock measured (ns)"),
        ("branch", "Branch"), ("commit", "Commit"), ("dirty", "Uncommitted changes"),
        ("patchid", "Patch id"), ("patch", "Patch file"),
        # Only present on a run whose two snapshots disagreed, and then it is
        # the row that turns "no number here is attributable" into something a
        # reader can act on. It carries its own Markdown — the generic cell
        # below would wrap "(+37 more)" in backticks and then truncate it away.
        ("moved_paths", "Paths that changed during the run"),
        ("pycircuit_root", "pyCircuit checkout"), ("pycircuit_rev", "pyCircuit revision"),
        ("pycircuit_pin", "pyCircuit gitlink (pin)"), ("pycircuit_version", "pyCircuit version"), ("pycc", "pyCircuit compiler"),
        ("spire_root", "Spire checkout"), ("spire_rev", "Spire revision"),
        ("spire_pin", "Spire gitlink (pin)"), ("spire_python", "Spire interpreter"),
        ("orfs", "ORFS checkout"), ("orfs_pin", "ORFS gitlink (pin)"),
        ("isa", "isa submodule"), ("python", "Python"),
        ("yosys", "yosys on PATH (impl-gate, rtl)"),
        ("yosys_flow", "yosys of synth, lec, pnr, signoff (YOSYS_EXE)"),
        ("verilator", "verilator"), ("gpp", "g++"), ("cmake", "cmake"),
        ("pandoc", "pandoc"),
        ("host", "Host"), ("kernel", "Kernel"), ("date", "Run at (UTC)"),
        ("trace", "check-backends trace"), ("cycles", "check-backends cycles"),
        ("sweep_cycles", "sweep cycle cap"), ("sweep_traces", "sweep traces"),
    ]
    # A run with a tool table states its tools once, there, below: the rows here
    # are the same facts from PATH, which is not what every stage ran -- Yosys
    # 0.51 where synth ran 0.63. A run from before the table keeps its rows, and
    # its `yosys` row (CLI-FLOW-002: the one on PATH) says which Yosys it was.
    # A run since D-0031 also records `yosys_flow`, the YOSYS_EXE the measuring
    # stages ran; only a run without it needs the row to say what is missing.
    TOOL_KEYS = {"pycircuit_root", "pycircuit_rev", "pycircuit_pin", "pycircuit_version",
                 "pycc", "spire_root", "spire_rev", "spire_pin", "spire_python", "orfs",
                 "orfs_pin", "python", "yosys", "yosys_flow", "verilator", "gpp", "cmake",
                 "pandoc"}
    if not tools and meta.get("yosys") and not meta.get("yosys_flow"):
        order = [(k, "yosys on PATH — synth, lec and pnr run YOSYS_EXE, which this "
                     "run did not record" if k == "yosys" else lab)
                 for k, lab in order]
    for key, label in order:
        if tools and key in TOOL_KEYS:
            continue
        val = meta.get(key, "")
        if key == "moved_paths":
            if moved_cell:
                A(f"| {label} | {moved_cell} |")
            continue
        if not val and key in ("design_rtl", "design_top"):
            val = "— none declared; this design is a specification"
        if val:
            if len(val) > 110:
                val = val[:107] + "…"
            A(f"| {label} | `{val}` |")
    A("")
    # Both are abbreviated hashes, and not always to the same length: `1afc298a`
    # against the pin `1afc298` is one commit, and the warning fired on it.
    # (`_tool`, not `name`: that is this run's record name, which "Recent runs"
    # below still needs to mark this run's row.)
    for _tool, key, var in (("pyCircuit", "pycircuit", "PYCIRCUIT_ROOT"),
                            ("Spire", "spire", "SPIRE_ROOT")):
        rev, pin = meta.get(f"{key}_rev", ""), meta.get(f"{key}_pin", "")
        if rev and pin and not (rev.startswith(pin) or pin.startswith(rev)):
            A(
                f"> The flow ran against {_tool} `{rev}`, **not** the pinned "
                f"`{pin}`: `{var}` (or `hdl/scripts/local.env`) points "
                "elsewhere. That is the supported override, but every number here belongs to the "
                "checkout named above."
            )
            A("")

    if tools:
        A("## Tools")
        A("")
        A(tools_table(tools, state, name, meta, record_meta))
        A("")

    # ---------------------------------------------------------------- caveats
    # What a green `check-backends`, `sweep` or `lec` row does and does not
    # establish is the same for every design and is the reading guide's. The
    # numbers this section used to repeat are the `coverage` row's headline and
    # the provenance table's sweep rows.

    # ---------------------------------------------------------------- repro
    # ------------------------------------------------------------------ history
    hist = ld.hist
    if hist:
        A("# Recent runs")
        A("")
        A("| # | Date (UTC) | Invocation | Tree | Host |")
        # (Dash counts are pandoc's relative column widths for a wide table.)
        A("| -: | ---------- | ------------------------------ | -------- | ----- |")
        for i_, h in enumerate(hist, 1):
            _tree = f"`{h['commit']}`" + (f" + `{h['patchid']}`" if h["patchid"] else "")
            _inv = h["invocation"].replace("|", "\\|")
            _rec = f" · [record]({h['href']})" if h.get("href") else ""
            A(f"| {i_} | {_hm(h['date'])}{' · this run' if h['name'] == name else _rec} | "
              f"`{_inv}` | {_tree} | {h['host'] or '—'} |")
        A("")
        L.extend(run_grid(hist, list(_pos)))
        A("")
    A("# Reproducing the latest run")
    A("")
    A("```sh")
    if dirty:
        A(f"git checkout {meta.get('commit', '<sha>')}")
        A(f"git apply {meta.get('patch', 'patches/<id>.patch')}")
    else:
        A(f"git checkout {meta.get('commit', '<sha>')}")
    A(f"{meta.get('invocation', 'scripts/flow.sh')}")
    A("```")
    A("")
    A(f"Each stage's latest log is `logs/<stage>.log` beside this file; the latest "
      f"run's working directory, with every intermediate it kept, is `{run_dir}`.")
    A("")
    return L, assets


def write_board(out_dir: Path, status_name: str, lines: list[str], assets: dict[str, str],
                build_html: bool = True) -> int:
    """Write what `render` made: its files, the Markdown, and the HTML built from it."""
    for rel_, text_ in assets.items():
        p_ = out_dir / rel_
        p_.parent.mkdir(parents=True, exist_ok=True)
        p_.write_text(text_, encoding="utf-8")
    # Through a temporary name and a rename, so a reader opening the file while
    # a run rewrites it after each stage never sees half of it.
    md = out_dir / f"{status_name}.md"
    _tmp = out_dir / f".{status_name}.md.tmp"
    _tmp.write_text("\n".join(lines) + "\n")
    _tmp.replace(md)
    print(f"[flow-report] wrote {md}")

    if not build_html:
        return 0
    builder = Path(__file__).resolve().parent / "build_report.py"
    if not builder.is_file():
        print(f"[flow-report] {builder} missing — HTML not built", file=sys.stderr)
        return 0
    html_ = out_dir / f"{status_name}.html"
    _tmp_html = out_dir / f".{status_name}.html.tmp"
    r = subprocess.run([sys.executable, str(builder), "--md", str(md), "--out", str(_tmp_html)])
    if r.returncode == 0 and _tmp_html.is_file():
        _tmp_html.replace(html_)
    if r.returncode != 0:
        print("[flow-report] pandoc build failed — the Markdown is still there", file=sys.stderr)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, default=None,
                    help="default: the board flow.sh wrote the run into, from its meta.tsv -- "
                         "designs/<design>/reports/status, or <design_build>/reports/status "
                         "for a run built under another root (--hdl, --build)")
    ap.add_argument("--no-html", action="store_true")
    ap.add_argument("--repo", type=Path, default=None,
                    help="the checkout whose build root the files are in, when it is not "
                         "the one the run recorded — a run pulled from the cluster "
                         "(scripts/slurm/pull.sh) names the cluster's path")
    args = ap.parse_args()

    ld = load(args.run_dir, args.out_dir, args.repo)
    if ld is None:
        print("[flow-report] no run.tsv — nothing to render", file=sys.stderr)
        return 1
    dv = derive(ld)
    lines, assets = render(ld, dv)
    return write_board(ld.out_dir, dv.status_name, lines, assets, build_html=not args.no_html)


if __name__ == "__main__":
    raise SystemExit(main())
