"""scripts/diff_equiv.py: the declaration it reads and the eqy configuration it writes.

The proofs themselves need pyCircuit, the slang plugin and eqy, which a test
host may lack; what is tested here is what decides which names may be paired,
because a cut-point the design did not declare is how a differential gate comes
to pass a change it never compared.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import diff_equiv as de  # noqa: E402


def write(d: Path, text: str) -> Path:
    (d / de.CONFIG).write_text(text)
    return d


GOOD = """\
checks:
  rs:
    source: hw/rs.py
    module: Rs
    base: abc123
    match: ports registers
    why: |
      a tree re-shaped
"""


def test_a_declared_check_is_read_with_its_defaults(tmp_path):
    c = de.load_checks(write(tmp_path, GOOD))["rs"]
    assert c["match"] == ["ports", "registers"] and c["depth"] == 5
    assert c["source"] == "hw/rs.py" and c["base"] == "abc123"


@pytest.mark.parametrize("text, says", [
    ("checks: {}\n", "no `checks:`"),
    (GOOD.replace("    base: abc123\n", ""), "lacks base"),
    (GOOD.replace("ports registers", "ports nets"), "match words"),
    (GOOD.replace("hw/rs.py", "../other/rs.py"), "must be relative"),
    (GOOD.replace("hw/rs.py", "/abs/rs.py"), "must be relative"),
    (GOOD + "    depth: zero\n", "not a positive integer"),
])
def test_a_declaration_it_cannot_stand_behind_is_refused(tmp_path, text, says):
    with pytest.raises(de.Refused, match=says):
        de.load_checks(write(tmp_path, text))


def test_no_declaration_is_a_refusal_not_a_pass(tmp_path):
    with pytest.raises(de.Refused, match="declares no check"):
        de.load_checks(tmp_path)


def rules(cfg: str) -> list[str]:
    body = cfg.split("[match top]\n", 1)[1].split("\n\n", 1)[0]
    return body.splitlines()


def test_only_declared_names_are_cut_points():
    cfg = de.eqy_config([Path("g.sv")], [Path("t.sv")], ["ports", "registers"], ["clk", "q_out"], 7)
    r = rules(cfg)
    assert r == ["final-gold-match clk", "final-gold-match q_out",
                 f"final-gold-match {de.REGISTER_Q}", "gold-nomatch *", "gate-nomatch *"]
    # every name not declared is unmatched, on both sides, after the declared ones
    assert r[-2:] == ["gold-nomatch *", "gate-nomatch *"]
    assert "depth 7" in cfg and "use sat" in cfg


def test_ports_alone_pairs_no_register():
    r = rules(de.eqy_config([Path("g.sv")], [Path("t.sv")], ["ports"], ["a"], 5))
    assert not any(de.REGISTER_Q in x for x in r)


def test_both_sides_are_read_by_slang_as_emitted():
    cfg = de.eqy_config([Path("gold/x.sv")], [Path("gate/x.sv")], ["ports"], ["a"], 5)
    gold = cfg.split("[gold]\n", 1)[1].split("[gate]", 1)[0]
    gate = cfg.split("[gate]\n", 1)[1].split("[match", 1)[0]
    for side, f in ((gold, "gold/x.sv"), (gate, "gate/x.sv")):
        assert "plugin -i slang" in side and f"read_slang -D SYNTHESIS --top top {f}" in side
        assert "sv2v" not in side


def test_the_wrapper_ports_are_read_in_order(tmp_path):
    w = tmp_path / "wrap.sv"
    w.write_text("module top (\n    input  wire clk,\n    input  wire [7:0] op,\n"
                 "    output wire [10:0] tag,\n    output wire v\n);\nendmodule\n")
    assert de.wrapper_ports(w) == ["clk", "op", "tag", "v"]


@pytest.mark.parametrize("statuses, verdict", [
    ({"a": "PASS", "b": "PASS"}, "PASS"),
    ({"a": "PASS", "b": "UNKNOWN"}, "UNKNOWN"),
    ({"a": "UNKNOWN", "b": "FAIL"}, "FAIL"),
    ({"a": "PASS", "b": "ERROR"}, "ERROR"),
])
def test_a_check_takes_its_worst_partition(tmp_path, monkeypatch, statuses, verdict):
    """Run the verdict logic with the build and eqy stubbed out."""
    d = write(tmp_path, GOOD)
    monkeypatch.setattr(de, "gold_tree", lambda *a: ("c0ffee", d))
    monkeypatch.setattr(de, "gate_commit", lambda d: "beef+dirty")
    monkeypatch.setattr(de, "emit", lambda src, mod, out: (out.mkdir(parents=True, exist_ok=True),
                                                           (out / "wrap.sv").write_text(
                                                               "module top (\n input wire a\n);\n"),
                                                           [out / "wrap.sv"])[-1])
    monkeypatch.setenv("EQY", "/bin/true")

    def fake_statuses(work):
        return statuses
    monkeypatch.setattr(de, "partition_statuses", fake_statuses)
    monkeypatch.setattr(de, "tool_env", lambda: {})
    row = de.check_one("rs", de.load_checks(d)["rs"], d, tmp_path / "out", 1)
    assert row["verdict"] == verdict and row["base"] == "c0ffee" and row["gate"] == "beef+dirty"
    assert row["partitions"] == len(statuses)


def test_an_unexpected_failure_is_an_error_row_not_a_traceback(tmp_path, monkeypatch):
    d = write(tmp_path, GOOD)

    def boom(*a):
        raise ValueError("not in the subpath")
    monkeypatch.setattr(de, "gold_tree", boom)
    row = de.check_one("rs", de.load_checks(d)["rs"], d, tmp_path / "out", 1)
    assert row["verdict"] == "ERROR" and "ValueError: not in the subpath" in row["why"]
