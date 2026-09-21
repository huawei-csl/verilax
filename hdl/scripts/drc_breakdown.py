#!/usr/bin/env python3
"""Per-rule and per-cell breakdown of a KLayout DRC report database.

Both callers use this one parser on purpose. `signoff.sh` reads the design's own
`6_drc.lyrdb`; `drc-control.sh` reads the one from ORFS's own reference design,
and `signoff.sh` then attributes its rule families against that baseline
(TODO #76). An attribution is only worth anything if the two sides were counted
the same way, so counting them twice in two scripts is the one thing this file
exists to prevent.

    drc_breakdown.py <lyrdb> <top-cell> <out.tsv> [--baseline <control.tsv>]
                     [--flat-engine]

Writes the TSV and prints `<total> <design> <library>` on stdout, plus, when a
baseline is given, `<families_platform> <families_design_only>` and one
`family<TAB>...` line per rule family. `signoff.sh` reads those back into
signoff.txt rows.

--flat-engine SAYS THE CELL COLUMN CANNOT BE TRUSTED. KLayout's deep engine
reports a violation once per cell variant and names the cell it is in; its flat
one (which is what `signoff.sh --drc-engine tiled` runs, because only the flat
engine threads) reports the same violation once per INSTANCE and names the top
cell every time. Measured on fir6_top: 26 items against 1743, agreeing exactly
where the violations really are in the top cell and multiplying by the instance
count where they are not. So under --flat-engine the design-versus-library split
is not "0 in the library", it is UNKNOWN, and this prints `-` for both rather
than a number that would read as "all of them are this design's".

WHY THE RULE NAME HAS TO BE RECOVERED. `asap7.lydrc:296` passes `"  "` as
M1.S.2's category, so 18 of fir6_top's 40 violations arrive with a blank rule
name. The DESCRIPTION is intact in the same record and its first token is the
rule id, so the name is recovered from the deck's own text rather than printed
as "(unnamed)" -- a violation nobody can look up is a violation nobody will fix.
"""
from __future__ import annotations

import collections
import html
import re
import sys
from pathlib import Path


def parse(lyrdb: Path, top: str) -> tuple[collections.Counter, collections.Counter, dict[str, str], int]:
    """(by_rule, by_cell, rule descriptions, item count) for one report database."""
    text = lyrdb.read_text(encoding="utf-8", errors="replace")

    desc: dict[str, str] = {}
    for name, body in re.findall(
            r"<category>\s*<name>(.*?)</name>\s*<description>(.*?)</description>", text, re.S):
        desc[name.strip()] = html.unescape(body.strip())

    blank = next((v for k, v in desc.items() if not k.strip()), "")
    blank_name = (blank.split(":", 1)[0].strip() or "(unnamed rule)") if blank else "(unnamed rule)"
    if blank:
        desc[blank_name] = blank

    items = re.findall(r"<item>(.*?)</item>", text, re.S)
    by_rule: collections.Counter = collections.Counter()
    by_cell: collections.Counter = collections.Counter()
    for item in items:
        m = re.search(r"<category>'?(.*?)'?</category>", item, re.S)
        raw = (m.group(1).strip() if m else "")
        rule = raw if raw else blank_name
        m = re.search(r"<cell>(.*?)</cell>", item, re.S)
        cell = (m.group(1).strip() if m else "") or "(no cell)"
        by_rule[rule] += 1
        by_cell[cell] += 1
    return by_rule, by_cell, desc, len(items)


def design_rules(lyrdb: Path, top: str) -> collections.Counter:
    """Per-family counts for the violations sitting in the TOP cell.

    A second pass over the file, because by_rule and by_cell are independent
    tallies and the cross product cannot be recovered from them. The top-cell
    count is the one that means anything here: a family's TOTAL includes
    violations inside vendored cells, which are the library's in every design
    that instantiates them and say nothing about this routing.
    """
    text = lyrdb.read_text(encoding="utf-8", errors="replace")
    desc_blank = ""
    for name, body in re.findall(
            r"<category>\s*<name>(.*?)</name>\s*<description>(.*?)</description>", text, re.S):
        if not name.strip():
            desc_blank = html.unescape(body.strip())
    blank_name = (desc_blank.split(":", 1)[0].strip() or "(unnamed rule)") if desc_blank else "(unnamed rule)"
    out: collections.Counter = collections.Counter()
    for item in re.findall(r"<item>(.*?)</item>", text, re.S):
        m = re.search(r"<cell>(.*?)</cell>", item, re.S)
        if (m.group(1).strip() if m else "") != top:
            continue
        m = re.search(r"<category>'?(.*?)'?</category>", item, re.S)
        raw = (m.group(1).strip() if m else "")
        out[raw if raw else blank_name] += 1
    return out


