#!/usr/bin/env python3
"""Count every SRAM macro's reads and writes on a power trace, exactly (D-0043).

    sram_access_check.py --netlist <6_final.v> --vcd <activity.vcd> \
        --scope <power.txt's activity_scope> [--lib-dir pnr/lib-power] [--out <json>]

pnr/lib-power/ prices an access as `when : "ce_in"` (the read energy) plus
`when : "we_in"` (the write's excess), and OpenSTA weights each by the pin's
duty. That is exact only if `we_in` is never high while `ce_in` is low. This
reads the netlist's macro instances and their `ce_in`/`we_in` nets, samples
them at every rising edge of the tile's `clk_i` (the values set up for that
edge, i.e. before the edge's own timestep is applied), and reports per macro:
reads, writes, cycles with `we_in & !ce_in` (must be 0), the duties OpenSTA
sees, and the energy both ways. Exit 1 if any `we_in & !ce_in` cycle is found
or the two energies differ by more than 0.1 %.
"""
import argparse
import json
import re
import sys
from pathlib import Path

INST = re.compile(r"^\s*(fakeram7_\w+)\s+(\\\S+|\w+)\s*\(", re.M)


def macro_nets(netlist):
    text = Path(netlist).read_text()
    out = []
    for m in INST.finditer(text):
        cell, inst = m.group(1), m.group(2).lstrip("\\")
        body = text[m.end(): text.index(");", m.end())]
        pins = {}
        for p in ("ce_in", "we_in"):
            pm = re.search(r"\." + p + r"\(\s*(\\\S+|[\w\[\]]+)\s*\)", body)
            if not pm:
                sys.exit(f"sram_access_check: {inst} has no single-net .{p}")
            pins[p] = pm.group(1).lstrip("\\")
        out.append({"cell": cell, "inst": inst, **pins})
    if not out:
        sys.exit("sram_access_check: no fakeram7_* instance in the netlist")
    return out


def lib_energy(lib_dir, cell):
    text = (Path(lib_dir) / f"{cell}.lib").read_text()
    e = {}
    for when in ("ce_in", "we_in"):
        m = re.search(r'when\s*:\s*"' + when + r'";\s*rise_power\(\w+\)\s*\{[^}]*values\s*\("([0-9.eE+-]+)',
                      text)
        e[when] = float(m.group(1)) if m else 0.0
    return e


def scan(vcd, scope, wanted):
    """wanted: set of net names under scope (plus 'clk_i'). Returns id->name, and drives the scan."""
    path = scope.split("/")
    ids, stack = {}, []
    f = open(vcd, "rb")
    for raw in f:
        line = raw.decode("ascii", "replace").strip()
        if line.startswith("$scope"):
            stack.append(line.split()[2])
        elif line.startswith("$upscope"):
            stack.pop()
        elif line.startswith("$var"):
            if stack == path:
                tok = line.split()
                # $var wire 1 <id> <ref> [<range>] $end
                ref = " ".join(tok[4:-1])
                ref = ref.lstrip("\\")
                if tok[2] == "1" and ref in wanted:
                    ids.setdefault(tok[3], []).append(ref)
        elif line.startswith("$enddefinitions"):
            break
    return f, ids


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--netlist", required=True)
    ap.add_argument("--vcd", required=True)
    ap.add_argument("--scope", required=True)
    ap.add_argument("--lib-dir", default=str(Path(__file__).resolve().parents[3] / "pnr" / "lib-power"))
    ap.add_argument("--out")
    a = ap.parse_args()

    macros = macro_nets(a.netlist)
    wanted = {"clk_i"} | {m["ce_in"] for m in macros} | {m["we_in"] for m in macros}
    f, ids = scan(a.vcd, a.scope, wanted)
    found = {n for v in ids.values() for n in v}
    missing = sorted(wanted - found)
    if missing:
        sys.exit(f"sram_access_check: {len(missing)} nets not in the trace under {a.scope}, "
                 f"e.g. {missing[:3]}")

    val = {n: 0 for n in wanted}
    hi_time = {n: 0 for n in wanted}       # time each net spent high, for the duty
    since = {n: 0 for n in wanted}
    edges = 0
    cnt = {m["inst"]: {"ce": 0, "we": 0, "we_no_ce": 0} for m in macros}
    t, t0 = 0, None
    block = []

    def flush():
        nonlocal edges
        rose = any(n == "clk_i" and v == 1 and val["clk_i"] == 0 for n, v in block)
        if rose:
            edges += 1
            for m in macros:
                c, w = val[m["ce_in"]], val[m["we_in"]]
                k = cnt[m["inst"]]
                k["ce"] += c
                k["we"] += w
                k["we_no_ce"] += w and not c
        for n, v in block:
            if v != val[n]:
                if val[n] == 1:
                    hi_time[n] += t - since[n]
                since[n] = t
                val[n] = v
        block.clear()

    for raw in f:
        if not raw:
            continue
        ch = raw[0:1]
        if ch == b"#":
            flush()
            t = int(raw[1:])
            if t0 is None:
                t0 = t
                for n in wanted:
                    since[n] = t
        elif ch in (b"0", b"1", b"x", b"z", b"X", b"Z"):
            code = raw[1:].strip().decode()
            names = ids.get(code)
            if names:
                v = 1 if ch == b"1" else 0
                for n in names:
                    block.append((n, v))
    flush()
    t_end = t
    for n in wanted:
        if val[n] == 1:
            hi_time[n] += t_end - since[n]
    span = max(t_end - (t0 or 0), 1)

    rows, bad = [], []
    for m in macros:
        k = cnt[m["inst"]]
        e = lib_energy(a.lib_dir, m["cell"])
        reads, writes = k["ce"] - k["we"] + k["we_no_ce"], k["we"] - k["we_no_ce"]
        exact = reads * e["ce_in"] + writes * (e["ce_in"] + e["we_in"])
        duty_ce, duty_we = hi_time[m["ce_in"]] / span, hi_time[m["we_in"]] / span
        sta = edges * (duty_ce * e["ce_in"] + duty_we * e["we_in"])
        rel = abs(sta - exact) / exact if exact else 0.0
        if k["we_no_ce"] or rel > 1e-3:
            bad.append(m["inst"])
        rows.append({"inst": m["inst"], "cell": m["cell"], "reads": reads, "writes": writes,
                     "we_without_ce": k["we_no_ce"], "duty_ce": round(duty_ce, 6),
                     "duty_we": round(duty_we, 6), "energy_exact_pj": round(exact, 3),
                     "energy_duty_pj": round(sta, 3), "rel_diff": round(rel, 6)})
    res = {"vcd": a.vcd, "scope": a.scope, "edges": edges, "macros": rows, "ok": not bad}
    for r in rows:
        print(f"{r['inst']:42s} reads {r['reads']:8d} writes {r['writes']:8d} "
              f"we&!ce {r['we_without_ce']:4d}  duty-vs-exact {100 * r['rel_diff']:.3f} %")
    print(f"edges {edges}; {'ok' if not bad else 'FAIL: ' + ', '.join(bad)}")
    if a.out:
        Path(a.out).write_text(json.dumps(res, indent=2) + "\n")
    sys.exit(0 if not bad else 1)


if __name__ == "__main__":
    main()
