"""`scripts/design.py` against fixtures, and against the manifests in the tree.

The manifest is what makes `--design` possible everywhere else, so the things it
must not get wrong are structural rather than cosmetic:

* **two designs must never declare the same build root.** The names under a build
  root are named for their *stage* — `synth/`, `lec/`, `backends/` — so a shared
  root means whichever design ran last is the one the status report quotes, with
  nothing saying so. `problems()` is the check and this is the test that it fires.
* **`n/a` is derived where the fact is already in the manifest.** `params` needs
  a surface map and `unit` needs a test root; declaring "not applicable" a second
  time is how two copies of one fact come to disagree. A row a design writes for
  either is checked against the field rather than trusted.
* **a declared path that does not exist yet is a gap, not a defect.** A design
  under construction names where its implementation *will* live before it does,
  and failing `check` over that would block the only workflow that fixes it.
* **the manifest is YAML, and a stage it does not list takes its class's
  default** (TODO #197). `yaml.safe_load` reads every manifest; a skip is a map
  with a verdict and the reason for it, so a reason may hold any colon; and a
  stage the table leaves out is answered by `harness.yaml`'s `default:` and
  marked inherited, so a stage added to the flow edits one file.

Ported from the tree the flow was built in, where it was one design's test of a
repository-wide script. Rewritten onto the `flow:` table TODO #91 replaced the
two `not-applicable:`/`unserved:` blocks with, onto build roots and lint
budgets that are a function of the design's name with no exception (TODO #85),
and onto YAML rows over class defaults (TODO #197).
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "design.py"

SPEC = importlib.util.spec_from_file_location("design_manifest", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
DM = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = DM               # dataclasses resolve through sys.modules
SPEC.loader.exec_module(DM)


def _row(stage: str, verdict: str, why: str = "") -> str:
    """One `flow:` row as a manifest writes it."""
    if verdict == DM.RUN and not why:
        return f"  {stage}: run\n"
    return f"  {stage}:\n    verdict: {verdict}\n    why: >-\n      {why}\n"


def _default(stage: str, klass: str = "dataflow"):
    return DM.M.stage_default(DM._HARNESS, stage, klass)[0]


MINIMAL = (
    "design: widget\n"
    "title: A Widget\n"
    "ndf: designs/widget/ndf\n"
    "class: dataflow\n"
    "rtl:\n"
    "  root: designs/widget/rtl\n"
    "  top: widget_top\n"
    "  entry: designs/widget/rtl/widget_top.py\n"
    "build: designs/widget/build\n"
    "tests: designs/widget/tests\n"
    "surface: designs/widget/surface.yaml\n"
    "flow:\n"
    + _row("isa", "n/a", "it has no ISA: nothing outside this tree is normative for it")
    # `ir-em: run` wants an `ir-limit:` clause the widget has no tree for.
    + _row("ir-em", "unserved", "the widget's tree states no IR-drop limit")
)


# ---------------------------------------------------------------- the reader

def test_reader_takes_the_whole_scalar_and_the_whole_reason():
    d = DM.read_manifest(MINIMAL, "widget")
    assert d.name == "widget"
    assert d.rtl_root == "designs/widget/rtl"
    assert d.entry == "designs/widget/rtl/widget_top.py"
    assert d.build == "designs/widget/build"
    # The reason contains a colon of its own and must survive intact.
    assert d.not_applicable["isa"] == "it has no ISA: nothing outside this tree is normative for it"


def test_trailing_comment_is_not_part_of_a_path():
    d = DM.read_manifest("build: designs/widget/build   # this design's, exclusively\n", "widget")
    assert d.build == "designs/widget/build"


def test_unknown_keys_are_ignored_rather_than_guessed_at():
    d = DM.read_manifest(MINIMAL + "future-thing: 42\n", "widget")
    assert d.build == "designs/widget/build"


def test_every_scalar_is_read_as_the_text_written():
    """No implicit types: `0.25` and `6` arrive as the strings a shell gets."""
    d = DM.read_manifest(MINIMAL + "clock-ns: 0.250\nvt: SLVT\n", "widget")
    assert d.clock_ns == "0.250" and d.vt == "SLVT"


def test_a_key_written_twice_is_refused():
    """PyYAML would keep the second silently; a duplicated row is two answers."""
    with pytest.raises(DM.M.ManifestError, match="written twice"):
        DM.read_manifest(MINIMAL + _row("isa", "run"), "widget")


def test_the_manifest_is_yaml_safe_load_reads():
    assert yaml.safe_load(MINIMAL)["flow"]["isa"]["verdict"] == "n/a"


# ---------------------------------------------------------------- verdicts

def test_declared_not_applicable_carries_its_reason():
    d = DM.read_manifest(MINIMAL, "widget")
    verdict, reason = d.stage_verdict("isa")
    assert verdict == DM.NA
    assert "nothing outside this tree" in reason


def test_a_stage_the_table_leaves_out_takes_its_class_default_marked_inherited():
    """TODO #197: a design lists its deviations; the rest is harness.yaml's."""
    d = DM.read_manifest(MINIMAL, "widget")
    assert set(d.flow) == set(DM.STAGES)
    assert d.declared == {"isa", "ir-em"}
    upf = _default("upf")
    assert d.flow["upf"] == upf.verdict
    assert d.stage_verdict("upf")[1] == f"{DM.M.INHERITED} {upf.why}"
    # A class answers differently: `fw` is n/a for dataflow and run for compute.
    assert d.flow["fw"] == DM.NA
    compute = DM.read_manifest(MINIMAL.replace("class: dataflow", "class: compute"), "widget")
    assert compute.flow["fw"] == DM.RUN


