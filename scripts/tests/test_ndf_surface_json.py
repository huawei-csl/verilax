"""A performance model's parameters, read out of its own JSON and held to the clauses.

TODO #150: the `model` stage asks the built model for the parameters it runs
with and `scripts/ndf_surface.py` compares them, through a map whose `code:`
block says `json:` instead of naming a module. Four claims, each a way for that
to come undone:

* **nested keys flatten to the names a row uses**, and a boolean is not a number;
* **a verdict that moved fails**, as in `params`, and a recorded divergence does not;
* **`triage: symbols` makes an untriaged parameter fail** and an untriaged clause not;
* **the stage passes the file it wrote** to the comparison that reads it.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "ndf_surface.py"
MANIFEST = REPO_ROOT / "harness.yaml"

SPEC = importlib.util.spec_from_file_location("ndf_surface_json", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
SURFACE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = SURFACE
SPEC.loader.exec_module(SURFACE)

CLAUSES = """\
# Model facts

## Window {#ROB-001}
<!-- ndf: kind=req level=must layer=L2 -->

The ROB MUST hold 384 entries.

## Width {#CON-WIDTH-001}
<!-- ndf: kind=constraint level=must layer=L2 -->

The frontend MUST be 2-wide.

## Something the model does not model {#OTHER-001}
<!-- ndf: kind=req level=must layer=L2 -->

The cache MUST be 32 KiB.
"""

PARAMS = {"rob": {"entries": 384}, "frontend_width": {"fetch_width": 1},
          "cube_cost": {"overlap_mode": False}}


def _tree(tmp_path: Path, *, verdict: str = "diverges",
          symbols: dict | None = None) -> tuple[Path, Path, Path]:
    ndf = tmp_path / "ndf"
    ndf.mkdir()
    (ndf / "facts.md").write_text(CLAUSES)
    params = tmp_path / "params.json"
    params.write_text(json.dumps(PARAMS))
    surface = {
        "version": 1,
        "triage": "symbols",
        "code": {"json": "model"},
        "facts": [
            {"id": "rob", "fact": "ROB entries", "clause": "ROB-001",
             "ndf": {"regex": r"hold (\d+) entries"}, "code": {"symbol": "ROB_ENTRIES"},
             "relation": "eq", "verdict": "agrees"},
            {"id": "width", "fact": "frontend width", "clause": "CON-WIDTH-001",
             "ndf": {"regex": r"MUST be (\d+)-wide"},
             "code": {"symbol": "FRONTEND_WIDTH_FETCH_WIDTH"},
             "relation": "eq", "verdict": verdict},
        ],
        "code_symbols": {"model": symbols if symbols is not None else
                         {"ROB_ENTRIES": "fact", "FRONTEND_WIDTH_FETCH_WIDTH": "fact"}},
    }
    path = tmp_path / "map.yaml"
    path.write_text(yaml.safe_dump(surface, allow_unicode=True))
    return path, ndf, params


def _run(path: Path, ndf: Path, params: Path, tmp_path: Path) -> int:
    return SURFACE.main(["--coverage", "--quiet", "--map", str(path), "--ndf", str(ndf),
                         "--code-json", str(params), "--tsv", str(tmp_path / "s.tsv")])


def test_nested_keys_flatten_and_booleans_are_not_parameters(tmp_path: Path) -> None:
    params = tmp_path / "p.json"
    params.write_text(json.dumps(PARAMS))
    constants = SURFACE.load_json_constants("flat", params)
    assert constants == {"ROB_ENTRIES": 384, "FRONTEND_WIDTH_FETCH_WIDTH": 1}


def test_a_recorded_divergence_passes_and_the_table_says_it(tmp_path: Path) -> None:
    assert _run(*_tree(tmp_path), tmp_path) == 0
    rows = [line.split("\t") for line in (tmp_path / "s.tsv").read_text().splitlines()[1:]]
    assert {row[0]: row[-1] for row in rows} == {"rob": "agrees", "width": "diverges"}


def test_a_verdict_that_moved_fails(tmp_path: Path) -> None:
    assert _run(*_tree(tmp_path, verdict="agrees"), tmp_path) == 1


def test_an_untriaged_parameter_fails_and_an_untriaged_clause_does_not(tmp_path: Path) -> None:
    # OTHER-001 is in no bucket and the map has no `clauses:` at all: not owed.
    path, ndf, params = _tree(tmp_path, symbols={"ROB_ENTRIES": "fact"})
    assert _run(path, ndf, params, tmp_path) == 1


def test_a_json_map_without_its_json_refuses(tmp_path: Path) -> None:
    path, ndf, _ = _tree(tmp_path)
    assert SURFACE.main(["--quiet", "--map", str(path), "--ndf", str(ndf)]) == 2


def test_the_model_stage_compares_the_file_it_wrote() -> None:
    owner = yaml.safe_load(MANIFEST.read_text())["stages"]["model"]["owner"].splitlines()
    written = owner[0].split("--out ")[1].split()[0]
    assert "cycle-model config" in owner[0]
    assert owner[1].startswith("scripts/ndf_surface.py")
    assert f"--code-json {written}" in owner[1]
    assert owner[-1].startswith("-m pytest")


def test_an_expr_is_arithmetic_and_nothing_else() -> None:
    names = {"N_TAPS": 8, "COEF_W": 9, "ACC_W": 20}
    assert SURFACE.eval_arith("N_TAPS * (3 * ((COEF_W + 1) // 2) + 3)", names) == 8 * (3 * 5 + 3)
    assert SURFACE.eval_arith("2 ** (ACC_W - 1) - 1", names) == 2 ** 19 - 1
    assert SURFACE.eval_arith("-N_TAPS % 3 + +1 / 2", names) == (-8 % 3) + 0.5
    import pytest
    with pytest.raises(NameError):
        SURFACE.eval_arith("UNKNOWN + 1", names)
    for hostile in ("__import__('os').system('true')", "N_TAPS.real", "[1][0]",
                    "(lambda: 1)()", "'a' * 3", "N_TAPS if 1 else 0", "N_TAPS << 1"):
        with pytest.raises(ValueError):
            SURFACE.eval_arith(hostile, names)
