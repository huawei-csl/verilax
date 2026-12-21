"""`scripts/harness.py` against fixtures, and `harness.yaml` against the tree.

The harness manifest answers the question the other two do not: not what a design
is, and not where it keeps its things, but what has to EXIST for it to be
generated from its NDF and which of those parts a script here writes. So the
things it must not get wrong are:

* **the reader is a reader for this file's shape, not YAML.** It is hand-rolled
  so the shell stages can call it before anything is installed, which means the
  one test that matters most is that it agrees with a real YAML parser over the
  real manifest — a subset reader that silently drops a key would make every
  verdict below it a fiction.
* **MISSING and `unbound` are different claims.** MISSING means the artifact has
  an address and has not been written; `unbound` means nothing names it, so no
  generator could write it. Collapsing them loses the finding this file is for.
* **a `<top>` template is not an address** for a design that has no top module.
  Resolving it anyway would report a path with `<top>` still in it as owed. No
  binding in `harness.yaml` needs the substitution today — every derived template
  is a function of the name alone — and `bindings:` states the derived binding as
  a function of "the design's name or top module", so the rule is tested against
  a template rather than against a live binding.
* **`n/a` is derived from the stage list**, for `design.py:stage_verdict()`'s
  reason: the fact is already in `design.yaml`.
* **an `unserved:` stage excuses nothing** (#87). The flow skips it, but the
  design is owed what the stage does, so the role resolves through its bindings
  and reports the gap — and a `repository:` script does not resolve for a design
  none of whose consuming stages runs, because the script IS that stage's
  harness.
* **an `optional` role that nothing binds is not owed** (Q-002): `n/a`, with the
  one reason a role gives itself, and never `unbound`. Once something binds it,
  it is judged like any other role.
* **a vendored role is on neither side of the count** (Q-003): the report's
  "survive a new NDF" line is out of the roles that are not vendored.
* **two bindings that resolve and disagree are a defect**, because two addresses
  for one artifact is how a gate comes to test the file nobody edits.

TODO #86 owns the manifest.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "harness.py"

SPEC = importlib.util.spec_from_file_location("harness_manifest", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
HM = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = HM               # dataclasses resolve through sys.modules
SPEC.loader.exec_module(HM)

DM = HM.DM


# ---------------------------------------------------------------- the reader

FIXTURE = """\
# a comment, and a blank line follow

schema: 1
classes:
  dataflow:
    title: a block
    what: |
      Two lines, the second indented further
        and kept that way.
  compute:
    title: a machine
roles:
  oracle:
    classes: [dataflow, compute]
    bound-by: [ndf-meta:model, manifest:harness.oracle]
    stages: [unit]
