"""The Python-interface tables in `docs/ndf-harness/30-interfaces/python-api.md` against the modules.

The suite under `scripts/tests` is the gate a rebuilt harness script has to pass
(the tree's VER-CLI-001), and it reaches into each script for module-level names,
not only its command line. A rebuild that cannot know those names fails the gate
at import: the fifth clean-room rebuild passed 271 of 603 tests and nine modules
never collected. CLI-API-001…004 list every name the suite reads, traced with
`apitrace.py`; this is VER-API-001, which holds each table to its module:

* every listed name exists, with the listed kind;
* a function's parameter names are the ones its listed signature gives;
* a string constant has the listed value.

Tables are read out of the clause at run time, never copied here.
"""
from __future__ import annotations

import importlib.util
import inspect
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
API = REPO_ROOT / "docs" / "ndf-harness" / "30-interfaces" / "python-api.md"
CLAUSES = {"CLI-API-001": "harness.py", "CLI-API-002": "design.py",
           "CLI-API-003": "ndf2manifest.py", "CLI-API-004": "flow_report.py"}
KINDS = {"function": inspect.isfunction, "class": inspect.isclass, "module": inspect.ismodule,
         "str": lambda o: isinstance(o, str), "int": lambda o: isinstance(o, int),
         "float": lambda o: isinstance(o, float), "dict": lambda o: isinstance(o, dict),
         "list": lambda o: isinstance(o, list), "tuple": lambda o: isinstance(o, tuple),
         "Path": lambda o: isinstance(o, Path)}


def load(script: str):
    name = f"api_{script[:-3]}"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / script)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def table(clause_id: str) -> list[list[str]]:
    text = API.read_text()
    at = text.find(f"{{#{clause_id}}}")
    assert at >= 0, f"{clause_id} is not in {API}"
    block = re.search(r"```text ndf:normative\n(.*?)```", text[at:], re.S).group(1)
    rows = []
    for line in block.splitlines()[1:]:
        if not line.strip():
            continue
        # name and kind from the left, meaning from the right: a signature may
        # itself contain " | " (`Path | None`), so it is whatever lies between.
        parts = line.split(" | ")
        rows.append([parts[0], parts[1], " | ".join(parts[2:-1]), parts[-1]])
    return rows


def params(signature: str) -> list[str]:
    """Parameter names of `(a: T, b: dict[str, list[str]] = x) -> R`, split at
    top-level commas only."""
    inner = signature[signature.index("(") + 1:signature.rindex(")")]
    parts, depth, cur = [], 0, ""
    for ch in inner:
        depth += ch in "[(" and 1 or (ch in "])" and -1 or 0)
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return [p.split(":")[0].split("=")[0].strip().lstrip("*")
            for p in parts if p.strip() and p.strip() != "*"]


ROWS = [(cid, script, row) for cid, script in CLAUSES.items() for row in table(cid)]


@pytest.mark.parametrize("cid,script,row", ROWS, ids=[f"{s}:{r[0]}" for _, s, r in ROWS])
def test_each_listed_name_has_its_listed_kind_and_signature(cid, script, row):
    name, kind, sig = row[0], row[1], row[2]
    module = load(script)
    assert hasattr(module, name), f"{script} lacks {name}, which {cid} lists"
    obj = getattr(module, name)
    assert KINDS[kind](obj), f"{script}.{name} is not a {kind}"
    if kind == "function":
        assert list(inspect.signature(obj).parameters) == params(sig), \
            f"{script}.{name}{inspect.signature(obj)} against {cid}'s {sig}"
    if kind == "str":
        assert repr(obj) == sig, f"{script}.{name} is {obj!r}, {cid} says {sig}"


def test_every_table_has_rows():
    assert all(table(cid) for cid in CLAUSES)
