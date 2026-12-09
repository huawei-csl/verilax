#!/usr/bin/env python3
"""Physical bounds on the figures the status board quotes.

    scripts/bounds.py --build designs/fir/build --class dataflow [--variant base]

A number a stage writes can be wrong in ways its own stage never notices: a
speedup above the core count, an area below the macros it contains, a total
power below its own leakage, an fmax faster than the cells on its critical path
can switch. Each of those is impossible, not merely unlikely, so the report
checks every figure it quotes against the bound physics puts on it, and a
broken bound fails the stage that wrote the figure. The bounds are clauses of
the harness's own NDF tree, `docs/ndf-harness/20-behavior/bounds.md`
(HAR-BND-*); `BOUNDS` below names the clause each check implements, and
`scripts/tests/test_bounds.py` holds the two to each other both ways.

A bound whose evidence is missing is `unchecked`, with the reason, never
`held`: no evidence is never a pass. A bound with no figure to check (no stage
of this design wrote one) is `n/a`.

`flow_report.py` loads this file by path and calls `check()`; run on its own it
prints one line per bound and exits 1 when one is broken.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

HELD, BROKEN, UNCHECKED, NA = "held", "BROKEN", "unchecked", "n/a"

# What the report writes into a stage's `why` when a bound overrides its verdict,
# and how it finds the verdict flow.sh gave, to restore it once the bound holds.
MARK = "physical bound broken —"
WAS = re.compile(r"\[flow\.sh said (\S+)\]$")

# The tolerance a comparison allows for the rounding of the printed figures it
# reads, relative to the bound (HAR-BND-001). A figure printed to three
# significant digits is good to 0.5 %; nothing here is checked tighter than
# its own print. Counts (speedup against cores, matched against compared) are
# exact.
REL_TOL = 0.005


@dataclass
class Result:
    clause: str          # the HAR-BND-* clause the check implements
    stage: str           # the stage that wrote the figure
    figure: str          # what was checked, in the board's words
    verdict: str         # held | BROKEN | unchecked | n/a
    said: str            # the numbers, or why there are none
    evidence: list[str] = field(default_factory=list)  # files read


def facts_of(path: Path) -> dict[str, str]:
    """A stage record's `key<TAB>value` lines (area.txt, pnr.txt, power.txt)."""
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for line in path.read_text(errors="replace").splitlines():
        if line.startswith("#") or "\t" not in line:
            continue
        k, _, rest = line.partition("\t")
        out.setdefault(k, rest.split("\t")[0])
    return out


def num(facts: dict, key: str) -> float | None:
    try:
        return float(str(facts.get(key, "")).rstrip("%"))
    except ValueError:
        return None


def _decimals(text: str) -> int:
    t = str(text).strip().lstrip("-+")
    return len(t.split(".", 1)[1]) if "." in t else 0


def _rel(a: float, b: float) -> float:
    return REL_TOL * max(abs(a), abs(b))


# ---------------------------------------------------------------- HAR-BND-002 area

LEF_MACRO = re.compile(r"^\s*MACRO\s+(\S+)")
LEF_CLASS = re.compile(r"^\s*CLASS\s+(\S+)")
LEF_SIZE = re.compile(r"^\s*SIZE\s+([0-9.eE+-]+)\s+BY\s+([0-9.eE+-]+)")


def lef_blocks(paths: list[Path]) -> dict[str, float]:
    """{macro name: footprint µm²} of every CLASS BLOCK macro in these LEFs."""
    out: dict[str, float] = {}
    for p in paths:
        name = cls = None
        size = None
        for line in p.read_text(errors="replace").splitlines():
            if m := LEF_MACRO.match(line):
                name, cls, size = m.group(1), None, None
            elif name and (m := LEF_CLASS.match(line)) and cls is None:
                cls = m.group(1)
            elif name and (m := LEF_SIZE.match(line)):
                size = float(m.group(1)) * float(m.group(2))
            elif name and line.strip() == f"END {name}":
                if cls == "BLOCK" and size is not None:
                    out[name] = size
                name = None
    return out


