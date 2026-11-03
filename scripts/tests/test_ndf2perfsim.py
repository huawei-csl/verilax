"""`ndf2perfsim`'s own gate: what it calls a model that reads the RTL (TODO #154).

Against a toy design laid out in a temporary directory, so no design here has to
bring a model: an include, a relative path or an import that reaches the RTL
root fails `independent`, and so does a path into the RTL's build outputs; the
same words in a comment or docstring, and the model's own build directories,
pass. The gate list is the one `harness.yaml` names, in its order, and the
brief keeps the round's file tools out of the RTL.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location("ndf2perfsim", REPO_ROOT / "scripts" / "ndf2perfsim.py")
assert SPEC is not None and SPEC.loader is not None
N2P = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = N2P
SPEC.loader.exec_module(N2P)


def toy(tmp_path: Path, files: dict[str, str]):
    """A design at tmp_path/d: hw/ is its RTL root, build/ its build root, model/ the model."""
    root = tmp_path / "d"
    (root / "hw").mkdir(parents=True)
    (root / "hw" / "core_rtl.py").write_text("X = 1\n")
    (root / "hw" / "core.h").write_text("#pragma once\n")
    (root / "build").mkdir()
    for rel, text in files.items():
        path = root / "model" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    d = SimpleNamespace(name="d", rtl_root=str(root / "hw"), build=str(root / "build"))
    return root / "model", d


def problems(tmp_path, files):
    where, d = toy(tmp_path, files)
    return N2P.independence_problems(where, d)


def test_a_model_that_names_nothing_of_the_rtl_passes(tmp_path):
    assert problems(tmp_path, {
        "src/rob.cpp": '#include "rob.hpp"\n#include <vector>\nint rob() { return 384; }\n',
        "src/rob.hpp": "#pragma once\n",
        "CMakeLists.txt": "add_executable(gfsim src/rob.cpp)\n",
        "src/orchestrate.py": "import json\nimport subprocess\n",
    }) == []


def test_an_include_that_resolves_into_the_rtl_root_fails(tmp_path):
    found = problems(tmp_path, {"src/rob.cpp": '#include "../../hw/core.h"\n'})
    assert any("#include '../../hw/core.h'" in p for p in found)


def test_a_relative_path_in_the_build_files_fails(tmp_path):
    found = problems(tmp_path, {"CMakeLists.txt": "include_directories(../hw)\n"})
    assert any("reaches the RTL root" in p for p in found)


def test_an_import_of_an_rtl_module_fails(tmp_path, monkeypatch):
    where, d = toy(tmp_path, {"src/orchestrate.py": "import core_rtl\n"})
    found = N2P.independence_problems(where, d)
    assert any("imports 'core_rtl'" in p for p in found)


def test_a_path_into_the_rtl_outputs_fails_and_the_models_own_build_dirs_pass(tmp_path):
    where, d = toy(tmp_path, {})
    (where / "src").mkdir(parents=True)
    (where / "src" / "a.py").write_text(f"OUT = {d.build + '/esl/gfsim-build'!r}\n")
    assert N2P.independence_problems(where, d) == []
    (where / "src" / "b.py").write_text(f"V = {d.build + '/top.v'!r}\n")
    found = N2P.independence_problems(where, d)
    assert len(found) == 1 and "the RTL's outputs" in found[0]


def test_prose_about_independence_passes(tmp_path):
    where, d = toy(tmp_path, {})
    (where / "src").mkdir(parents=True)
    (where / "src" / "rob.cpp").write_text(f"// never reads {d.rtl_root}\n/* nor ../../hw */\nint x;\n")
    (where / "src" / "o.py").write_text(f'"""Never imports from {d.rtl_root}."""\n# ../../hw\n')
    (where / "CMakeLists.txt").write_text(f"# not {d.rtl_root}\nadd_executable(gfsim x.cpp)\n")
    assert N2P.independence_problems(where, d) == []


def test_the_models_tests_and_docs_are_not_the_model(tmp_path):
    """The tests may name anything (they are the `model` stage's); a doc is prose."""
    hw = str(tmp_path / "d" / "hw")
    where, d = toy(tmp_path, {"tests/test_x.py": f"P = {hw!r}\n",
                              "docs/notes.txt": f"see {hw}\n"})
    assert N2P.independence_problems(where, d) == []


def test_the_gates_are_harness_yamls_in_its_order():
    import harness as HM
    named = [g.strip() for g in HM.load()["generators"]["ndf2perfsim"]["gate"].split("→")]
    assert named == [cmd.split(":")[1] for cmd in N2P.INTERNAL]


def test_the_round_may_not_open_the_rtl_root():
    d = SimpleNamespace(name="x", rtl_root="designs/x/hw")
    rules = N2P.deny_rules(N2P.denied_paths(d))
    hw = (REPO_ROOT / "designs/x/hw").resolve()
    for tool in ("Read", "Grep", "Glob", "Edit", "Write"):
        assert f"{tool}(/{hw}/**)" in rules
