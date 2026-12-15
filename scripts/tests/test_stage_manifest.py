"""`harness.yaml`'s `stages:` and `artifacts:` blocks, and the two readers of them.

The flow's shape used to be written out by hand in nine places — an ASCII map in
`scripts/flow.sh`'s comment header, its `STAGES` array, a second copy of the list
in `scripts/design.py`, `SOFT_FAIL`, `PARTIAL_STAGES`, one bash function per
stage, `stimulus_path`, the run collector's `keep`/`stamp` lists, and
`scripts/flow_report.py`'s hand-placed figure. Nothing checked them against each
other (TODO #91). They are one block now, so what needs testing is the things
that can still come apart:

* **the two readings of the list agree.** `design.py` scans the block with ten
  lines of its own because it cannot import `harness.py` — `harness.py` imports
  IT to resolve a design — so a block the scan mis-parses would silently
  shorten the flow rather than fail.
* **every stage is exactly one kind of thing.** A command, a body in `flow.sh`,
  or a gap this repository reports. A stage that is two of them is a stage whose
  driver has to guess, and one that is none of them is a name.
* **a `body: shell` stage has a body.** The manifest names four; the driver
  refuses to start when one of them is missing, and this is the same question
  asked without starting a run.
* **the figure is a function of the artifacts.** Its nodes, its edges and — for
  an artifact that declares no `at:` — its layout. A design whose flow has a
  shape nobody drew has to get a figure of ITS stages, which is the whole point
  of deriving one.
* **the templates resolve.** Every `<key>` in a command reaches a variable
  `flow.sh` actually sets, because the failure mode is a command that runs with
  an empty path in it.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FLOW = REPO_ROOT / "scripts" / "flow.sh"


def _module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod                   # dataclasses resolve through sys.modules
    spec.loader.exec_module(mod)
    return mod


HM = _module("harness_manifest", REPO_ROOT / "scripts" / "harness.py")
FR = _module("flow_report", REPO_ROOT / "scripts" / "flow_report.py")
DM = HM.DM
MANIFEST = HM.load()
STAGES = HM.stages(MANIFEST)
ARTIFACTS = HM.artifacts(MANIFEST)


# ---------------------------------------------------------------- the list

def test_both_readings_of_the_stage_list_agree():
    """`design.py`'s ten-line scan against `harness.py`'s full parse.

    The one that matters: the scan exists because of an import cycle, and a
    block it reads as twenty-two stages would drop one from every design's
    verdict table without failing anything.
    """
    assert list(DM.STAGES) == list(STAGES)


def test_the_order_is_the_manifest_key_order():
    """No separate `order:` field to disagree with the entries — the block's own
    key order IS the run order, and `deps` first and `perf` last is the flow —
    `perf` reads what `esl` and `sweep` wrote (TODO #131b)."""
    assert list(STAGES)[0] == "deps"
    assert list(STAGES)[-1] == "perf"
    assert list(STAGES).index("perf") > max(list(STAGES).index(s) for s in ("esl", "sweep"))
    assert list(STAGES).index("impl") < list(STAGES).index("rtl")
    # `conform-<leg>` comes after the stage that writes what it reads.
    for leg, writer in (("rtl", "rtl"), ("synth", "synth"), ("pnr", "pnr")):
        assert list(STAGES).index(f"conform-{leg}") > list(STAGES).index(writer)


def test_the_manifest_describes_the_flow_it_drives():
    """`harness.py check` over the real tree, which is what the flow calls."""
    assert HM.cmd_check(_args(design=None)) == 0


# ---------------------------------------------------------------- the stages

def test_every_stage_is_one_kind_of_thing():
    for name, stage in STAGES.items():
        how = [k for k in ("owner", "body") if stage.get(k)]
        if stage.get("requires"):
            # A guard, not a gap: it has a command AND the answer for a design
            # whose declared input is not on disk.
            assert how and stage.get("missing"), name
        else:
            assert len(how) + bool(stage.get("missing")) == 1, (name, how)


def test_a_shell_body_has_a_body():
    """The four the manifest names, against the functions `flow.sh` defines."""
    flow = FLOW.read_text()
    named = [n for n, s in STAGES.items() if s.get("body") == "shell"]
    assert named == ["deps", "impl", "pnr", "signoff"]
    for name in named:
        assert f"stage_{name.replace('-', '_')}() {{" in flow, name
    # And the reverse: a function nothing declares is a function nothing calls.
    for got in re.findall(r"^stage_([a-z_]+)\(\)", flow, re.M):
        assert got.replace("_", "-") in named, got


def test_a_stage_nobody_implemented_reports_the_role_it_is_owed():
    """The distinction TODO #87 drew: a gap names what it would need, and the
    role it names has to be a role this file declares."""
    unimplemented = [n for n, s in STAGES.items() if not HM.implemented(s)]
    # `cppsim` (now `rtlsim`) was the first of the five program-driven stages to
    # leave this list: a design vendored an SoC, so a model of it can be built and
    # the programs can be run on it (`fwsim` then, `conform-rtl` now).
    #
    # The other four left together, and deliberately: a compute design arrived
    # carrying the harness they were owed, and `sim/verif/` is that harness with
    # the design taken out of it — the scripts take `--design`, read the paths
    # out of `scripts/design.py env`, and extract the compared port list from
    # the emitted module header rather than listing it, so none of them knows a
    # port or a design. `program-runner` and `liveness` moved to `scope: design`
    # in the same change, because the DRIVER those scripts build binds the
    # design's ports by name and no version of it could be shared.
    #
    # THE LIST IS EMPTY NOW, and `area`, `cycle` (now `esl`) and `model` are the three that
    # emptied it (TODO #9; `area` has since been removed outright). They were a different kind of gap from the five: no
    # harness role is owed them — `harness.yaml` still says a design can be
    # complete without either side path — so what they were waiting for was not
    # a role but an ADDRESS, and the design carrying a workbook and a cycle
    # model already had all three at paths that are a function of its name.
    #
    # An empty list is not this test going quiet. Every stage now has a command
    # AND a `missing:` body, because all three arrived with `requires:`, where
    # `missing:` stops meaning "nobody implemented this" and starts meaning
    # "this design did not bring the artifact" — so the loop below moved to
    # every stage that guards a path, which is where the claim now lives.
    #
    # NINE ARE BACK, on purpose (TODO #172). They are the industrial flow's tasks
    # that nothing here does — DFT, power intent, crossings, signal integrity,
    # IR/EM, antenna, ECO, fill, tapeout — given rows so that every design has to
    # answer for them and the board shows the gap (`docs/industrial-tasks.md`).
    # The list is asserted rather than derived so that one leaving it, or a tenth
    # joining it, is a deliberate act. Each says what it would need, and no
    # design may claim to `run` a stage that has nothing to run.
    #
    # SEVEN NOW (TODO #178): `ir-em` and `antenna` read what ORFS already
    # measures on every pnr, through `hdl/scripts/orfs_checks.py`.
    assert unimplemented == ["cdc", "upf", "dft", "sta-si",
                             "eco", "dfm-fill", "tapeout"]
    for name in unimplemented:
        assert HM.lines_of(STAGES[name], "missing"), name
        for role in HM.listed(STAGES[name], "owed"):
            assert role in MANIFEST["roles"], (name, role)
    for design in DM.known_designs():
        flow = DM.load(design).flow
        for name in unimplemented:
            assert flow.get(name) != "run", (
                f"{design} says it runs {name}, which no stage here implements")
    guarded = [n for n, s in STAGES.items() if s.get("requires")]
    assert guarded, "requires: is what a `missing:` body means once a stage has a command"
    for name in guarded:
        assert HM.lines_of(STAGES[name], "missing"), name
        assert HM.implemented(STAGES[name]), name
        for role in HM.listed(STAGES[name], "owed"):
            assert role in MANIFEST["roles"], (name, role)


def test_every_template_key_reaches_a_variable_the_driver_sets():
    """A `<key>` nothing maps to would emit a command with a hole in it.

    Both halves: the key has to be in the substitution table, and what it
    substitutes TO has to be a variable something sets — either
    `scripts/design.py env`, which `flow.sh` evals for a design's paths, or
    `flow.sh` itself for the run's own.
    """
    got = subprocess.run([sys.executable, str(REPO_ROOT / "scripts" / "design.py"),
                          "env", "fir"], capture_output=True, text=True, cwd=REPO_ROOT)
    assert got.returncode == 0, got.stderr
    exported = set(re.findall(r"^([A-Z_]+)=", got.stdout, re.M))
    exported |= set(re.findall(r"^([A-Z_]+)=", FLOW.read_text(), re.M))
    exported |= set(re.findall(r"^\s*([A-Z_]+)=", FLOW.read_text(), re.M))
    for name, stage in STAGES.items():
        texts = (HM.command_of(stage) + HM.lines_of(stage, "missing")
                 + [stage.get("requires", ""), stage.get("gap", "")])
        for key in {k for text in texts for k in re.findall(r"<([a-z-]+)>", text)}:
            assert key in HM.SHELL_VARS, (name, key)
        for var in {v for text in texts
                    for v in re.findall(r"\$\{([A-Z_]+)", HM.shell(text))}:
            assert var in exported, (name, var)


def test_the_policy_lists_are_the_ones_the_driver_used_to_hold():
    soft = [n for n, s in STAGES.items() if s.get("on-fail") == "soft"]
    partial = [n for n, s in STAGES.items() if s.get("on-exit-2") == "partial"]
    assert set(soft) == {"spec", "lec", "isa", "impl-gate", "coverage",
                         "ir-em", "antenna", "esl", "perf", "drift", "diff-equiv", "lint"}
    # `unit`: a suite in which every test skipped is a gap, not a pass.
    # `perf` and `drift`: an estimate outside its limit, report-only (D-0041).
    assert set(partial) == {"spec", "lec", "isa", "pnr", "signoff", "ir-em", "sweep",
                            "unit", "perf", "drift", "diff-equiv", "lint"}
    # Soft-fail is about a FAIL not stopping the run and partial is about exit 2
    # not being a FAIL at all. The two sets used to nest, and `impl-gate` is
    # what separated them: it is soft because its five gates re-run what `rtl`
    # and `conform-rtl` do, so the specific verdict is the downstream one --
    # while `ndf2rtl.py --gate-only` returns 0 or 1 and never the exit 2 a
    # partial describes. Which of the two a stage carries is a fact about its
    # script, and not a rule in either direction.
    #
    # `coverage` (then `activity`) and `sweep` joined one list each when the
    # program-driven stages landed, and on the same principle. `coverage` is soft because low
    # interface coverage is a measurement and not a broken gate — stopping the
    # run there would hide the stages after it, and the number IS the finding.
    # `sweep` is partial because its cap is real: a sweep that drained some
    # traces and capped others answered part of its question and reports which
    # part, which is what exit 2 means everywhere else in this table.
    #
    # `esl` (then `cycle`) joined the soft list when the side paths got stage bodies (TODO
    # #9), and the reason was ORDER and not softness: the side paths were the
    # last stages, so halting there discarded nothing downstream but each other.
    # (`area`, the floorplan side path, was soft for the same reason and has
    # since been removed: no design here brings a workbook.) `model` is
    # deliberately NOT soft: the model's own tests failing is the one verdict
    # about the model that gates. `perf` (TODO #131b) is soft because it is
    # report-only — no band is agreed (#131a), so it measures and judges nothing.
    #
    # `ir-em` and `antenna` (TODO #178) are soft because the stages after them
    # check other things about the same layout. `ir-em` is also partial, because
    # with no dynamic IR or EM analysis a layout within the static limit has
    # answered only part of the question.
    #
    # `diff-equiv` (TODO #211) is both, for `lec`'s reason: it is `lec` across a
    # change rather than across synthesis. A counterexample is FAIL and does not
    # stop the run; an induction that did not close is exit 2, neither accepted
    # nor refused.
    #
    # `lint` is both, for `spec`'s reason: a finding over its budget is FAIL and
    # does not stop synthesis; a design with no budget yet is exit 2, counted and
    # not held.
    assert set(soft) & set(partial) == {"spec", "lec", "isa", "ir-em", "perf", "drift",
                                        "diff-equiv", "lint"}


# ---------------------------------------------------------------- the artifacts

def test_every_artifact_names_a_stage_and_real_inputs():
    for name, art in ARTIFACTS.items():
        if art.get("by"):
            assert art["by"] in STAGES, (name, art["by"])
        for src in HM.listed(art, "from"):
            assert src in ARTIFACTS, (name, src)
        assert art.get("path"), name


def test_the_artifact_graph_is_acyclic():
    """A cycle would make the derived layout meaningless — and `graph`'s depth
    walk stops at the repeat rather than reporting it, so it is asked here."""
    inputs = {n: [s for s in HM.listed(a, "from") if s in ARTIFACTS]
              for n, a in ARTIFACTS.items()}
    for name in ARTIFACTS:
        seen, front = set(), list(inputs[name])
        while front:
            one = front.pop()
            assert one != name, f"{name} is made, transitively, from itself"
            if one not in seen:
                seen.add(one)
                front += inputs.get(one, [])


def test_a_collected_artifact_says_which_stage_wrote_it():
    """The run collector lists a file under the stage that WROTE it, and skips
    one whose stage did not run: a fixed path still holds an earlier run's file,
    and collecting it would put a stale artifact in a report that never made
    one. Without `by` there is nothing to ask."""
    collected = [(n, a) for n, a in ARTIFACTS.items() if a.get("collect")]
    # 25 until 2026-09-18, when `power` added power/power.txt; 27 since
    # 2026-09-24, when `params` added params/surface.tsv (TODO #112). The count is
    # asserted rather than derived so that adding a collected artifact is a
    # deliberate act: a run's report is built from exactly these files. 28 since
    # 2026-10-23: conform/pnr/run.log, the routed netlist's firmware log on the
    # vendored path (TODO #122). 30 since 2026-10-29: `perf`'s table and tally
    # (TODO #131b). 32 since 2026-12-09: `ir-em`'s and `antenna`'s records
    # (TODO #178). 34 since 2026-12-10: `drift`'s table and tally (D-0041). 35
    # since 2026-12-15: `diff-equiv`'s per-check verdicts (TODO #211). 36 since
    # 2026-12-15: `lint`'s per-rule counts against the budget.
    assert len(collected) == 36
    for name, art in collected:
        assert art["by"] in STAGES, name
        assert art["collect"] in ("keep", "stamp"), name


def test_a_when_splits_one_stage_over_two_paths_and_never_strands_a_design():
    """`when:` says which KIND of design writes an artifact, and the two values
    have to partition: a design matching neither would have `synth` collect
    nothing and draw no box, which is the defect the key was added to fix."""
    tagged = {n: a for n, a in ARTIFACTS.items() if a.get("when")}
    assert tagged, "the key is documented in harness.yaml; something uses it"
    for name, art in tagged.items():
        assert art["when"] in ("pycircuit", "vendored"), name
        # The stages that run over two paths. `synth` maps `<top>.v` with its own
        # yosys or hands the SystemVerilog to ORFS; `conform-synth` points either
        # an acceptance suite or the design's own firmware at whichever netlist
        # that left. `conform-rtl` joined them when `fwsim` was folded into it
        # (2026-10-19): the golden suite's log on the pyCircuit path, the
        # programs' own logs on the vendored one. `conform-pnr` joined on
        # 2026-10-23 for `conform-synth`'s reason, one netlist later (TODO #122).
        # A further stage needing the key is a real change, and should have to
        # come through this assertion.
        assert art["by"] in ("synth", "conform-synth", "conform-rtl", "conform-pnr"), name
    # Per STAGE, not just overall. A stage tagged on one path and not the other
    # has a leg writing nothing anyone declared, which is how a green stage comes
    # to collect no artifacts and draw no box — the defect this key was added for.
    for stage in sorted({a["by"] for a in tagged.values()}):
        for path in ("pycircuit", "vendored"):
            got = {n for n, a in tagged.items()
                   if a["when"] == path and a["by"] == stage}
            assert got, f"{stage} writes nothing on the {path} path"
            assert any(ARTIFACTS[n].get("kind") for n in got), \
                f"{stage} has no DRAWN artifact on the {path} path — its box would vanish"


def test_a_tally_belongs_to_a_stage_with_an_independent_oracle():
    """`records: stimulus` is what the summary totals, and a stage that drove
    nothing cannot record what it drove. `perf` and `drift` hold an estimate to a
    measurement with a stated limit, and their tallies say so (`oracle banded` and
    `oracle limits`, D-0041), so the report subtotals them apart."""
    tallies = {a["by"] for a in ARTIFACTS.values()
               if a.get("records") == "stimulus"}
    assert tallies == {"check-pycc", "conform-rtl", "conform-synth", "conform-pnr", "perf",
                       "drift"}


# ---------------------------------------------------------------- the figure

def test_the_figure_is_the_manifest():
    """Every drawn box is an artifact with a `kind`, and every arrow an input."""
    drawn = {n for n, a in ARTIFACTS.items() if a.get("kind")}
    assert set(FR.GRAPH_NODES) == drawn
    for src, dst, stage in FR.GRAPH_EDGES:
        assert src in drawn and dst in drawn
        assert ARTIFACTS[dst]["by"] == stage
        assert src in HM.listed(ARTIFACTS[dst], "from")


def test_layout_is_derived_when_the_manifest_states_none():
    """The column is depth in the `from` graph, the row the order within it.

    Over a fixture, because every artifact in the real manifest carries an
    `at:` — they are the coordinates the figure was hand-tuned to, kept so it
    did not move. A design that adds a stage adds no coordinate, and this is
    what happens then.
    """
    fixture = {"artifacts": {
        "spec":  {"kind": "file", "path": "a", "title": "a"},
        "one":   {"kind": "file", "path": "b", "title": "b", "from": "spec", "by": "x"},
        "two":   {"kind": "file", "path": "c", "title": "c", "from": "spec", "by": "x"},
        "three": {"kind": "file", "path": "d", "title": "d",
                  "from": ["one", "two"], "by": "y"},
    }}
    place, edges = HM.graph(fixture)
    assert place["spec"] == (0, 0)
    assert place["one"] == (1, 0)
    assert place["two"] == (1, 1)          # same column, next row
    assert place["three"] == (2, 0)        # longest path from the root
    assert len(edges) == 4
    # Deterministic: the same manifest lays out the same way every time.
    assert HM.graph(fixture)[0] == place


def test_no_two_drawn_artifacts_share_a_coordinate():
    """One box per slot, over the REAL manifest. The derivation places a row by
    a per-column high-water mark and `at:` states a slot outright, so the two
    can meet — and when they do, the figure draws one box on top of another and
    says nothing. Which is what `impl-gate`'s `gates.tsv` did to `<top>.v`."""
    place, _ = HM.graph(HM.load())
    seen: dict[tuple[int, int], str] = {}
    for name, pos in place.items():
        assert pos not in seen, (pos, seen[pos], name)
        seen[pos] = name


def test_an_at_override_wins_over_the_derivation():
    fixture = {"artifacts": {
        "spec": {"kind": "file", "path": "a", "title": "a"},
        "one":  {"kind": "file", "path": "b", "title": "b", "from": "spec",
                 "by": "x", "at": "4 2"},
    }}
    place, _ = HM.graph(fixture)
    assert place["one"] == (4, 2)


def test_a_designs_figure_draws_only_the_stages_of_its_own_run():
    """The point of deriving the figure at all.

    A run's `n/a` and unselected stages are dropped, and — the part that used to
    be wrong — a box whose WRITER was dropped goes with it. `gds` and `finalv`
    are `pnr`'s, and for a design whose `pnr` is `n/a` they used to survive as
    the tail of `signoff`'s two arrows: two dashed boxes with no stage named
    above them, claiming the repository owed a layout to a design that does not
    want one.
    """
    meta = {"design_build": "designs/x/build", "design_top": "t",
            "design_ndf": "designs/x/ndf", "design_rtl": "designs/x/rtl"}
    every = {s: "ok" for s in STAGES}
    nodes, edges = FR.graph_for(meta, every)
    assert "gds" in nodes and "signoff" in nodes

    physical = dict(every, pnr="n/a", synth="n/a", lec="n/a",
                    signoff="n/a", **{"conform-synth": "n/a", "conform-pnr": "n/a"})
    nodes, edges = FR.graph_for(meta, physical)
    assert not {"gds", "finalv", "mapped", "lecrep", "signoff",
                "confsyn", "confpnr"} & set(nodes)
    assert {"ndf", "src", "ir", "verilog", "confrtl"} <= set(nodes)
    assert all(stage not in ("pnr", "synth", "lec", "signoff")
               for _, _, stage in edges)


def test_a_spire_run_draws_its_source_as_spire_and_skips_the_ir():
    """`--hdl spire`: no `<top>.ir` on disk, so no box for it, and the source
    leads straight to `<top>.v` under `rtl`; the source box names the front end."""
    meta = {"design_build": "designs/x/build/spire", "design_top": "t",
            "design_ndf": "designs/x/ndf", "design_rtl": "designs/x/hw-spire"}
    every = {s: "ok" for s in STAGES}
    nodes, edges = FR.graph_for(dict(meta, design_hdl="spire"), every)
    assert "ir" not in nodes and "verilog" in nodes
    assert ("src", "verilog", "rtl") in edges
    assert not [e for e in edges if "ir" in (e[0], e[1])]
    assert "Spire" in nodes["src"][5] and "pyCircuit" not in nodes["src"][5]

    for old in ({}, {"design_hdl": "pycircuit"}):   # a record from before the row, and a pyCircuit run
        nodes, edges = FR.graph_for(dict(meta, **old), every)
        assert "ir" in nodes and ("src", "verilog", "rtl") not in edges
        assert nodes["src"][5] == "the pyCircuit DSL"


def test_a_note_too_wide_for_its_box_is_wrapped_into_it():
    """An SVG `<text>` does not wrap.

    So a note wider than its box is not clipped and not shrunk — it is drawn
    straight out through the side of the box and on across whatever the figure
    has there. `signoff`'s verdict did it on every run that was not a signoff,
    because that box has three legs to report and 170 px to report them in.
    """
    note = "NOT SIGNED OFF — 51 DRC, no LVS (accepted)"
    assert FR._tw(note, FR.DETAIL_SIZE) > FR.DETAIL_W, "the case this test is about"
    lines = FR._wrap(note, FR.DETAIL_W, FR.DETAIL_SIZE, FR.DETAIL_MAX)
    assert len(lines) > 1
    assert all(FR._tw(line, FR.DETAIL_SIZE) <= FR.DETAIL_W for line in lines)
    # Wrapped, not truncated: the words that went in are the words that come out.
    assert " ".join(lines) == note


def test_a_grouped_number_is_never_broken_across_two_lines():
    """`thin()` groups digits with U+2009, which `str.split()` treats as a space.

    Broken there, `19 497 077` comes out as `19 497` on one line and `077` on the
    next — a different number, drawn as two.
    """
    n = FR.thin(19497077)
    lines = FR._wrap(f"{n} compared, 100.000 % matched",
                     FR.DETAIL_W, FR.DETAIL_SIZE, FR.DETAIL_MAX)
    assert any(n in line for line in lines), lines


def test_a_token_with_nowhere_to_break_is_broken_anyway():
    """A path or a module name has no space in it, and a box it does not fit in
    is still a box it has to stay inside."""
    lines = FR._wrap("designs/x/build/pnr/results/asap7/a_very_long_top/base/6_final.gds",
                     FR.DETAIL_W, FR.DETAIL_SIZE, FR.DETAIL_MAX)
    assert all(FR._tw(line, FR.DETAIL_SIZE) <= FR.DETAIL_W for line in lines)


def test_no_note_in_a_rendered_figure_is_written_outside_its_box():
    """The whole figure, with every box given a note too long for it.

    Measured off the SVG rather than off `_wrap`, because the box also has to
    have grown the height to hold what the wrap produced: a second line drawn
    below the bottom edge is the same bug pointed downward.
    """
    meta = {"design_build": "designs/x/build", "design_top": "t",
            "design_ndf": "designs/x/ndf", "design_rtl": "designs/x/rtl"}
    long = "NOT SIGNED OFF — 51 DRC violations, no LVS deck (accepted)"
    svg = FR.artifact_graph({s: "ok" for s in STAGES}, REPO_ROOT, meta,
                            notes={k: long for k in FR.GRAPH_NODES})
    assert svg
    boxes = [tuple(float(g) for g in m.groups()) for m in re.finditer(
        r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', svg)]
    seen = 0
    for m in re.finditer(
            rf'<text x="([\d.]+)" y="([\d.]+)" font-size="{FR.DETAIL_SIZE}" '
            r'font-family="sans-serif" [^>]*>([^<]*)</text>', svg):
        x, y, text = float(m.group(1)), float(m.group(2)), m.group(3)
        owner = [b for b in boxes if b[0] <= x <= b[0] + b[2] and b[1] <= y <= b[1] + b[3]]
        assert owner, f"{text!r} is drawn inside no box at all"
        bx, by, bw, bh = owner[0]
        assert x + FR._tw(text, FR.DETAIL_SIZE) <= bx + bw, f"{text!r} runs out of its box"
        seen += 1
    assert seen > len(boxes), "every box should have taken more than one note line"


# ------------------------------------------------- every design answers for it

def test_every_design_answers_for_every_stage():
    """The property the `flow:` table exists for.

    A design used to say only which stages it does NOT run, so a stage added to
    the flow was run by every design until each one said why not — and a stage
    left out of the list by accident ran and reported MISSING, which is at least
    loud. Inverting it to the stages a design DOES run would have made silence
    mean "skip", so the table answers for all 28 and `design.py check` refuses a
    manifest with a row missing (TODO #91).
    """
    for name in DM.known_designs():
        design = DM.load(name)
        assert set(design.flow) == set(STAGES), (
            name, set(design.flow) ^ set(STAGES))
        assert list(design.flow) == list(STAGES), f"{name}: rows out of flow order"
        assert not design.legacy, (name, design.legacy)


def test_every_skip_is_a_claim_with_grounds():
    """`n/a` and `unserved` are different claims and neither is worth anything
    without its reason — the flow prints it, and a role that inherits the `n/a`
    prints it too, in the words of whoever decided it."""
    for name in DM.known_designs():
        design = DM.load(name)
        for stage, verdict in design.flow.items():
            assert verdict in DM.VERDICTS, (name, stage, verdict)
            if verdict != DM.RUN:
                assert design.stage_verdict(stage)[1].strip(), (name, stage)


def test_the_two_derived_rows_agree_with_the_field_that_decides_them():
    """`params` needs a surface map and `unit` a test root, and both facts are
    already in the manifest. The row is checked against the field rather than
    trusted, because stating one fact twice is how the copies come to differ."""
    for name in DM.known_designs():
        design = DM.load(name)
        assert bool(design.surface) == (design.stage_verdict("params")[0] == DM.RUN), name
        assert bool(design.tests) == (design.stage_verdict("unit")[0] == DM.RUN), name


def test_a_manifest_that_answers_for_nothing_fails_its_own_check():
    """The gate, not just the convention: with no class there are no defaults
    to answer for the stages it does not list (TODO #197)."""
    bare = DM.read_manifest("design: x\nndf: designs/fir/ndf\nbuild: designs/x/build\n", "x")
    assert any("no class:" in one for one in DM.problems(bare))


def test_a_stage_added_to_harness_yaml_alone_is_answered_for_every_design(tmp_path):
    """The point of class defaults: a new stage edits `harness.yaml` and nothing
    else, and every design in the tree answers for it, marked inherited."""
    h = DM.M.read((REPO_ROOT / "harness.yaml").read_text())
    h["stages"]["probe"] = {"title": "a stage added in a scratch copy", "map": "nothing",
                            "missing": "not implemented",
                            "default": {"dataflow": {"verdict": "n/a", "why": "no need"},
                                        "compute": {"verdict": "unserved", "why": "owed"}}}
    assert DM.M.default_problems(h) == []
    for name in DM.known_designs():
        design = DM.load(name)
        table = DM.M.read(design.path.read_text()).get("flow") or {}
        rows, declared, problems = DM.M.resolve_flow(h, design.harness_class, table)
        assert problems == [], (name, problems)
        assert rows["probe"].inherited and "probe" not in declared, name
        assert rows["probe"].verdict == ("n/a" if design.harness_class == "dataflow"
                                         else "unserved"), name


# ---------------------------------------------------------------- the driver

def test_stage_env_is_evaluable_and_covers_every_stage():
    """What `flow.sh` evals. A stage with neither a command, a shell body nor a
    missing body would reach the driver as a name and nothing else."""
    got = subprocess.run([sys.executable, str(REPO_ROOT / "scripts" / "harness.py"),
                          "stage-env", "fir"],
                         capture_output=True, text=True, cwd=REPO_ROOT)
    assert got.returncode == 0, got.stderr
    env = got.stdout
    assert f"FLOW_STAGES='{' '.join(STAGES)}'" in env
    for name, stage in STAGES.items():
        var = name.replace("-", "_")
        has = (f"FLOW_CMD_{var}=" in env or f"FLOW_MISSING_{var}=" in env
               or stage.get("body") == "shell")
        assert has, name
    # bash can read it, and reading it twice is the same thing twice.
    quoted = subprocess.run(
        ["bash", "-c", f"set -u\n{env}\nprintf '%s' \"${{FLOW_STAGES}}\"\n"],
        capture_output=True, text=True)
    assert quoted.returncode == 0, quoted.stderr
    assert quoted.stdout.split() == list(STAGES)


def test_the_stage_table_has_a_row_for_every_stage(capsys):
    assert HM.cmd_stages(_args()) == 0
    out = capsys.readouterr().out
    for name, stage in STAGES.items():
        assert name in out
        assert stage.get("map", "") in out
    # The (gate) row is a sub-step of `rtl`, run inside it, and is not a stage.
    assert "(gate)" in out
    assert "(gate)" not in STAGES


class _args:                                   # argparse.Namespace, without the import
    def __init__(self, **kw):
        self.__dict__.update(kw)


# --- exit 42 is MISSING only where the stage's command speaks that protocol ---
#
# Every stage's exit 42 used to land as MISSING, so a tool that happened to exit
# 42 under a `set -e` script turned a failure into a gap. `on-exit-42: missing`
# now names the stages whose command uses 42 for MISSING; `run_stage` (lifted
# verbatim) turns any other 42 into a failure.

def _run_stage(stage: str, missing_42: str) -> int:
    src = FLOW.read_text()
    i = src.index("run_stage() {")
    j = src.index("\n}\n", i)
    var = stage.replace("-", "_")
    script = "\n".join([
        f". '{REPO_ROOT / 'hdl' / 'scripts' / 'verdict.sh'}'",
        "run() { \"$@\"; }",
        "die() { exit 99; }",
        "FLOW_BODY_SHELL=''",
        f"FLOW_MISSING_42='{missing_42}'",
        f"FLOW_CMD_{var}='\"bash\" \"-c\" \"exit 42\"'",
        src[i:j + 3],
        f"run_stage {stage}",
    ])
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True).returncode


def test_a_stray_exit_42_is_a_failure_not_missing():
    assert _run_stage("synth", "conform-rtl power") == 1


def test_a_declared_exit_42_stays_missing():
    assert _run_stage("power", "conform-rtl power") == 42


def test_the_stages_that_speak_the_missing_protocol():
    declared = {n for n, s in STAGES.items() if s.get("on-exit-42") == "missing"}
    # Their commands exit 42 for MISSING (conform.sh, rtlsim.sh, power.sh,
    # port_coverage.py, perf_compare.py) or are a design's own script, whose
    # protocol is the design's to keep.
    assert {"conform-rtl", "conform-synth", "conform-pnr", "rtlsim", "power",
            "coverage", "perf"} <= declared
    assert not declared & {"spec", "unit", "synth", "lec", "pnr", "signoff"}
