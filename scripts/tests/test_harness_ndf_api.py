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
           "CLI-API-003": "ndf2manifest.py", "CLI-API-004": "flow_report.py",
           "CLI-API-006": "manifest.py", "CLI-API-007": "verdict.py"}
KINDS = {"function": inspect.isfunction, "class": inspect.isclass, "module": inspect.ismodule,
         "str": lambda o: isinstance(o, str), "int": lambda o: isinstance(o, int),
         "float": lambda o: isinstance(o, float), "dict": lambda o: isinstance(o, dict),
         "list": lambda o: isinstance(o, list), "tuple": lambda o: isinstance(o, tuple),
         "Path": lambda o: isinstance(o, Path), "Pattern": lambda o: isinstance(o, re.Pattern)}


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


def shapes() -> dict[str, list[str]]:
    text = API.read_text()
    at = text.find("{#CLI-API-005}")
    block = re.search(r"```text ndf:normative\n(.*?)```", text[at:], re.S).group(1)
    return {parts[1]: parts[2].split() for parts in
            (line.split(" | ") for line in block.splitlines() if line.startswith("shape"))}


def test_the_shapes_cli_api_005_states_are_what_the_functions_return():
    want = shapes()
    HM, DM = load("harness.py"), load("harness.py").DM
    import dataclasses
    fir = DM.load("fir")
    assert [f.name for f in dataclasses.fields(fir)] == want["Design"]
    for prop in want["Design properties"]:
        assert isinstance(getattr(type(fir), prop), property), prop
    manifest = HM.load()
    role = next(iter(manifest["roles"]))
    assert list(HM.resolve(fir, role, manifest["roles"][role])) == want["resolve()"]
    row = next(iter(HM.freshness(manifest, fir).values()))
    assert list(row) == want["freshness() row"]
    assert list(HM.stage_io(manifest, fir, "synth")) == want["stage_io()"]
    assert list(HM.age(API) or {}) == want["age()"]
    for method in want["Design methods"]:
        assert callable(getattr(type(fir), method)), method
    NM = load("ndf2manifest.py")
    assert [f.name for f in dataclasses.fields(NM.Chunk)] == want["Chunk"]
    assert [f.name for f in dataclasses.fields(NM.Clause)] == want["Clause"]


def test_sections_and_their_clauses_are_cli_api_005():
    text = API.read_text()
    at = text.find("{#CLI-API-005}")
    block = re.findall(r"```text ndf:normative\n(.*?)```", text[at:], re.S)[1]
    want = {}
    for line in block.splitlines()[1:]:
        section, file, area, rest = line.split(None, 3)
        noun, refines, layer = rest.rsplit(None, 2)
        want[section] = (file, area, noun.strip(), refines, layer)
    NM = load("ndf2manifest.py")
    assert list(NM.SECTIONS) == list(want)
    assert NM.SECTIONS == want


def test_read_stamp_and_read_yaml_types(tmp_path):
    HM = load("harness.py")
    assert HM.read_stamp(tmp_path / "absent.tsv") == {}
    stamp = tmp_path / "s.tsv"
    stamp.write_text("# run\tr1\nin\ta/b\t1.000000\t3\t-\n")
    got = HM.read_stamp(stamp)
    assert list(got) == shapes()["read_stamp()"]
    assert got["in"]["a/b"] == {"mtime": "1.000000", "bytes": "3", "sha256": "-"}
    y = HM.read_yaml("a:\n  b: 1\n  c: [x, y]\n  d: |\n    one\n      two\n")
    assert y == {"a": {"b": "1", "c": ["x", "y"], "d": "one\n  two"}}


ANCHORS = API.with_name("source-anchors.md")


def anchor_rows() -> list[tuple[str, str, str, str]]:
    import json
    text, out = ANCHORS.read_text(), []
    for cid, script in (("CLI-SRC-001", "scripts/flow.sh"), ("CLI-SRC-002", "scripts/flow_report.py")):
        at = text.find(f"{{#{cid}}}")
        block = re.search(r"```text ndf:normative\n(.*?)```", text[at:], re.S).group(1)
        for line in block.splitlines()[1:]:
            how, rest = line.split(" | ", 1)
            needle = json.loads(rest.rsplit(" | ", 1)[0])
            out.append((cid, script, how, needle))
    return out


@pytest.mark.parametrize("cid,script,how,needle", anchor_rows(),
                         ids=[f"{r[1].rsplit('/', 1)[-1]}:{r[3][:40]}" for r in anchor_rows()])
def test_each_source_anchor_is_still_in_its_file(cid, script, how, needle):
    text = (REPO_ROOT / script).read_text()
    if how == "literal":
        assert needle in text, f"{script} lost {needle!r}, which {cid} lists"
    else:
        assert re.search(needle, text, re.S | re.M), f"{script}: {needle!r} ({cid}) no longer matches"


# ---- CLI-MSG-001/002: the messages, as templates rendered from the source ----

import ast as _ast

MESSAGES = API.with_name("messages.md")


def _render(node, src):
    if isinstance(node, _ast.Constant):
        return str(node.value)
    if isinstance(node, _ast.JoinedStr):
        out = ""
        for v in node.values:
            if isinstance(v, _ast.Constant):
                out += str(v.value)
            else:
                expr = re.sub(r"\s+", " ", _ast.get_source_segment(src, v.value))
                out += "{" + expr + ("!r" if v.conversion == 114 else "") + "}"
        return out
    if isinstance(node, _ast.BinOp):
        left, right = _render(node.left, src), _render(node.right, src)
        return left + right if left is not None and right is not None else None
    return None


