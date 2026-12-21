"""Freshness: whether what a stage last wrote is still worth the disk it is on.

`harness.yaml`'s `artifacts:` block already names the file every stage WRITES
and the files it was MADE FROM. Walked with the clock instead of a pen, that
same graph answers a second question — a stage all of whose outputs are present
and none of them older than any input has nothing left to compute — and
`scripts/flow.sh --reuse` skips exactly those (TODO #104).

WHAT THIS FILE IS GUARDING IS A FALSEHOOD, NOT A FEATURE. On 2026-09-01 ORFS's
own `make` reported the routed artifacts up to date over a netlist carrying 142
ports against the RTL's 96, and the `pnr.txt` it wrote three minutes before the
RTL changed said so; every number in the report that followed described a design
that had stopped existing, and nothing in it said so. Every assertion below is
one of the four rules that came out of that, in the direction that matters:

* an empty build root has NOTHING current — an absent output is never evidence;
* `stale` propagates, so a netlist newer than the Verilog beside it is still
  stale when the stage above is going to rewrite that Verilog;
* a stage whose inputs the manifest does not name is `unknown` and runs;
* the skip is refused where it cannot be trusted — a `--relax-clock` run
  rewrites the variant the snapshot was taken against, and the `needs-stage`
  gate outranks a snapshot taken before the failure it is reading.

The mtime tie-break is asserted in both directions too, because it is the one
place this check is deliberately WEAKER than mtime alone: a `git checkout` or a
`scripts/slurm/pull.sh` moves mtimes over bytes that did not change, and a stage
that re-runs for that costs three quarters of an hour on a relaxation search.

The shell half is lifted out of `scripts/flow.sh` by pattern rather than
retyped, the rule `test_needs_stage.py` set: a copy of a mechanism is not a test
of one, and an edit that renames or deletes the real thing must fail the lift
instead of quietly passing against a stale transcription.
"""
from __future__ import annotations

import argparse
import copy
import dataclasses
import importlib.util
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
FLOW_SH = REPO_ROOT / "scripts" / "flow.sh"
HARNESS_PY = REPO_ROOT / "scripts" / "harness.py"

SPEC = importlib.util.spec_from_file_location("harness_freshness", HARNESS_PY)
assert SPEC is not None and SPEC.loader is not None
HM = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = HM               # dataclasses resolve through sys.modules
SPEC.loader.exec_module(HM)

MANIFEST = HM.load()
FIR = HM.DM.load("fir")                   # the pyCircuit path: this repo emits its RTL
VENDORED = HM.DM.load("cva6-ara")         # the other path: the RTL is vendored

OLD = time.time() - 30 * 24 * 3600
NEW = time.time()

# One worker for the whole module. A test below moves the real `fir` tree's
# newest NDF file a minute into the future and back; under `-n auto` a test on
# another worker that reads `fir`'s inputs in that window sees a changed input
# and fails (`has no stamp` became `... changed since ...`). ~7 s serially.
pytestmark = pytest.mark.xdist_group("fir-tree-mtimes")