trailing: "a value: with a colon in it"
"""


def test_reader_handles_the_whole_subset():
    got = HM.read_yaml(FIXTURE)
    assert got["schema"] == "1"                       # scalars stay strings, as in design.py
    assert set(got["classes"]) == {"dataflow", "compute"}
    assert got["roles"]["oracle"]["bound-by"] == ["ndf-meta:model", "manifest:harness.oracle"]
    assert got["roles"]["oracle"]["stages"] == ["unit"]
    # A block scalar keeps its relative indentation and loses its common prefix.
    assert got["classes"]["dataflow"]["what"] == (
        "Two lines, the second indented further\n  and kept that way.")
    # YAML's rule, since TODO #197: a value holding `: ` is quoted.
    assert got["trailing"] == "a value: with a colon in it"
    with pytest.raises(SystemExit, match="not YAML"):
        HM.read_yaml("trailing: a value: with a colon in it\n")


def test_reader_agrees_with_a_real_yaml_parser_over_the_real_manifest():
    """The one that matters: a subset reader that drops a key drops a verdict."""
    yaml = pytest.importorskip("yaml")
    mine = HM.load()
    theirs = yaml.safe_load((REPO_ROOT / "harness.yaml").read_text())

    def same(a, b, path=""):
        if isinstance(b, dict):
            assert isinstance(a, dict), path
            assert set(a) == set(b), f"{path}: {set(a) ^ set(b)}"
            for key in b:
                same(a[key], b[key], f"{path}/{key}")
        elif isinstance(b, list):
            assert a == b, path
        else:
            # This reader keeps every scalar a string and strips a block
            # scalar's trailing newline; nothing above it reads a bool or an int.
            assert str(a).strip() == str(b).strip().replace("True", "true"), path

    same(mine, theirs)


# ------------------------------------------------------- the manifest itself

def test_the_manifest_describes_this_repository():
    assert HM.cmd_check(_args(design=None)) == 0


def test_every_role_names_a_real_stage_and_a_declared_generator():
    manifest = HM.load()
    for name, role in manifest["roles"].items():
        assert HM.stages_of(role), f"{name} consumes no stage"
        for stage in HM.stages_of(role):
            assert stage in DM.STAGES, f"{name}: {stage} is not a flow.sh stage"
        gen = role.get("generator", "none")
        assert gen == "none" or gen in manifest["generators"], f"{name}: {gen}"
        assert role.get("provenance") in manifest["provenance"], name


def test_every_design_declares_a_class_the_manifest_knows():
    manifest = HM.load()
    for name in DM.known_designs():
        klass = DM.load(name).harness_class
        assert klass, f"{name} declares no class:"
        assert klass in manifest["classes"], f"{name}: {klass}"


def test_a_generator_and_its_roles_agree_about_each_other():
    """Both directions, because one of them was wrong when this was written."""
    manifest = HM.load()
    for gen, spec in manifest["generators"].items():
        for role in spec.get("writes", []):
            assert manifest["roles"][role].get("generator") == gen


# ------------------------------------------------------------ the resolution

def test_a_top_template_is_not_an_address_without_a_top_module():
    fake = DM.Design(name="widget", top="")
    assert HM.derived(fake, "hdl/pnr/<top>/constraint.sdc") == ""
    fake.top = "widget_top"
    assert HM.derived(fake, "hdl/pnr/<top>/constraint.sdc") == "hdl/pnr/widget_top/constraint.sdc"


def test_a_derived_binding_resolves_whether_or_not_the_file_is_there():
    """Otherwise a design that is OWED an artifact reports `unbound` instead."""
    fake = DM.Design(name="nonesuch")
    assert HM.derived(fake, "designs/<name>/tests") == "designs/nonesuch/tests"
    role = {"classes": ["dataflow"], "stages": [], "bound-by": ["derived:designs/<name>/tests"]}
    assert HM.resolve(fake, "acceptance", role)["verdict"] == HM.MISSING


def test_nothing_naming_the_artifact_is_unbound_and_not_missing():
    fake = DM.Design(name="nonesuch")
    role = {"classes": ["dataflow"], "stages": [], "bound-by": ["manifest:harness.oracle"]}
    assert HM.resolve(fake, "oracle", role)["verdict"] == HM.UNBOUND


def test_na_is_derived_from_the_stages_and_carries_the_designs_own_reason():
    fir = DM.load("fir")
    role = {"classes": ["dataflow"], "stages": ["check-backends", "sweep"], "bound-by": []}
    resolved = HM.resolve(fir, "program-runner", role)
    assert resolved["verdict"] == HM.NA
    # The design's own words, not this file's: fir's check-backends reason is why.
    # (It was rtlsim's until TODO #131c made rtlsim run for fir.)
    assert resolved["detail"].startswith("check-backends: ")
    assert fir.not_applicable["check-backends"] in resolved["detail"]
    # One stage that still runs is enough to make the role apply.
    role["stages"] = ["check-backends", "unit"]
    assert HM.resolve(fir, "program-runner", role)["verdict"] != HM.NA


def test_an_unserved_stage_does_not_excuse_a_role():
    """rv32i is owed a liveness check; `n/a` would say it is not (#87). (It was
    the program runner until TODO #135 bound one.)"""
    rv = DM.load("rv32i")
    manifest = HM.load()
    resolved = HM.resolve(rv, "liveness", manifest["roles"]["liveness"])
    assert resolved["verdict"] == HM.UNBOUND
    assert "unserved" in resolved["detail"]


def test_a_repository_binding_does_not_resolve_through_an_unserved_stage():
    """The shared script IS the stage's harness, so a design the stage does not
    serve is not served by the script either — its existence must not report as
    that design having the artifact.

    Over fixtures rather than two real designs: the rule is about the resolver,
    and tying it to which tree happens to leave a stage unserved today would make
    it a test of the manifests instead.
    """
    manifest = HM.load()
    role = next(r for r in manifest["roles"].values()
                if any(b.startswith("repository:") for b in r.get("bound-by", [])))
    path = next(b.split(":", 1)[1] for b in role["bound-by"]
                if b.startswith("repository:"))

    served = HM.resolve(DM.Design(name="served"), "shared", role)
    assert served["via"] == "repository"
    assert served["path"] == path

    unserved = DM.Design(name="unserved-everywhere",
                         unserved={s: "no stage here does this" for s in HM.stages_of(role)})
    got = HM.resolve(unserved, "shared", role)
    assert got["verdict"] == HM.UNBOUND
    assert "unserved" in got["detail"]


def test_earned_na_survives_the_unserved_mechanics():
    """cva6-ara's compute roles split, and the split is the mechanic working.

    Its skips used to cite D-0004 uniformly — verification of what the SoC workspace
    vendors is the SoC workspace's — and every compute role was `n/a`. Then the programs
    and the RTL were both vendored here, and `cppsim` (now `rtlsim`) runs: this
    design IS owed a program run, so `program-runner`, which `rtlsim` consumes,
    is owed and says so.

    What must NOT move is the other half. `isa` and `coverage` are still `n/a`
    on D-0004's own terms, so `stream-comparator` and `coverage` keep the n/a
    they earned — a reclassification that leaked into every role would mean the
    derivation was reading the design and not its stages. `liveness` joined them
    on 2026-10-19: its stages are `check-backends` and `sweep`, a comparison of
    pycc's two lowerings, and a design with no pyCircuit source has no pair.
    """
    ara = DM.load("cva6-ara")
    manifest = HM.load()
    resolved = HM.resolve(ara, "program-runner", manifest["roles"]["program-runner"])
    assert resolved["verdict"] == HM.UNBOUND, resolved
    for role, cited in (("stream-comparator", "isa:"), ("coverage", "D-0004"),
                        ("liveness", "check-backends:")):
        resolved = HM.resolve(ara, role, manifest["roles"][role])
        assert resolved["verdict"] == HM.NA, (role, resolved)
        # Each keeps the reason of the stage that earned it, and they are not the
        # same reason: `isa` is n/a because the conformance target is a
        # specification this repository does not hold, `coverage` because of the
        # boundary itself, `liveness` because there is no pair of lowerings. A shared string here would hide that.
        assert cited in resolved["detail"], (role, resolved["detail"])


def test_the_ndf_binds_firs_oracle_and_the_manifest_does_not_have_to():
    """`model=` on VER-MODEL-001 is the binding that makes a role generatable."""
    fir = DM.load("fir")
    assert "oracle" not in fir.harness
    manifest = HM.load()
    resolved = HM.resolve(fir, "oracle", manifest["roles"]["oracle"])
    assert resolved["verdict"] == HM.PRESENT
    assert resolved["path"] == "designs/fir/tests/fir6_model.py"
    assert "VER-MODEL-001" in resolved["via"]


def test_two_bindings_that_disagree_are_reported_as_a_conflict():
    fir = DM.load("fir")
    fir.harness = dict(fir.harness, oracle="designs/fir/tests/somewhere_else.py")
    role = {"classes": ["dataflow"], "stages": ["unit"],
            "bound-by": ["ndf-meta:model", "manifest:harness.oracle"]}
    assert HM.resolve(fir, "oracle", role)["conflicts"] == [
        "designs/fir/tests/somewhere_else.py"]


def test_an_optional_role_nothing_binds_is_not_owed():
    """Q-002: admissible for the class, not owed by it, so not a gap."""
    fake = DM.Design(name="nonesuch")
    role = {"classes": ["dataflow"], "stages": [], "optional": "true",
            "bound-by": ["manifest:harness.bulk-engine"]}
    got = HM.resolve(fake, "bulk-engine", role)
    assert got["verdict"] == HM.NA and got["detail"] == HM.NOT_OWED


def test_an_optional_role_once_bound_is_judged_like_any_other():
    fake = DM.Design(name="nonesuch")
    role = {"classes": ["dataflow"], "stages": [], "optional": "true",
            "bound-by": ["derived:designs/<name>/sim/bulk.cpp"]}
    assert HM.resolve(fake, "bulk-engine", role)["verdict"] == HM.MISSING


def test_the_real_bulk_engine_is_not_a_gap_where_nothing_binds_it():
    """The design-level reading of Q-002: a dataflow design without one."""
    fir = DM.load("fir")
    fir.harness = {k: v for k, v in fir.harness.items() if k != "bulk-engine"}
    role = HM.load()["roles"]["bulk-engine"]
    assert HM.is_optional(role)
    assert HM.resolve(fir, "bulk-engine", role)["verdict"] == HM.NA


# ---------------------------------------------------------------- the report

def test_a_vendored_role_is_in_neither_count(capsys):
    """Q-003, HAR-PROV-005: the count is out of the roles that are not vendored."""
    roles = HM.load()["roles"]
    prov = [r.get("provenance") for r in roles.values()]
    vendored = prov.count("vendored")
    survive = sum(p in ("generated", "agentic") for p in prov)
    counted = len(prov) - vendored
    assert vendored, "the test means nothing without a vendored role"
    assert HM.cmd_report(_args(design="fir")) == 0
    out = capsys.readouterr().out
    assert (f"{survive} of {counted} roles survive a new NDF; the other "
            f"{counted - survive} arrive with a human; {vendored} ") in out


def test_every_command_runs_over_the_real_tree(capsys):
    for cmd in (HM.cmd_classes, HM.cmd_roles, HM.cmd_report):
        assert cmd(_args(design=None)) == 0
    assert HM.cmd_show(_args(design="fir")) == 0
    out = capsys.readouterr().out
    assert "dataflow" in out and "unbound" in out


class _args:                                   # argparse.Namespace, without the import
    def __init__(self, **kw):
        self.__dict__.update(kw)


# ------------------------------------------- the stage map: what the NDF feeds

def test_ndf_feed_tells_a_written_generator_from_an_owed_one():
    """`impl` comes out of the clauses; a role with no NDF link says nothing, and
    the stage map must not draw it at all. Every named generator now exists, so
    there is no owed role to tell from a written one on the real manifest: the
    owed branch is pinned on a copy whose generator has `script: none`.
    (`constraints` was the owed example until `ndf2constraints` was written,
    `program-corpus` until `ndf2programs` was.)"""
    manifest = HM.load()
    roles = manifest["roles"]
    assert HM.ndf_feed(manifest, roles["impl"]) == "generated by ndf2rtl"
    assert HM.ndf_feed(manifest, roles["constraints"]) == "generated by ndf2constraints"
    assert HM.ndf_feed(manifest, roles["program-corpus"]) == "generated by ndf2programs"
    owed = {**manifest, "generators": {**manifest["generators"],
                                      "ndf2programs": {"script": "none"}}}
    assert HM.ndf_feed(owed, roles["program-corpus"]).startswith("owed ndf2programs")
    assert HM.ndf_feed(manifest, roles["spec"]) == "the clause tree itself"
    assert HM.ndf_feed(manifest, roles["arch-model"]).startswith("named by the NDF")
    assert HM.ndf_feed(manifest, roles["program-runner"]) == ""


def test_ndf_feeds_puts_the_golden_model_under_the_conform_legs_and_the_perf_model_under_esl():
    feeds = HM.ndf_feeds(HM.load())
    for leg in ("conform-rtl", "conform-synth", "conform-pnr"):
        how = dict(feeds[leg])
        assert "oracle" in how["generated by ndf2harness [dataflow]"].split(", ")
    assert dict(feeds["params"])["reads the clauses"] == "scripts/ndf_surface.py"
    # The performance model is a role the NDF names (TODO #147, D-0014). Its
    # numbers are written by ndf2model (TODO #151, D-0017), its code by
    # ndf2perfsim (TODO #154, D-0019).
    for stage in ("esl", "model"):
        how = dict(feeds[stage])
        assert how["generated by ndf2model"] == "perf-params"
        assert how["generated by ndf2perfsim"] == "perf-model"


def test_perf_model_is_bound_by_its_own_key_and_never_by_model():
    """`model=` names the golden model; a performance model bound through it
    would resolve to the oracle in any tree that has both (D-0014)."""
    role = HM.load()["roles"]["perf-model"]
    assert role["bound-by"][0] == "ndf-meta:perf-model"
    assert "ndf-meta:model" not in role["bound-by"]
    spec = importlib.util.spec_from_file_location("ndf_lint", REPO_ROOT / "scripts" / "ndf.py")
    ndf = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = ndf
    spec.loader.exec_module(ndf)
    assert "perf-model" in ndf.META_KEYS
