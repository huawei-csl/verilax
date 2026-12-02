"""conftest.py claims this directory's helper names: a module of the same name that
another directory left in `sys.modules` (the mempool tree's suite, in one bare `pytest`)
is replaced by this tree's own, and handed back afterwards."""
import importlib
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _conftest(config):
    return next(p for p in config.pluginmanager.get_plugins()
                if Path(getattr(p, "__file__", None) or "/").resolve() == HERE / "conftest.py")


def test_claim_replaces_a_foreign_helper(pytestconfig, tmp_path, monkeypatch):
    name = "mempool_sim"
    (tmp_path / f"{name}.py").write_text("FOREIGN = True\n")
    spec = importlib.util.spec_from_file_location(name, tmp_path / f"{name}.py")
    foreign = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(foreign)
    monkeypatch.setitem(sys.modules, name, foreign)
    monkeypatch.syspath_prepend(str(tmp_path))
    conftest = _conftest(pytestconfig)

    conftest._claim_helpers()
    mod = importlib.import_module(name)
    assert Path(sys.modules[name].__file__).resolve().parent == HERE
    assert mod is sys.modules[name] and not hasattr(mod, "FOREIGN")

    conftest._release_helpers()             # what follows this suite gets its own again
    assert name not in sys.modules and str(HERE) not in sys.path
    assert importlib.import_module(name) is not mod
    conftest._claim_helpers()
    assert sys.modules[name] is mod


def test_the_unit_tests_build_this_trees_rtl():
    """What the mix-up looked like: in one run with the mempool tree's suite, this
    suite's `ms.HERE` was that tree's `tests/`, and its unit tests compiled that
    tree's RTL. Under the claim it is this directory again."""
    import mempool_sim as ms
    assert ms.HERE.resolve() == HERE
