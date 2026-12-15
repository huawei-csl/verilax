"""designs/README.md's contract-coverage table states, per tree, what
`ndf.py --design <name> coverage` counts: L1 must-level contracts, and how many
have an acceptance criterion. A row that disagrees with the count is stale."""
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
README = REPO / "designs" / "README.md"


def rows():
    text = README.read_text()
    block = text[text.index("<!-- coverage -->"):text.index("<!-- /coverage -->")]
    for line in block.splitlines():
        m = re.match(r"\| `([\w-]+)` \| [^|]+ \| (\d+) \| (\d+) \| (\d+) % \|$", line)
        if m:
            yield m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))


def test_every_row_states_what_ndf_counts():
    found = list(rows())
    assert len(found) >= 14
    for design, contracts, verified, share in found:
        out = subprocess.run([sys.executable, str(REPO / "scripts" / "ndf.py"), "--design",
                              design, "--format", "json", "coverage"],
                             capture_output=True, text=True, check=True, cwd=REPO).stdout
        counts = json.loads(out)["counts"]
        assert (contracts, verified) == (counts["L1 must-level contracts"],
                                         counts["verified by an L3 verif clause"]), design
        assert share == round(100 * verified / contracts), design


def test_every_tree_with_contracts_has_a_row():
    listed = {r[0] for r in rows()}
    out = subprocess.run([sys.executable, str(REPO / "scripts" / "ndf.py"), "designs"],
                         capture_output=True, text=True, check=True, cwd=REPO).stdout
    for design in (l.split("\t")[0] for l in out.splitlines() if l.strip()):
        js = subprocess.run([sys.executable, str(REPO / "scripts" / "ndf.py"), "--design",
                             design, "--format", "json", "coverage"],
                            capture_output=True, text=True, check=True, cwd=REPO).stdout
        if json.loads(js)["counts"]["L1 must-level contracts"]:
            assert design in listed, design


# ------------------------------------------------------------------ the scale table

def scale_rows():
    text = README.read_text()
    block = text[text.index("<!-- scale"):text.index("<!-- /scale -->")]
    for line in block.splitlines():
        m = re.match(r"\| `([\w-]+)` \| (\d+) \| (\d+) \| ([\d.]+) \| (\d+) \| (\d+) \| (.+) \|$",
                     line)
        if m:
            yield m.groups()


def test_the_scale_table_states_what_ndf_check_counts():
    """designs/README.md's scale table, row for row: one per tree `ndf.py designs`
    lists, each stating the clauses and refs `ndf.py check` counts, their ratio,
    the D-* and Q-* files, and the check's verdict. Its predecessor was a table
    measured once, dated, and four trees and three months out of step."""
    found = {r[0]: r[1:] for r in scale_rows()}
    out = subprocess.run([sys.executable, str(REPO / "scripts" / "ndf.py"), "designs"],
                         capture_output=True, text=True, check=True, cwd=REPO).stdout
    trees = {l.split("\t")[0]: l.split("\t")[1] for l in out.splitlines() if l.strip()}
    assert set(found) == set(trees), sorted(set(found) ^ set(trees))
    for design, (clauses, refs, ratio, d, q, verdict) in found.items():
        js = json.loads(subprocess.run(
            [sys.executable, str(REPO / "scripts" / "ndf.py"), "--design", design,
             "--format", "json", "check"],
            capture_output=True, text=True, cwd=REPO).stdout)
        tree, ndf = js["tree"], REPO / trees[design]
        assert (int(clauses), int(refs)) == (tree["clauses"], tree["refs"]), design
        assert ratio == f"{tree['refs'] / tree['clauses']:.1f}", design
        assert int(d) == len(list((ndf / "decisions").glob("D-*.md"))), design
        assert int(q) == len(list((ndf / "open").glob("Q-*.md"))), design
        w = js["warnings"]
        expect = ("clean" if not w else f"clean, {w} warning" + ("s" if w != 1 else "")) \
            if not js["errors"] else f"{js['errors']} errors"
        assert verdict == expect, design
