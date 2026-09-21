"""`hdl/scripts/drc_subset.py` — the deck-subset generator behind `--drc-deck metal`.

TODO #77. ASAP7's own DRC deck does not converge on a large design's GDS on a
workstation, so signoff.sh can run a generated subset of it. A subset deck is
only honest if three things hold, and each is one line of code away from failing
silently: a kept rule must never reference a definition that left with a dropped
section (the deck would raise NameError three rules in, or worse, bind a stale
name); the report title must say it is a subset, so a .lyrdb can never be read
as the full deck's answer; and a --drop-rule that matches nothing must fail
loudly rather than "drop" a rule that was never there.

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
deep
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
    signoff.sh's gate must read that as NOT signed off (exit 2): 114 rules
    never ran on this design. The gate block is lifted verbatim out of
    signoff.sh and executed against a synthetic record, the same technique
    (and the same anchor) as test_signoff_gate.run_gate — self-contained here
    so this file pins every #77 property on its own."""
    import shlex
    signoff_sh = REPO_ROOT / "hdl" / "scripts" / "signoff.sh"
    anchor = ("\n# ------------------------------------------------------------"
              "---- the gate ---\n")
    text = signoff_sh.read_text(encoding="utf-8")
    assert text.count(anchor) == 1, "the gate can no longer be lifted out"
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