def macro_lefs(design_dir: Path | None, build: Path) -> list[Path]:
    """The LEFs a design brings for its hard macros: its own `pnr/` tree and its
    build's `pnr/lef/`. The platform's LEFs are standard cells, never blocks."""
    out: list[Path] = []
    if design_dir and (design_dir / "pnr").is_dir():
        out += sorted((design_dir / "pnr").rglob("*.lef"))
    if (build / "pnr" / "lef").is_dir():
        out += sorted((build / "pnr" / "lef").glob("*.lef"))
    return out


def count_instances(netlist: Path, masters: set[str], cache: Path | None) -> dict[str, int]:
    """Instances of each master in a structural Verilog netlist.

    A routed SoC's netlist is 100+ MB and the report renders before and after
    every stage, so the count is cached against the netlist's size and mtime.
    """
    st = netlist.stat()
    key = {"path": str(netlist), "size": st.st_size, "mtime": st.st_mtime,
           "masters": sorted(masters)}
    if cache and cache.is_file():
        try:
            got = json.loads(cache.read_text())
            if got.get("key") == key:
                return got["counts"]
        except (ValueError, KeyError):
            pass
    counts = {m: 0 for m in masters}
    with netlist.open(errors="replace") as f:
        for line in f:
            tok = line.split(None, 1)
            if tok and tok[0] in counts:
                counts[tok[0]] += 1
    if cache:
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps({"key": key, "counts": counts}))
        except OSError:
            pass
    return counts


def bnd_area(ctx: "Ctx") -> list[Result]:
    out = []
    s = ctx.synth
    if s:
        area, seq = num(s, "area_um2"), num(s, "sequential_area_um2")
        if area is None:
            out.append(Result("HAR-BND-002", "synth", "cell area ≥ its sequential part",
                              UNCHECKED, "area.txt has no area_um2", [str(ctx.area_txt)]))
        elif area <= 0:
            out.append(Result("HAR-BND-002", "synth", "cell area > 0", BROKEN,
                              f"area_um2 {area:g} µm² for {s.get('cells', '?')} cells",
                              [str(ctx.area_txt)]))
        elif seq is None:
            out.append(Result("HAR-BND-002", "synth", "cell area ≥ its sequential part",
                              UNCHECKED, "area.txt has no sequential_area_um2", [str(ctx.area_txt)]))
        else:
            v = HELD if area + _rel(area, seq) >= seq >= 0 else BROKEN
            out.append(Result("HAR-BND-002", "synth", "cell area ≥ its sequential part", v,
                              f"{area:,.2f} µm² against {seq:,.2f} µm² sequential",
                              [str(ctx.area_txt)]))
    p = ctx.pnr
    if p:
        area = num(p, "design_area_um2")
        lefs = macro_lefs(ctx.design_dir, ctx.build)
        blocks = lef_blocks(lefs)
        ev = [str(ctx.pnr_txt)] + [str(x) for x in lefs]
        if area is None:
            out.append(Result("HAR-BND-002", "pnr", "design area ≥ its hard macros", UNCHECKED,
                              "pnr.txt has no design_area_um2", ev))
        elif not blocks:
            v = HELD if area > 0 else BROKEN
            out.append(Result("HAR-BND-002", "pnr", "design area ≥ its hard macros", v,
                              f"{area:,.0f} µm²; the design brings no CLASS BLOCK LEF, "
                              f"so its macros sum to 0", ev))
        else:
            netlist = ctx.results / "6_final.v" if ctx.results else None
            if not netlist or not netlist.is_file():
                out.append(Result("HAR-BND-002", "pnr", "design area ≥ its hard macros",
                                  UNCHECKED, f"{len(blocks)} macro LEF(s) but no routed netlist "
                                  f"(6_final.v) to count their instances in", ev))
            else:
                cache = ctx.cache_dir / f"macro-count{ctx.tag}.json" if ctx.cache_dir else None
                counts = count_instances(netlist, set(blocks), cache)
                total = sum(blocks[m] * n for m, n in counts.items())
                n = sum(counts.values())
                v = HELD if area + _rel(area, total) >= total else BROKEN
                out.append(Result("HAR-BND-002", "pnr", "design area ≥ its hard macros", v,
                                  f"{area:,.0f} µm² against {n} macro instance(s) of "
                                  f"{sum(1 for c in counts.values() if c)} LEF master(s) "
                                  f"summing {total:,.0f} µm²", ev + [str(netlist)]))
    return out


# ---------------------------------------------------------------- HAR-BND-003 power

