"""`hdl/scripts/drc_subset.py` — the deck-subset generator behind `--drc-deck metal`.

TODO #77. ASAP7's own DRC deck does not converge on a large design's GDS on a
workstation, so signoff.sh can run a generated subset of it. A subset deck is
only honest if three things hold, and each is one line of code away from failing
silently: a kept rule must never reference a definition that left with a dropped
section (the deck would raise NameError three rules in, or worse, bind a stale
name); the report title must say it is a subset, so a .lyrdb can never be read
as the full deck's answer; and a --drop-rule that matches nothing must fail
loudly rather than "drop" a rule that was never there.

A fourth arrived with `--engine tiled`. The vendored deck asks for `deep`,
`tiles(1000.um)` and `threads(8)` together, and KLayout honours only the first:
deep neither tiles nor threads, so the deck ran on one core of any host. Tiling
is the only thing that threads it, and it is correct ONLY while the tile border
covers the longest distance a kept rule reaches across — so the generator
measures that reach over the kept rules and refuses a border under it. It also
changes what the answer MEANS (per instance, no cell attribution), which is why
the engine is stamped into the report title beside the section list.

These tests run on a synthetic deck, not the vendored one: the property under
test is the generator's, and the vendored deck's own shape is pinned by the
fir6_top validation recorded in TODO #77 (every kept rule reports the same
violations as the full deck).

Ported from the tree the flow was built in, where it sat under one design's
`tests/unit/` although the script it tests is this repository's. Nothing about
the generator changed in the move, so the assertions did not either — only the
root it counts from, and the design whose GDS motivated it, which is named by
size here because no one design is the reason the tool exists.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DRC_SUBSET = REPO_ROOT / "hdl" / "scripts" / "drc_subset.py"

DECK = """<?xml version="1.0" encoding="utf-8"?>
<klayout-macro>
 <interpreter>dsl</interpreter>
 <text>
# a synthetic deck in the vendored deck's shape
if $report_file
  report("SYNTH DRC runset", $report_file)
end

# Use a tile size of 1mm
tiles(1000.um)
# Use a tile border of 10 micron:
tile_borders(1.um)
#no_borders

# Hierachical
deep

# Use 4 CPU cores
threads(8)
m1 = input(19, 0)
active = input(11, 0)
gate = input(7, 0)
class DRC::DRCLayer
  def with_holes(min, max)
    new_data = RBA::Region::new
    DRC::DRCLayer::new(@engine, new_data)
  end
end
info("DRC section")
helper = active - gate
###   ACTIVE
active.width(27.nm).output("ACTIVE.W.1", "min width")
helper.space(9.nm).output("ACTIVE.S.1", "helper spacing")
###   M1
m1.space(25.nm).output("M1.S.2", "min spacing")
##########################################################
if false
m1.ongrid(1.nm).output("GRID", "offgrid")
end
 </text>
