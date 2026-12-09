"""`scripts/design-consistency.py` against every manifest in the tree.

`scripts/design.py check` asks whether each manifest is well formed. This asks
the question nothing asked before it: whether the manifests agree with *each
other*. For most of this repository's life they did not, and the shape of this
file follows from that.

**`BASELINE` is empty, and keeping it that way is the point.** It was written as
a budget in the shape of a design's `ndf-lint-budget.tsv`, holding the seven
divergences that stood while the first tree kept its pyCircuit source in a
top-level `srcs/core/` and its tests in `srcs/tests/`. TODO #85 moved them under
the directory named for the design, and the budget went to zero in two steps
that are worth recording because they are what a budget is *for*:

* `fir`'s `pytest-reach` row went first, when `pyproject.toml` grew a `testpaths`
  that names `designs` — fir's tests had been green only when somebody named
  their path, and a bare `pytest` had collected another design's alone.
* the other six went with the move, including the two branches in
  `scripts/design.py` that switched on the design's own name and that no gate
  had ever covered.

The assertion is set **equality**, not containment, and that is deliberate in
both directions: a new divergence fails, and a row that has started passing must
be deleted. A budget nobody burns down is a budget that has stopped measuring
anything. Both edges fired during #85 — the `fir` row failed this test the
moment `testpaths` closed it, which is how the burn-down stayed honest.
"""
from __future__ import annotations

import importlib.util
import inspect
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "design-consistency.py"