def bnd_power(ctx: "Ctx") -> list[Result]:
    w = ctx.power
    if not w:
        return []
    ev = [str(ctx.power_txt)]
    parts = {k: num(w, f"{k}_w") for k in ("internal", "switching", "leakage", "total")}
    if any(v is None for v in parts.values()):
        miss = ", ".join(f"{k}_w" for k, v in parts.items() if v is None)
        return [Result("HAR-BND-003", "power", "total power ≥ leakage", UNCHECKED,
                       f"power.txt has no {miss}", ev)]
    out = []
    neg = [k for k, v in parts.items() if v < 0]
    tot, leak = parts["total"], parts["leakage"]
    out.append(Result("HAR-BND-003", "power", "total power ≥ leakage ≥ 0",
                      BROKEN if neg or tot + _rel(tot, leak) < leak else HELD,
                      (f"negative {', '.join(neg)}; " if neg else "")
                      + f"total {tot:.3g} W against leakage {leak:.3g} W", ev))
    s = parts["internal"] + parts["switching"] + parts["leakage"]
    out.append(Result("HAR-BND-003", "power", "total = internal + switching + leakage",
                      HELD if abs(s - tot) <= max(_rel(s, tot) * 2, 1e-15) else BROKEN,
                      f"{parts['internal']:.3g} + {parts['switching']:.3g} + "
                      f"{parts['leakage']:.3g} = {s:.3g} W against total {tot:.3g} W", ev))
    groups = []
    for line in ctx.power_txt.read_text(errors="replace").splitlines():
        if line.startswith("group_"):
            cols = line.split("\t")
            try:
                groups.append((cols[0][6:], float(cols[-1])))
            except (ValueError, IndexError):
                pass
    if groups:
        g = sum(v for _, v in groups)
        out.append(Result("HAR-BND-003", "power", "the groups sum to the total",
                          HELD if abs(g - tot) <= max(_rel(g, tot) * 2, 1e-15)
                          and all(v >= 0 for _, v in groups) else BROKEN,
                          f"{len(groups)} groups sum to {g:.3g} W against total {tot:.3g} W", ev))
    return out


# ---------------------------------------------------------------- HAR-BND-004 period

@dataclass
class Path_:
    arrival: float       # data arrival time
    wires: float         # the wire (net) delays inside it
    required: float      # data required time
    edge: float          # the capture clock edge's time
    cells: int           # cell arcs on the data path, launch flop's clock-to-Q included


def read_max_path(path: Path) -> Path_ | None:
    """The first `Path Type: max` path of an OpenSTA `report_checks`, split into
    what its cells and its wires contribute.

    In OpenSTA's layout a pin row that follows a `(net)` row carries that net's
    wire delay; every other pin row's delay is a cell arc (or, on the clock
    lines, an ideal or external delay that is neither). A report printed
    without `-fields {net}` has no wire rows, and every arc is a cell's: that
    is the synthesis report, which has no wires to model.
    """
    if not path.is_file():
        return None
    lines = path.read_text(errors="replace").splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if l.strip() == "Path Type: max")
    except StopIteration:
        return None
    arrival = required = edge = None
    wires, cells, after_net, phase = 0.0, 0, False, "arrival"
    pin = re.compile(r"^\s*(?:\S+\s+){0,3}(-?[0-9.]+)\s+(-?[0-9.]+)\s+[v^]\s+\S+\s+\(")
    for line in lines[start:]:
        s = line.strip()
        if s.endswith("data arrival time") and phase == "arrival":
            arrival = float(s.split()[0])
            phase = "required"
            continue
        if phase == "required":
            if edge is None and re.search(r"clock \S+ \((rise|fall) edge\)$", s):
                edge = float(s.split()[-5])
            if s.endswith("data required time"):
                required = float(s.split()[0])
                break
            continue
        if s.endswith("(net)"):
            after_net = True
            continue
        m = pin.match(line)
        if m:
            d = float(m.group(1))
            if after_net:
                wires += d
            elif "/" in s.split("(")[0] and d != 0.0:
                cells += 1
            after_net = False
    if arrival is None or required is None or edge is None:
        return None
    return Path_(arrival, wires, required, edge, cells)


