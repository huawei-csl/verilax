"""scripts/lint.py: how slang's and yosys's words become counted findings, how the
`vlx_` attributes are read back, and how the counts are held to a budget.

The parsing is tested on text in the shape the tools print it. One test runs the
whole read on a small SystemVerilog file when a yosys that loads the slang
plugin is at hand -- YOSYS_EXE from the environment, else from
hdl/scripts/local.env as the lint stage (flow.sh sources it) takes it, else
`yosys` on PATH -- and is skipped otherwise: that is the test
that says an attribute written in the source comes back off the elaborated
design, and a latch, a loop, a truncation and an FSM are each seen.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lint as L  # noqa: E402


# ── slang's diagnostics ──────────────────────────────────────────────────────

LOG = """\
/src/a.sv:6:14: warning: implicit conversion truncates from 4 to 3 bits [-Wwidth-trunc]
  assign z = a + b;
/src/a.sv:6:14: warning: implicit conversion truncates from 4 to 3 bits [-Wwidth-trunc]
/src/b.sv:2:1: warning: something with no flag
/src/c.sv:9:3: error: unknown module 'foo'
ERROR: Failed to elaborate the design.
Build succeeded: 0 errors, 2 warnings
"""


def test_each_slang_warning_is_counted_once_under_its_flag():
    warns, errs = L.slang_findings(LOG)
    assert [w.rule for w in warns] == ["slang/width-trunc", "slang/other"]
    assert warns[0].where == "/src/a.sv:6:14"
    assert "truncates from 4 to 3" in warns[0].what


def test_a_slang_error_and_a_yosys_error_are_both_errors():
    _, errs = L.slang_findings(LOG)
    assert [e.rule for e in errs] == ["slang/other", "yosys"]


# ── yosys's check, latches and FSMs ──────────────────────────────────────────

CHECK = """\
4. Executing CHECK pass (checking for obvious problems).
Checking module m$top.u0...
Warning: found logic loop in module m$top.u0:
    cell $6 ($and) source: a.sv:10.15-10.24
Warning: Wire m$top.u0.\\bus [1] is used but has no driver.
Warning: Wire m$top.u0.\\bus [0] is used but has no driver.
Warning: Wire m$top.u0.$tmp_d$158 is used but has no driver.
Warning: multiple conflicting drivers for top.\\x [0]:
Warning: Drivers conflicting with a constant 1'0 driver:
"""


def test_check_warnings_are_sorted_into_rules_and_a_bus_counts_once():
    found = L.check_findings(CHECK)
    assert Counter(f.rule for f in found) == {
        "comb-loop": 1, "undriven": 1, "undriven-internal": 1, "multi-driver": 1,
        "check-other": 1}
    loop = next(f for f in found if f.rule == "comb-loop")
    assert loop.where == "top.u0"


def test_a_latch_is_named_by_its_instance():
    found = L.latch_findings("top\nm$top.u0.gate/$6\n")
    assert [(f.rule, f.where, f.what) for f in found] == [("latch", "top.u0.gate", "$6")]


def test_an_fsm_is_named_by_its_instance_and_state_register():
    text = ("Found FSM state register ctl$top.u_ctl.state_q.\n"
            "Not marking ctl$top.u_ctl.other_q as FSM state register:\n")
    assert L.fsms(text) == ["top.u_ctl.state_q"]


# ── the attributes ───────────────────────────────────────────────────────────

def vlx_json(tmp_path: Path, modules: dict) -> Path:
    p = tmp_path / "vlx.json"
    p.write_text(json.dumps({"modules": modules}))
    return p


ONE = "00000000000000000000000000000001"


def test_a_valueless_attribute_reads_as_empty_and_a_string_keeps_its_text():
    assert L.attr_value(ONE) == ""
    assert L.attr_value("acc_q, valid_q") == "acc_q, valid_q"
    assert L.attr_value("x ") == "x"       # yosys pads a string that looks like bits


def test_a_module_anchor_resolves_only_to_signals_the_module_has(tmp_path):
    p = vlx_json(tmp_path, {"mac$top.u0": {
        "attributes": {"vlx_anchor": "acc_q, gone_q", "src": "b.sv:2.8"},
        "netnames": {"acc_q": {"attributes": {}}}}})
    attrs, found = L.read_vlx(p)
    assert [(a.word, a.inst, a.kind, a.check) for a in attrs] == [
        ("anchor", "top.u0", "module", "unresolved")]
    assert [f.rule for f in found] == ["vlx-anchor-unresolved"]
    assert "gone_q" in found[0].what and "acc_q" not in found[0].what.split("names ")[1].split(",")[0]


def test_a_wire_anchor_is_resolved_and_a_name_claimed_twice_is_a_finding(tmp_path):
    p = vlx_json(tmp_path, {"top": {
        "attributes": {},
        "netnames": {"a_q": {"attributes": {"vlx_anchor": ONE, "src": "t.sv:4"}},
                     "b_q": {"attributes": {"vlx_anchor": "a_q", "src": "t.sv:5"}}}}})
    attrs, found = L.read_vlx(p)
    assert [(a.obj, a.check) for a in attrs] == [("a_q", "resolved"), ("b_q", "resolved")]
    assert [f.rule for f in found] == ["vlx-anchor-duplicate"]


def test_a_word_outside_the_vocabulary_is_a_finding_and_a_known_one_is_listed(tmp_path):
    p = vlx_json(tmp_path, {"top": {
        "attributes": {"vlx_free_impl": "mult; obj=area"},
        "netnames": {"w": {"attributes": {"vlx_ancor": ONE}}}}})
    attrs, found = L.read_vlx(p)
    assert {(a.word, a.check) for a in attrs} == {("free_impl", "unchecked"), ("ancor", "unknown")}
    assert [f.rule for f in found] == ["vlx-unknown"]


def test_no_attribute_file_is_no_attribute(tmp_path):
    assert L.read_vlx(tmp_path / "absent.json") == ([], [])


# ── the read and the budget ──────────────────────────────────────────────────

def test_the_read_puts_orfs_flags_first_and_ours_last():
    r = L.Read(top="t", files=["a.sv"], defines=["-D", "X"], incdirs=["inc"],
               params=["-G", "W=8"], blackboxes=["ram"], extra=["--error-limit=0"])
    args = r.args()
    assert args[:len(L.ORFS_SLANG)] == L.ORFS_SLANG
    assert args[-len(L.LINT_SLANG):] == L.LINT_SLANG
    assert args.index("--error-limit=0") > args.index("a.sv")
    assert ["--top", "t"] == args[len(L.ORFS_SLANG):len(L.ORFS_SLANG) + 2]
    assert ["-I", "inc"] == args[args.index("-I"):args.index("-I") + 2]
    assert ["--blackboxed-module", "ram"] == args[args.index("--blackboxed-module"):][:2]


def test_a_budget_written_is_the_budget_read_with_every_structural_rule(tmp_path):
    p = tmp_path / L.BUDGET
    L.write_budget(p, "d", Counter({"slang/width-trunc": 3, "latch": 1}), None)
    b = L.read_budget(p)
    assert b["slang/width-trunc"] == 3 and b["latch"] == 1
    assert all(b[r] == (1 if r == "latch" else 0) for r in L.STRUCTURAL)


def test_a_malformed_budget_row_is_refused(tmp_path):
    p = tmp_path / L.BUDGET
    p.write_text("latch\tmany\t\n")
    with pytest.raises(L.Refused):
        L.read_budget(p)


def test_no_budget_file_reads_as_none(tmp_path):
    assert L.read_budget(tmp_path / L.BUDGET) is None


# ── the whole read, when the tool is here ────────────────────────────────────

TOY = """\
(* vlx_anchor = "acc_q, gone_q" *)
module mac(input logic clk, input logic [3:0] a, output logic [7:0] acc);
  logic [7:0] acc_q;
  (* vlx_anchor *) logic [3:0] a_q;
  always_ff @(posedge clk) begin a_q <= a; acc_q <= acc_q + a_q; end
  assign acc = acc_q;