def test_params_and_unit_are_derived_from_the_fields_they_need():
    """Not declared twice: the empty field IS the declaration."""
    d = DM.read_manifest(MINIMAL.replace("surface: designs/widget/surface.yaml", "surface:")
                                .replace("tests: designs/widget/tests", "tests:"), "widget")
    assert d.stage_verdict("params")[0] == DM.NA
    assert "surface map" in d.stage_verdict("params")[1]
    assert d.stage_verdict("unit")[0] == DM.NA
    assert "test root" in d.stage_verdict("unit")[1]


def test_unserved_is_skipped_by_the_flow_but_kept_apart_from_not_applicable():
    """Two different claims (TODO #87): `n/a` means the design has no need of
    what the stage does; `unserved` means it does and the repository's stage
    cannot provide it. The flow skips both; `harness.py` reads them apart.
    """
    d = DM.read_manifest(
        MINIMAL + _row("rtlsim", "unserved", "that simulator is another design's harness"),
        "widget")
    verdict, reason = d.stage_verdict("rtlsim")
    assert verdict == DM.NA                      # flow.sh must still skip it
    assert "another design's harness" in reason
    assert "rtlsim" in d.unserved and "rtlsim" not in d.not_applicable
    assert d.flow["rtlsim"] == DM.UNSERVED       # and the table kept the finer word


def test_a_wrapped_skip_reason_folds_and_never_becomes_a_stage():
    """A folded reason joins its lines with a space, and a colon inside one is
    prose: it used to be the trap, parsed as a key into a phantom stage."""
    d = DM.read_manifest(MINIMAL.replace(
        "      it has no ISA: nothing outside this tree is normative for it\n",
        "      it has no ISA: nothing outside this tree is normative\n"
        "      for it, and the source: none exists\n"), "widget")
    assert d.not_applicable["isa"] == ("it has no ISA: nothing outside this "
                                       "tree is normative for it, and the "
                                       "source: none exists")
    assert set(d.flow) == set(DM.STAGES)         # and no phantom "for it" stage
    # The real trees rely on it: rv32i's unserved reasons wrap, and the
    # load-bearing half of the sentence must survive into the printed claim.
    rv = DM.load("rv32i")
    assert "it is not written yet" in rv.unserved["check-backends"]


def test_a_design_with_everything_runs_every_stage():
    runs = "".join(_row(s, "run") for s in DM.STAGES
                   if s != "isa" and _default(s).verdict != DM.RUN)
    d = DM.read_manifest(MINIMAL.replace(
        _row("isa", "n/a", "it has no ISA: nothing outside this tree is normative for it"),
        _row("isa", "run")).replace(
        _row("ir-em", "unserved", "the widget's tree states no IR-drop limit"),
        "") + runs, "widget")
    assert d.applicable() == DM.STAGES