def _period_bound(stage: str, facts: dict, rpt: Path, src: Path, slack_key: str) -> Result:
    fig = "claimed period ≥ its critical path's cells"
    fmax, period_ps = num(facts, "fmax_mhz"), num(facts, "clock_period_ps")
    ev = [str(src), str(rpt)]
    if fmax is None or fmax <= 0:
        return Result("HAR-BND-004", stage, fig, UNCHECKED if fmax is None else BROKEN,
                      "no fmax_mhz" if fmax is None else f"fmax {fmax:g} MHz", ev)
    p = read_max_path(rpt)
    if p is None:
        return Result("HAR-BND-004", stage, fig, UNCHECKED,
                      f"no max path with arrival and required time in {rpt.name}", ev)
    # The report's own unit: its capture edge is one clock period.
    scale = 1.0
    if period_ps:
        scale = 1000.0 if abs(p.edge * 1000 - period_ps) < abs(p.edge - period_ps) else 1.0
    claimed_ps = 1e6 / fmax
    floor_ps = ((p.arrival - p.wires) - (p.required - p.edge)) * scale
    # The rounding of the figure fmax was derived from: synthesis divides by
    # the period less a WNS printed to a fixed number of decimals.
    slack_txt = facts.get(slack_key, "")
    tol = _rel(claimed_ps, floor_ps)
    if slack_txt:
        tol += 0.5 * 10 ** -_decimals(slack_txt) * 1000.0
    v = HELD if claimed_ps + tol >= floor_ps else BROKEN
    return Result("HAR-BND-004", stage, fig, v,
                  f"1/fmax = {claimed_ps:,.1f} ps against {floor_ps:,.1f} ps of the reported "
                  f"path with its {p.wires * scale:,.1f} ps of wire taken out "
                  f"({p.cells} cell arcs)", ev)


def bnd_period(ctx: "Ctx") -> list[Result]:
    out = []
    if ctx.synth and ctx.synth.get("fmax_mhz") not in (None, "", "—"):
        out.append(_period_bound("synth", ctx.synth, ctx.build / "synth" / "sta.log",
                                 ctx.area_txt, "wns_ns"))
    if ctx.pnr and ctx.pnr.get("fmax_mhz") not in (None, "", "—"):
        rpt = ctx.reports / "6_finish.rpt" if ctx.reports else Path("/nonexistent/6_finish.rpt")
        out.append(_period_bound("pnr", ctx.pnr, rpt, ctx.pnr_txt, ""))
    return out


# ---------------------------------------------------------------- HAR-BND-005 ratios

PERCENT = (("synth", "sequential_share"), ("pnr", "utilization_pct"),
           ("power", "activity_coverage_pct"))


def bnd_ratio(ctx: "Ctx") -> list[Result]:
    out = []
    src = {"synth": (ctx.synth, ctx.area_txt), "pnr": (ctx.pnr, ctx.pnr_txt),
           "power": (ctx.power, ctx.power_txt)}
    for stage, key in PERCENT:
        facts, path = src[stage]
        v = num(facts, key) if facts else None
        if v is None:
            continue
        out.append(Result("HAR-BND-005", stage, f"{key} within 0–100 %",
                          HELD if 0 <= v <= 100 else BROKEN, f"{v:g} %", [str(path)]))
    for stage, (compared, matched) in sorted((ctx.tallies or {}).items()):
        out.append(Result("HAR-BND-005", stage, "matched ≤ compared",
                          HELD if 0 <= matched <= compared else BROKEN,
                          f"{matched:,} matched of {compared:,} compared", []))
    return out


# ---------------------------------------------------------------- HAR-BND-006 speedup

def bnd_speedup(ctx: "Ctx") -> list[Result]:
    fig = "speedup ≤ cores"
    if ctx.cls != "compute":
        return [Result("HAR-BND-006", "—", fig, NA, f"class {ctx.cls or '?'}: no instruction "
                       f"stream, no speedup", [])]
    out = []
    for stage, path in ctx.speedup_sources():
        f = facts_of(path)
        sp, cores = num(f, "speedup"), num(f, "cores")
        if sp is None:
            continue
        if cores is None:
            out.append(Result("HAR-BND-006", stage, fig, UNCHECKED,
                              f"speedup {sp:g} with no `cores` beside it", [str(path)]))
            continue
        out.append(Result("HAR-BND-006", stage, fig,
                          HELD if 0 < sp <= cores else BROKEN,
                          f"{sp:g}× on {cores:g} cores", [str(path)]))
    if not out:
        out.append(Result("HAR-BND-006", "—", fig, NA,
                          "no stage of this design writes a speedup", []))
    return out


