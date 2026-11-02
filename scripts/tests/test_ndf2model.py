"""`ndf2model` writes a performance model's parameters from the clauses (TODO #151).

Against a toy tree, map and dump, so no design here has to bring a model: the
values come out of the clauses through the map's extractions; a parameter two
rows disagree about, or one the model does not have, is left out and its gate is
red; a bound keeps the model's value when it satisfies it; an `unowned`
parameter is never written; the file is the same bytes twice; and the model's
own refusal reaches the record in the model's words.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("ndf2model", REPO_ROOT / "scripts" / "ndf2model.py")
assert SPEC is not None and SPEC.loader is not None
N2M = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = N2M
SPEC.loader.exec_module(N2M)
NS = N2M.NS

TREE = """\
# Core

## Window {#ROB-001}
<!-- ndf: kind=arch layer=L2 -->

The PE-thread has a unified ROB (384 entries).

## Widths {#PIPE-STG-001}
<!-- ndf: kind=arch layer=L2 -->

```text ndf:normative
Fetch      2
Rename     2
INT IQ     32
VEC IQ     64
```

## Bandwidth {#BW-001}
<!-- ndf: kind=arch layer=L2 -->

CUBE MUST be ≤50% (512B/cycle).

## Later {#TBD-001}
<!-- ndf: kind=arch layer=L2 -->