def read_baseline(path: Path) -> tuple[set[str], str]:
    """Rule families the reference design's own top cell violates, and its name."""
    families: set[str] = set()
    ref = "?"
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("# reference-top"):
            ref = line.split("\t", 1)[-1].strip() if "\t" in line else line.split()[-1]
            continue
        if line.startswith("#") or not line.strip():
            continue
        cols = line.split("\t")
        if len(cols) >= 3 and cols[0] == "design-rule":
            families.add(cols[1])
    return families, ref


def main(argv: list[str]) -> int:
    if len(argv) < 4:
        sys.exit(__doc__)
    lyrdb, top, out = Path(argv[1]), argv[2], Path(argv[3])
    baseline: Path | None = None
    if "--baseline" in argv:
        cand = Path(argv[argv.index("--baseline") + 1])
        baseline = cand if cand.is_file() else None
    # `--reference` marks this run as the control itself: the TSV then also
    # carries `design-rule` rows, which is the shape read_baseline() consumes.
    is_reference = "--reference" in argv
    # The engine that WROTE the lyrdb, not a request: a flat report's <cell> is
    # the top cell for every item, so no split can be made from it.
    flat_engine = "--flat-engine" in argv

    by_rule, by_cell, desc, total = parse(lyrdb, top)
    mine = design_rules(lyrdb, top)
    design = sum(v for k, v in by_cell.items() if k == top)
    library = sum(by_cell.values()) - design
    split = ("-", "-") if flat_engine else (str(design), str(library))

    ref_families: set[str] = set()
    ref_name = "?"
    if baseline is not None:
        ref_families, ref_name = read_baseline(baseline)

    with out.open("w", encoding="utf-8") as f:
        f.write("# per-rule and per-cell breakdown of %s\n" % lyrdb)
        if flat_engine:
            f.write("# FLAT ENGINE. Every item names the top cell, so the `cell` rows below say\n")
            f.write("# nothing about where the geometry is and no design/library split can be\n")
            f.write("# made. Counts are per INSTANCE: a violation inside a cell placed N times\n")
            f.write("# is N items here and ONE item in a deep-engine report. Do not compare\n")
            f.write("# these totals with any run that did not carry this line.\n")
        else:
            f.write("# `cell` is where the shape is: %s is this design's routing,\n" % top)
            f.write("# anything else is inside a vendored ASAP7 cell or via array.\n")
        if is_reference:
            f.write("# reference-top\t%s\n" % top)
            f.write("# `design-rule` rows are the families THIS reference violates in its own\n")
            f.write("# top cell — the baseline signoff.sh attributes a design's families against.\n")
        elif ref_families:
            f.write("# attribution against the platform's own reference design (%s):\n" % ref_name)
            f.write("#   `platform`  = %s violates this family too under the same deck, so it\n" % ref_name)
            f.write("#                 is the deck disagreeing with the LEF, not this floorplan\n")
            f.write("#   `unmatched` = %s does not show this family. That is NOT the same as\n" % ref_name)
            f.write("#                 'ours': the reference is far smaller, so a family it never\n")
            f.write("#                 exercised lands here too. An unmatched family needs its own\n")
            f.write("#                 look — bracket it with hdl/scripts/drc-bracket.drc (TODO #76).\n")
            if flat_engine:
                f.write("#   under the flat engine this attribution runs over EVERY violation, not\n")
                f.write("#   just the top cell's, because the report cannot tell them apart. A\n")
                f.write("#   `platform` label still holds — the reference violates that family too,\n")
                f.write("#   whatever engine either side used. An `unmatched` one is weaker than\n")
                f.write("#   usual: it may be a family that lives only inside a vendored cell, which\n")
                f.write("#   a deep-engine report would have kept out of this list altogether.\n")
        f.write("kind\tname\tcount\twhat the deck calls it\n")
        for k, v in by_rule.most_common():
            f.write("rule\t%s\t%d\t%s\n" % (k, v, desc.get(k, "")))
        for k, v in by_cell.most_common():
            f.write("cell\t%s\t%d\t%s\n"
                    % (k, v, "the flat engine names the top cell for everything" if flat_engine
                       else "this design's routing" if k == top else "vendored ASAP7 geometry"))
        if is_reference:
            for k, n in sorted(mine.items()):
                f.write("design-rule\t%s\t%d\t%s\n" % (k, n, desc.get(k, "")))
        elif ref_families:
            for k in sorted(mine):
                where = "platform" if k in ref_families else "unmatched"
                f.write("attribution\t%s\t%s\t%s\n" % (k, where, desc.get(k, "")))

    print("%d %s %s" % (total, split[0], split[1]))
    if ref_families:
        shared = sorted(k for k in mine if k in ref_families)
        only = sorted(k for k in mine if k not in ref_families)
        print("%d %d" % (len(shared), len(only)))
        print("reference\t%s" % ref_name)
        print("platform\t%s" % (",".join(shared) or "-"))
        print("unmatched\t%s" % (",".join(only) or "-"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
