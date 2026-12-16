"""A design's second front end: `rtl-<hdl>:` in `design.yaml`, `flow.sh --hdl`.

`docs/ndf-harness` D-0030. One manifest, two views of it: the `rtl:` block's
(pyCircuit) and, under FLOW_HDL, the `rtl-<hdl>:` block's. What must hold:

* **the view moves only what the block names.** Source root, entry, module and
  reset come from the block, the build root moves to `<build>/<hdl>`, and the
  top, the tests, the `flow:` table and every other field stay the design's;
* **the pyCircuit-only stages are derived `n/a`** in the other view, with a
  reason, and nowhere else;
* **FLOW_HDL never leaks into another design's view**, so `check` inside a
  `--hdl` run still reads every manifest, and `env` refuses a design that has
  no such block instead of quietly printing its pyCircuit view;
* **a malformed block is refused by `check`**, each defect by name;
* **`flow.sh --hdl` refuses what it cannot run** before anything runs, and its
  run lives under the variant's own root with `_<hdl>` in its name.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("design_hdl", REPO_ROOT / "scripts" / "design.py")
assert SPEC is not None and SPEC.loader is not None
DM = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = DM
SPEC.loader.exec_module(DM)

FLOW_SH = REPO_ROOT / "scripts" / "flow.sh"
DESIGN_PY = REPO_ROOT / "scripts" / "design.py"


def _flow() -> str:
    """Every stage `run`: a row for each one whose class default is not."""
    return "flow:\n" + "".join(
        f"  {s}: run\n" for s in DM.STAGES
        if DM.M.stage_default(DM._HARNESS, s, "dataflow")[0].verdict != DM.RUN)


BASE = """design: demo
ndf: designs/demo/ndf
class: dataflow
build: designs/demo/build
rtl:
  root: designs/demo/hw
  top: demo_top
  entry: designs/demo/hw/demo_top.py
  module: DemoTop
  pycircuit: 6
  in-reset: din=0
"""

SPIRE = """rtl-spire:
  root: designs/demo/hw-spire
  entry: designs/demo/hw-spire/demo_top.py
  module: DemoTop
  reset: sync