endmodule
module top(input logic clk, rst, en, input logic [3:0] a, b,
           output logic [7:0] y, output logic [2:0] z, output logic l, w, q);
  mac u0(.clk, .a, .acc(y));
  logic [1:0] st;
  always_ff @(posedge clk)
    if (rst) st <= 2'd0;
    else case (st) 2'd0: st <= en ? 2'd1 : 2'd0; 2'd1: st <= 2'd2; default: st <= 2'd0; endcase
  assign q = (st == 2'd2);
  always_latch if (en) l = a[0];
  assign z = a + b;
  logic w1, w2;
  assign w1 = w2 ^ a[1];
  assign w2 = w1 & b[1];
  assign w = w1;
endmodule
"""


LOCAL_ENV = Path(__file__).resolve().parents[2] / "hdl" / "scripts" / "local.env"


def local_env_yosys() -> str:
    """local.env's YOSYS_EXE, read by sourcing it as flow.sh does; "" without one.
    pytest does not read local.env, and on the desktop the only yosys that loads
    slang (ORFS's) is named there (P-0032)."""
    if not LOCAL_ENV.is_file():
        return ""
    r = subprocess.run(["bash", "-c", '. "$1" >/dev/null 2>&1; printf %s "${YOSYS_EXE:-}"',
                        "local.env", str(LOCAL_ENV)],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
    return r.stdout.strip()


def slang_yosys() -> str | None:
    """The first of YOSYS_EXE, local.env's YOSYS_EXE and `yosys` on PATH that loads
    the slang plugin, else None."""
    seen = set()
    for y in (os.environ.get("YOSYS_EXE"), local_env_yosys(), shutil.which("yosys")):
        if not y or y in seen:
            continue
        seen.add(y)
        try:
            r = subprocess.run([y, "-q", "-p", "plugin -i slang"], capture_output=True, text=True,
                               stdin=subprocess.DEVNULL, timeout=120)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if r.returncode == 0:
            return y
    return None


@pytest.mark.skipif(slang_yosys() is None, reason="no yosys that loads the slang plugin "
                    "(set YOSYS_EXE, or name it in hdl/scripts/local.env)")
def test_the_whole_read_finds_each_kind_and_brings_the_attributes_back(tmp_path, monkeypatch):
    monkeypatch.setenv("YOSYS_EXE", slang_yosys())
    src = tmp_path / "toy.sv"
    src.write_text(TOY)
    rc, log = L.run_yosys(L.Read(top="top", files=[str(src)]), tmp_path)
    assert rc == 0, log[-2000:]
    warns, errs = L.slang_findings(log)
    assert not errs
    assert "slang/width-trunc" in {w.rule for w in warns}
    found = (L.check_findings((tmp_path / "check.txt").read_text())
             + L.latch_findings((tmp_path / "latches.txt").read_text()))
    rules = {f.rule for f in found}
    assert {"comb-loop", "latch"} <= rules
    assert L.fsms((tmp_path / "fsm.txt").read_text()) == ["top.st"]
    attrs, vfound = L.read_vlx(tmp_path / "vlx.json")
    assert {(a.word, a.kind, a.obj, a.check) for a in attrs} == {
        ("anchor", "module", "", "unresolved"), ("anchor", "wire", "a_q", "resolved")}
    assert attrs[0].src.startswith(str(src)) or "toy.sv" in attrs[0].src
    assert [f.rule for f in vfound] == ["vlx-anchor-unresolved"]
