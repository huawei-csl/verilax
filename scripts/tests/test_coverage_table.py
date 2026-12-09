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