# ---------------------------------------------------------------- the registry

# clause → (the classes it binds, its check). Read by test_bounds.py against
# the clauses of bounds.md, both ways.
BOUNDS = {
    "HAR-BND-002": (("dataflow", "compute"), bnd_area),
    "HAR-BND-003": (("dataflow", "compute"), bnd_power),
    "HAR-BND-004": (("dataflow", "compute"), bnd_period),
    "HAR-BND-005": (("dataflow", "compute"), bnd_ratio),
    "HAR-BND-006": (("compute",), bnd_speedup),
}


@dataclass
class Ctx:
    build: Path
    cls: str
    variant: str = "base"
    design_dir: Path | None = None
    cache_dir: Path | None = None
    tallies: dict | None = None

    def __post_init__(self):
        self.tag = "" if self.variant == "base" else f"-{self.variant}"
        self.area_txt = self.build / "synth" / "area.txt"
        self.pnr_txt = self.build / "pnr" / ("pnr.txt" if self.variant == "base"
                                             else f"pnr-{self.variant}.txt")
        self.power_txt = self.build / "power" / "power.txt"
        self.synth = facts_of(self.area_txt)
        self.pnr = facts_of(self.pnr_txt)
        self.power = facts_of(self.power_txt)
        # ORFS keeps results/<platform>/<top>/<variant>/ and reports/ beside it;
        # pnr.txt names the GDS, which fixes all three.
        self.results = self.reports = None
        gds = self.pnr.get("gds", "")
        if gds:
            g = Path(gds)
            if not g.is_absolute():
                g = self._repo() / g
            self.results = g.parent
            parts = list(g.parent.parts)
            if "results" in parts:
                i = len(parts) - 1 - parts[::-1].index("results")
                self.reports = Path(*parts[:i], "reports", *parts[i + 1:])

    def _repo(self) -> Path:
        # <repo>/designs/<d>/build: the paths a record names are repo-relative.
        b = self.build.resolve()
        return b.parents[2] if len(b.parents) > 2 else Path(".")

    def speedup_sources(self) -> list[tuple[str, Path]]:
        return [(s, p) for s, p in (("synth", self.area_txt), ("pnr", self.pnr_txt),
                                    ("power", self.power_txt),
                                    ("perf", self.build / "perf" / "perf.txt"),
                                    ("esl", self.build / "esl" / "esl.txt")) if p.is_file()]


def check(build: Path, cls: str, variant: str = "base", design_dir: Path | None = None,
          cache_dir: Path | None = None, tallies: dict | None = None) -> list[Result]:
    """Every bound of `cls`'s class against the figures `build` holds."""
    ctx = Ctx(Path(build), cls, variant, design_dir, cache_dir, tallies)
    out: list[Result] = []
    for clause, (classes, fn) in BOUNDS.items():
        if cls not in classes and fn is not bnd_speedup:
            continue
        try:
            out += fn(ctx)
        except (OSError, ValueError, IndexError) as e:
            out.append(Result(clause, "—", "the check itself", UNCHECKED,
                              f"{type(e).__name__}: {e}", []))
    return out


def broken_by_stage(results: list[Result]) -> dict[str, list[Result]]:
    out: dict[str, list[Result]] = {}
    for r in results:
        if r.verdict == BROKEN:
            out.setdefault(r.stage, []).append(r)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--build", type=Path, required=True)
    ap.add_argument("--class", dest="cls", required=True, choices=("dataflow", "compute"))
    ap.add_argument("--variant", default="base")
    ap.add_argument("--design-dir", type=Path, default=None,
                    help="default: the build root's parent")
    a = ap.parse_args()
    res = check(a.build, a.cls, a.variant, a.design_dir or a.build.parent)
    for r in res:
        print(f"{r.verdict:9} {r.clause}  {r.stage:6} {r.figure}: {r.said}")
    return 1 if any(r.verdict == BROKEN for r in res) else 0


if __name__ == "__main__":
    sys.exit(main())