SPEC = importlib.util.spec_from_file_location("design_consistency", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
DC = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = DC               # dataclasses resolve through sys.modules
SPEC.loader.exec_module(DC)


# The standing divergence set: (design, check) -> why it stands. Empty since
# TODO #85, and an addition here needs a reason a reader can act on, not a
# restatement of the check that fired. Prefer fixing the tree.
BASELINE: dict[tuple[str, str], str] = {}


def _failing() -> set[tuple[str, str]]:
    return {(f.design, f.check) for f in DC.collect(None) if f.failed}


# ---------------------------------------------------------------- the budget

def test_no_new_divergence_and_no_stale_baseline_entry():
    found, expected = _failing(), set(BASELINE)
    new = found - expected
    fixed = expected - found
    assert not new, (
        "new divergence(s) — a change made two designs differ in a way nothing "
        f"had recorded: {sorted(new)}. Run scripts/design-consistency.py check.")
    assert not fixed, (
        "these divergences no longer hold and their BASELINE entries are now "
        f"stale — delete them: {sorted(fixed)}")


def test_every_design_matches_the_canonical_shape():
    """The state TODO #85 reached: no design diverges, so `check` exits 0."""
    assert _failing() == set()
    assert DC.main(["check"]) == 0


def test_a_baseline_entry_carries_its_reason():
    """Empty today. A row added without a why is a suppression, not a budget."""
    assert all(BASELINE.values()), "a baseline entry with no reason is a suppression"


# ------------------------------------------------------- the contract itself

def test_canonical_is_a_function_of_the_name_alone():
    """The whole thesis of the script: no path depends on anything but `<name>`."""
    for name in ("adder", "fir", "cva6-ara"):
        want = DC.canonical(name)
        assert want == {
            "ndf": f"designs/{name}/ndf",
            "hw": f"designs/{name}/hw",
            "tests": f"designs/{name}/tests",
            "build": f"designs/{name}/build",
            "budget": f"designs/{name}/ndf-lint-budget.tsv",
            # TODO #105. A design's experiments are a member of the shape for
            # the same reason its build root is: `scripts/experiment.py` finds
            # them by the name and nothing declared, so a design that kept them
            # elsewhere would need an `if` in a reader.
            "experiments": f"designs/{name}/experiments",
        }
        assert DC.surface_map(want["tests"]) == f"designs/{name}/tests/data/ndf_rtl_surface.yaml"
        assert DC.surface_test(want["tests"]) == f"designs/{name}/tests/test_ndf_surface.py"


def test_only_diverges_fails_the_gate():
    """`pending` is work owed and must not fail — design.py:gaps()'s reason."""
    assert DC.FAILING == (DC.DIVERGES,)
    assert not DC.Finding("x", "c", DC.PENDING).failed
    assert not DC.Finding("x", "c", DC.NA).failed
    assert not DC.Finding("x", "c", DC.OK).failed
    assert DC.Finding("x", "c", DC.DIVERGES).failed


def _specification_only() -> list:
    """Designs that run `impl` and declare no generator: owed one, none written.
    rv32i was the example until TODO #135 gave it an implementation, so the set
    is read off the manifests rather than named."""
    return [n for n in DC.DM.known_designs()
            if not DC.DM.load(n).rtl_root and DC.DM.load(n).flow.get("impl") == DC.DM.RUN]


def test_a_specification_only_design_is_pending_and_not_a_divergence():
    """A design that declares no generator: `impl` reports MISSING; that is the honest state."""
    names = _specification_only()
    if not names:
        pytest.skip("every design that runs `impl` declares a generator now — "
                    "the rule has no live case to check")
    for name in names:
        rows = {f.check: f for f in DC.check_design(name)}
        assert rows["rtl-root"].verdict == DC.PENDING, name
        assert "MISSING" in rows["rtl-root"].detail, name
        assert not any(f.failed for f in rows.values()), \
            [(f.check, f.detail) for f in rows.values() if f.failed]


def test_a_projected_design_marks_its_generator_na_with_the_reason():
    """cva6-ara has no pyCircuit source *in principle* — D-0004 — and says why."""
    rows = {f.check: f for f in DC.check_design("cva6-ara")}
    assert rows["rtl-root"].verdict == DC.NA
    assert rows["rtl-root"].detail.strip(), "an n/a with no reason is a suppression"
    assert not any(f.failed for f in rows.values())


def test_every_design_carries_the_same_ndf_members():
    for name in DC.DM.known_designs():
        rows = {f.check: f for f in DC.check_design(name)}
        assert rows["ndf-shape"].verdict == DC.OK, (name, rows["ndf-shape"].detail)


def test_every_check_runs_for_every_design():
    """A check that silently skips a design is a check that measures nothing."""
    per_design = {name: {f.check for f in DC.check_design(name)}
                  for name in DC.DM.known_designs()}
    assert len(set(map(frozenset, per_design.values()))) == 1, per_design


# ---------------------------------------------------------------- the CLI

@pytest.mark.parametrize("argv,expected", [
    (["rules"], 0),
    (["report"], 0),
    (["scaffold", "adder"], 0),
    (["check", "cva6-ara"], 0),
    (["check", "rv32i"], 0),              # an implemented tree, written from its own NDF
])
def test_cli_exit_codes(argv, expected, capsys):
    assert DC.main(argv) == expected
    assert capsys.readouterr().out.strip()


def test_scaffold_names_only_canonical_paths(capsys):
    DC.main(["scaffold", "adder"])
    out = capsys.readouterr().out
    for path in DC.canonical("adder").values():
        assert path in out, path
    assert "srcs/" not in out, "the scaffold must not teach the exception"


# ---------------------------------------------------------------- the Vt
#
# Every design states its ASAP7 threshold flavour: `vt:` in design.yaml, and the
# same as ASAP7_USE_VT in every pnr/config.mk. The platform and synth.sh both
# fall back to RVT, so a design that says nothing is still measured, but its
# record can only call the flavour the platform's choice, and nothing stops the
# two legs drifting apart once one of them names a different one.

@pytest.mark.parametrize("text,expected", [
    ("export ASAP7_USE_VT = SLVT\n", "SLVT"),
    ("export ASAP7_USE_VT           = RVT   # the platform default\n", "RVT"),
    ("ASAP7_USE_VT ?= LVT\n", "LVT"),
    ("export ASAP7_USE_VT := RVT\nexport ASAP7_USE_VT = SLVT\n", "SLVT"),   # make's last
    ("# export ASAP7_USE_VT = SLVT\nexport CORNER = TC\n", None),           # a comment says nothing
    ("export CORNER = TC\n", None),
])
def test_config_vt_reads_the_last_assignment(text, expected):
    assert DC.config_vt(text) == expected


def _design(vt: str = "RVT", synth: str = "run", pnr: str = "run"):
    return DC.DM.Design(name="widget", vt=vt, flow={"synth": synth, "pnr": pnr})


def _tree(tmp_path: Path, configs: dict[str, str]) -> Path:
    root = tmp_path / "widget"
    for rel, text in configs.items():
        (root / "pnr" / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / "pnr" / rel).write_text(text)
    root.mkdir(exist_ok=True)
    return root


def _rows(d, root) -> dict:
    return {check: (verdict, detail) for check, verdict, detail, _fix
            in DC.vt_findings(d, root)}


def test_vt_agreeing_everywhere_is_ok(tmp_path):
    root = _tree(tmp_path, {"config.mk": "export ASAP7_USE_VT = RVT\n",
                            "Block/config.mk": "export ASAP7_USE_VT = RVT\n"})
    rows = _rows(_design(), root)
    assert rows["vt"][0] == DC.OK and rows["vt-pnr"][0] == DC.OK, rows
    assert "2 config.mk" in rows["vt-pnr"][1]


def test_a_manifest_that_names_no_vt_diverges(tmp_path):
    root = _tree(tmp_path, {"config.mk": "export ASAP7_USE_VT = RVT\n"})
    assert _rows(_design(vt=""), root)["vt"][0] == DC.DIVERGES


def test_an_unserved_synth_still_owes_a_vt(tmp_path):
    """Owed the stage is owed the flavour it will map at."""
    rows = _rows(_design(vt="", synth="unserved", pnr="unserved"), _tree(tmp_path, {}))
    assert rows["vt"][0] == DC.DIVERGES
    assert rows["vt-pnr"][0] == DC.NA


def test_a_flavour_asap7_does_not_spell_diverges(tmp_path):
    assert _rows(_design(vt="HVT"), _tree(tmp_path, {}))["vt"][0] == DC.DIVERGES


def test_a_block_config_that_leaves_the_vt_to_the_platform_diverges(tmp_path):
    root = _tree(tmp_path, {"config.mk": "export ASAP7_USE_VT = RVT\n",
                            "Block/config.mk": "export CORNER = TC\n"})
    verdict, detail = _rows(_design(), root)["vt-pnr"]
    assert verdict == DC.DIVERGES
    assert "widget/pnr/Block/config.mk" in detail and "widget/pnr/config.mk" not in detail


def test_a_config_that_disagrees_with_the_manifest_diverges(tmp_path):
    """fir's failure mode: synthesis and P&R against different libraries."""
    root = _tree(tmp_path, {"config.mk": "export ASAP7_USE_VT = SLVT\n"})
    verdict, detail = _rows(_design(vt="RVT"), root)["vt-pnr"]
    assert verdict == DC.DIVERGES and "SLVT" in detail


def test_a_pnr_that_runs_without_a_config_is_pending_not_a_divergence(tmp_path):
    rows = _rows(_design(), _tree(tmp_path, {}))
    assert rows["vt"][0] == DC.OK and rows["vt-pnr"][0] == DC.PENDING


def test_no_cell_mapping_stage_owes_no_vt(tmp_path):
    rows = _rows(_design(vt="", synth="n/a", pnr="n/a"), _tree(tmp_path, {}))
    assert rows["vt"][0] == DC.NA and rows["vt-pnr"][0] == DC.NA
    assert all(detail.strip() for _v, detail in rows.values()), "an n/a with no reason"


def test_a_design_in_a_clone_of_its_own_gets_no_vt_exemption():
    """Its manifest and configs live in its own repository, but this one's
    synth.sh and pnr.sh read them, so the pair can disagree there too. The
    check takes no say in whether a design is carried, which is how it stays
    free of one."""
    assert list(inspect.signature(DC.vt_findings).parameters) == ["d", "design_dir"]


def test_every_design_that_maps_to_cells_states_its_vt_in_both_places():
    """The tree itself, a clone of its own included where one is present."""
    for name in DC.DM.known_designs():
        rows = {f.check: f for f in DC.check_design(name)}
        assert not rows["vt"].failed, (name, rows["vt"].detail)
        assert not rows["vt-pnr"].failed, (name, rows["vt-pnr"].detail)


def test_fir_states_slvt_in_both_places():
    """The one design whose NDF names a flavour (CON-TECH-001, D-0009)."""
    rows = {f.check: f for f in DC.check_design("fir")}
    assert rows["vt"].verdict == DC.OK and rows["vt"].detail == "vt: SLVT"
    assert rows["vt-pnr"].verdict == DC.OK and "SLVT" in rows["vt-pnr"].detail