def _touch(path: Path, mtime: float, body: bytes = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    os.utime(path, (mtime, mtime))
    return path


def _at(where: str) -> Path:
    """An artifact path as `freshness` resolves it — absolute roots win, which
    is what lets a test measure a build root outside the repository."""
    return REPO_ROOT / where


def _stamp_every_stage(manifest: dict, design, build: str) -> None:
    """What a run whose every stage returned `ok` leaves: a stamp per stage.
    Without it no stage is `current` (Q-005, D-0021), so a test that means to
    reach the mtime rules has to say that the last run was ok."""
    for name in HM.stages(manifest):
        io = HM.stage_io(manifest, design, name, build=build)
        if io["out"]:
            HM.write_stamp(design, name, io, {"run": "t"}, build=build)


# ---------------------------------------------------------------- primitives

def test_an_absent_path_has_no_age_and_an_empty_directory_is_absent(tmp_path: Path) -> None:
    """A directory is its newest file, so a directory with no files is not an
    artifact. A half-cleaned build root must report `absent` and not a date."""
    assert HM.age(tmp_path / "nothing-here") is None
    (tmp_path / "empty").mkdir()
    assert HM.age(tmp_path / "empty") is None
    _touch(tmp_path / "d" / "a", OLD)
    newest = _touch(tmp_path / "d" / "b", NEW)
    got = HM.age(tmp_path / "d")
    assert got is not None
    assert got["witness"] == newest, "a directory's age is its NEWEST file"
    assert got["files"] == 2


def test_a_touch_does_not_move_a_digest_and_an_edit_does(tmp_path: Path) -> None:
    """The whole reason the check is not mtime alone. `git checkout`, `git
    stash` and `scripts/slurm/pull.sh` all move mtimes over unchanged bytes."""
    one = _touch(tmp_path / "f.v", OLD, b"module top; endmodule\n")
    before = HM.digest(one)
    os.utime(one, (NEW, NEW))
    assert HM.digest(one) == before, "a touch changed the fingerprint"
    one.write_bytes(b"module top; wire w; endmodule\n")
    assert HM.digest(one) != before, "an edit did not change the fingerprint"


def test_a_directory_digest_sees_a_file_added_removed_or_renamed(tmp_path: Path) -> None:
    """`<ndf>` and `<src>` are directories, and they are exactly the trees a
    checkout moves. A digest that only hashed contents would miss a deletion."""
    root = tmp_path / "ndf"
    _touch(root / "a.md", OLD, b"clause A\n")
    _touch(root / "b.md", OLD, b"clause B\n")
    base = HM.digest(root)
    assert base
    _touch(root / "c.md", OLD, b"clause C\n")
    added = HM.digest(root)
    assert added != base
    (root / "c.md").rename(root / "d.md")
    assert HM.digest(root) != added, "a rename left the digest unchanged"
    (root / "d.md").unlink()
    assert HM.digest(root) == base


def test_pythons_byte_code_cache_is_neither_age_nor_digest(tmp_path: Path) -> None:
    """P-0012 (#162): a stage that imports a design's `hw/*.py` inside a run's
    frozen copy writes a fresh `__pycache__/*.pyc` there. Counted, it became the
    newest input on the next run in that copy and staled every pyCircuit stage."""
    hw = tmp_path / "hw"
    src = _touch(hw / "fir_params.py", OLD, b"TAPS = 8\n")
    base = HM.digest(hw)
    _touch(hw / "__pycache__" / "fir_params.cpython-313.pyc", NEW, b"\x00bytecode")
    _touch(hw / "stray.pyc", NEW, b"\x00bytecode")
    got = HM.age(hw)
    assert got is not None
    assert got["witness"] == src, "the byte-code cache was taken as the newest input"
    assert got["files"] == 1
    assert HM.digest(hw) == base, "the byte-code cache moved the digest"
    only_cache = tmp_path / "only-cache"
    _touch(only_cache / "__pycache__" / "x.cpython-313.pyc", NEW)
    assert HM.age(only_cache) is None, "a directory of byte-code alone is absent"


def test_a_path_over_the_cap_is_not_digested_at_all(tmp_path: Path) -> None:
    """`<build>/sim` is 974 MB and `<build>/pnr` is 22 GB. "" is the honest
    answer that mtime is all this check can afford there, and the row says so
    rather than the check quietly costing more than the stage it saves."""
    big = _touch(tmp_path / "big.gds", NEW, b"0" * 4096)
    assert HM.digest(big, cap=1024) == ""
    assert HM.digest(big, cap=1 << 20)


def test_a_stamp_round_trips_and_a_corrupt_one_reads_as_absent(tmp_path: Path) -> None:
    """A half-written stamp must not be able to make a stale stage look current,
    so anything unparseable is treated the way a missing one is: fall back to
    the mtime, which is what `fw.sh --check` has always done."""
    src = _touch(tmp_path / "in" / "a.py", OLD, b"x = 1\n")
    out = _touch(tmp_path / "out" / "a.v", NEW)
    where = HM.write_stamp(
        FIR, "unit-test",
        {"in": [str(src)], "out": [str(out)]}, {"run": "r1"}, build=str(tmp_path))
    got = HM.read_stamp(where)
    assert got["meta"]["run"] == "r1"
    assert got["in"][str(src)]["sha256"] == HM.digest(src)
    assert str(out) in got["out"]
    where.write_text("# role\tpath\nnonsense\n", encoding="utf-8")
    assert HM.read_stamp(where) == {}
    assert HM.read_stamp(tmp_path / "never-written.tsv") == {}


# ---------------------------------------------------------------- the graph

def test_a_stage_is_not_its_own_input() -> None:
    """`rtl` writes the MLIR, the Verilog lowered from it and the elaboration
    log read from that: two of its three `from:` arrows start and end inside the
    stage. Counting them made every `rtl` stale against itself."""
    io = HM.stage_io(MANIFEST, FIR, "rtl")
    assert io["out"], "rtl declares no artifacts — the manifest moved"
    assert not (set(io["in"]) & set(io["out"])), io


def test_the_two_synth_paths_do_not_borrow_each_others_files() -> None:
    """`when:` splits `synth` between its own yosys and ORFS's front-end. A
    design must never be held against the other path's netlist."""
    mine = HM.stage_io(MANIFEST, FIR, "synth")["out"]
    theirs = HM.stage_io(MANIFEST, VENDORED, "synth")["out"]
    assert any("mapped" in p for p in mine), mine
    assert not any("mapped" in p for p in theirs), theirs
    assert any("1_2_yosys" in p for p in theirs), theirs


def test_the_firmware_leg_is_held_against_the_programs_it_runs() -> None:
    """The check found this one. `conform-synth`'s log is what happened when
    THESE programs ran on THAT netlist, and the graph named only the netlist —
    so `--reuse` reported the stage current over firmware a stale `fw` was
    about to rebuild. The artifact's own `why:` had claimed the pair all along;
    the arrow was simply not drawn."""
    ins = HM.stage_io(MANIFEST, VENDORED, "conform-synth")["in"]
    fw = HM.stage_io(MANIFEST, VENDORED, "fw")["out"]
    assert fw and set(fw) <= set(ins), (ins, fw)


def test_an_input_from_a_stage_this_design_does_not_run_is_dropped() -> None:
    """The GDS is made from `verilog` OR `synthv` — alternatives, not a pair.
    Holding a vendored design's layout against a `<top>.v` no stage of it emits
    would report every routed design stale forever."""
    assert VENDORED.stage_verdict("rtl")[0] != HM.DM.RUN, "cva6-ara now emits RTL"
    ins = HM.stage_io(MANIFEST, VENDORED, "pnr")["in"]
    assert not any(p.endswith(".v") and "1_2_yosys" not in p for p in ins), ins


# ---------------------------------------------------------------- the verdicts

def test_an_empty_build_root_has_nothing_current(tmp_path: Path) -> None:
    """The first rule, and the one the 2026-09-01 defect broke: an output that is
    not there is never evidence of anything."""
    rows = HM.freshness(MANIFEST, FIR, build=str(tmp_path))
    current = [n for n, r in rows.items() if r["verdict"] == HM.CURRENT]
    assert current == [], current
    assert any(r["verdict"] == HM.ABSENT for r in rows.values())


def test_stale_propagates_to_a_stage_whose_own_files_look_newer(tmp_path: Path) -> None:
    """The second rule. `synth`'s netlist can be newer than the `<top>.v` beside
    it and still be stale, because `rtl` is going to rewrite that file before
    `synth` would ever read it. A table that read each stage in isolation would
    say exactly the wrong thing about the second one — which is the shape of the
    defect this whole model exists to refuse."""
    rtl = HM.stage_io(MANIFEST, FIR, "rtl", build=str(tmp_path))
    synth = HM.stage_io(MANIFEST, FIR, "synth", build=str(tmp_path))
    for where in rtl["out"]:
        _touch(_at(where), OLD)           # older than designs/fir/hw, so rtl is stale
    for where in synth["out"]:
        _touch(_at(where), NEW)           # newer than everything rtl wrote

    rows = HM.freshness(MANIFEST, FIR, build=str(tmp_path))
    assert rows["rtl"]["verdict"] == HM.STALE, rows["rtl"]
    assert rows["synth"]["verdict"] == HM.STALE, rows["synth"]
    assert "after rtl" in rows["synth"]["why"], rows["synth"]["why"]


def test_a_touched_input_leaves_the_stage_current_and_says_which_test_answered(
        tmp_path: Path) -> None:
    """The tie-break, end to end: the stage's own stamp is what lets a checkout
    that moved an mtime over unchanged bytes stop costing a re-run — and the row
    has to say that is what happened, or `current` is once again a word with
    nothing behind it."""
    io = HM.stage_io(MANIFEST, FIR, "spec", build=str(tmp_path))
    assert io["in"] == [FIR.ndf], io       # the clauses, and nothing else
    for where in io["out"]:
        _touch(_at(where), NEW)
    HM.write_stamp(FIR, "spec", io, {"run": "t"}, build=str(tmp_path))

    rows = HM.freshness(MANIFEST, FIR, build=str(tmp_path))
    assert rows["spec"]["verdict"] == HM.CURRENT, rows["spec"]

    # Now the clauses look newer than the lint report, with the same bytes.
    newest = HM.age(_at(FIR.ndf))["witness"]
    was = newest.stat().st_mtime
    try:
        os.utime(newest, (NEW + 60, NEW + 60))
        row = HM.freshness(MANIFEST, FIR, build=str(tmp_path))["spec"]
        assert row["verdict"] == HM.CURRENT, row
        assert "did not change" in row["why"], row["why"]
    finally:
        os.utime(newest, (was, was))


def test_a_stage_whose_last_run_was_not_ok_is_never_current(tmp_path: Path) -> None:
    """Q-005, D-0021. A stage that FAILed or was PARTIAL can leave its outputs
    on disk, newer than its inputs — `spec` writes `ndf-lint.txt` over a lint
    error. Its stamp is what says the last run was ok, and `flow.sh` removes it
    before the stage runs, so with no stamp the stage is `stale` and the rerun
    dooms what follows; `--reuse` must not call the failure `reused`."""
    io = HM.stage_io(MANIFEST, FIR, "spec", build=str(tmp_path))
    for where in io["out"]:
        _touch(_at(where), NEW)
    rows = HM.freshness(MANIFEST, FIR, build=str(tmp_path))
    assert rows["spec"]["verdict"] == HM.STALE, rows["spec"]
    assert "has no stamp" in rows["spec"]["why"], rows["spec"]["why"]
    assert all(rows[n]["verdict"] != HM.CURRENT for n in rows), rows

    # The same files with the stamp an ok leaves: current. So what the
    # assertion above caught is the stamp, not the setup.
    HM.write_stamp(FIR, "spec", io, {"run": "t"}, build=str(tmp_path))
    assert HM.freshness(MANIFEST, FIR, build=str(tmp_path))["spec"]["verdict"] \
        == HM.CURRENT


def test_flow_removes_a_stages_stamp_before_running_it() -> None:
    """The shell half of D-0021: the stamp is removed before the stage runs,
    after the reuse skip and the needs-stage gate, so only a stage that runs
    loses it, and only an `ok` gives it back."""
    src = FLOW_SH.read_text()
    assert "unstamp_stage() {" in src
    assert '"${root}/.flow-stamps/$1.tsv"' in src
    skip = src.index('if [ "${REUSE}" = 1 ] && [ "$(fresh_of "$s")" = current ]; then')
    unstamp = src.index('unstamp_stage "$s"', skip)
    run = src.index('run_stage "$s"', skip)
    assert skip < unstamp < run
    assert HM.STAMP_DIR == ".flow-stamps"


def test_a_stage_the_manifest_cannot_answer_for_is_unknown_and_never_current(
        tmp_path: Path) -> None:
    """The third rule. `check-pycc` writes a tally with no `from:`, so nothing on
    disk can say whether it still holds — and a verification stage that skips
    reports green over a hole."""
    io = HM.stage_io(MANIFEST, FIR, "check-pycc", build=str(tmp_path))
    assert io["out"] and not io["in"], io
    for where in io["out"]:
        _touch(_at(where), NEW)
    rows = HM.freshness(MANIFEST, FIR, build=str(tmp_path))
    assert rows["check-pycc"]["verdict"] == HM.UNKNOWN, rows["check-pycc"]
    for name in ("deps", "unit"):
        assert rows[name]["verdict"] == HM.UNKNOWN, rows[name]


def test_params_answers_for_itself_since_it_writes_a_file(tmp_path: Path) -> None:
    """`params` was the third stage in the list above until TODO #112 gave it
    `params/surface.tsv`. Now its output against the NDF and the code root it
    compares, like every stage whose rows say where they came from."""
    io = HM.stage_io(MANIFEST, FIR, "params", build=str(tmp_path))
    assert io["out"] and io["in"], io
    rows = HM.freshness(MANIFEST, FIR, build=str(tmp_path))
    assert rows["params"]["verdict"] == HM.ABSENT, rows["params"]


def test_impl_is_never_reusable_and_never_dirties_anything_below_it(
        tmp_path: Path) -> None:
    """`impl` counts hand-written pyCircuit source and runs no tool, so its
    `src` artifact is an INPUT to the flow wearing a `by:`. `current` there
    would be a claim about the author, and `stale` would dirty the whole flow
    over a file the stage is never going to write. Declared, not guessed."""
    assert HM.stages(MANIFEST)["impl"].get("reuse") == "never"
    assert HM.stages(MANIFEST)["impl"].get("reuse-why")
    rows = HM.freshness(MANIFEST, FIR, build=str(tmp_path))
    assert rows["impl"]["verdict"] == HM.ALWAYS, rows["impl"]
    assert "after impl" not in rows["rtl"]["why"], rows["rtl"]["why"]


def test_an_output_with_no_input_on_disk_is_not_current(tmp_path: Path) -> None:
    """`current` means "newer than everything it was made from", and a
    comparison against nothing establishes that vacuously — which is the shape
    of every false "up to date" this model exists to refuse. It happens
    honestly: a design that declares the whole generator path and has written
    no pyCircuit source (rv32i did, until TODO #135) has a `<src>` that is an
    address and not a tree."""
    # A design whose clauses are declared and not written. Built by replacing
    # the one field rather than by inventing a manifest, so what is measured is
    # the real reader over the real `artifacts:` block.
    unwritten = dataclasses.replace(FIR, ndf="designs/fir/ndf-that-is-not-there")
    io = HM.stage_io(MANIFEST, unwritten, "spec", build=str(tmp_path))
    assert io["in"] == [unwritten.ndf] and not _at(unwritten.ndf).exists(), io
    for where in io["out"]:
        _touch(_at(where), NEW)
    row = HM.freshness(MANIFEST, unwritten, build=str(tmp_path))["spec"]
    assert row["verdict"] == HM.UNKNOWN, row
    assert "is on disk" in row["why"], row["why"]

    # And the same stage, with the clauses where they really are, IS current —
    # so what the assertion above caught is the absent input and not the setup.
    _stamp_every_stage(MANIFEST, FIR, str(tmp_path))
    assert HM.freshness(MANIFEST, FIR, build=str(tmp_path))["spec"]["verdict"] \
        == HM.CURRENT


def test_a_stale_input_outside_the_repository_is_still_named(tmp_path: Path) -> None:
    """`--build /tmp/try7` puts a run's artifacts outside the tree. The row has
    to name the file that went stale there, not raise trying to shorten it."""
    rtl = HM.stage_io(MANIFEST, FIR, "rtl", build=str(tmp_path))
    conform = HM.stage_io(MANIFEST, FIR, "conform-rtl", build=str(tmp_path))
    for where in rtl["out"]:
        _touch(_at(where), NEW)           # newer than designs/fir/hw: rtl current
    for where in conform["out"]:
        _touch(_at(where), OLD)           # older than the Verilog it read
    # rtl's stamp only: conform-rtl's would record today's Verilog, and the
    # digest would then call the newer file touched rather than changed.
    HM.write_stamp(FIR, "rtl", rtl, {"run": "t"}, build=str(tmp_path))
    row = HM.freshness(MANIFEST, FIR, build=str(tmp_path))["conform-rtl"]
    assert row["verdict"] == HM.STALE, row
    assert str(tmp_path) in row["witness"], row
    assert "changed since" in row["why"], row["why"]


def test_an_optional_output_absent_is_not_an_absent_stage(tmp_path: Path) -> None:
    """`<top>.split/compile_stats.json` exists only under `gen-rtl.sh --split`,
    which this flow does not pass. Counting its absence reported every `rtl`
    ABSENT forever, over a file no run of this flow has ever written."""
    art = HM.artifacts(MANIFEST)["compile-stats"]
    assert art.get("presence") == "optional" and art.get("why")
    io = HM.stage_io(MANIFEST, FIR, "rtl", build=str(tmp_path))
    optional = io["optional"]
    assert optional and all(o in io["out"] for o in optional)
    for where in io["out"]:
        if where not in optional:
            _touch(_at(where), NEW)
    _stamp_every_stage(MANIFEST, FIR, str(tmp_path))
    assert HM.freshness(MANIFEST, FIR, build=str(tmp_path))["rtl"]["verdict"] \
        == HM.CURRENT


def _with_sdc_at(where: Path, **others: Path) -> dict:
    """The real manifest with only the SDC's address moved, so a test can age
    the constraint file without touching the design's tracked one. `others`
    moves more inputs the same way, by artifact name (`pnrcfg=`, `vt=`)."""
    manifest = copy.deepcopy(MANIFEST)
    manifest["artifacts"]["sdc"]["path"] = str(where)
    for name, path in others.items():
        manifest["artifacts"][name]["path"] = str(path)
    return manifest


def _every_output_at(manifest: dict, design, build: Path, mtime: float) -> None:
    """Every artifact this design writes into `build`, at one time — a build
    root as a whole run leaves it. A `dir` artifact gets one file inside."""
    for art in HM.artifacts(manifest).values():
        where = _at(HM.fill(design, art.get("path", ""), str(build)))
        if art.get("by") and build in where.parents:
            _touch(where / "f" if art.get("kind") == "dir" else where, mtime)


def test_the_sdc_is_an_input_of_synth_and_pnr_on_both_paths() -> None:
    """TODO #144a. Both stages read the clock out of the design's SDC (`synth.sh`
    for abc, ORFS for everything), and a manifest that did not name it left both
    `current` over a changed constraint."""
    for design in (FIR, VENDORED):
        sdc = f"designs/{design.name}/pnr/constraint.sdc"
        for stage in ("synth", "pnr"):
            assert sdc in HM.stage_io(MANIFEST, design, stage)["in"], (design.name, stage)


def test_a_changed_sdc_stales_synth_and_pnr_and_what_follows(tmp_path: Path) -> None:
    """The defect, end to end: everything written after the constraint is
    current; edit the constraint and both stages that read it go stale, and
    `signoff` behind `pnr` with them."""
    sdc = _touch(tmp_path / "constraint.sdc", OLD, b"set clk_period 500\n")
    manifest = _with_sdc_at(sdc)
    build = tmp_path / "build"
    _every_output_at(manifest, FIR, build, NEW)
    _stamp_every_stage(manifest, FIR, str(build))
    rows = HM.freshness(manifest, FIR, build=str(build))
    assert rows["synth"]["verdict"] == HM.CURRENT, rows["synth"]
    assert rows["pnr"]["verdict"] == HM.CURRENT, rows["pnr"]

    _touch(sdc, NEW + 60, b"set clk_period 400\n")
    rows = HM.freshness(manifest, FIR, build=str(build))
    for stage in ("synth", "pnr"):
        assert rows[stage]["verdict"] == HM.STALE, rows[stage]
        assert rows[stage]["witness"] == str(sdc), rows[stage]
    assert rows["signoff"]["verdict"] == HM.STALE, rows["signoff"]
    assert "after pnr" in rows["signoff"]["why"], rows["signoff"]["why"]


def test_an_sdc_alone_never_vouches_for_a_stage(tmp_path: Path) -> None:
    """`vouches: never`. A vendored design whose `soc` does not run has nothing
    but the SDC behind its `synth` — its SystemVerilog has no node — so the SDC
    must be able to stale that stage and must never make it `current`, which is
    what it was (`unknown`, and run) before the SDC was named at all."""
    xs = HM.DM.load("xiangshan")
    sdc = _touch(tmp_path / "constraint.sdc", OLD, b"set clk_period 1000\n")
    cfg = _touch(tmp_path / "config.mk", OLD, b"export CORNER = TC\n")
    manifest = _with_sdc_at(sdc, pnrcfg=cfg)
    build = tmp_path / "build"
    io = HM.stage_io(manifest, xs, "synth", build=str(build))
    # The ORFS config is the other input of this shape (TODO #174): it can
    # stale the stage and never vouch for it, so the verdict below is the same.
    assert io["in"] == [str(sdc), str(cfg)], \
        f"xiangshan's synth names more than the SDC and its config now: {io}"
    _every_output_at(manifest, xs, build, NEW)

    row = HM.freshness(manifest, xs, build=str(build))["synth"]
    assert row["verdict"] == HM.UNKNOWN, row
    assert "constraint" in row["why"], row["why"]

    _touch(sdc, NEW + 60, b"set clk_period 900\n")
    row = HM.freshness(manifest, xs, build=str(build))["synth"]
    assert row["verdict"] == HM.UNKNOWN, row      # no source behind it either way


def test_every_stage_a_design_skips_is_reported_with_the_designs_own_reason() -> None:
    """The table answers for every stage in the flow, the way `design.yaml`'s
    own `flow:` table has to. A stage missing from it is a stage a reader has to
    go and ask about somewhere else."""
    rows = HM.freshness(MANIFEST, FIR)
    assert list(rows) == list(HM.stages(MANIFEST))
    for name, row in rows.items():
        verdict, why = FIR.stage_verdict(name)
        if verdict == HM.DM.NA:
            assert row["verdict"] == HM.NA, (name, row)
            # Folded to one line, because a reason reaches `run.tsv` and a shell
            # block that cannot hold a second one. The words must still be the
            # design's own, not a summary of them.
            assert row["why"] == " ".join(why.split()), name


# ------------------------------------------------- the configuration (TODO #174)

def test_the_orfs_config_and_the_stated_vt_are_inputs_of_the_stages_that_read_them() -> None:
    """TODO #174. `pnr/config.mk` holds the corner set and the Vt ORFS maps,
    places and routes with; `design.yaml`'s `vt:` is the flavour `synth.sh` maps
    the pyCircuit path against. Unnamed, a Vt or corner change left both stages
    `current` and `--reuse` skipped them. Each is an input exactly where a stage
    opens it: the config of `pnr` on both paths and of the vendored `synth`
    (which is `pnr.sh --to synth`), the `vt:` of the pyCircuit `synth`."""
    for design in (FIR, VENDORED):
        cfg = f"designs/{design.name}/pnr/config.mk"
        yml = f"designs/{design.name}/design.yaml"
        io = HM.stage_io(MANIFEST, design, "pnr")
        assert cfg in io["in"], design.name
        assert io["fingerprint"][cfg] == "make", io
        assert yml not in io["in"], design.name
    fir_synth = HM.stage_io(MANIFEST, FIR, "synth")
    assert fir_synth["fingerprint"].get(f"designs/{FIR.name}/design.yaml") == "keys vt"
    assert f"designs/{FIR.name}/pnr/config.mk" not in fir_synth["in"]
    ven_synth = HM.stage_io(MANIFEST, VENDORED, "synth")
    assert f"designs/{VENDORED.name}/pnr/config.mk" in ven_synth["in"]
    assert f"designs/{VENDORED.name}/design.yaml" not in ven_synth["in"]


def test_the_make_fingerprint_reads_assignments_and_not_comments(tmp_path: Path) -> None:
    """What `fingerprint: make` keeps: a comment, a blank line or a re-aligned
    column does not move it, a changed, added or removed value does, and so does
    the text after an escaped `#`, which make keeps."""
    base = ("# why the corner is TC\n"
            "export CORNER        = TC\n"
            "export CORNERS       = tc \\\n    bc\n"
            "export ASAP7_USE_VT  = RVT  # the default, stated\n")
    one = _touch(tmp_path / "a.mk", OLD, base.encode())
    fp = HM.fingerprint(one, "make")
    assert fp and fp != HM.digest(one)
    same = ("export CORNER = TC\n\n# reworded, moved\n"
            "export CORNERS = tc bc\nexport ASAP7_USE_VT = RVT\n")
    assert HM.fingerprint(_touch(tmp_path / "b.mk", OLD, same.encode()), "make") == fp
    for changed in (base.replace("RVT", "LVT"),
                    base + "export PLACE_DENSITY = 0.6\n",
                    base.replace("export CORNER        = TC\n", ""),
                    base.replace("= TC", r"= TC\#x")):
        assert HM.fingerprint(_touch(tmp_path / "c.mk", OLD, changed.encode()),
                              "make") != fp, changed


def test_the_keys_fingerprint_reads_only_the_keys_it_names(tmp_path: Path) -> None:
    yml = _touch(tmp_path / "design.yaml", OLD,
                 b"name: d\nvt: RVT   # stated\nflow:\n  pnr: run\n")
    fp = HM.fingerprint(yml, "keys vt")
    _touch(yml, OLD, b"name: d\n# a note\nvt: RVT\nflow:\n  pnr: n/a  # why\n")
    assert HM.fingerprint(yml, "keys vt") == fp
    _touch(yml, OLD, b"name: d\nvt: SLVT\nflow:\n  pnr: run\n")
    assert HM.fingerprint(yml, "keys vt") != fp
    _touch(yml, OLD, b"name: d\nflow:\n  pnr: run\n")         # no key: empty, not ""
    assert HM.fingerprint(yml, "keys vt") not in (fp, "")


def test_a_config_comment_leaves_pnr_current_and_a_value_stales_it(tmp_path: Path) -> None:
    """The defect, end to end, in both directions. A reworded comment in
    `config.mk` is newer than the layout and changes nothing ORFS reads: `pnr`
    stays current and says why. A changed Vt stales `pnr`, names the file, and
    takes `signoff` with it. `synth` on the pyCircuit path does not read the
    config and stays current throughout."""
    sdc = _touch(tmp_path / "constraint.sdc", OLD, b"set clk_period 500\n")
    cfg = _touch(tmp_path / "config.mk", OLD,
                 b"# corner\nexport CORNER = TC\nexport ASAP7_USE_VT = SLVT\n")
    yml = _touch(tmp_path / "design.yaml", OLD, b"name: fir\nvt: SLVT\n")
    manifest = _with_sdc_at(sdc, pnrcfg=cfg, vt=yml)
    build = tmp_path / "build"
    _every_output_at(manifest, FIR, build, NEW)
    _stamp_every_stage(manifest, FIR, str(build))
    assert HM.freshness(manifest, FIR, build=str(build))["pnr"]["verdict"] == HM.CURRENT

    _touch(cfg, NEW + 60, b"# the corner, reworded\nexport CORNER = TC\n"
                          b"export ASAP7_USE_VT   = SLVT\n")
    row = HM.freshness(manifest, FIR, build=str(build))["pnr"]
    assert row["verdict"] == HM.CURRENT, row
    assert "edited only where no stage reads it" in row["why"], row["why"]

    _touch(cfg, NEW + 120, b"export CORNER = TC\nexport ASAP7_USE_VT = LVT\n")
    rows = HM.freshness(manifest, FIR, build=str(build))
    assert rows["pnr"]["verdict"] == HM.STALE, rows["pnr"]
    assert rows["pnr"]["witness"] == str(cfg), rows["pnr"]
    assert "after pnr" in rows["signoff"]["why"], rows["signoff"]
    assert rows["synth"]["verdict"] == HM.CURRENT, rows["synth"]


def test_a_changed_vt_stales_synth_and_the_rest_of_design_yaml_does_not(
        tmp_path: Path) -> None:
    sdc = _touch(tmp_path / "constraint.sdc", OLD, b"set clk_period 500\n")
    cfg = _touch(tmp_path / "config.mk", OLD, b"export ASAP7_USE_VT = SLVT\n")
    yml = _touch(tmp_path / "design.yaml", OLD, b"name: fir\nvt: SLVT\nflow:\n")
    manifest = _with_sdc_at(sdc, pnrcfg=cfg, vt=yml)
    build = tmp_path / "build"
    _every_output_at(manifest, FIR, build, NEW)
    _stamp_every_stage(manifest, FIR, str(build))

    _touch(yml, NEW + 60, b"name: fir\ntitle: a new title\nvt: SLVT\nflow:\n")
    assert HM.freshness(manifest, FIR, build=str(build))["synth"]["verdict"] == HM.CURRENT

    _touch(yml, NEW + 120, b"name: fir\nvt: RVT\nflow:\n")
    row = HM.freshness(manifest, FIR, build=str(build))["synth"]
    assert row["verdict"] == HM.STALE, row
    assert row["witness"] == str(yml), row


def test_a_stamp_from_before_the_config_was_an_input_does_not_vouch_for_it(
        tmp_path: Path) -> None:
    """The roll-out, stated: a stage stamped before its config was named has
    no digest of it, so a config newer than the outputs stales the stage once.
    Nothing on disk says which values the last run used, and a missing record
    is not a match."""
    sdc = _touch(tmp_path / "constraint.sdc", OLD, b"set clk_period 500\n")
    cfg = _touch(tmp_path / "config.mk", OLD, b"export ASAP7_USE_VT = SLVT\n")
    manifest = _with_sdc_at(sdc, pnrcfg=cfg)
    build = tmp_path / "build"
    _every_output_at(manifest, FIR, build, NEW)
    _stamp_every_stage(MANIFEST, FIR, str(build))       # stamps that name no config
    stamp = HM.stamp_path(FIR, "pnr", str(build))
    stamp.write_text("".join(line for line in stamp.read_text().splitlines(True)
                             if "config.mk" not in line))
    assert HM.freshness(manifest, FIR, build=str(build))["pnr"]["verdict"] == HM.CURRENT
    os.utime(cfg, (NEW + 60, NEW + 60))
    assert HM.freshness(manifest, FIR, build=str(build))["pnr"]["verdict"] == HM.STALE


def test_check_refuses_a_fingerprint_it_cannot_take(monkeypatch, capsys) -> None:
    """`harness.py check` holds the field to its three forms, and `make` and
    `keys` to hand-written inputs: reading part of a generated file as if it were
    a configuration's text would let a regenerated one look unchanged. `except`
    names the files of a generated directory no reader opens, so it may sit on
    one -- `socpkg` carries it -- but it must name them."""
    manifest = copy.deepcopy(MANIFEST)
    for art, how in (("pnrcfg", "sha1"), ("vt", "keys"), ("sdc", "make vt"),
                     ("gds", "make"), ("socpkg", "except")):
        manifest["artifacts"][art]["fingerprint"] = how
    monkeypatch.setattr(HM, "load", lambda: manifest)
    assert HM.cmd_check(argparse.Namespace(design=None)) != 0
    text = capsys.readouterr().out
    for art in ("pnrcfg", "vt", "sdc", "gds", "socpkg"):
        assert f"artifact {art}: fingerprint" in text, text
    assert MANIFEST["artifacts"]["socpkg"]["fingerprint"] == "except doc/*"


def test_the_except_fingerprint_leaves_out_the_files_it_names(tmp_path: Path) -> None:
    """The SoC generator writes `doc/*.md` beside the package `synth` compiles:
    a reworded register description must not stale a synthesis, and an edited
    package must."""
    soc = tmp_path / "soc"
    _touch(soc / "blocks" / "uart_reg_pkg.sv", OLD, b"package uart; endpackage\n")
    _touch(soc / "doc" / "uart.md", OLD, b"# UART\n")
    before = HM.fingerprint(soc, "except doc/*")
    assert before and before != HM.digest(soc)
    _touch(soc / "doc" / "uart.md", NEW, b"# UART, reworded\n")
    _touch(soc / "doc" / "variants" / "v" / "memory-map.md", NEW, b"# map\n")
    assert HM.fingerprint(soc, "except doc/*") == before
    _touch(soc / "blocks" / "uart_reg_pkg.sv", NEW, b"package uart2; endpackage\n")
    assert HM.fingerprint(soc, "except doc/*") != before


def test_the_soc_documentation_is_not_an_input_synth_answers_for() -> None:
    io = HM.stage_io(MANIFEST, VENDORED, "synth", build=VENDORED.build)
    soc = [w for w in io["in"] if w.endswith("/soc")]
    assert soc and io["fingerprint"][soc[0]] == "except doc/*", io


def test_a_stamp_answers_for_an_input_however_its_path_is_spelt(tmp_path: Path) -> None:
    """`flow.sh` stamps with a repository-relative build root and the board asks
    with an absolute one; and a frozen copy's build root is a link to the
    checkout's. The same file is found under every spelling -- before, the board
    found no row, never compared the digest, and called a stage whose netlist
    had only been touched "out of sync" (`rv32i`'s `pnr`)."""
    rel = "designs/fir/design.yaml"
    stamp = {"in": {rel: {"sha256": "abc"}}}
    assert HM.stamp_input(stamp, rel)["sha256"] == "abc"
    assert HM.stamp_input(stamp, str(REPO_ROOT / rel))["sha256"] == "abc"
    real = _touch(tmp_path / "real" / "top.v", OLD)
    (tmp_path / "link").symlink_to(tmp_path / "real")
    linked = {"in": {str(tmp_path / "link" / "top.v"): {"sha256": "def"}}}
    assert HM.stamp_input(linked, str(real))["sha256"] == "def"
    assert HM.stamp_input(linked, str(tmp_path / "other.v")) == {}
    assert HM.stamp_input({}, rel) == {}


# ---------------------------------------------------------------- the driver

def _flow_source() -> str:
    return FLOW_SH.read_text(encoding="utf-8")


def test_the_reuse_skip_sits_after_the_needs_stage_gate() -> None:
    """Order, and it is the correctness point rather than a tidiness one. The
    snapshot was taken before the run; the gate reads THIS run's verdicts. A
    `signoff` whose `pnr` FAILED must not be reused on the strength of a
    snapshot that predates the failure, so the gate has to get there first."""
    src = _flow_source()
    gate = src.index('need_var="FLOW_AFTER_${s//-/_}"')
    skip = src.index('if [ "${REUSE}" = 1 ] && [ "$(fresh_of "$s")" = current ]; then')
    stage = src.index('{ ( set -e; run_stage "$s" ); ')
    assert gate < skip < stage, "the reuse skip moved out from between the two"
    assert '[ "${STATUS[$need_stage]}" != reused ]' in src, (
        "the needs-stage gate no longer lets a REUSED predecessor through, so "
        "`signoff` after a reused `pnr` would be recorded not-run")


def test_reuse_and_relax_clock_are_refused_together() -> None:
    """`--relax-clock` rewrites ${PNR_VARIANT} while the run is going, and every
    verdict in the snapshot was measured against the variant that was true
    before it started. Reusing a physical stage under it would sign off
    whichever directory happened to be current when the run began."""
    out = subprocess.run(
        ["bash", str(FLOW_SH), "--design", "fir", "--reuse", "--relax-clock",
         "--dry-run", "--no-report"],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=120)
    assert out.returncode != 0, out.stdout
    assert "--reuse and --relax-clock" in out.stderr, out.stderr


def test_a_run_that_skips_a_stale_stage_says_so_without_refusing_it(
        tmp_path: Path) -> None:
    """`--from` and `--exclude` are the invocation's own claim and this file has
    never disputed either. What it can do is say when the claim is false — which
    is the whole of what nobody could do on 2026-09-01 — and then run anyway."""
    out = subprocess.run(
        ["bash", str(FLOW_SH), "--design", "fir", "--from", "signoff",
         "--build", str(tmp_path), "--dry-run", "--no-report"],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=300)
    assert "whose artifacts are NOT current" in out.stderr, out.stderr
    assert "--freshness is the whole picture" in out.stderr
    # WARNED, and then run: the banner and the stage list are printed after the
    # warning, so their presence is the whole assertion. The exit code is not —
    # an empty build root has no GDS for `signoff` to sign, and MISSING is that
    # question's answer rather than a refusal to ask it.
    assert "NDF → GDS" in out.stdout, out.stdout
    assert "stages: signoff" in out.stdout, out.stdout


def test_freshness_is_read_only_and_runs_without_a_build_root(
        tmp_path: Path) -> None:
    """It is a question, not a run: it takes no lock, writes nothing, and
    answers for a root that does not exist yet. A check that had to be run
    before it could be trusted would be the thing it is replacing."""
    before = sorted(p.name for p in tmp_path.iterdir())
    out = subprocess.run(
        ["bash", str(FLOW_SH), "--design", "fir", "--build", str(tmp_path),
         "--freshness"],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stderr
    assert "0 stage(s) current" in out.stdout, out.stdout
    assert not (tmp_path / ".flow.pid").exists(), "it took the build root's lock"
    assert sorted(p.name for p in tmp_path.iterdir()) == before


@pytest.mark.parametrize("verdict", ["current", "stale", "absent", "unknown",
                                     "always"])
def test_every_verdict_the_model_can_return_is_explained_in_one_place(
        verdict: str) -> None:
    """`FRESHNESS` is what the table's own footer and this repository's prose
    are written from. A verdict the model can return and the vocabulary does not
    carry is a word a reader meets with nowhere to look it up."""
    assert verdict in HM.FRESHNESS and HM.FRESHNESS[verdict]