def test_the_lec_cap_is_a_per_design_fact():
    """300 s is right for control logic and wrong for a multiplier — TODO #65."""
    assert DM.load("fir").lec_timeout_s.isdigit()
    assert DM.load("rv32i").lec_timeout_s == ""        # unset falls back in lec.sh


def test_the_lint_budget_is_a_function_of_the_name_alone():
    """No exception, and no `if` for the first tree — TODO #85."""
    assert DM.Design(name="widget").budget == "designs/widget/ndf-lint-budget.tsv"
    assert DM.Design(name="fir").budget == "designs/fir/ndf-lint-budget.tsv"


def test_the_surface_test_follows_the_test_root_rather_than_a_second_field():
    """`params` runs the design's own assertions, derived from `tests:`."""
    d = DM.read_manifest(MINIMAL, "widget")
    assert d.surface_test == "designs/widget/tests/test_ndf_surface.py"
    assert DM.load("fir").surface_test == "designs/fir/tests/test_ndf_surface.py"


def test_a_design_with_no_surface_map_has_no_surface_test_to_run():
    """Empty, not a path that does not exist: `params` is `n/a` for this design."""
    d = DM.read_manifest(
        MINIMAL.replace("surface: designs/widget/surface.yaml", "surface:")
        + _row("params", "n/a", "no surface map"), "widget")
    assert d.surface_test == ""
    assert d.stage_verdict("params")[0] == DM.NA
    assert DM.load("rv32i").surface_test == ""


# ---------------------------------------------------------------- validation

def _write(tmp_path: Path, name: str, text: str) -> None:
    d = tmp_path / "designs" / name
    d.mkdir(parents=True)
    (d / "design.yaml").write_text(text)
    (tmp_path / "designs" / name / "ndf").mkdir()


def test_two_designs_may_not_share_a_build_root(tmp_path):
    _write(tmp_path, "widget", MINIMAL)
    _write(tmp_path, "gadget", MINIMAL.replace("design: widget", "design: gadget")
                                      .replace("designs/widget/ndf", "designs/gadget/ndf"))
    errs = DM.problems(DM.load("widget", tmp_path), tmp_path)
    assert any("also gadget's build root" in e for e in errs), errs


def test_an_unknown_stage_name_in_the_flow_table_is_a_defect(tmp_path):
    _write(tmp_path, "widget", MINIMAL + _row("sinthesis", "n/a", "typo"))
    errs = DM.problems(DM.load("widget", tmp_path), tmp_path)
    assert any("'sinthesis' is not a stage" in e for e in errs), errs


def test_a_row_that_repeats_its_class_default_is_a_defect(tmp_path):
    """A design lists its deviations (TODO #197): a copy of the default is a
    second statement of one fact, and the two would drift."""
    upf = _default("upf")
    _write(tmp_path, "widget", MINIMAL + _row("upf", upf.verdict, upf.why) + _row("pnr", "run"))
    errs = DM.problems(DM.load("widget", tmp_path), tmp_path)
    assert any("upf repeats the dataflow class's default" in e for e in errs), errs
    assert any("pnr repeats the dataflow class's default" in e for e in errs), errs


def test_a_design_with_no_class_has_no_defaults_to_take(tmp_path):
    _write(tmp_path, "widget", MINIMAL.replace("class: dataflow\n", ""))
    errs = DM.problems(DM.load("widget", tmp_path), tmp_path)
    assert any("no class:" in e for e in errs), errs


def test_the_old_one_line_row_is_refused_by_name(tmp_path):
    """`stage: n/a <prose>` is what `yaml.safe_load` could not read (TODO #197)."""
    _write(tmp_path, "widget", MINIMAL + "  soc: n/a it has none\n")
    errs = DM.problems(DM.load("widget", tmp_path), tmp_path)
    assert any("old one-line form" in e for e in errs), errs


def test_a_skip_with_no_reason_is_a_suppression(tmp_path):
    _write(tmp_path, "widget", MINIMAL + "  soc:\n    verdict: n/a\n")
    errs = DM.problems(DM.load("widget", tmp_path), tmp_path)
    assert any("soc: n/a with no why" in e for e in errs), errs


def test_a_verdict_outside_the_three_is_a_defect(tmp_path):
    _write(tmp_path, "widget", MINIMAL + "  soc: maybe later\n")
    errs = DM.problems(DM.load("widget", tmp_path), tmp_path)
    assert any("is not one of" in e for e in errs), errs