def emitted(script: str, funcs: set[str], sink: str) -> list[str]:
    """Every message `funcs` pass to `sink`, in source order, rendered as a template."""
    src = (REPO_ROOT / "scripts" / script).read_text()
    out = []
    for fn in _ast.walk(_ast.parse(src)):
        if isinstance(fn, _ast.FunctionDef) and fn.name in funcs:
            for node in _ast.walk(fn):
                if (isinstance(node, _ast.Call) and node.args
                        and (getattr(node.func, "attr", None) or getattr(node.func, "id", None)) == sink):
                    got = _render(node.args[0], src)
                    if got and got.strip() and got not in out:
                        out.append(got)
    return out


def message_table(clause_id: str) -> list[str]:
    text = MESSAGES.read_text()
    at = text.find(f"{{#{clause_id}}}")
    block = re.search(r"```text ndf:normative\n(.*?)```", text[at:], re.S).group(1)
    return [line.split(" | ", 1)[1] for line in block.splitlines()[1:]
            if line.strip() and not line.startswith(("derived ", "derived-hdl "))]


def test_design_py_messages_are_cli_msg_001():
    want = emitted("design.py", {"problems", "gaps", "_check_signoff_drc", "_check_alt_rtl",
                                 "_scalar", "_block", "harness_key_problems"}, "append") \
        + emitted("manifest.py", {"parse_row", "resolve_flow"}, "append")
    assert sorted(message_table("CLI-MSG-001")) == sorted(want)


def test_the_pycircuit_only_reasons_are_cli_msg_001s_derived_hdl_rows():
    """A view in another front end skips these stages, with these reasons (DES-SYN-001)."""
    text = MESSAGES.read_text()
    at = text.find("{#CLI-MSG-001}")
    block = re.search(r"```text ndf:normative\n(.*?)```", text[at:], re.S).group(1)
    rows = dict(line.split(" | ", 1)[1].split(": ", 1) for line in block.splitlines()
                if line.startswith("derived-hdl "))
    assert rows == load("design.py").PYCIRCUIT_ONLY


def test_harness_check_messages_are_cli_msg_002():
    want = [m for m in emitted("harness.py", {"cmd_check"}, "print")
            if not m.startswith("\n") and "problem(s)" not in m] \
        + emitted("manifest.py", {"stage_default", "default_problems"}, "append")
    assert sorted(message_table("CLI-MSG-002")) == sorted(want)


FRESH = REPO_ROOT / "docs" / "ndf-harness" / "20-behavior" / "freshness.md"


def _assigned(script: str, func: str, target: str) -> list[str]:
    """Every value `func` assigns to `target` that renders as a template."""
    src = (REPO_ROOT / "scripts" / script).read_text()
    out = []
    for fn in _ast.walk(_ast.parse(src)):
        if isinstance(fn, _ast.FunctionDef) and fn.name == func:
            for node in _ast.walk(fn):
                if isinstance(node, _ast.Assign) and any(
                        _ast.get_source_segment(src, t) == target for t in node.targets):
                    got = _render(node.value, src)
                    if got and got not in out:
                        out.append(got)
    return out


def test_every_freshness_why_is_stg_fresh_006():
    text = FRESH.read_text()
    at = text.find("{#STG-FRESH-006}")
    blocks = re.findall(r"```text ndf:normative\n(.*?)```", text[at:], re.S)
    rules = [line.split(" | ", 1)[1] for line in blocks[0].splitlines()[1:]]
    stray = [w for w in _assigned("harness.py", "freshness", 'row["why"]') if w not in rules]
    assert not stray, f"freshness() says {stray}, which STG-FRESH-006 does not list"
    claims = dict(line.split(None, 1) for line in blocks[1].splitlines())
    assert load("harness.py").FRESHNESS == claims


def flow_messages() -> list[str]:
    """CLI-MSG-003's extraction rule, applied to flow.sh."""
    src = (REPO_ROOT / "scripts" / "flow.sh").read_text()
    src = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("#"))
    out = []
    for call, first in re.findall(r'(?<![\w-])(die|warn) (?:\\\n\s*)?"((?:[^"\\\n]|\\.)*)', src):
        row = f"{call} | {first}"
        if first.strip() and row not in out:
            out.append(row)
    return out


def test_flow_sh_messages_are_cli_msg_003():
    text = MESSAGES.read_text()
    at = text.find("{#CLI-MSG-003}")
    block = re.search(r"```text ndf:normative\n(.*?)```", text[at:], re.S).group(1)
    assert block.splitlines()[1:] == flow_messages()


def test_the_signoff_drc_constants_are_the_clauses():
    DM = load("design.py")
    text = MESSAGES.read_text()
    splits = re.search(r"^SIGNOFF_DRC_SPLITS\s+(.*)$", text, re.M).group(1)
    assert DM.SIGNOFF_DRC_SPLITS == tuple({d.strip() for d in s.split(",")}
                                          for s in splits.split("|"))
    row = re.search(r"^SIGNOFF_DRC_ENGINES\s+(.*)$", text, re.M).group(1)
    engines = {deck.strip(): {e.strip() for e in rest.split(",")}
               for deck, rest in (part.split(":") for part in row.split("·"))}
    assert DM.SIGNOFF_DRC_ENGINES == engines
