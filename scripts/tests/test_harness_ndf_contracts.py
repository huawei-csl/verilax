"""Two L1 contracts of the harness tree that no other test cited: an `agentic`
role's gate, and what a `dataflow` design's own NDF tree must specify.

* **HAR-PROV-003, an `agentic` role is decided by a fixed gate.** Every role
  marked `agentic` names a generator that is itself `agentic`, whose `script:`
  is a file git tracks here, and whose `gate:` and `evidence:` are not `none`.
  The `gate:` chain in `harness.yaml` is the one the script runs: the keys its
  `gates_for()` returns, in order. A chain that names gates the script does not
  run would let the manifest promise a check nobody makes.
* **HAR-CLASS-002, a dataflow design's tree specifies its oracle.** For every
  design of class `dataflow`, the oracle, the cycle reference and the stimulus
  vocabulary resolve `present` through a clause of the design's OWN NDF tree
  (an `ndf-meta:` binding), not through `design.yaml` alone. And the oracle
  passes `ndf2harness.py`'s `independent` gate, which is the clause's "imports
  nothing from the implementation".

What neither checks: that the agent's own report never counts as the verdict
(the second sentence of HAR-PROV-003), and that the flow measures a dataflow
design's latency rather than reading it back (the last sentence of
HAR-CLASS-002). Both are properties of code paths, not of the manifests.

This is VER-CONTRACT-001 in the harness tree. TODO #132 wrote it.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod               # dataclasses resolve through sys.modules
    spec.loader.exec_module(mod)
    return mod


N2H = _load("ndf2harness_contracts", REPO_ROOT / "scripts" / "ndf2harness.py")
HM = N2H.harness_mod
DM = N2H.design_mod

MANIFEST = HM.load()
DESIGNS = [DM.load(n) for n in DM.known_designs()]
AGENTIC_ROLES = sorted(n for n, r in MANIFEST["roles"].items()
                       if r.get("provenance") == "agentic")
AGENTIC_GENERATORS = sorted({MANIFEST["roles"][n].get("generator", "none")
                             for n in AGENTIC_ROLES})
DATAFLOW = [d for d in DESIGNS if d.harness_class == "dataflow"]
SPECIFIED = ("oracle", "cycle-reference", "stimulus-vocabulary")


def _tracked(path: str) -> bool:
    out = subprocess.run(["git", "ls-files", "--error-unmatch", path], cwd=REPO_ROOT,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out.returncode == 0


# ------------------------------------------------------------- HAR-PROV-003

def test_there_are_agentic_roles_to_hold():
    """An empty parametrisation would pass every test below by reading nothing."""
    assert AGENTIC_ROLES and AGENTIC_GENERATORS


@pytest.mark.parametrize("role", AGENTIC_ROLES)
def test_an_agentic_role_names_an_agentic_generator(role):
    gen = MANIFEST["roles"][role].get("generator", "none")
    assert gen in MANIFEST["generators"], f"{role}: generator {gen!r} is not declared"
    assert MANIFEST["generators"][gen]["provenance"] == "agentic", (
        f"{role} is agentic, but its generator {gen} says "
        f"{MANIFEST['generators'][gen]['provenance']}")


@pytest.mark.parametrize("gen", AGENTIC_GENERATORS)
def test_an_agentic_generator_has_a_fixed_gate_here(gen):
    entry = MANIFEST["generators"][gen]
    assert entry["script"] != "none" and _tracked(entry["script"]), (
        f"{gen}: the gate must be a script this repository tracks, not {entry['script']!r}")
    assert entry["gate"] != "none", f"{gen}: an agentic generator with no gate"
    assert entry["evidence"] != "none", f"{gen}: a gate whose verdict is written nowhere"


@pytest.mark.parametrize("gen", AGENTIC_GENERATORS)
def test_the_gate_chain_is_the_one_the_script_runs(gen):
    entry = MANIFEST["generators"][gen]
    script = _load(f"{gen}_contracts", REPO_ROOT / entry["script"])
    classes = set().union(*(HM.role_classes(MANIFEST["roles"][r]) for r in entry["writes"]))
    design = next(d for d in DESIGNS if d.harness_class in classes)
    keys = [g.key for g in script.gates_for(design, sys.executable)]
    assert entry["gate"].split(" → ") == keys, (
        f"{gen}: harness.yaml says {entry['gate']!r}, {entry['script']} runs {keys}")


# ------------------------------------------------------------ HAR-CLASS-002

def test_there_is_a_dataflow_design_to_hold():
    assert DATAFLOW


@pytest.mark.parametrize("design", DATAFLOW, ids=lambda d: d.name)
def test_a_dataflow_tree_specifies_its_oracle(design):
    res = {r["role"]: r for r in HM.resolve_design(MANIFEST, design)}
    for role in SPECIFIED:
        r = res[role]
        assert r["verdict"] == HM.PRESENT, f"{design.name} {role}: {r['verdict']} {r['detail']}"
        assert r["via"].startswith("ndf "), (
            f"{design.name} {role} is bound by {r['via']!r}, not by a clause of its NDF tree")


@pytest.mark.parametrize("design", DATAFLOW, ids=lambda d: d.name)
def test_a_dataflow_oracle_imports_nothing_from_the_implementation(design):
    gate = N2H.Gate("independent", "", ["python-internal:independent"], "")
    N2H._gate_independent(gate, design)
    assert gate.status == "ok", gate.output