The depth is ⟨TBD⟩ entries.
"""

DUMP = {
    "rob": {"entries": 64},
    "frontend_width": {"fetch_width": 1, "rename_width": 1},
    "issue_queue": {"entries": 8},
    "cube_cost": {"input_bandwidth_bytes_per_cycle": 256, "overlap_mode": False},
    "scalar": {"count": 1},
}


def row(id_, clause, ndf, symbol, relation="eq"):
    return {"id": id_, "fact": id_, "clause": clause, "ndf": ndf,
            "code": {"symbol": symbol}, "relation": relation, "verdict": "diverges"}


def surface(*rows):
    return {"version": 1, "triage": "symbols", "code": {"json": "toy"},
            "facts": list(rows), "clauses": {},
            "code_symbols": {"toy": {"SCALAR_COUNT": "unowned"}}}


ROB = row("rob", "ROB-001", {"regex": r"unified ROB \((\d+) entries\)"}, "ROB_ENTRIES")
FETCH = row("fetch", "PIPE-STG-001", {"block": {"row": "Fetch"}}, "FRONTEND_WIDTH_FETCH_WIDTH")
RENAME = row("rename", "PIPE-STG-001", {"block": {"row": "Rename"}}, "FRONTEND_WIDTH_RENAME_WIDTH")
INT_IQ = row("int-iq", "PIPE-STG-001", {"block": {"row": "INT IQ"}}, "ISSUE_QUEUE_ENTRIES")
VEC_IQ = row("vec-iq", "PIPE-STG-001", {"block": {"row": "VEC IQ"}}, "ISSUE_QUEUE_ENTRIES")
CUBE = row("cube", "BW-001", {"regex": r"≤50% \((\d+)B/cycle\)"},
           "CUBE_COST_INPUT_BANDWIDTH_BYTES_PER_CYCLE", relation="le")


@pytest.fixture
def clauses(tmp_path):
    (tmp_path / "ndf").mkdir()
    (tmp_path / "ndf" / "core.md").write_text(TREE)
    return NS.load_clauses(tmp_path / "ndf")


def test_the_flattening_is_undone_from_the_dump_and_booleans_are_not_parameters():
    index = N2M.unflatten_index(DUMP)
    assert index["FRONTEND_WIDTH_FETCH_WIDTH"] == ("frontend_width", "fetch_width")
    assert "CUBE_COST_OVERLAP_MODE" not in index


def test_values_come_out_of_the_clauses(clauses):
    plan = N2M.plan(surface(ROB, FETCH, RENAME), clauses, DUMP)
    assert {s: p.value for s, p in plan.params.items()} == {
        "ROB_ENTRIES": 384, "FRONTEND_WIDTH_FETCH_WIDTH": 2, "FRONTEND_WIDTH_RENAME_WIDTH": 2}
    assert all(g.verdict == N2M.PASS for g in plan.gates[:3])


def test_two_values_for_one_parameter_is_left_out_and_red(clauses):
    plan = N2M.plan(surface(FETCH, INT_IQ, VEC_IQ), clauses, DUMP)
    assert "ISSUE_QUEUE_ENTRIES" not in plan.params
    assert plan.left_out == ["ISSUE_QUEUE_ENTRIES"]
    gate = plan.gate("consistent")
    assert gate.verdict == N2M.FAIL and "32/64" in gate.detail


def test_a_parameter_the_model_lacks_is_left_out_and_red(clauses):
    ghost = row("ghost", "ROB-001", {"regex": r"\((\d+) entries\)"}, "ROB_GHOST")
    plan = N2M.plan(surface(ROB, ghost), clauses, DUMP)
    assert "ROB_GHOST" not in plan.params and plan.gate("known").verdict == N2M.FAIL


def test_a_tbd_clause_is_not_written(clauses):
    tbd = row("later", "TBD-001", {"regex": r"depth is (⟨TBD⟩)"}, "SCALAR_COUNT")
    plan = N2M.plan(surface(ROB, tbd), clauses, DUMP)
    assert "SCALAR_COUNT" not in plan.params and plan.gate("extract").verdict == N2M.FAIL


def test_a_bound_keeps_the_models_value_when_it_satisfies_it(clauses):
    plan = N2M.plan(surface(CUBE), clauses, DUMP)
    param = plan.params["CUBE_COST_INPUT_BANDWIDTH_BYTES_PER_CYCLE"]
    assert (param.value, param.how) == (256, "bound kept")
    over = json.loads(json.dumps(DUMP))
    over["cube_cost"]["input_bandwidth_bytes_per_cycle"] = 1024
    param = N2M.plan(surface(CUBE), clauses, over).params["CUBE_COST_INPUT_BANDWIDTH_BYTES_PER_CYCLE"]
    assert (param.value, param.how) == (512, "bound")


def test_unowned_parameters_are_counted_and_never_written(clauses):
    plan = N2M.plan(surface(ROB), clauses, DUMP)
    toml = N2M.render_toml(plan.params, N2M.unflatten_index(DUMP), "toy", plan)
    assert plan.unowned == ["SCALAR_COUNT"] and "[scalar]" not in toml


def test_the_file_is_toml_in_the_models_sections_and_the_same_bytes_twice(clauses):
    import tomllib
    texts = []
    for _ in range(2):
        plan = N2M.plan(surface(ROB, FETCH, RENAME, CUBE), clauses, DUMP)
        texts.append(N2M.render_toml(plan.params, N2M.unflatten_index(DUMP), "toy", plan))
    assert texts[0] == texts[1]
    parsed = tomllib.loads(texts[0])
    assert parsed["rob"]["entries"] == 384
    assert parsed["frontend_width"] == {"fetch_width": 2, "rename_width": 2}
    assert "# ROB-001" in texts[0]


def test_the_cli_writes_the_file_and_the_record_under_write_only(clauses, tmp_path):
    (tmp_path / "map.yaml").write_text(json.dumps(surface(ROB, INT_IQ, VEC_IQ)))
    (tmp_path / "params.json").write_text(json.dumps(DUMP))
    out = tmp_path / "out"
    assert N2M.main(["--design", "fir", "--map", str(tmp_path / "map.yaml"),
                     "--ndf", str(tmp_path / "ndf"), "--params", str(tmp_path / "params.json"),
                     "--out", str(out), "--write-only"]) == 0
    record = (out / "gates.tsv").read_text().splitlines()
    assert record[0] == "gate\tverdict\tdetail"
    assert record[2].startswith("consistent\tfail")
    assert "entries = 384" in (out / "perf-model.toml").read_text()


def test_the_cli_runs_the_model_and_fails_on_its_refusal(clauses, tmp_path):
    """`accepted` red, with the binary's own stderr in the record, not the wrapper's."""
    binary = tmp_path / "gfsim"
    binary.write_text("#!/bin/sh\necho 'rob.entries must be a power of two' >&2\nexit 1\n")
    binary.chmod(0o755)
    cli = tmp_path / "designs" / "fir" / "model" / "scripts" / "cycle_model.py"
    cli.parent.mkdir(parents=True)
    cli.write_text(
        "import subprocess, sys\n"
        f"subprocess.run([{str(binary)!r}, 'config'], check=True, capture_output=True)\n")
    ok, why = N2M.accept(cli, tmp_path / "x.toml", tmp_path / "a.json", tmp_path, sys.executable)
    assert not ok and why == "rob.entries must be a power of two"


def test_agreement_reads_what_the_model_reports(clauses, tmp_path):
    reported = json.loads(json.dumps(DUMP))
    reported["rob"]["entries"] = 384
    (tmp_path / "a.json").write_text(json.dumps(reported))
    ok, why = N2M.agreement(surface(ROB), clauses, tmp_path / "a.json")
    assert ok and why == "1/1 agree"
    ok, why = N2M.agreement(surface(ROB, FETCH), clauses, tmp_path / "a.json")
    assert not ok and "fetch (2 vs 1)" in why
