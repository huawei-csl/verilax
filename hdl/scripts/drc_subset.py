#!/usr/bin/env python3
"""Carve a subset out of a KLayout .lydrc DRC deck, without editing the deck (TODO #77).

    drc_subset.py <in.lydrc> <out.lydrc> --keep-sections '^(M[1-9]|V[0-9])$'
    drc_subset.py <in.lydrc> <out.lydrc> --drop-rule ACTIVE.LUP.1
    drc_subset.py <in.lydrc> <out.lydrc> --keep-sections ... --engine tiled
    drc_subset.py <in.lydrc> <out.lydrc> --keep-rule ACTIVE.LUP.1 --grow-stepwise

WHY THIS EXISTS. ASAP7's own deck does not converge on a 181 MB GDS
on a workstation: the run dies inside ACTIVE.LUP.1, the latch-up rule, which
sizes every ACTIVE polygon by 30 um and then asks for non-interaction — on a
die a few hundred um across that makes every sized polygon overlap thousands of
others, and memory grows without bound (measured: killed at 29 GiB, and again
at 4.4 GiB, both inside the same rule). The rules a ROUTER can actually violate
are the metal-stack ones (M1..M9, V0..V9); the front-end rules read layers only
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

--keep-rule NAME keeps only the named rules: within the kept sections every
other output line goes, a section left with no rule goes entirely (and its
definitions fall under the guard above), and a construction line in a
surviving section that no kept line reads is dropped the way an unused
prologue construction is. It exists for the one rule the deck's own expression
cannot finish (TODO #122): ACTIVE.LUP.1, carved out alone so the rest of the
front end can run without it (`--keep-sections` for everything but the metal
stack, `--drop-rule ACTIVE.LUP.1`).

--grow-stepwise, AND WHY ACTIVE.LUP.1 NEEDS IT. The rule sizes every MOS active
polygon by 30 um -- a hundred cell pitches -- and asks which merged blob touches
no tap. On cva6-ara's 947 453 instances that is 3.3 M rectangles of 60 um, each
overlapping thousands of others, and every engine choked on the overlap: deep
ran 24 h past 260 GB in the not_interacting (2026-10-13); flat and tiled with a
30 um border died at a 70G cap in 146 s, holding 11 M clipped pieces; plain flat
died at 24G before it had even selected the MOS active.

The flag rewrites `.sized(D)` for D >= 1 um in the kept lines as `.grown(D)`, a
helper written into the deck: flatten, then size in doubling steps from 50 nm
with a merge after each. For rectilinear shapes sizing is the Minkowski sum
with a square, and B(a) + B(b) = B(a + b), so the union is exactly the deck's
own sized(D); the merges only keep each step's overlap local. The selection
before it stays on the deck's deep engine, where it is cheap (279 hierarchical
polygons). Measured on cva6-ara: 541 s, 8.6 GiB peak, on one core. It is the
deck's rule and the deck's answer, not a stricter or a looser one -- see
scripts/tests/test_drc_subset.py for the layout that proves the two agree,
chain and all.

--engine, AND WHY ITS DEFAULT IS deep. The vendored deck's engine block asks for
three things that do not compose: `tiles(1000.um)`, `deep`, and `threads(8)`.
KLayout's deep engine does not tile and does not thread -- measured on fir6_top's
GDS, where this subset runs at 104 % CPU with threads(8), 92 % with threads(1)
and 110 % with threads(32), all reporting the identical 26 violations, and again
at 100 % under KLayout 0.30.7, so the pinned 0.28.12 is not what makes it serial.
Nor is dropping `deep` enough on its own: 1 mm tiles over a die a few hundred um
across is ONE tile, and flat-with-one-tile measured 96 % CPU. Only flat with a
tile small enough to cut the die threads at all -- 5 um tiles, 32 threads, 702 %
CPU, 27 s against the deep engine's 108 s on the same GDS.

It holds at scale: on a 337 090-instance ASAP7 layout, tiled-32 reached the V1/M1
enclosure rule in 260 s of wall where deep took 1 038 s over the same ten deck
lines -- 4x, on a layer of 15 758 475 drawn and 3 825 hierarchical polygons, so
the cores win even where the hierarchy is worth four thousand to one. (Time such
a run from OUTSIDE: KLayout's verbose `Elapsed:` is wall time under deep and
aggregated THREAD time under tiled, and 2 311 s of it fitted in those 260 s.)

`--engine tiled` is OPT-IN all the same, because it is not the same answer. A
violation inside a cell instantiated N times is reported ONCE by the deep engine
and N times by the flat one, and the flat one names the top cell for every item.
Measured on fir6_top: 26 against 1743, agreeing exactly where the violations are
in the top cell (M1.S.2 6, M1.S.6 2, M4.S.5 8) and multiplying by the instance
count where they are not (V4.M5.AUX.2 2 -> 980). So a tiled run cannot answer
`drc_breakdown.py`'s design-versus-library split at all -- pass it --flat-engine
and it says so -- and its totals are not comparable with any deep run's.

Tiling is only CORRECT when the tile border covers the largest distance a kept
rule reaches across, so the script measures that reach over the kept lines and
refuses a border smaller than it. The metal stack reaches 1.0 um (m8.sized(-1.um)),
exactly what the vendored deck's own tile_borders(1.um) covers. The full deck
reaches 1 mm, in GATE.AUX.2's gate.sized(1.dbu,1.mm), and ACTIVE.LUP.1 alone
reaches 30 um (and is not tiled: see --grow-stepwise) -- so the deck as shipped would be wrong at every tile edge if it
ever did tile, which is a second reason the subset is the thing to tile and the
full deck is not.

Prints `kept dropped` rule counts on stdout.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

SECTION_RE = re.compile(r"^###(?!#)\s*(\S.*?)\s*$")  # '###   M1', '### ACTIVE'
BANNER_RE = re.compile(r"^#{5,}\s*$")                # ends the rule-section area
ASSIGN_RE = re.compile(r"^\s*(?:\(\s*(\w+)\s*,\s*(\w+)\s*\)|(\w+))\s*=[^=]")
OUTPUT_RE = re.compile(r'\.output\(')

# The engine block the ASAP7 deck ships. Matched as a unit rather than line by
# line so that a deck whose block has been edited fails loudly here instead of
# emitting a deck that is half one engine and half the other.
ENGINE_RE = re.compile(
    r"^# Use a tile size of 1mm\n"
    r"tiles\([^)]*\)\n"
    r"# Use a tile border of [^\n]*\n"
    r"tile_borders\([^)]*\)\n"
    r"#no_borders\n"
    r"\n"
    r"# Hierachical\n"
    r"deep\n"
    r"\n"
    r"# Use [^\n]*\n"
    r"threads\([^)]*\)$", re.M)

STRING_RE = re.compile(r'"(?:[^"\\]|\\.)*"')
# .with_length(36.nm..100.mm) and .without_length(...) are FILTERS on a shape's
# own dimensions, not distances the rule reaches across, so their literals must
# not be mistaken for a reach.
FILTER_RE = re.compile(r"\.with(?:out)?_\w+\s*\([^()]*\)")
DIST_RE = re.compile(r"(\d+(?:\.\d+)?)\.(nm|um|mm)\b")
UM = {"nm": 1e-3, "um": 1.0, "mm": 1e3}
SIZED_RE = re.compile(r"\.sized\((\d+(?:\.\d+)?)\.(nm|um|mm)\)")
GROWN_RE = re.compile(r"\.grown\((\d+(?:\.\d+)?)\)")

# The helper --grow-stepwise writes into the deck, after its own helpers. XML
# escaped, because the deck is a .lydrc macro and its text is an XML element.
GROWN_HELPER = '''
# grown(d), written by drc_subset.py --grow-stepwise (TODO #122): the union of
# the polygons sized by d, built in doubling steps from 50 nm with a merge after
# each. For rectilinear shapes sizing is a Minkowski sum with a square and
# B(a) + B(b) = B(a+b), so this is the deck's own sized(d) -- without the
# overlap of millions of d-sized squares that no engine finished on cva6-ara.
class DRC::DRCLayer
  def grown(total)
    r = self.flatten
    done = 0.0
    step = 0.05
    while done &lt; total - 1e-9
      s = [step, total - done].min
      r = r.sized(s).merged
      done += s
      step *= 2
    end
    r
  end
end
'''


def max_reach_um(body: str) -> tuple[float, str]:
    """The largest distance the kept rules reach across, and the line carrying it.

    A tile border smaller than this makes a tiled run WRONG at every tile edge,
    silently -- so this is what --engine tiled is checked against. Strings go
    first (a rule's description quotes its own dimensions in prose) and the
    with_*/without_* filters after them.
    """
    best, where = 0.0, ""
    for line in body.splitlines():
        stripped = FILTER_RE.sub("", STRING_RE.sub('""', line))
        for value in GROWN_RE.findall(stripped):
            if float(value) > best:
                best, where = float(value), line.strip()
        for value, unit in DIST_RE.findall(stripped):
            um = float(value) * UM[unit]
            if um > best:
                best, where = um, line.strip()
    return best, where


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("deck", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--keep-sections", metavar="REGEX", default=None,
                    help="keep only rule sections whose header name matches")
    ap.add_argument("--drop-rule", action="append", default=[], metavar="NAME",
                    help="drop every line carrying this rule name (repeatable)")
    ap.add_argument("--keep-rule", action="append", default=[], metavar="NAME",
                    help="keep only the rules with these names (repeatable); a "
                         "section left with none goes with the dropped ones")
    ap.add_argument("--grow-stepwise", action="store_true",
                    help="rewrite each kept .sized(D) with D >= 1 um as a stepwise, "
                         "merged growth -- the same union, without the overlap blowup")
    ap.add_argument("--engine", choices=("deep", "tiled"), default="deep",
                    help="deep (the deck's own, hierarchical, one core) or tiled "
                         "(flat, threaded, a DIFFERENT answer -- read the header)")
    ap.add_argument("--tile-um", type=float, default=20.0, metavar="UM",
                    help="tiled: tile size (default 20); the die must be several "
                         "tiles across or nothing is parallelised")
    ap.add_argument("--tile-border-um", type=float, default=1.0, metavar="UM",
                    help="tiled: tile border (default 1, the deck's own); must "
                         "cover the largest distance a kept rule reaches across")
    ap.add_argument("--threads", type=int, default=0, metavar="N",
                    help="tiled: worker threads (default: every core this host has)")
    args = ap.parse_args(argv[1:])
    if (args.keep_sections is None and not args.drop_rule and not args.keep_rule
            and not args.grow_stepwise):
        ap.error("nothing to do: give --keep-sections, --keep-rule, --drop-rule and/or --grow-stepwise")
    keep = re.compile(args.keep_sections) if args.keep_sections else None
    threads = args.threads or os.cpu_count() or 1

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

    def assigned(line: str) -> list[str]:
        m = ASSIGN_RE.match(line)
        return [g for g in (m.groups() if m else ()) if g]

    # --keep-rule: only the named rules' output lines survive inside the kept
    # sections. A section left with no rule is dropped whole, so its
    # definitions fall under the dropped-section guard below; a construction
    # inside a surviving section that no remaining line reads goes too, since
    # it would be computed for nothing (the metal sections' m1long and the
    # like each cost a spacing pass over the whole layer).
    if args.keep_rule:
        for r in args.keep_rule:
            if not any('"%s"' % r in l for _, b in sections for l in b):
                sys.exit("drc_subset: --keep-rule %s matches nothing in %s" % (r, args.deck))
        survivors: list[tuple[str, list[str]]] = []
        for name, body in kept_sections:
            lines_kept = [l for l in body if not OUTPUT_RE.search(l)
                          or any('"%s"' % r in l for r in args.keep_rule)]
            if not any(OUTPUT_RE.search(l) for l in lines_kept):
                dropped_sections.append((name, body))
                continue
            survivors.append((name, lines_kept))
        rest = "".join(l for _, b in survivors for l in b) + "".join(epilogue)
        kept_sections = []
        for name, body in survivors:
            pruned = []
            for line in body:
                names = assigned(line)
                if names and not OUTPUT_RE.search(line):
                    others = rest.replace(line, "", 1)
                    if not any(re.search(r"\b%s\b" % re.escape(n), others) for n in names):
                        continue
                pruned.append(line)
            kept_sections.append((name, pruned))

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

    grown = 0
    if args.grow_stepwise:
        def grow(m: re.Match) -> str:
            um = float(m.group(1)) * UM[m.group(2)]
            if um < 1.0:
                return m.group(0)
            return ".grown(%g)" % um
        for i, (n, b) in enumerate(kept_sections):
            out = []
            for line in b:
                new_line, k = SIZED_RE.subn(grow, line) if OUTPUT_RE.search(line) else (line, 0)
                grown += sum(1 for _ in SIZED_RE.finditer(line)) - len(SIZED_RE.findall(new_line))
                out.append(new_line)
            kept_sections[i] = (n, out)
        if grown == 0:
            sys.exit("drc_subset: --grow-stepwise found no .sized(D >= 1 um) in the kept rules")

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

    # The engine block, rewritten or left exactly as the deck wrote it. Nothing
    # here touches a rule: `deep` and `tiles` are the two mutually exclusive
    # engines KLayout offers and the vendored block asks for both, so choosing
    # one is choosing which of the deck's own statements to honour.
    if args.engine == "tiled":
        reach, line = max_reach_um(kept_text)
        if reach > args.tile_border_um:
            sys.exit("drc_subset: --engine tiled needs a tile border of at least "
                     "%g um for these rules, not %g — a border under the longest "
                     "distance a rule reaches across is wrong at every tile edge, "
                     "and silently. The rule that asks for it:\n  %s"
                     % (reach, args.tile_border_um, line))
        engine = ("# ENGINE: flat + tiles, written by drc_subset.py --engine tiled.\n"
                  "# The deck's own `deep` is dropped: KLayout's deep engine neither\n"
                  "# tiles nor threads, so the deck's tiles() and threads() were dead\n"
                  "# beside it. Counts here are PER INSTANCE and every item names the\n"
                  "# top cell — not the same answer as a deep run, by construction.\n"
                  "tiles(%g.um)\n"
                  "tile_borders(%g.um)\n"
                  "threads(%d)" % (args.tile_um, args.tile_border_um, threads))
        def swap_engine(text: str) -> tuple[str, int]:
            return ENGINE_RE.subn(lambda m: engine, text)
    else:
        def swap_engine(text: str) -> tuple[str, int]:
            return text, 1

    # Stamp the report title so the .lyrdb names what it is.
    desc = []
    if keep:
        desc.append("sections %s" % args.keep_sections)
    if args.keep_rule:
        desc.append("only %s" % ",".join(args.keep_rule))
    if args.drop_rule:
        desc.append("minus %s" % ",".join(args.drop_rule))
    if args.engine == "tiled":
        desc.append("engine tiled %gum/%gum x%d, counts PER INSTANCE"
                    % (args.tile_um, args.tile_border_um, threads))
    if grown:
        desc.append("sized >= 1um grown stepwise (%d)" % grown)
    stamp = "subset: " + "; ".join(desc)
    if grown:
        at = next((i for i, l in enumerate(kept_prologue) if 'info("DRC section")' in l),
                  len(kept_prologue))
        kept_prologue[at:at] = [GROWN_HELPER]
    stamped, n_rep = re.subn(r'report\("([^"]*)"', r'report("\1 (%s)"' % stamp,
                             "".join(kept_prologue))
    if n_rep == 0:
        sys.exit("drc_subset: no report(...) line found in the deck's prologue")
    stamped, n_eng = swap_engine(stamped)
    if n_eng != 1:
        sys.exit("drc_subset: the deck's engine block is not the one this script "
                 "knows how to rewrite (matched %d times in %s) — read it before "
                 "asking for --engine tiled" % (n_eng, args.deck))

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