"""


def _design(extra: str = SPIRE) -> "DM.Design":
    return DM.read_manifest(BASE + extra + _flow(), "demo")


def _run(*args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=REPO_ROOT, capture_output=True, text=True,
                          env={**os.environ, **(env or {})})


# ── the view ──────────────────────────────────────────────────────────────────

def test_the_block_is_read_but_not_applied():
    d = _design()
    assert d.alt_rtl == {"spire": {"root": "designs/demo/hw-spire",
                                   "entry": "designs/demo/hw-spire/demo_top.py",
                                   "module": "DemoTop", "reset": "sync"}}
    assert (d.hdl, d.rtl_root, d.build) == ("", "designs/demo/hw", "designs/demo/build")


def test_select_moves_the_source_and_the_build_root_and_nothing_else():
    d = _design()
    v = DM.select_hdl(d, "spire")
    assert (v.hdl, v.rtl_root, v.entry, v.module, v.reset) == (
        "spire", "designs/demo/hw-spire", "designs/demo/hw-spire/demo_top.py", "DemoTop", "sync")
    # in-reset stays: what the ports read in reset is the design's, and the Spire
    # route applies it too (TODO #168h); pycircuit is the pyCircuit block's alone.
    assert (v.pycircuit, v.in_reset) == ("", "din=0")
    assert v.build == "designs/demo/build/spire"
    assert (v.top, v.ndf, v.flow, v.tests) == (d.top, d.ndf, d.flow, d.tests)
    assert DM.select_hdl(d, "") is d and DM.select_hdl(d, "pycircuit") is d


def test_an_undeclared_front_end_is_refused_by_select():
    with pytest.raises(SystemExit, match="declares no rtl-verilog: block"):
        DM.select_hdl(_design(), "verilog")


def test_the_pycircuit_only_stages_are_derived_na_in_the_other_view_only():
    d = _design()
    v = DM.select_hdl(d, "spire")
    for stage in DM.PYCIRCUIT_ONLY:
        assert d.stage_verdict(stage) == (DM.RUN, "")
        verdict, reason = v.stage_verdict(stage)
        assert verdict == DM.NA and "Spire HDL" in reason and "{" not in reason
    others = [s for s in DM.STAGES if s not in DM.PYCIRCUIT_ONLY]
    assert [v.stage_verdict(s) for s in others] == [d.stage_verdict(s) for s in others]


def test_a_stage_the_design_already_skips_keeps_its_own_reason():
    text = BASE + SPIRE + _flow() + "  backends:\n    verdict: n/a\n    why: no model wanted\n"
    v = DM.select_hdl(DM.read_manifest(text, "demo"), "spire")
    assert v.stage_verdict("backends") == (DM.NA, "no model wanted")


def test_flow_hdl_selects_fir_and_leaves_a_design_without_the_block_alone(monkeypatch):
    monkeypatch.setenv("FLOW_HDL", "spire")
    assert DM.load("fir").hdl == "spire"
    assert DM.load("ibex").hdl == ""                 # declares no rtl-spire:
    assert DM.load("fir", hdl="").hdl == ""          # the manifest as declared


# ── check ─────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("block, says", [
    (SPIRE.replace("rtl-spire:", "rtl-verilog:"), "is not a front end the flow knows"),
    (SPIRE.replace("  reset: sync\n", ""), "rtl-spire: reset is not set"),
    (SPIRE + "  top: other\n", "'top' is not a key it takes"),
    (SPIRE.replace("hw-spire", "hw"), "root is rtl.root"),
    (SPIRE.replace("entry: designs/demo/hw-spire/", "entry: designs/demo/elsewhere/"),
     "is not under its root"),
    (SPIRE.replace("reset: sync", "reset: sometimes"), "reset 'sometimes' is not"),
    (SPIRE.replace("reset: sync", "reset: sync port=clk"), "reset 'sync port=clk' is not"),
])
def test_a_malformed_block_is_refused_by_name(block, says):
    d = DM.read_manifest(BASE + block + _flow(), "demo")
    assert any(says in p for p in DM.problems(d)), DM.problems(d)


def test_a_block_with_nothing_to_be_a_variant_of_is_refused():
    text = BASE.replace("  root: designs/demo/hw\n", "") + SPIRE + _flow()
    assert any("nothing to be a variant of" in p
               for p in DM.problems(DM.read_manifest(text, "demo")))


@pytest.mark.parametrize("text, want", [
    ("sync", ("sync", False, "rst")),
    ("async active-low", ("async", True, "rst_n")),
    ("sync active-low port=rst_ni", ("sync", True, "rst_ni")),
    ("async port=reset", ("async", False, "reset")),
    ("", None), ("sync loud", None), ("both", None), ("sync port=9x", None),
])
def test_the_reset_grammar(text, want):
    assert DM.parse_reset(text) == want


def test_the_tree_s_manifests_check_with_flow_hdl_set():
    r = _run(sys.executable, str(DESIGN_PY), "check", env={"FLOW_HDL": "spire"})
    assert r.returncode == 0, r.stdout + r.stderr


# ── env ───────────────────────────────────────────────────────────────────────

def test_env_prints_the_view_and_refuses_an_undeclared_one():
    plain = _run(sys.executable, str(DESIGN_PY), "env", "fir")
    assert "DESIGN_HDL=pycircuit" in plain.stdout and "DESIGN_RESET=''" in plain.stdout
    spire = _run(sys.executable, str(DESIGN_PY), "env", "fir", env={"FLOW_HDL": "spire"})
    assert spire.returncode == 0, spire.stderr
    for line in ("DESIGN_HDL=spire", "DESIGN_RESET=sync", "DESIGN_BUILD=designs/fir/build/spire",
                 "DESIGN_RTL_ROOT=designs/fir/hw-spire"):
        assert line in spire.stdout.splitlines(), line
    assert "backends" in next(ln for ln in spire.stdout.splitlines()
                              if ln.startswith("DESIGN_NA="))
    refused = _run(sys.executable, str(DESIGN_PY), "env", "ibex", env={"FLOW_HDL": "spire"})
    assert refused.returncode != 0 and "declares no rtl-spire: block" in refused.stderr


# ── flow.sh --hdl ─────────────────────────────────────────────────────────────

def test_hdl_with_several_designs_is_refused():
    r = _run("bash", str(FLOW_SH), "--design", "fir,rv32i", "--hdl", "spire", "--dry-run")
    assert r.returncode != 0 and "--hdl selects one design's" in r.stderr
    assert "NDF → GDS" not in r.stdout


@pytest.mark.parametrize("name", ["pycircuit", "Spire", "spi re"])
def test_a_name_that_is_no_front_end_is_refused(name):
    r = _run("bash", str(FLOW_SH), "--design", "fir", "--hdl", name, "--dry-run")
    assert r.returncode != 0 and "name a front end" in r.stderr


def test_a_design_without_the_block_is_refused():
    r = _run("bash", str(FLOW_SH), "--design", "ibex", "--hdl", "spire", "--dry-run")
    assert r.returncode != 0 and "declares no rtl-spire: block" in r.stderr


# It writes under fir's own build root (the variant root is inside it), which
# test_build_root.py asserts a --build run leaves alone: one xdist worker for both.
@pytest.mark.xdist_group("fir-build-root")
def test_a_dry_run_lives_under_the_variant_root_and_answers_the_pycircuit_stages():
    r = _run("bash", str(FLOW_SH), "--design", "fir", "--hdl", "spire", "--dry-run",
             "--no-report", "impl", "impl-gate", "rtl", "backends", "check-pycc")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "build:  designs/fir/build/spire" in r.stdout
    assert "status_fir_spire_" in r.stdout
    for stage in DM.PYCIRCUIT_ONLY:
        assert f"── {stage} ──\x1b[0m n/a" in r.stdout, stage
    assert "designs/fir/hw-spire/" in r.stdout
