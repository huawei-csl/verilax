#!/usr/bin/env python3
"""Worst setup slack per path class, from ends.tcl's log.

    ends.py <ends.log>      prints one `class<TAB>endpoints<TAB>worst_all<TAB>worst_reg2reg` per class

An endpoint's class is the stage its register ends, read off the register's
name, which gen.py chooses for that purpose: `p<i>c<k>` the i-th product cut of
cell k, `pa<k>s<i>` the i-th stage of cell k's product adder, `s<k>`/`k<k>` the
pair (the recurrence), `oa<i>` the output adder's i-th stage, `yq` the output
register, `c<k>` the coefficients, `v` the valid bits; ports by their name.
`worst_all` is the endpoint's slack over every path into it, port paths
included; `worst_reg2reg` over paths launched by a register only.
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict


def klass(ep: str) -> str:
    n = ep.replace("\\", "")
    for pat, name in (
        (r"^p(\d+)c\d", lambda m: f"product cut {m.group(1)}"),
        (r"^pa\d+s(\d+)", lambda m: f"product adder stage {m.group(1)}"),
        (r"^[sk]\d[\[._$]", lambda m: "pair (recurrence)"),
        (r"^oa(\d+)", lambda m: f"output adder stage {m.group(1)}"),
        (r"^yq", lambda m: "output register"),
        (r"^c\d[\[._$]", lambda m: "coefficient"),
        (r"^v\d", lambda m: "valid"),
        (r"^y_(data|valid)", lambda m: "output port"),
    ):
        mm = re.match(pat, n)
        if mm:
            return name(mm)
    return "other: " + n.split("/")[0][:24]


def parse(lines: list[str]) -> dict[str, float]:
    out: dict[str, float] = {}
    for l in lines:
        f = [x for x in l.split() if x not in ("(VIOLATED)", "(MET)")]
        if len(f) >= 4 and re.match(r"^-?\d+(\.\d+)?$", f[-1]) and ("/" in f[0] or f[0].startswith("y_")):
            ep = f[0]
            out[ep] = min(float(f[-1]), out.get(ep, 1e9))
    return out


def main() -> None:
    text = open(sys.argv[1]).read().splitlines()
    sec: dict[str, list[str]] = defaultdict(list)
    cur = None
    for l in text:
        if l.startswith("=== "):
            cur = l[4:].strip()
            continue
        if cur:
            sec[cur].append(l)
    allv, r2r = parse(sec["ENDS ALL"]), parse(sec["ENDS REG2REG"])
    groups: dict[str, list[str]] = defaultdict(list)
    for ep in allv:
        groups[klass(ep)].append(ep)
    print("class\tendpoints\tworst_all_ps\tworst_reg2reg_ps")
    for k in sorted(groups, key=lambda k: min(allv[e] for e in groups[k])):
        eps = groups[k]
        rr = [r2r[e] for e in eps if e in r2r]
        print(f"{k}\t{len(eps)}\t{min(allv[e] for e in eps):.1f}\t{(min(rr) if rr else float('nan')):.1f}")


if __name__ == "__main__":
    main()
