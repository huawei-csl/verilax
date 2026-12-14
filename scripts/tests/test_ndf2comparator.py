"""`ndf2comparator` writes a design's stream comparator from its tree, and `stream_join` joins.

* **every design's verdict is pinned.** `--gate` reads each tree that owes the
  `stream-comparator` role; a design moving between `current`, `unstated` and
  the rest is a change somebody makes on purpose, here;
* **a generated comparator is current.** rv32i's is the generator's output; a
  clause edited without regenerating it is `stale`, and this goes red;
* **the tree is held to itself.** A stream field with no row, a row naming a
  model field that does not exist, and a model field no row names are each an
  error, never a narrower comparator;
* **the join can fail, and says what it did not reach.** A differing field, a
  surplus, a stream still running at its bound and a runner reporting a field
  the tree calls unreachable each come out as what they are; a table with an
  unreached field never comes out PASS.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


N2C = _load("ndf2comparator", REPO_ROOT / "scripts" / "ndf2comparator.py")
SJ = _load("stream_join", REPO_ROOT / "scripts" / "stream_join.py")

# What each tree states against what is at the role's path, on the day this
# was written (2026-12-14). A design missing here fails `test_every_design_is_pinned`.
EXPECTED = {
    "rv32i": "current",          # VER-OBS-001; its comparator is the generator's output
    "cv32e40p": "unstated",
    "ibex": "unstated",
    "mempool": "unstated",
    "mempool-pulp": "unstated",
    "xiangshan": "unstated",
}


def test_every_design_is_pinned():
    assert sorted(N2C.owing_designs()) == sorted(EXPECTED), (
        "the designs that owe a stream comparator changed: pin each one's verdict in EXPECTED")


@pytest.mark.parametrize("design", sorted(EXPECTED))
def test_the_verdict_is_the_pinned_one(design):
    v = N2C.gate(design)
    assert v.verdict == EXPECTED[design], f"{design}: {v.verdict}\n  " + "\n  ".join(v.detail)


def test_rv32i_is_generated_and_current():
    text = (REPO_ROOT / "designs" / "rv32i" / N2C.COMPARATOR_REL).read_text()
    assert N2C.MARKER in text.splitlines()[1]
    assert text == N2C.render(N2C.read_spec("rv32i")), (
        "designs/rv32i/sim/verif/verify_isa.py is not what rv32i's tree states now: "
        "run scripts/ndf2comparator.py --design rv32i --write")


def test_the_comparator_is_the_same_bytes_twice():
    assert N2C.render(N2C.read_spec("rv32i")) == N2C.render(N2C.read_spec("rv32i"))


def test_rv32i_reaches_four_of_five_fields():
    t = N2C.read_spec("rv32i").table
    assert [(o["event"], o["model"], o["reach"]) for o in t["obligations"]] == [
        ("retire", "pc", "observed"), ("retire", "regs", "unreached"),
        ("retire", "next_pc", "observed"), ("halt", "pc", "observed"),
        ("halt", "fault", "observed")]
    assert t["model"]["events"] == {"retire": ["pc", "regs", "next_pc"], "halt": ["pc", "fault"]}


def test_an_unstated_tree_writes_nothing(tmp_path):
    assert N2C.main(["--design", "ibex", "--out", str(tmp_path)]) == N2C.EXIT_UNSTATED
    assert not list(tmp_path.iterdir())


# ------------------------------------------------- the tree, held to itself

def _mutated(monkeypatch, edit):
    """rv32i's real clauses with VER-OBS-001's table passed through `edit`."""
    real = N2C.NS.load_clauses

    def load(root):
        clauses = real(root)
        obs = clauses["VER-OBS-001"]
        obs.blocks = [edit(b) if b.startswith("join") else b for b in obs.blocks]
        return clauses
    monkeypatch.setattr(N2C.NS, "load_clauses", load)


def test_a_stream_field_with_no_row_is_an_error(monkeypatch):
    _mutated(monkeypatch, lambda b: "\n".join(l for l in b.splitlines()
                                              if not l.startswith("retire   next pc")))
    with pytest.raises(N2C.TreeError, match="one row per field"):
        N2C.read_spec("rv32i")


def test_a_row_naming_no_model_field_is_an_error(monkeypatch):
    _mutated(monkeypatch, lambda b: b.replace("model next_pc", "model npc"))
    with pytest.raises(N2C.TreeError, match="Retire.npc"):
        N2C.read_spec("rv32i")


def test_a_model_field_named_twice_is_an_error(monkeypatch):
    _mutated(monkeypatch, lambda b: b.replace("model regs", "model pc"))
    with pytest.raises(N2C.TreeError, match="each model field exactly once"):
        N2C.read_spec("rv32i")


def test_a_join_it_does_not_write_is_unread(monkeypatch):
    _mutated(monkeypatch, lambda b: b.replace("join     ordered", "join     conservation", 1))
    with pytest.raises(N2C.Unread, match="conservation"):
        N2C.read_spec("rv32i")


def test_the_stream_clause_parses_a_tuple_across_lines():
    clause = N2C.NS.Clause(id="X", path="", title="", meta={}, body="", blocks=[
        "retire  (pc, x0..x31 after write-back, next pc)   one per retired instruction,\n"
        "                                                  in program order  VER-CONF-001\n"
        "halt    (pc of the offending instruction,         terminal: nothing follows it\n"
        "         fault code of EXEC-HALT-003)             until reset       EXEC-HALT-001\n"])
    assert N2C.stream_shapes(clause) == {
        "retire": ["pc", "x0..x31 after write-back", "next pc"],
        "halt": ["pc of the offending instruction", "fault code of EXEC-HALT-003"]}


# ------------------------------------------------------------------ the join

TABLE = N2C.read_spec("rv32i").table


def _streams(tmp_path, design, model):
    d, m = tmp_path / "design.jsonl", tmp_path / "model.jsonl"
    d.write_text("".join(json.dumps(r) + "\n" for r in design))
    m.write_text("".join(json.dumps(r) + "\n" for r in model))
    return d, m


def _model(name="p", n=3, end="halt"):
    out = [{"stream": name, "event": "retire", "pc": 4 * i, "regs": [0] * 32,
            "next_pc": 4 * i + 4} for i in range(n)]
    if end == "halt":
        out.append({"stream": name, "event": "halt", "pc": 4 * n, "fault": 2})
    return out + [{"stream": name, "end": end}]


def _design(model):
    out = []
    for r in model:
        r = {k: v for k, v in r.items() if k != "regs"}
        out.append(r)
    return out


def test_agreement_with_an_unreached_field_is_partial(tmp_path):
    m = _model()
    res = SJ.judge(TABLE, *_streams(tmp_path, _design(m), m))
    assert res.code == SJ.PARTIAL, res.report
    assert "not reached: retire x0..x31" in res.report


def test_agreement_on_every_field_is_pass(tmp_path):
    table = copy.deepcopy(TABLE)
    for o in table["obligations"]:
        o["reach"] = "observed"
    m = _model()
    res = SJ.judge(table, *_streams(tmp_path, m, m))
    assert res.code == SJ.PASS, res.report


def test_a_differing_field_fails_at_the_first_event(tmp_path):
    m = _model(n=5)
    d = _design(m)
    d[1]["next_pc"] = 0x40
    d[3]["pc"] = 0x80
    res = SJ.judge(TABLE, *_streams(tmp_path, d, m))
    assert res.code == SJ.FAIL
    assert "event 1, next_pc" in res.report and "event 3" not in res.report


def test_a_halt_where_the_model_retires_fails(tmp_path):
    m = _model(n=3)
    d = _design(_model(n=1))
    res = SJ.judge(TABLE, *_streams(tmp_path, d, m))
    assert res.code == SJ.FAIL and "the design's is a `halt`" in res.report


def test_a_surplus_after_the_model_halts_fails(tmp_path):
    m = _model(n=2)
    d = _design(m)
    d.insert(-1, {"stream": "p", "event": "retire", "pc": 0, "next_pc": 4})
    res = SJ.judge(TABLE, *_streams(tmp_path, d, m))
    assert res.code == SJ.FAIL and "surplus" in res.report


def test_a_stream_still_running_at_the_bound_is_undetermined(tmp_path):
    m = _model(n=5)
    d = _design(_model(n=3, end="bound"))
    res = SJ.judge(TABLE, *_streams(tmp_path, d, m))
    assert res.code == SJ.PARTIAL and "still running" in res.report


def test_a_runner_reporting_an_unreachable_field_is_an_error(tmp_path):
    m = _model()
    res = SJ.judge(TABLE, *_streams(tmp_path, m, m))
    assert res.code == SJ.ERROR and "cannot reach" in res.report


def test_a_missing_stream_fails(tmp_path):
    m = _model("p") + _model("q")
    d = _design(_model("p"))
    res = SJ.judge(TABLE, *_streams(tmp_path, d, m))
    assert res.code == SJ.FAIL and "q: unmatched" in res.report


def test_a_stream_with_no_end_is_an_error(tmp_path):
    m = _model()
    d = _design(m)[:-1]
    res = SJ.judge(TABLE, *_streams(tmp_path, d, m))
    assert res.code == SJ.ERROR and "no `end` line" in res.report
