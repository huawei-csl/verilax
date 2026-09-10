#!/usr/bin/env python3
"""Carve a subset out of a KLayout .lydrc DRC deck, without editing the deck (TODO #77).

    drc_subset.py <in.lydrc> <out.lydrc> --keep-sections '^[MV][1-9]$'
    drc_subset.py <in.lydrc> <out.lydrc> --drop-rule ACTIVE.LUP.1

WHY THIS EXISTS. ASAP7's own deck does not converge on a 181 MB GDS
on a workstation: the run dies inside ACTIVE.LUP.1, the latch-up rule, which
sizes every ACTIVE polygon by 30 um and then asks for non-interaction — on a
die a few hundred um across that makes every sized polygon overlap thousands of
others, and memory grows without bound (measured: killed at 29 GiB, and again
at 4.4 GiB, both inside the same rule). The rules a ROUTER can actually violate
are the metal-stack ones (M1..M9, V1..V9); the front-end rules read layers only
the vendored cells draw, so their verdict is a property of the cell library,
identical in every design that instantiates it, and already measured on designs
small enough to run the full deck (fir, and ORFS's own gcd — TODO #76).

NOTE the diagnosis above corrects TODO #77's original one: KLayout's verbose log
numbers lines within the macro's <text> block, ~18 lines above the .lydrc file
numbering, so "line 186" in the log is ACTIVE.LUP.1 (file line ~204), not
ACTIVE.W.2 (file line 186). ACTIVE.W.2's twelve chained without_bbox_height
passes complete in ~7 s on the same GDS.

WHAT IT DOES. Reads the vendored deck, keeps its prologue (source/report
handling, engine config, layer definitions, helpers) verbatim, keeps only the
rule sections whose `###  NAME` header matches --keep-sections, and drops any
line carrying a --drop-rule name. Two guards keep the subset honest:

  * an identifier assigned in a dropped section (or an unused prologue
    construction) must not be referenced by a kept line — the script fails
    rather than emit a deck that raises NameError three rules in;
  * the report() title is stamped with the subset description, so a .lyrdb
    made from a subset deck can never be read as the full deck's answer.

Deep mode evaluates every rule independently, so a kept rule's counts are the
same as in a full-deck run; validated on fir6_top, where the full deck runs.

Prints `kept dropped` rule counts on stdout.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SECTION_RE = re.compile(r"^###(?!#)\s*(\S.*?)\s*$")  # '###   M1', '### ACTIVE'
BANNER_RE = re.compile(r"^#{5,}\s*$")                # ends the rule-section area
ASSIGN_RE = re.compile(r"^\s*(?:\(\s*(\w+)\s*,\s*(\w+)\s*\)|(\w+))\s*=[^=]")
OUTPUT_RE = re.compile(r'\.output\(')


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("deck", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--keep-sections", metavar="REGEX", default=None,
                    help="keep only rule sections whose header name matches")
    ap.add_argument("--drop-rule", action="append", default=[], metavar="NAME",
                    help="drop every line carrying this rule name (repeatable)")
    args = ap.parse_args(argv[1:])
    if args.keep_sections is None and not args.drop_rule:
        ap.error("nothing to do: give --keep-sections and/or --drop-rule")
    keep = re.compile(args.keep_sections) if args.keep_sections else None

    lines = args.deck.read_text(encoding="utf-8").splitlines(keepends=True)
    t0 = next(i for i, l in enumerate(lines) if l.strip() == "<text>")
    t1 = next(i for i, l in enumerate(lines) if l.strip() == "</text>")

    # Split the DRC text into prologue / named rule sections / epilogue. The
    # epilogue (everything from the first #### banner after the sections) is
    # kept: it holds the OFFGRID block, disabled by the deck's own flag.
    prologue: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    epilogue: list[str] = []
    where = prologue
    for line in lines[t0 + 1:t1]:
        m = SECTION_RE.match(line)
        if m:
            sections.append((m.group(1), [line]))
            where = sections[-1][1]
        elif sections and BANNER_RE.match(line):
            epilogue.append(line)
            where = epilogue
        else:
            where.append(line)

    dropped_sections = [(n, b) for n, b in sections if keep and not keep.search(n)]
    kept_sections = [(n, b) for n, b in sections if (n, b) not in dropped_sections]

    def drop_rules(body: list[str]) -> tuple[list[str], int]:
        out, n = [], 0
        for line in body:
            if any('"%s"' % r in line for r in args.drop_rule):
                n += 1
            else:
                out.append(line)
        return out, n

    rule_drops = 0
    if args.drop_rule:
        for i, (n, b) in enumerate(kept_sections):
            b2, k = drop_rules(b)
            kept_sections[i] = (n, b2)
            rule_drops += k
        for r in args.drop_rule:
            if not any('"%s"' % r in l for _, b in sections for l in b):
                sys.exit("drc_subset: --drop-rule %s matches nothing in %s" % (r, args.deck))

    kept_text = "".join(l for _, b in kept_sections for l in b) + "".join(epilogue)

    # A prologue construction feeding only dropped sections is dropped with
    # them (on a large layout the three active/lig booleans alone cost ~20 s);
    # one still referenced is kept. Only lines AFTER the deck's own
    # `info("DRC section")` anchor are candidates — that window is where the
    # vendored deck builds its cross-section constructions, and nothing above
    # it may be touched: the helper-method definitions there assign local
    # variables (`new_data` inside with_holes) that no section references,
    # and dropping one corrupts the helper for every deck that calls it.
    # input() layer definitions always survive regardless (the OFFGRID
    # epilogue names every layer). References are checked against the whole
    # emitted document minus the candidate line itself.
    def assigned(line: str) -> list[str]:
        m = ASSIGN_RE.match(line)
        return [g for g in (m.groups() if m else ()) if g]

    anchor = next((i for i, l in enumerate(prologue) if 'info("DRC section")' in l),
                  len(prologue))
    kept_prologue: list[str] = list(prologue[:anchor + 1])
    for i in range(anchor + 1, len(prologue)):
        line = prologue[i]
        names = assigned(line)
        if names and "input(" not in line:
            rest = "".join(prologue[:i]) + "".join(prologue[i + 1:]) + kept_text
            if not any(re.search(r"\b%s\b" % re.escape(n), rest) for n in names):
                continue
        kept_prologue.append(line)

    # No dropped assignment may be referenced by a kept line.
    for name, body in dropped_sections:
        for line in body:
            for ident in assigned(line):
                if re.search(r"\b%s\b" % re.escape(ident), kept_text):
                    sys.exit("drc_subset: dropped section %s defines '%s', which a "
                             "kept rule references — this subset would not run" % (name, ident))

    # Stamp the report title so the .lyrdb names what it is.
    desc = []
    if keep:
        desc.append("sections %s" % args.keep_sections)
    if args.drop_rule:
        desc.append("minus %s" % ",".join(args.drop_rule))
    stamp = "subset: " + "; ".join(desc)
    stamped, n_rep = re.subn(r'report\("([^"]*)"', r'report("\1 (%s)"' % stamp,
                             "".join(kept_prologue))
    if n_rep == 0:
        sys.exit("drc_subset: no report(...) line found in the deck's prologue")

    body = stamped + "".join(l for _, b in kept_sections for l in b) + "".join(epilogue)
    banner = ("# GENERATED by hdl/scripts/drc_subset.py from %s — DO NOT EDIT.\n"
              "# %s\n" % (args.deck, stamp))
    out_text = "".join(lines[:t0 + 1]) + banner + body + "".join(lines[t1:])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(out_text, encoding="utf-8")

    # Rule counts over the named sections only: the epilogue's OFFGRID checks
    # are behind the deck's own disabled flag and identical in every subset,
    # so counting them would overstate what a subset runs.
    kept_rules = len(OUTPUT_RE.findall("".join(l for _, b in kept_sections for l in b)))
    total_rules = len(OUTPUT_RE.findall("".join(l for _, b in sections for l in b)))
    print("%d %d" % (kept_rules, total_rules - kept_rules))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