</klayout-macro>
"""


def run(deck_text: str, *args: str, tmp_path: Path) -> tuple[int, str, str, Path]:
    src = tmp_path / "in.lydrc"
    out = tmp_path / "out.lydrc"
    src.write_text(deck_text, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(DRC_SUBSET), str(src), str(out), *args],
        capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr, out


def test_kept_sections_survive_and_dropped_ones_do_not(tmp_path: Path) -> None:
    rc, stdout, _, out = run(DECK, "--keep-sections", "^M1$", tmp_path=tmp_path)
    assert rc == 0
    text = out.read_text(encoding="utf-8")
    assert 'output("M1.S.2"' in text
    assert "ACTIVE.W.1" not in text
    assert stdout.split() == ["1", "2"], "counts are rules in sections, kept/dropped"


def test_a_prologue_construction_feeding_only_dropped_rules_goes_with_them(
        tmp_path: Path) -> None:
    """`helper = active - gate` costs real time on a big GDS; when no kept rule
    reads it, it must not run. input() layers always survive (the vendored
    deck's disabled OFFGRID epilogue names every one of them)."""
    _, _, _, out = run(DECK, "--keep-sections", "^M1$", tmp_path=tmp_path)
    text = out.read_text(encoding="utf-8")
    assert "helper = active - gate" not in text
    assert "active = input(11, 0)" in text


def test_a_helper_methods_internal_assignment_is_never_dropped(
        tmp_path: Path) -> None:
    """Found the hard way (#77): `new_data = RBA::Region::new` inside the
    vendored deck's with_holes helper is referenced by no rule section, and
    the first generator dropped it — corrupting the helper for any deck that
    calls it (the front-end subset died in GATE.AUX.2 with a NameError).
    Only construction lines after the deck's own `info("DRC section")` anchor
    are candidates for dropping."""
    _, _, _, out = run(DECK, "--keep-sections", "^M1$", tmp_path=tmp_path)
    text = out.read_text(encoding="utf-8")
    assert "new_data = RBA::Region::new" in text
    assert "helper = active - gate" not in text, \
        "the anchored construction window no longer drops unused constructions"


def test_a_kept_rule_referencing_a_dropped_definition_fails_loudly(
        tmp_path: Path) -> None:
    deck = DECK.replace('m1.space(25.nm).output("M1.S.2", "min spacing")',
                        'm1sub = m1 - gate\nm1sub.space(25.nm).output("M1.S.2", "s")')
    deck = deck.replace('helper.space(9.nm).output("ACTIVE.S.1", "helper spacing")',
                        'm1sub.space(9.nm).output("ACTIVE.S.1", "uses a metal def")')
    rc, _, stderr, _ = run(deck, "--keep-sections", "^ACTIVE$", tmp_path=tmp_path)
    assert rc != 0
    assert "m1sub" in stderr and "kept rule references" in stderr


def test_the_report_title_names_the_subset(tmp_path: Path) -> None:
    """A .lyrdb from a subset deck must say so in its own runset name."""
    _, _, _, out = run(DECK, "--keep-sections", "^M1$", tmp_path=tmp_path)
    assert 'report("SYNTH DRC runset (subset: sections ^M1$)"' in out.read_text(
        encoding="utf-8")


def test_dropping_a_rule_that_is_not_there_is_an_error(tmp_path: Path) -> None:
    rc, _, stderr, _ = run(DECK, "--drop-rule", "NO.SUCH.RULE", tmp_path=tmp_path)
    assert rc != 0
    assert "NO.SUCH.RULE" in stderr


def test_drop_rule_removes_exactly_the_named_rule(tmp_path: Path) -> None:
    rc, stdout, _, out = run(DECK, "--drop-rule", "ACTIVE.S.1", tmp_path=tmp_path)
    assert rc == 0
    text = out.read_text(encoding="utf-8")
    assert 'output("ACTIVE.S.1"' not in text
    assert 'output("ACTIVE.W.1"' in text and 'output("M1.S.2"' in text
    assert stdout.split() == ["2", "1"]


def test_the_generator_refuses_a_no_op(tmp_path: Path) -> None:
    rc, _, stderr, _ = run(DECK, tmp_path=tmp_path)
    assert rc != 0
    assert "nothing to do" in stderr


def test_a_clean_subset_drc_is_not_a_signoff(tmp_path: Path) -> None:
    """A `--drc-deck metal` run with 0 violations records `clean-subset`, and
    signoff.sh's gate must read that as NOT signed off (exit 2): the rules
    outside the kept sections never ran on this design. The gate block is lifted verbatim out of
    signoff.sh and executed against a synthetic record, the same technique
    (and the same anchor) as test_signoff_gate.run_gate — self-contained here
    so this file pins every #77 property on its own."""
    import shlex
    signoff_sh = REPO_ROOT / "hdl" / "scripts" / "signoff.sh"
    anchor = ("\n# ------------------------------------------------------------"
              "---- the gate ---\n")
    text = signoff_sh.read_text(encoding="utf-8")
    assert text.count(anchor) == 1, "the gate can no longer be lifted out"
    # The gate's list membership, signoff.sh's own `among`, lifted with it.
    among = re.search(r"^among\(\) \{.*\}$", text, re.M)
    assert among, "signoff.sh no longer defines among() on one line"
    record = tmp_path / "signoff.txt"
    record.write_text(
        "design\tprobe\ntop\tprobe_top\nvariant\tbase\n"
        "drc\tclean-subset\t7\t0 violations from the metal-stack subset — "
        "the front-end rules did not run on this design (#77)\n"
        "lvs\tpass\t7\t6_lvs.lvsdb written\n"
        "glsim\tpass\t7\tevery compared output identical on every cycle\n",
        encoding="utf-8")
    prelude = "\n".join([
        "set -euo pipefail",
        f". {shlex.quote(str(REPO_ROOT / 'hdl' / 'scripts' / 'verdict.sh'))}",
        among.group(0),
        "warn() { printf '[signoff] warn: %s\\n' \"$*\" >&2; }",
        "bad()  { printf '[signoff] %s\\n' \"$*\"; }",
        "good() { printf '[signoff] %s\\n' \"$*\"; }",
        f"REPO_DIR={shlex.quote(str(REPO_ROOT))}",
        "TOP=probe_top", "VARIANT=base", "ALL_LEGS=(drc lvs glsim)",
        f"SIGNOFF_TXT={shlex.quote(str(record))}", "",
    ])
    proc = subprocess.run(["bash", "-c", prelude + text.split(anchor, 1)[1]],
                          capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 2
    assert "NOT SIGNED OFF" in out
    assert "metal-stack subset" in out


# --------------------------------------------------------------- the engine ---
#
# The vendored deck's engine block asks for three things KLayout does not do
# together. Measured on fir6_top's GDS with the metal-stack subset: deep runs at
# 104 % CPU with threads(8), 92 % with threads(1) and 110 % with threads(32) --
# and at 100 % under KLayout 0.30.7 as well, so the pinned 0.28.12 is not what
# makes it serial. Dropping `deep` is not enough either: 1 mm tiles over a die a
# few hundred um across is ONE tile, and that measured 96 %. Only flat with a
# tile that actually cuts the die threads -- 11.4 s at 1654 % against deep's
# 60.1 s at 111 %, same host, same subset, 26 violations against 1743. It holds
# at scale too: on a 337 090-instance layout, 260 s of wall to the V1/M1
# enclosure rule against deep's 1 038 s over the same ten deck lines.

def test_the_default_engine_leaves_the_decks_own_block_alone(tmp_path: Path) -> None:
    """Every number this repository has recorded came from the deep engine.
    Generating a subset must not quietly move that floor."""
    _, _, _, out = run(DECK, "--keep-sections", "^M1$", tmp_path=tmp_path)
    text = out.read_text(encoding="utf-8")
    assert "\ndeep\n" in text
    assert "tiles(1000.um)" in text and "threads(8)" in text
    assert "PER INSTANCE" not in text


def test_engine_tiled_replaces_the_whole_block_and_says_so(tmp_path: Path) -> None:
    _, _, _, out = run(DECK, "--keep-sections", "^M1$",
                       "--engine", "tiled", "--tile-um", "20", "--threads", "32",
                       tmp_path=tmp_path)
    text = out.read_text(encoding="utf-8")
    assert "\ndeep\n" not in text, "the deep engine must be gone, not merely outvoted"
    assert "tiles(20.um)" in text and "tiles(1000.um)" not in text
    assert "threads(32)" in text and "threads(8)" not in text
    # ...and the title carries it, so a .lyrdb can never be read as a deep run's.
    assert "engine tiled 20um/1um x32, counts PER INSTANCE" in text


def test_engine_tiled_refuses_a_border_under_a_kept_rules_reach(tmp_path: Path) -> None:
    """The whole correctness condition in one line. A tile border shorter than
    the longest distance a rule reaches across is wrong at every tile edge and
    reports nothing about it -- which is how ACTIVE.LUP.1, whose 30 um sizing
    is 30x the border the vendored deck sets, would have silently lied."""
    deck = DECK.replace('m1.space(25.nm).output("M1.S.2", "min spacing")',
                        'm1.sized(30.um).output("M1.LUP.1", "a rule that reaches far")')
    rc, _, stderr, _ = run(deck, "--keep-sections", "^M1$", "--engine", "tiled",
                           tmp_path=tmp_path)
    assert rc != 0
    assert "tile border of at least 30 um" in stderr
    assert "M1.LUP.1" in stderr, "the message has to name the rule that asks for it"


def test_the_reach_is_measured_over_the_KEPT_rules_only(tmp_path: Path) -> None:
    """The same far-reaching rule in a section this subset drops must not veto
    it -- that is the point of carving the deck in the first place."""
    deck = DECK.replace('active.width(27.nm).output("ACTIVE.W.1", "min width")',
                        'active.sized(30.um).output("ACTIVE.LUP.1", "far")')
    rc, _, stderr, out = run(deck, "--keep-sections", "^M1$", "--engine", "tiled",
                             tmp_path=tmp_path)
    assert rc == 0, stderr
    assert "tiles(" in out.read_text(encoding="utf-8")


def test_a_shape_filter_is_not_a_reach(tmp_path: Path) -> None:
    """`with_length(36.nm..100.mm)` bounds a shape's own edge, it does not make
    the rule look 100 mm away. Counting it would make every tiled run refuse."""
    deck = DECK.replace('m1.space(25.nm).output("M1.S.2", "min spacing")',
                        'm1.space(25.nm).polygons.not_interacting('
                        'm1.edges.with_length(36.nm..100.mm)).output("M1.S.2", "s")')
    rc, _, stderr, _ = run(deck, "--keep-sections", "^M1$", "--engine", "tiled",
                           tmp_path=tmp_path)
    assert rc == 0, stderr


def test_a_deck_whose_engine_block_is_not_the_known_one_fails_loudly(
        tmp_path: Path) -> None:
    """Rewriting an engine block this script has not read would emit a deck that
    is half one engine and half the other. Refuse instead."""
    deck = DECK.replace("# Hierachical\ndeep\n", "# Hierachical\ndeep\nflat\n")
    rc, _, stderr, _ = run(deck, "--keep-sections", "^M1$", "--engine", "tiled",
                           tmp_path=tmp_path)
    assert rc != 0
    assert "engine block" in stderr


# ------------------------------------------------- the engine, read back in ---
#
# The other half of the same property: a report the flat engine wrote cannot
# answer the question signoff.txt's drc_violations_design/library rows ask. Deep
# names the cell a violation sits in; flat names the top cell for every item and
# repeats the item once per instance. Measured on fir6_top: 26 against 1743,
# agreeing exactly on the rules whose violations really are in the top cell
# (M1.S.2 6, M1.S.6 2, M4.S.5 8) and multiplying by the placement count where
# they are not (V4.M5.AUX.2 2 -> 980).

DRC_BREAKDOWN = REPO_ROOT / "hdl" / "scripts" / "drc_breakdown.py"

LYRDB = """<?xml version="1.0" encoding="utf-8"?>
<report-database>
 <top-cell>probe_top</top-cell>
 <categories>
  <category>
   <name>M1.S.2</name>
   <description>M1.S.2 : min spacing</description>
  </category>
 </categories>
 <items>
  <item><category>'M1.S.2'</category><cell>probe_top</cell></item>
  <item><category>'M1.S.2'</category><cell>probe_top</cell></item>
  <item><category>'M1.S.2'</category><cell>VENDOR_CELL_X</cell></item>
 </items>
</report-database>
"""


def run_breakdown(*args: str, tmp_path: Path) -> tuple[int, str, str]:
    lyrdb = tmp_path / "drc.lyrdb"
    lyrdb.write_text(LYRDB, encoding="utf-8")
    tsv = tmp_path / "drc.tsv"
    proc = subprocess.run(
        [sys.executable, str(DRC_BREAKDOWN), str(lyrdb), "probe_top", str(tsv), *args],
        capture_output=True, text=True)
    return proc.returncode, proc.stdout, tsv.read_text(encoding="utf-8") if tsv.exists() else ""


def test_a_deep_report_still_splits_design_from_library(tmp_path: Path) -> None:
    rc, stdout, tsv = run_breakdown(tmp_path=tmp_path)
    assert rc == 0
    assert stdout.split("\n")[0].split() == ["3", "2", "1"]
    assert "vendored ASAP7 geometry" in tsv


def test_a_flat_report_reports_the_split_as_unknown_not_as_zero(
        tmp_path: Path) -> None:
    """`-`, not 0. Under the flat engine every item names the top cell, so a
    numeric split would read as "all of them are this design's" — the one
    conclusion the report cannot support."""
    rc, stdout, tsv = run_breakdown("--flat-engine", tmp_path=tmp_path)
    assert rc == 0
    assert stdout.split("\n")[0].split() == ["3", "-", "-"]
    assert "FLAT ENGINE" in tsv and "per INSTANCE" in tsv
    assert "vendored ASAP7 geometry" not in tsv


# ------------------------------------------------------------ one rule alone ---
#
# TODO #122. ACTIVE.LUP.1 is the one rule whose engine is not the deck's: it
# sizes every p-type active polygon by 30 um, and on a 947 453-instance layout
# the deep engine ran 24 h past 260 GB inside it and never finished, where every
# other front-end rule converged at 52 GB. Flat per tile it is one merge, so the
# rule is carved out alone (--keep-rule) and tiled with its own reach as the
# border, while the rest of the front end stays deep (--drop-rule).

LUP_DECK = DECK.replace(
    'active.width(27.nm).output("ACTIVE.W.1", "min width")',
    'active.width(27.nm).output("ACTIVE.W.1", "min width")\n'
    '(active & gate).sized(30.um).not_interacting(active).size(-30.um)'
    '.output("ACTIVE.LUP.1", "tap distance")')


def test_keep_rule_keeps_exactly_the_named_rule_and_what_it_reads(tmp_path: Path) -> None:
    rc, stdout, stderr, out = run(DECK, "--keep-rule", "ACTIVE.S.1", tmp_path=tmp_path)
    assert rc == 0, stderr
    text = out.read_text(encoding="utf-8")
    assert 'output("ACTIVE.S.1"' in text
    assert "ACTIVE.W.1" not in text and "M1.S.2" not in text
    assert "helper = active - gate" in text, "the construction the kept rule reads stays"
    assert "###   M1" not in text, "a section left with no rule goes whole"
    assert stdout.split() == ["1", "2"]
    assert 'report("SYNTH DRC runset (subset: only ACTIVE.S.1)"' in text


def test_keep_rule_that_is_not_there_is_an_error(tmp_path: Path) -> None:
    rc, _, stderr, _ = run(DECK, "--keep-rule", "NO.SUCH.RULE", tmp_path=tmp_path)
    assert rc != 0
    assert "NO.SUCH.RULE" in stderr


def test_keep_rule_drops_an_in_section_construction_nobody_reads(tmp_path: Path) -> None:
    """The metal sections build m1long and the like with a spacing pass over
    the whole layer; a deck that keeps one rule of the section must not pay
    for a construction no kept line reads."""
    deck = DECK.replace(
        'm1.space(25.nm).output("M1.S.2", "min spacing")',
        'm1long = m1.space(20.nm).polygons\n'
        'm1long.space(25.nm).output("M1.S.2", "min spacing")\n'
        'm1.width(18.nm).output("M1.W.1", "min width")')
    rc, stdout, stderr, out = run(deck, "--keep-rule", "M1.W.1", tmp_path=tmp_path)
    assert rc == 0, stderr
    text = out.read_text(encoding="utf-8")
    assert 'output("M1.W.1"' in text and "M1.S.2" not in text
    assert "m1long" not in text
    assert stdout.split() == ["1", "3"]
    rc, _, stderr, out = run(deck, "--keep-rule", "M1.S.2", tmp_path=tmp_path)
    assert rc == 0, stderr
    assert "m1long = m1.space(20.nm).polygons" in out.read_text(encoding="utf-8"), \
        "...and must keep the one the kept rule does read"


def test_the_latch_up_rule_alone_tiles_only_with_its_own_reach_as_the_border(tmp_path: Path) -> None:
    """Tiling the rule alone is refused under its 30 um reach and allowed at it.
    signoff.sh no longer asks for this: on cva6-ara the tiled run held 11 M
    clipped 60 um pieces and died at a 70G cap in 146 s (#122) -- but the
    generator's border guard is the same guard, and it still holds."""
    rc, _, stderr, _ = run(LUP_DECK, "--keep-rule", "ACTIVE.LUP.1", "--engine", "tiled",
                           tmp_path=tmp_path)
    assert rc != 0
    assert "tile border of at least 30 um" in stderr and "ACTIVE.LUP.1" in stderr
    rc, stdout, stderr, out = run(LUP_DECK, "--keep-rule", "ACTIVE.LUP.1", "--engine", "tiled",
                                  "--tile-border-um", "30", "--tile-um", "72", "--threads", "32",
                                  tmp_path=tmp_path)
    assert rc == 0, stderr
    text = out.read_text(encoding="utf-8")
    assert "tile_borders(30.um)" in text and "tiles(72.um)" in text and "\ndeep\n" not in text
    assert 'output("ACTIVE.LUP.1"' in text and "ACTIVE.W.1" not in text
    assert stdout.split() == ["1", "3"]
    assert "only ACTIVE.LUP.1; engine tiled 72um/30um x32" in text


def test_the_front_end_minus_the_latch_up_rule_stays_deep(tmp_path: Path) -> None:
    """The other half of the split: every section but the metal stack, with
    ACTIVE.LUP.1 dropped, on the deck's own engine."""
    rc, stdout, stderr, out = run(LUP_DECK, "--keep-sections", "^(?!(M[1-9]|V[0-9])$)",
                                  "--drop-rule", "ACTIVE.LUP.1", tmp_path=tmp_path)
    assert rc == 0, stderr
    text = out.read_text(encoding="utf-8")
    assert 'output("ACTIVE.W.1"' in text and 'output("ACTIVE.S.1"' in text
    assert 'output("ACTIVE.LUP.1"' not in text and "M1.S.2" not in text, \
        "the rule is gone; its name stays in the title, which says what was dropped"
    assert "\ndeep\n" in text
    assert stdout.split() == ["2", "2"]


# ------------------------------------------------------- growing stepwise ---
#
# TODO #122. The deck's own ACTIVE.LUP.1 sizes 3.3 M rectangles by 30 um on
# cva6-ara and no engine finished the overlap. --grow-stepwise rewrites the
# sizing as flatten + doubling steps with a merge after each -- the same union,
# because sizing a rectilinear shape is a Minkowski sum with a square and those
# add. The generator half is tested on the synthetic deck; the claim that the
# answer is the deck's own is tested against the vendored deck in KLayout.

def test_grow_stepwise_rewrites_only_reaches_of_a_micron_or_more(tmp_path: Path) -> None:
    deck = LUP_DECK.replace(
        'active.width(27.nm).output("ACTIVE.W.1", "min width")',
        'active.sized(5.nm).width(27.nm).output("ACTIVE.W.1", "min width")')
    rc, stdout, stderr, out = run(deck, "--grow-stepwise", tmp_path=tmp_path)
    assert rc == 0, stderr
    text = out.read_text(encoding="utf-8")
    assert ".grown(30).not_interacting(active)" in text
    assert "active.sized(5.nm).width" in text, "a nanometre sizing is not the problem and stays"
    assert "def grown(total)" in text and "r = self.flatten" in text
    assert "while done &lt; total" in text, "the deck is XML; a bare < breaks the macro"
    assert "grown stepwise (1)" in text


def test_grow_stepwise_with_nothing_to_grow_is_an_error(tmp_path: Path) -> None:
    rc, _, stderr, _ = run(DECK, "--keep-sections", "^M1$", "--grow-stepwise", tmp_path=tmp_path)
    assert rc != 0 and "found no .sized" in stderr


def test_a_grown_rule_still_reaches_its_distance(tmp_path: Path) -> None:
    """The rewrite must not hide the 30 um reach from the tile-border guard."""
    rc, _, stderr, _ = run(LUP_DECK, "--keep-rule", "ACTIVE.LUP.1", "--grow-stepwise",
                           "--engine", "tiled", tmp_path=tmp_path)
    assert rc != 0 and "tile border of at least 30 um" in stderr


def _vendored_deck() -> Path | None:
    for root in (REPO_ROOT, Path(subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--path-format=absolute",
             "--git-common-dir"], capture_output=True, text=True).stdout.strip()).parent):
        deck = root / "toolchains/openroad/flow/platforms/asap7/drc/asap7.lydrc"
        if deck.is_file():
            return deck
    return None


