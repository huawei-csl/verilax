"""The `params` stage writes a file, so the flow can see it ran.

It is the one stage that holds a design's clauses against the code implementing
them, and until TODO #112 it wrote nothing: no box in the report figure (whose
nodes are `harness.yaml`'s `artifacts:`), no stamp for `flow.sh --reuse`, and no
record from one run to the next of how many facts it compared. `ndf_surface.py
--tsv` is that file, and `harness.yaml` declares it.

Three claims, each a different way for the wiring to come undone:

* **the script writes the whole table**, one row per mapped fact whatever the
  invocation prints — the stage runs `--coverage`, which prints no table at all;
* **the stage's command passes the flag** to the path the artifact declares, so
  the two cannot name different files;
* **the artifact is drawn and answers for `params`**, with the design's NDF and
  code root behind it, which is what the figure and the freshness check read.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "ndf_surface.py"
MANIFEST = REPO_ROOT / "harness.yaml"
FIR_MAP = REPO_ROOT / "designs" / "fir" / "tests" / "data" / "ndf_rtl_surface.yaml"
FIR_NDF = REPO_ROOT / "designs" / "fir" / "ndf"

SPEC = importlib.util.spec_from_file_location("ndf_surface_artifact", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
SURFACE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = SURFACE
SPEC.loader.exec_module(SURFACE)


def test_tsv_holds_every_mapped_fact_under_coverage(tmp_path: Path) -> None:
    out = tmp_path / "params" / "surface.tsv"
    # The exit status is the gate's business, not this test's: an untriaged
    # clause makes it 1 and the table is still the table.
    SURFACE.main(["--coverage", "--quiet", "--map", str(FIR_MAP),
                  "--ndf", str(FIR_NDF), "--tsv", str(out)])
    lines = out.read_text().splitlines()
    assert lines[0].split("\t") == ["row", "clause", "fact", "NDF value",
                                    "code", "code value", "verdict"]
    facts = yaml.safe_load(FIR_MAP.read_text())["facts"]
    assert len(lines) - 1 == len(facts)
    assert all(line.split("\t")[-1] in SURFACE.VERDICTS for line in lines[1:])


def test_the_stage_writes_the_path_its_artifact_declares() -> None:
    manifest = yaml.safe_load(MANIFEST.read_text())
    art = manifest["artifacts"]["surfacemap"]
    owner = manifest["stages"]["params"]["owner"]
    assert f"--tsv {art['path']}" in owner


def test_the_artifact_is_drawn_and_answers_for_params() -> None:
    art = yaml.safe_load(MANIFEST.read_text())["artifacts"]["surfacemap"]
    assert art["by"] == "params"
    assert art.get("kind"), "an artifact with no kind is not drawn"
    assert set(art["from"]) == {"ndf", "src"}