def test_the_old_two_block_form_is_refused_by_name(tmp_path):
    """A manifest written before TODO #91 must fail loudly rather than parse to
    an empty flow table and take every stage's silence for a verdict."""
    _write(tmp_path, "widget", MINIMAL + "not-applicable:\n  isa: it has none\n")
    errs = DM.problems(DM.load("widget", tmp_path), tmp_path)
    assert any("old two-block form" in e for e in errs), errs


def test_a_row_that_contradicts_the_field_it_is_derived_from_is_a_defect(tmp_path):
    """`params: run` with no `surface:` gives the stage nothing to act on, and
    `params: n/a` beside one says the map is both there and not needed."""
    _write(tmp_path, "widget",
           MINIMAL.replace("surface: designs/widget/surface.yaml", "surface:")
           + _row("params", "run", "a row the design writes itself"))
    errs = DM.problems(DM.load("widget", tmp_path), tmp_path)
    assert any("params says run and surface: is empty" in e for e in errs), errs

    _write(tmp_path, "gadget",
           MINIMAL.replace("design: widget", "design: gadget")
                  .replace("designs/widget/ndf", "designs/gadget/ndf")
                  .replace("designs/widget/build", "designs/gadget/build")
           + _row("params", "n/a", "it has no map"))
    errs = DM.problems(DM.load("gadget", tmp_path), tmp_path)
    assert any("params says n/a and surface: names" in e for e in errs), errs


def test_a_declared_but_absent_path_is_a_gap_and_not_a_defect(tmp_path):
    _write(tmp_path, "widget", MINIMAL)
    d = DM.load("widget", tmp_path)
    assert DM.problems(d, tmp_path) == []
    gaps = DM.gaps(d, tmp_path)
    assert any("rtl.entry" in g for g in gaps)
    assert any("tests" in g for g in gaps)


def test_rtl_root_without_a_top_is_a_defect(tmp_path):
    _write(tmp_path, "widget", MINIMAL.replace("  top: widget_top\n", ""))
    errs = DM.problems(DM.load("widget", tmp_path), tmp_path)
    assert any("rtl.top" in e for e in errs), errs


# ---------------------------------------------------------------- the real tree

def test_every_manifest_in_the_tree_is_well_formed():
    for name in DM.known_designs():
        assert DM.problems(DM.load(name)) == [], name


def test_every_design_owns_a_distinct_build_root():
    roots = [DM.load(n).build for n in DM.known_designs()]
    assert len(roots) == len(set(roots)), roots


def test_every_design_answers_for_every_stage():
    """Every manifest answers for every stage — by its own row or by its class's
    default — so a stage added to `harness.yaml` is answered for everywhere."""
    for name in DM.known_designs():
        assert set(DM.load(name).flow) == set(DM.STAGES), name


@pytest.mark.parametrize("name", ["fir", "rv32i", "cva6-ara"])
def test_every_design_points_at_its_own_ndf_and_its_own_build_root(name):
    d = DM.load(name)
    assert d.ndf == f"designs/{name}/ndf"
    assert d.build == f"designs/{name}/build"
    assert (REPO_ROOT / d.ndf / "ndf.yaml").is_file()


def test_cva6_ara_marks_the_generator_stages_not_applicable_with_a_reason():
    """Its implementation is upstream SystemVerilog — those stages are not work owed."""
    d = DM.load("cva6-ara")
    for stage in ("impl", "rtl", "backends"):
        verdict, reason = d.stage_verdict(stage)
        assert verdict == DM.NA, stage
        assert reason.strip(), stage