def _klayout() -> str | None:
    proc = subprocess.run(["bash", str(REPO_ROOT / "hdl/scripts/klayout-capped.sh"), "--resolve"],
                          capture_output=True, text=True)
    return proc.stdout.strip() if proc.returncode == 0 and proc.stdout.strip() else None


LUP_LAYOUT = """
import pya
ly = pya.Layout(); ly.dbu = 0.001
L = {k: ly.layer(n, 0) for k, n in dict(nwell=1, gate=7, active=11, nsel=12, psel=13).items()}
top = ly.create_cell("TOP")
def um(x): return int(round(x * 1000))
def box(c, layer, x0, y0, x1, y1): c.shapes(L[layer]).insert(pya.Box(um(x0), um(y0), um(x1), um(y1)))
nmos = ly.create_cell("NMOS"); box(nmos, "active", 0, 0, 0.2, 0.1); box(nmos, "gate", 0.09, -0.05, 0.11, 0.15); box(nmos, "nsel", -0.05, -0.1, 0.25, 0.2)
pmos = ly.create_cell("PMOS"); box(pmos, "active", 0, 0, 0.2, 0.1); box(pmos, "gate", 0.09, -0.05, 0.11, 0.15); box(pmos, "psel", -0.05, -0.1, 0.25, 0.2); box(pmos, "nwell", -0.2, -0.2, 0.4, 0.3)
ptap = ly.create_cell("PTAP"); box(ptap, "active", 0, 0, 0.2, 0.1); box(ptap, "psel", -0.05, -0.1, 0.25, 0.2)
ntap = ly.create_cell("NTAP"); box(ntap, "active", 0, 0, 0.2, 0.1); box(ntap, "nsel", -0.05, -0.1, 0.25, 0.2); box(ntap, "nwell", -0.2, -0.2, 0.4, 0.3)
def put(c, x, y): top.insert(pya.CellInstArray(c.cell_index(), pya.Trans(um(x), um(y))))
put(nmos, 0, 0); put(ptap, 10, 0)                     # tapped nMOS           -> pass
for x in (200, 250, 300): put(nmos, x, 0)             # a chain whose first device
put(ptap, 190, 0)                                     #   has the tap         -> pass (merged blob)
put(nmos, 600, 0); put(nmos, 640, 0)                  # no tap in reach        -> fail
put(pmos, 0, 300); put(ntap, 20, 300)                 # tapped pMOS           -> pass
put(pmos, 400, 300)                                   # lone pMOS             -> fail
for i in range(40): put(nmos, 1000 + 0.5 * i, 0)      # a dense row 61 um from
put(ptap, 1080.5, 0)                                  #   its tap             -> fail
ly.write(out)
"""


