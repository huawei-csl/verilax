"""The tile's power by component: cores (Snitch, IPU), SPM interconnect, SPM banks,
instruction cache, AXI and the clock tree (TODO #141q item (1), D-0042).

`hdl/scripts/power.sh --design mempool --workload <k>` leaves every instance's
power in `build/power/<k>/instances.json`. `report_power` groups it by KIND of
cell (sequential, combinational, clock, macro); CON-POW-001 wants it by WHERE.
Synthesis flattened the tile, and only the flip-flops and the SRAM macros kept
their hierarchical names (`g_core[2].i_core.i_ipu.acc_q[5]...`): the ~165 k
combinational cells are `_NNN_`, and P&R's buffers `place123`, `input45`.

So the named cells are the seeds and every other cell is attributed by its
cones, D-0042's rules:

  S = the components among the named cells and ports its fan-in cone reaches,
  K = the same over its fan-out cone (both stop at the first named cell).
  1. S and K together name one component            -> that component
  2. K names one component and S contains it        -> it (logic computing
     that component's next state, partly from outside: a core's load alignment)
  3. S names one component and K contains it        -> it (a component's own
     outputs fanning out, e.g. an ALU result that also forms an address)
  4. all of S and K lie in one core                 -> that core's part in K
     if K names one, else its Snitch
  5. otherwise the cell joins two components:       -> AXI if either is AXI,
     else the instruction cache if either is, else the SPM interconnect

Rule 5 is the definition the paper's breakdown implies: the SPM interconnect
is what lies between the cores and the banks. Clock-tree cells (those that
drive a clock net) are their own row, as `report_power` keeps them.

    python power_breakdown.py --netlist <6_final.v> --run dotp=<dir> [...] --out <json>
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

# The component classes, in CON-POW-001's order. A core's parts are per core so
# that logic between two cores is not mistaken for one core's own.
CLASSES = ("snitch", "ipu", "core_rest", "spm_ic", "spm", "icache", "axi", "clock", "other")

OUTPUT_PINS_FALLBACK = {"Y", "Q", "QN", "CON", "SN", "H", "L"}


def liberty_outputs(libs: list[Path]) -> dict[str, set[str]]:
    """cell -> its output pin and bus names, read off the liberty files."""
    out: dict[str, set[str]] = defaultdict(set)
    cell_re = re.compile(r'^\s*cell\s*\(\s*"?([^")\s]+)"?\s*\)')
    pin_re = re.compile(r'^\s*(?:pin|bus)\s*\(\s*"?([^")\s]+)"?\s*\)')
    dir_re = re.compile(r'^\s*direction\s*:\s*"?(\w+)')
    for lib in libs:
        cell = pin = None
        for line in lib.open(errors="replace"):
            m = cell_re.match(line)
            if m:
                cell, pin = m.group(1), None
                continue
            m = pin_re.match(line)
            if m:
                pin = m.group(1)
                continue
            m = dir_re.match(line)
            if m and cell and pin and m.group(1) == "output":
                out[cell].add(pin)
    return out


def classify(name: str) -> str | None:
    """The component of a named (hierarchical) cell or net, or None."""
    m = re.match(r"g_core\[(\d+)\]\.(i_core|i_l0)\.(.*)", name)
    if m:
        c, sub, rest = m.groups()
        if sub == "i_l0":
            return "icache"
        return f"ipu{c}" if rest.startswith("i_ipu.") else f"snitch{c}"
    m = re.match(r"g_core\[(\d+)\]\.", name)
    if m:
        return f"core_rest{m.group(1)}"
    first = name.split(".", 1)[0]
    if first.startswith("g_bank"):
        return "spm"
    if first == "i_l1i":
        return "icache"
    if first in ("i_axi", "i_axi_xbar", "i_aw_reg", "i_w_reg", "i_ar_reg") or first.startswith("i_axi"):
        return "axi"
    if first in ("i_tile_xbar", "i_remote_xbar", "i_rsp_xbar") or first.startswith(("g_req_out", "g_rsp_in", "g_req_in", "g_rsp_out")):
        return "spm_ic"
    return "other" if "." in name else None


def port_class(port: str) -> str | None:
    if port.startswith("axi_"):
        return "axi"
    if port.startswith(("req_", "rsp_", "dma_")):
        return "spm_ic"
    if port.startswith(("wake_i", "sleeping_o", "illegal_o")):
        return "core_port"     # a core's own control wires, not one core's
    return None                # clk, reset, ids: constants or global


def base_class(lbl: str) -> str:
    return re.sub(r"\d+$", "", lbl)


def parse_netlist(path: Path, outputs: dict[str, set[str]]):
    """-> (cells: name -> type, drives: name -> set(nets), reads: name -> set(nets),
    ports: name -> 'input'|'output')"""
    text = path.read_text()
    m = re.search(r"\bmodule\s+\S+\s*\((.*?)\);(.*?)\bendmodule", text, re.S)
    body = m.group(2)
    ports = {}
    for d, rng, names in re.findall(r"^\s*(input|output)\s+(\[[^\]]*\]\s*)?([^;]+);", body, re.M):
        for n in names.split(","):
            n = n.strip()
            if rng:
                hi, lo = (int(x) for x in re.findall(r"-?\d+", rng))
                for i in range(min(hi, lo), max(hi, lo) + 1):
                    ports[f"{n}[{i}]"] = d
            else:
                ports[n] = d
    ident = r"(?:\\\S+\s|[A-Za-z_][\w$]*(?:\[\d+\])?)"
    inst_re = re.compile(r"^\s*([A-Za-z_]\w*)\s+(\\\S+\s|[A-Za-z_][\w$]*)\s*\((.*?)\);", re.M | re.S)
    pin_re = re.compile(r"\.(\w+)\s*\(\s*(\{.*?\}|[^()]*?)\s*\)", re.S)
    net_re = re.compile(r"\\\S+(?:\s|$)|[A-Za-z_][\w$]*(?:\[\d+\])?")
    cells, drives, reads = {}, {}, {}
    for cm in inst_re.finditer(body):
        typ, name, conns = cm.group(1), cm.group(2).strip(), cm.group(3)
        if typ in ("wire", "input", "output", "assign"):
            continue
        name = name.lstrip("\\").strip()
        cells[name] = typ
        outs = outputs.get(typ) or OUTPUT_PINS_FALLBACK
        dr, rd = set(), set()
        for pin, expr in pin_re.findall(conns):
            nets = [n.strip().lstrip("\\").strip() for n in net_re.findall(expr)]
            nets = [n for n in nets if n and not re.fullmatch(r"\d+'[bhd][0-9a-fA-F]+", n)]
            (dr if pin in outs else rd).update(nets)
        drives[name], reads[name] = dr, rd
    # `assign a = b;` (ORFS writes a few for feed-throughs): b drives a
    assigns = [(a.strip().lstrip("\\").strip(), b.strip().lstrip("\\").strip())
               for a, b in re.findall(r"^\s*assign\s+(.+?)\s*=\s*(.+?)\s*;", body, re.M)]
    return cells, drives, reads, ports, assigns


def attribute(cells, drives, reads, ports, assigns):
    """-> (label per cell, rule per cell)"""
    driver = {}                         # net -> driving cell (or 'port:<p>')
    sinks = defaultdict(list)           # net -> reading cells (or 'port:<p>')
    for c, nets in drives.items():
        for n in nets:
            driver[n] = c
    for c, nets in reads.items():
        for n in nets:
            sinks[n].append(c)
    for p, d in ports.items():
        if d == "input":
            driver.setdefault(p, f"port:{p}")
        else:
            sinks[p].append(f"port:{p}")
    for a, b in assigns:                # treat as a wire: a's readers read b
        sinks[b].extend(sinks.get(a, []))
        if a in ports and ports[a] == "output":
            sinks[b].append(f"port:{a}")

    # the clock tree: every cell that drives a net some sequential cell clocks on
    clock_nets = {n for c, nets in reads.items() for n in nets if n.startswith(("clknet_", "clk_i"))}
    clock_cells = {driver[n] for n in clock_nets if n in driver and not driver[n].startswith("port:")}
    # the reset is global: one of its fan-outs is not a cone
    global_nets = clock_nets | {n for n in driver if n.startswith("rst_ni")}
    global_nets |= {n for n, c in driver.items() if c in clock_cells}
    rst_driven = set()
    frontier = ["rst_ni"]
    while frontier:                     # the reset's buffer tree
        n = frontier.pop()
        for c in sinks.get(n, []):
            if c.startswith("port:") or c in rst_driven or "." in c:
                continue
            if cells.get(c, "").startswith(("BUF", "INV")):
                rst_driven.add(c)
                frontier.extend(drives[c])
    global_nets |= {n for c in rst_driven for n in drives[c]}

    seed = {}
    for c in cells:
        if c in clock_cells or c.startswith("clkload"):   # CTS's balancing loads too
            seed[c] = "clock"
        else:
            lbl = classify(c)
            if lbl:
                seed[c] = lbl
    for p in ports:
        pc = port_class(p)
        if pc:
            seed[f"port:{p}"] = pc

    labels = sorted(set(seed.values()))
    bit = {l: 1 << i for i, l in enumerate(labels)}

    def fanin(c):
        for n in reads.get(c, ()):
            if n in global_nets:
                continue
            d = driver.get(n)
            if d is not None:
                yield d

    def fanout(c):
        for n in drives.get(c, ()):
            if n in global_nets:
                continue
            yield from sinks.get(n, ())

    def cone(nbrs):
        memo = {}
        def solve(start):
            # iterative DFS; a combinational loop (none expected) is cut where met
            stack = [(start, iter(nbrs(start)))]
            on = {start}
            acc = {start: 0}
            while stack:
                node, it = stack[-1]
                nxt = next(it, None)
                if nxt is None:
                    stack.pop(); on.discard(node)
                    memo[node] = acc.pop(node)
                    if stack:
                        acc[stack[-1][0]] |= memo[node]
                    continue
                if nxt in seed:
                    acc[node] |= bit[seed[nxt]]
                elif nxt in memo:
                    acc[node] |= memo[nxt]
                elif nxt in on or nxt not in cells:
                    continue
                else:
                    on.add(nxt); acc[nxt] = 0
                    stack.append((nxt, iter(nbrs(nxt))))
            return memo[start]
        return solve, memo

    src_solve, _ = cone(fanin)
    snk_solve, _ = cone(fanout)
    names_of = lambda m: {l for l in labels if m & bit[l]}

    label, rule = {}, {}
    for c in cells:
        if c in seed:
            label[c], rule[c] = seed[c], "named"
            continue
        S, K = names_of(src_solve(c)), names_of(snk_solve(c))
        S.discard("clock"); K.discard("clock")
        label[c], rule[c] = decide(S, K)
    return label, rule


CORE_PART = re.compile(r"(snitch|ipu|core_rest)(\d+)$")


def decide(S: set[str], K: set[str]) -> tuple[str, str]:
    """The component of an unnamed cell from its fan-in (S) and fan-out (K)
    components, and the rule that decided it (the module docstring's)."""
    both, I = S | K, S & K
    core_of = lambda l: CORE_PART.match(l).group(2) if CORE_PART.match(l) else None
    # a core's own: its parts, its instructions (the cache's output) and its control port
    def own(labels, c):
        return all(core_of(l) == c or l in ("icache", "core_port") for l in labels)
    if not both:
        return "other", "unreached"
    if len(both) == 1:
        lbl = next(iter(both))
        return ("snitch?" if lbl == "core_port" else lbl), "1"
    if len(K) == 1 and K <= S:
        return next(iter(K)), "2"
    if len(I) == 1 and I != {"core_port"}:
        return next(iter(I)), "3"
    # 4b: reads from and feeds back into one core (and reads its instructions):
    # that core's own logic, however far else its result travels
    icores = {core_of(l) for l in I if core_of(l)}
    if len(icores) == 1 and own(I, next(iter(icores))):
        ic = [l for l in I if core_of(l)]
        return (ic[0] if len(ic) == 1 else f"snitch{next(iter(icores))}"), "4"
    cores = {core_of(l) for l in both if core_of(l)}
    if len(cores) == 1:
        c = next(iter(cores))
        kc = [l for l in K if core_of(l) == c]
        # 4a: feeds one part of one core from that core and its instructions
        if len(K) == 1 and kc and own(S, c):
            return kc[0], "4"
        if own(both, c):
            return (kc[0] if len(kc) == 1 else f"snitch{c}"), "4"
    # 5: between components
    if len(K) == 1 and core_of(next(iter(K))) and not any(core_of(l) for l in S):
        # a response into one core part, from the memory side
        if S & {"spm", "spm_ic"}:
            return "spm_ic", "5"
        if "axi" in S:
            return "axi", "5"
        if "icache" in S:
            return "icache", "5"
    if both & {"spm", "spm_ic"}:
        return "spm_ic", "5"
    if "axi" in both:
        return "axi", "5"
    if "icache" in both:
        return "icache", "5"
    return "spm_ic", "5"


def read_instances(path: Path) -> dict[str, float]:
    """OpenSTA's `report_power -instances -format json` -> name -> total W."""
    # OpenSTA writes a bus index escaped (`g_bank\[13\]`), not legal JSON
    data = json.loads(re.sub(r"\\([\[\]])", r"\1", path.read_text()))
    rows = data if isinstance(data, list) else data.get("instances") or data.get("Instances") or []
    out = {}
    for r in rows:
        name = (r.get("name") or r.get("instance") or r.get("Instance")).lstrip("\\").strip()
        tot = r.get("total", r.get("Total"))
        if tot is None:
            tot = sum(float(r.get(k, 0) or 0) for k in ("internal", "switching", "leakage"))
        out[name] = float(tot)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--netlist", type=Path, required=True)
    ap.add_argument("--lib", type=Path, action="append", default=[])
    ap.add_argument("--run", action="append", default=[], help="<workload>=<power.sh output dir>")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)

    outputs = liberty_outputs(a.lib)
    cells, drives, reads, ports, assigns = parse_netlist(a.netlist, outputs)
    label, rule = attribute(cells, drives, reads, ports, assigns)

    def group(lbl):
        b = base_class(lbl)
        return {"core_rest": "core_rest", "snitch?": "snitch"}.get(b, b)

    rules = defaultdict(int)
    for c in cells:
        rules[rule[c]] += 1
    import datetime
    result = {"written_by": "reports/paper/scripts/power_breakdown.py (TODO #141q, D-0042)",
              "date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
              "layout": "mp_tile 6_final, cluster job 5961325 (as power_tile.json)",
              "runs_from": "hdl/scripts/power.sh --design mempool --workload <k>, instances.json",
              "classes": "snitch, ipu, core_rest per core; spm_ic = SPM interconnect; spm = banks "
                         "(macros and bank logic); icache = L0s and L1; axi; clock = the clock tree",
              "cells": len(cells), "cells_by_rule": dict(sorted(rules.items())),
              "cells_by_component": {}, "runs": []}
    by_comp = defaultdict(int)
    for c in cells:
        by_comp[group(label[c])] += 1
    result["cells_by_component"] = dict(sorted(by_comp.items()))
    # The paper's breakdown has no clock row, so the clock tree is also shared out
    # by each component's clock sinks (its flip-flops and macros, all ungated).
    sinks = defaultdict(int)
    for c in cells:
        if label[c] != "clock" and any(n.startswith(("clknet_", "clk_i")) for n in reads[c]):
            sinks[group(label[c])] += 1
    result["clock_sinks_by_component"] = dict(sorted(sinks.items()))
    nsinks = sum(sinks.values())

    for spec in a.run:
        w, d = spec.split("=", 1)
        inst = read_instances(Path(d) / "instances.json")
        missing = [n for n in inst if n not in label]
        comp = defaultdict(float)
        per_rule = defaultdict(float)
        per_core = defaultdict(float)
        for n, p in inst.items():
            lbl = label.get(n, "other")
            comp[group(lbl)] += p
            per_rule[rule.get(n, "missing")] += p
            m = re.match(r"(snitch|ipu|core_rest)(\d)$", lbl)
            if m:
                per_core[m.group(2)] += p
        total = sum(inst.values())
        shared = {k: comp[k] + comp["clock"] * sinks.get(k, 0) / nsinks
                  for k in sorted(comp) if k != "clock"}
        result["runs"].append({
            "workload": w, "total_w": total, "instances": len(inst), "unmatched": len(missing),
            "unmatched_w": sum(inst[n] for n in missing),
            "by_component_w": {k: comp[k] for k in sorted(comp)},
            "by_component_clock_shared_w": shared,
            "by_core_w": dict(sorted(per_core.items())),
            "by_rule_w": dict(sorted(per_rule.items())),
        })
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "runs"}, indent=1))
    for r in result["runs"]:
        print(r["workload"], f"{r['total_w']*1e3:.2f} mW",
              " ".join(f"{k}={v*1e3:.2f}" for k, v in r["by_component_w"].items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