def test_two_designs_skip_the_same_stages_under_different_claims():
    """The same stage names, and not the same verdict — which is the whole of
    TODO #87. rv32i is OWED a runner, a corpus and a comparator, so its rows are
    `unserved` and `n/a` would say the design has no need of them. cva6-ara
    skips two of the same stages as `n/a`, because D-0004 places verification of
    what the SoC workspace vendors with the SoC workspace: not work owed here, and the reason says
    so by name.

    Both halves reach `stage_verdict` as `n/a`, because the flow must skip
    either — the distinction is one `harness.py` reads, not one `flow.sh` does.
    """
    rv = DM.load("rv32i")
    # `isa` left this set when its comparator was generated (ndf2comparator).
    assert {"check-backends", "sweep"} <= set(rv.unserved)
    for stage in rv.unserved:
        assert rv.stage_verdict(stage)[0] == DM.NA, stage   # the flow still skips
        assert stage not in rv.not_applicable, stage        # and only one block holds it

    ara = DM.load("cva6-ara")
    # `coverage` left this pair when TODO #131d made it run for rv32i.
    for stage in ("sweep",):
        assert ara.flow[stage] == DM.NA, stage
        assert "D-0004" in ara.not_applicable[stage], stage
        assert stage in rv.unserved, stage                  # the contrast is the point


# ------------------------------------------------------------ signoff-drc ---
# TODO #122. A design whose GDS ASAP7's full deck does not finish on declares the
# decks that cover it instead. The split is only worth a `pass` if it is the
# whole deck, and only runnable if each deck is on an engine signoff.sh accepts.

def _signoff_drc_problems(value: str) -> list[str]:
    d = DM.read_manifest(MINIMAL + f"signoff-drc: {value}   # a comment\n", "widget")
    return [p for p in DM._check_signoff_drc(d)]


def test_signoff_drc_is_read_and_exported_whole():
    d = DM.read_manifest(MINIMAL + "signoff-drc: metal/tiled  front/deep lup/deep  # why\n", "widget")
    assert d.signoff_drc == "metal/tiled front/deep lup/deep"
    assert DM.read_manifest(MINIMAL, "widget").signoff_drc == ""


def test_the_three_deck_split_and_the_full_deck_are_both_accepted():
    assert _signoff_drc_problems("metal/tiled front/deep lup/deep") == []
    assert _signoff_drc_problems("lup/deep metal/deep front/deep") == []
    assert _signoff_drc_problems("full/deep") == []


def test_front_in_two_is_accepted_and_only_near_tiles():
    # P-0007: near + far is front, so a split may name either, never both.
    assert _signoff_drc_problems("metal/tiled near/tiled far/deep lup/deep") == []
    assert _signoff_drc_problems("metal/tiled near/deep far/deep lup/deep") == []


@pytest.mark.parametrize("value, says", [
    ("metal/tiled front/deep", "is not the whole deck"),
    ("metal/tiled front/deep lup/deep lup/deep", "is not the whole deck"),
    ("full/deep metal/tiled front/deep lup/deep", "is not the whole deck"),
    ("front/tiled metal/tiled lup/deep", "front runs on deep"),
    ("lup/tiled metal/tiled front/deep", "lup runs on deep"),
    ("full/tiled", "full runs on deep"),
    ("metal/tiled near/tiled lup/deep", "is not the whole deck"),
    ("metal/tiled front/deep near/tiled far/deep lup/deep", "is not the whole deck"),
    ("metal/tiled near/tiled far/tiled lup/deep", "far runs on deep"),
    ("metal", "is not <deck>/<engine>"),
    ("gate/deep", "is not <deck>/<engine>"),
])
def test_a_split_that_is_not_the_whole_deck_or_not_runnable_is_refused(value, says):
    problems = _signoff_drc_problems(value)
    assert any(says in p for p in problems), problems


@pytest.mark.parametrize("key,says", [
    ("sim-harness", None),
    ("sim-harnes", "is not a role in harness.yaml"),
    ("X;touch_pwned", "is malformed"),
    ("Sim-Harness", "is malformed"),
])
def test_a_harness_key_must_be_a_role_harness_yaml_declares(tmp_path, monkeypatch, key, says):
    """A `harness:` key becomes a shell variable `flow.sh` evaluates, so an
    unknown or malformed one is a defect in `check` and `env` refuses it."""
    _write(tmp_path, "widget", MINIMAL + f"harness:\n  {key}: designs/widget/h.py\n")
    design = DM.load("widget", tmp_path)
    errs = DM.problems(design, tmp_path)
    monkeypatch.setattr(DM, "load", lambda name, root=None: design)
    if says is None:
        assert not any("harness:" in e for e in errs), errs
        assert DM.main(["env", "widget"]) == 0
    else:
        assert any(says in e for e in errs), errs
        with pytest.raises(SystemExit, match="refusing to emit env"):
            DM.main(["env", "widget"])