def test_the_grown_rule_gives_the_decks_own_answer(tmp_path: Path) -> None:
    """The vendored ACTIVE.LUP.1 on its own engine against the stepwise rewrite,
    over a layout where the rule fires and where the merged-blob semantics matter
    (a chain passes through its neighbours' growth). Same polygons, item for item."""
    import pytest
    import re
    deck, kl = _vendored_deck(), _klayout()
    if deck is None or kl is None:
        pytest.skip("needs the vendored ASAP7 deck and a KLayout")
    gds = tmp_path / "lup.gds"
    (tmp_path / "mk.py").write_text(LUP_LAYOUT, encoding="utf-8")
    subprocess.run([kl, "-b", "-rd", f"out={gds}", "-r", str(tmp_path / "mk.py")], check=True)
    found = {}
    for name, extra in (("orig", []), ("grown", ["--grow-stepwise"])):
        sub = tmp_path / f"{name}.lydrc"
        subprocess.run([sys.executable, str(DRC_SUBSET), str(deck), str(sub),
                        "--keep-rule", "ACTIVE.LUP.1", *extra], check=True, capture_output=True)
        rdb = tmp_path / f"{name}.lyrdb"
        subprocess.run([kl, "-b", "-rd", f"in_gds={gds}", "-rd", f"report_file={rdb}",
                        "-r", str(sub)], check=True, capture_output=True)
        found[name] = sorted(re.findall(r"<value>(.*?)</value>", rdb.read_text(encoding="utf-8")))
    assert len(found["orig"]) == 3, found["orig"]
    assert found["grown"] == found["orig"]
