#!/usr/bin/env python3
"""Compare every mapped NDF fact against the code that is supposed to implement it.

    scripts/ndf_surface.py                  # the whole surface as a markdown table (fir's)
    scripts/ndf_surface.py --design fir10ghz    # another design's map against its own tree
    scripts/ndf_surface.py --format tsv     # the same rows, tab-separated
    scripts/ndf_surface.py --coverage       # clause and code-symbol inventory only
    scripts/ndf_surface.py --verdict diverges   # one verdict class

`designs/<name>/ndf/` owns the numbers; `designs/<name>/hw/` implements them; nothing
compared the two, which is how eleven divergences — one against a `level=must`
clause — survived into every published area and cycle number (report F20).

This module is the comparison. It reads three things:

  * the NDF clause tree, parsed the way the format defines itself — `{#ID}`
    anchors, `<!-- ndf: k=v -->` metadata, ```` ```text ndf:normative ```` blocks;
  * `designs/<name>/tests/data/ndf_rtl_surface.yaml`, the map: which clause owns which
    fact, which code symbol implements it, and the verdict recorded last time;
  * the code itself — `designs/fir/hw/fir_params.py` and friends, imported,
    plus a path/symbol probe for structures that have no parameter at all.

A map names the tree it measures in its own `code:` block — `root:`, the import
root, and `module:`, the parameter module a row means when it names no other.
Both default to `fir`'s, which is the only design in this repository with a map
(TODO #66); a second design's map is compared against its own code and never
against fir's.

**The map carries no NDF numbers.** Every row names an extraction — a regex or a
row of a normative block — and the value is read out of the clause at run time.
A map that transcribed the numbers would be a third authority next to the
workbook and the v1 document, and would go stale in exactly the way this whole
exercise exists to catch. When a clause is edited so its extraction no longer
matches, that is an error, not a silent zero.

Verdicts, four of them, because three cannot tell "we looked and it agrees" from
"the NDF has not decided yet":

  agrees            the code value satisfies the clause under the row's relation
  diverges          the code value exists and contradicts the clause
  no-implementation nothing in the map's own code root implements the fact
  spec-tbd          the clause itself has no value yet (`⟨TBD⟩`, `default=TBD`)

`agrees` on a `relation: present` row means the named structure exists, nothing
more — behavioural conformance is the design's own VER-* clauses' job, not this
map's.

A map can also measure a PERFORMANCE model rather than an implementation (TODO
#150): its `code:` block says `json: <name>` instead of `root:`/`module:`, and the
constants are read out of the JSON the model prints about itself, passed as
`--code-json` — a model in C++ has no module to import, and the numbers that
count are the ones the built binary runs with, not its source text. Nested keys
flatten to the constant names a row uses, `{"rob": {"entries": 64}}` →
`ROB_ENTRIES`. Such a map also says `triage: symbols`: a model touches a handful
of a tree's clauses, so it does not owe a bucket for every clause in it, and owes
one instead for every parameter the model has — an untriaged parameter fails the
run, as an untriaged clause does under the default `triage: clauses`.

Owned by TODO #29; `designs/<name>/tests/test_ndf_surface.py` (#30) asserts the
same comparison, and `scripts/flow.sh`'s `params` stage runs that test.
"""
from __future__ import annotations

import argparse
import ast
import importlib
import operator
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
# The design a bare invocation measures; `--design` names another. The module
# constants below are its paths, and the library functions' defaults.
DEFAULT_DESIGN = "fir"
NDF_ROOT = REPO_ROOT / "designs" / DEFAULT_DESIGN / "ndf"
CODE_ROOT = REPO_ROOT / "designs" / DEFAULT_DESIGN / "hw"
MAP_PATH = REPO_ROOT / "designs" / DEFAULT_DESIGN / "tests" / "data" / "ndf_rtl_surface.yaml"

DEFAULT_MODULE = "fir_params"

AGREES = "agrees"
DIVERGES = "diverges"
NO_IMPL = "no-implementation"
SPEC_TBD = "spec-tbd"
VERDICTS = (AGREES, DIVERGES, NO_IMPL, SPEC_TBD)

CLAUSE_BUCKETS = ("fact", "subsumed", "behavioral", "hole", "meta")
SYMBOL_BUCKETS = ("fact", "unowned", "isa-owned", "derived")

# The format, as ndf/README.md defines it and review/tools/ndfcheck.py reads it.
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*$", re.M)
ANCHOR = re.compile(r"\{#([A-Za-z0-9][A-Za-z0-9._-]*)\}")
META = re.compile(r"<!--\s*ndf:(.*?)-->", re.S)
META_KV = re.compile(r"([a-z-]+)=([^\s]+)")
NORMATIVE = re.compile(r"```text\s+ndf:normative\n(.*?)```", re.S)
NUMBER = re.compile(r"\d+(?:\.\d+)?")
RANGE = re.compile(r"^(\d+)\s*[–—-]\s*(\d+)$")
MULT = re.compile(r"^(\d+)\s*[x×]\s*(\d+)$")
TBD = re.compile(r"^(?:tbd|⟨tbd[^⟩]*⟩)$", re.I)


class SurfaceError(Exception):
    """The map and the tree disagree about something the map cannot paper over."""


@dataclass(frozen=True)
class Range:
    low: float
    high: float

    def __contains__(self, value: float) -> bool:
        return self.low <= value <= self.high

    def __str__(self) -> str:
        return f"{_num(self.low)}–{_num(self.high)}"


@dataclass
class Clause:
    id: str
    path: str
    title: str
    meta: dict[str, str]
    body: str
    blocks: list[str] = field(default_factory=list)


def _num(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


# ------------------------------------------------------------------ the NDF

def load_clauses(ndf_root: Path = NDF_ROOT) -> dict[str, Clause]:
    """Every `{#ID}` clause in the tree, body trimmed at the next heading.

    Walks the directory rather than `git ls-files`, so a clause file that is
    written but not yet added still has to be triaged — the map is an inventory
    of the tree on disk. Duplicate ids keep the first occurrence;
    the tree has one today (`CUBE-ACC-001`, F16) and that is a linter's problem
    (TODO #33), not a reason for this to refuse to run.
    """
    clauses: dict[str, Clause] = {}
    ndf_root = Path(ndf_root).resolve()
    for path in sorted(ndf_root.rglob("*.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        # Relative to the repository when the tree is inside it, absolute when a
        # caller points this somewhere else; a clause path is for a reader to
        # follow, and refusing to run because it cannot be shortened is not.
        rel = (path.relative_to(REPO_ROOT).as_posix()
               if path.is_relative_to(REPO_ROOT) else path.as_posix())
        headings = list(HEADING.finditer(text))
        for index, heading in enumerate(headings):
            anchor = ANCHOR.search(heading.group(1))
            if anchor is None:
                continue
            start = heading.end()
            end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
            body = text[start:end]
            metadata = META.search(body)
            meta = dict(META_KV.findall(metadata.group(1))) if metadata else {}
            if metadata:
                body = body[metadata.end():]
            clause_id = anchor.group(1)
            clauses.setdefault(
                clause_id,
                Clause(
                    id=clause_id,
                    path=rel,
                    title=ANCHOR.sub("", heading.group(1)).strip(),
                    meta=meta,
                    body=body.strip(),
                    blocks=NORMATIVE.findall(body),
                ),
            )
    return clauses


def parse_value(raw: str) -> int | float | Range | str:
    """`"2"` → 2, `"16–32"` → Range, `"TBD"` → the string, prose → the string."""
    text = raw.strip().rstrip(".,;")
    if TBD.match(text):
        return "TBD"
    ranged = RANGE.match(text)
    if ranged:
        return Range(float(ranged.group(1)), float(ranged.group(2)))
    product = MULT.match(text)
    if product:                          # `2x20` — two banks of twenty entries
        return int(product.group(1)) * int(product.group(2))
    if re.fullmatch(r"\d+", text):
        return int(text)
    if re.fullmatch(r"\d+\.\d+", text):
        return float(text)
    return text


def extract(clause: Clause, spec: dict[str, Any]) -> int | float | Range | str:
    """Read this row's value out of the clause. Never out of the map."""
    if "regex" in spec:
        pattern = re.compile(spec["regex"], re.S)
        match = pattern.search(clause.body)
        if match is None:
            raise SurfaceError(
                f"{clause.id}: /{spec['regex']}/ no longer matches the clause "
                f"({clause.path}) — the clause moved, or the map did not"
            )
        return parse_value(match.group(1))
    if "block" in spec:
        want = spec["block"]["row"]
        nth = int(spec["block"].get("nth", 0))
        for block in clause.blocks:
            for line in block.splitlines():
                if not line.strip().startswith(want):
                    continue
                rest = line.strip()[len(want):]
                numbers = NUMBER.findall(rest)
                if len(numbers) <= nth:
                    raise SurfaceError(
                        f"{clause.id}: normative row {want!r} has "
                        f"{len(numbers)} numbers, the map wants #{nth}"
                    )
                return parse_value(numbers[nth])
        raise SurfaceError(
            f"{clause.id}: no ndf:normative row starts with {want!r} "
            f"({clause.path})"
        )
    raise SurfaceError(f"{clause.id}: row has neither `regex` nor `block`")


# ----------------------------------------------------------------- the code

def code_config(surface: dict[str, Any] | None) -> tuple[Path, str]:
    """`(import root, default module)` for one map — the default's unless it says.

    A map measures its own design's code, so the root it imports from and the
    parameter module a row means when it names no other belong to the map and
    not to this file. A map written before the `code:` block existed omits it
    (TODO #66), which is why a missing block falls back rather than erroring.
    """
    block = (surface or {}).get("code") or {}
    root = block.get("root")
    return (
        (REPO_ROOT / root) if root else CODE_ROOT,
        block.get("json") or block.get("module", DEFAULT_MODULE),
    )


def json_module(surface: dict[str, Any] | None) -> str | None:
    """The module name a `code: {json: ...}` map reads its constants under."""
    return ((surface or {}).get("code") or {}).get("json")


_MODULES: dict[tuple[str, str], Any] = {}


_JSON: dict[str, dict[str, Any]] = {}


def load_json_constants(name: str, path: Path) -> dict[str, Any]:
    """Register the JSON at `path` as the constants of module `name`.

    `{"rob": {"entries": 64}}` becomes `ROB_ENTRIES = 64`. Booleans are not
    numbers a clause states, and are left out as `module_constants` leaves out
    everything that is not an int or a float.
    """
    def flatten(prefix: str, value: Any) -> None:
        if isinstance(value, dict):
            for key, inner in value.items():
                flatten(f"{prefix}_{key}" if prefix else str(key), inner)
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            constants[re.sub(r"[^A-Z0-9_]", "_", prefix.upper())] = value

    constants: dict[str, Any] = {}
    flatten("", json.loads(Path(path).read_text(encoding="utf-8")))
    _JSON[name] = constants
    return constants


def load_module(name: str, root: Path | None = None) -> Any:
    """Import `name` out of `root` — two designs' modules cached apart.

    The cache is keyed on the root as well as the name because two designs may
    each declare a `parameters` module and they are not the same module.
    """
    root = root or CODE_ROOT
    key = (str(root), name)
    if key not in _MODULES:
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        _MODULES[key] = importlib.import_module(name)
    return _MODULES[key]


def module_constants(name: str, root: Path | None = None) -> dict[str, Any]:
    if name in _JSON:
        return dict(_JSON[name])
    module = load_module(name, root)
    return {
        key: value
        for key, value in vars(module).items()
        if re.fullmatch(r"[A-Z][A-Z0-9_]*", key) and isinstance(value, (int, float))
    }


MISSING = object()

_BINARY_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod, ast.Pow: operator.pow,
}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def eval_arith(expr: str, names: dict[str, Any]) -> Any:
    """Evaluate a map row's `expr:` -- arithmetic over the module's constants.

    Only numbers, the constants in `names`, `+ - * / // % **`, unary `+`/`-`
    and parentheses are accepted; anything else (calls, attributes,
    subscripts, comprehensions) is a ValueError, so a map can never run code.
    A name the module lacks raises NameError, as `eval` did.
    """
    def walk(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.Name):
            if node.id not in names:
                raise NameError(node.id)
            return names[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPS:
            return _BINARY_OPS[type(node.op)](walk(node.left), walk(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
            return _UNARY_OPS[type(node.op)](walk(node.operand))
        raise ValueError(f"expr {expr!r}: {type(node).__name__} is not allowed "
                         "(numbers, constants, + - * / // % ** and parentheses only)")
    return walk(ast.parse(str(expr), mode="eval"))


def resolve_code(spec: dict[str, Any], code_root: Path | None = None,
                 default_module: str = DEFAULT_MODULE) -> tuple[str, Any]:
    """(what the row points at, its value) — MISSING when the code has none."""
    code_root = code_root or CODE_ROOT
    if "probe" in spec:
        probe = spec["probe"]
        return (probe.get("label", "probe"), probe_code(probe, code_root))
    module = spec.get("module", default_module)
    if "expr" in spec:
        # Evaluated (arithmetic only, see eval_arith) against that module's
        # constants and nothing else, so a row can compare a fact the code
        # spells as arithmetic — the BG capacity is banks x depth x width,
        # not a constant anyone wrote down.
        namespace = module_constants(module, code_root)
        try:
            return (f"{module}: {spec['expr']}", eval_arith(spec["expr"], namespace))
        except NameError:
            return (f"{module}: {spec['expr']}", MISSING)
    symbol = spec["symbol"]
    constants = module_constants(module, code_root)
    return (f"{module}.{symbol}", constants.get(symbol, MISSING))


def symbols_of(row: dict[str, Any], module: str = DEFAULT_MODULE,
               default_module: str = DEFAULT_MODULE) -> set[str]:
    """The constants of `module` this row compares — none, for a probe row."""
    spec = row["code"]
    if "probe" in spec or spec.get("module", default_module) != module:
        return set()
    if "expr" in spec:
        return set(re.findall(r"[A-Z][A-Z0-9_]*", spec["expr"]))
    return {spec["symbol"]}


def probe_code(probe: dict[str, Any], code_root: Path | None = None) -> list[str]:
    """Where an implementation would show up if it existed. Empty = absent.

    `paths` are globs that must resolve to a file; `symbols` are whole words
    grepped inside `within` (default: every module under the code root). `root`
    is `code` — the map's own code root, `designs/fir/hw/` unless it says otherwise —
    or `repo`, which is how the `VER-*` rows ask whether any verification
    artifact in the tree cites their clause id.
    """
    root = REPO_ROOT if probe.get("root") == "repo" else (code_root or CODE_ROOT)
    hits: list[str] = []
    for pattern in probe.get("paths", []):
        for found in sorted(root.glob(pattern)):
            hits.append(found.relative_to(REPO_ROOT).as_posix())
    symbols = probe.get("symbols", [])
    if symbols:
        wanted = re.compile(r"\b(" + "|".join(re.escape(s) for s in symbols) + r")\b")
        sources: list[Path] = []
        for pattern in probe.get("within", ["**/*.py"]):
            sources.extend(sorted(p for p in root.glob(pattern) if p.is_file()))
        for source in sources:
            text = code_only(source)
            match = wanted.search(text)
            if match:
                hits.append(f"{source.relative_to(REPO_ROOT).as_posix()}:{match.group(1)}")
    return hits


def code_only(source: Path) -> str:
    """`source` with comments and string literals removed, for a symbol probe.

    A probe asks whether an implementation *exists*, so it must read code and not
    prose. Grepping the whole file gets that backwards in a specific and recurring
    way: a docstring that explains why a mechanism is absent names the very symbols
    the probe looks for, so documenting an absence manufactures a presence. That has
    now happened three times (TODO #32) -- twice on `IQ-CAP-001`, where a dead
    `SCALAR_DATA_W` import made a tag-only queue look data-capturing, and once on
    `IQ-LS-001`, where a docstring saying "`AGE_W` is no longer needed" was read as
    an age-ordered select.

    Comments and strings are dropped; identifiers, attribute names and keywords are
    kept. Non-Python sources, and any file that will not tokenise, fall back to the
    raw text -- a probe that cannot parse is better than a probe that silently
    matches nothing.
    """
    text = source.read_text(encoding="utf-8", errors="replace")
    if source.suffix != ".py":
        return text
    try:
        import io as _io
        import tokenize as _tokenize
        kept: list[str] = []
        for tok in _tokenize.generate_tokens(_io.StringIO(text).readline):
            if tok.type in (_tokenize.COMMENT, _tokenize.STRING):
                continue
            kept.append(tok.string)
        return "\n".join(kept)
    except (SyntaxError, _tokenize.TokenError, IndentationError, ValueError):
        return text


# ------------------------------------------------------------- the comparison

@dataclass
class Result:
    row: dict[str, Any]
    clause: Clause
    ndf_value: Any
    code_ref: str
    code_value: Any
    verdict: str

    @property
    def id(self) -> str:
        return self.row["id"]

    @property
    def recorded(self) -> str:
        return self.row["verdict"]

    def ndf_text(self) -> str:
        return str(self.ndf_value)

    def code_text(self) -> str:
        if self.row["relation"] in ("present", "absent"):
            return f"{len(self.code_value)} hit(s)" if self.code_value else "absent"
        if self.code_value is MISSING:
            return "absent"
        if isinstance(self.code_value, (int, float)):
            return _num(self.code_value)
        return str(self.code_value)


def compare(ndf_value: Any, relation: str, code_value: Any) -> str:
    if ndf_value == "TBD":
        return SPEC_TBD
    if relation == "present":
        return AGREES if code_value else NO_IMPL
    if relation == "absent":
        return DIVERGES if code_value else AGREES
    if isinstance(ndf_value, str):
        raise SurfaceError(
            f"extracted {ndf_value!r} is prose, which only `present` and "
            f"`absent` rows may compare — not `{relation}`"
        )
    if code_value is MISSING:
        return NO_IMPL
    if relation == "eq":
        return AGREES if code_value == ndf_value else DIVERGES
    if relation == "le":
        return AGREES if code_value <= ndf_value else DIVERGES
    if relation == "ge":
        return AGREES if code_value >= ndf_value else DIVERGES
    if relation == "within":
        if not isinstance(ndf_value, Range):
            raise SurfaceError(f"relation `within` needs a range, got {ndf_value!r}")
        return AGREES if code_value in ndf_value else DIVERGES
    raise SurfaceError(f"unknown relation {relation!r}")


def load_map(path: Path = MAP_PATH) -> dict[str, Any]:
    """The map, with its own vocabulary checked — a typo'd bucket is a hole."""
    surface = yaml.safe_load(path.read_text(encoding="utf-8"))
    root, _ = code_config(surface)
    if surface.get("triage", "clauses") not in ("clauses", "symbols"):
        raise SurfaceError(f"{path}: unknown triage {surface['triage']!r}")
    surface.setdefault("clauses", {})
    if json_module(surface) is None and not root.is_dir():
        raise SurfaceError(
            f"{path}: its code root {root} does not exist — a map that cannot "
            f"import the code it measures compares against nothing"
        )
    for row in surface["facts"]:
        if row["verdict"] not in VERDICTS:
            raise SurfaceError(f"{row['id']}: unknown verdict {row['verdict']!r}")
    for cid, bucket in surface["clauses"].items():
        name = bucket["bucket"] if isinstance(bucket, dict) else bucket
        if name not in CLAUSE_BUCKETS:
            raise SurfaceError(f"{cid}: unknown clause bucket {name!r}")
    for module, symbols in surface["code_symbols"].items():
        for symbol, bucket in symbols.items():
            if bucket not in SYMBOL_BUCKETS:
                raise SurfaceError(
                    f"{module}.{symbol}: unknown symbol bucket {bucket!r}"
                )
    return surface


def evaluate(surface: dict[str, Any] | None = None,
             clauses: dict[str, Clause] | None = None) -> list[Result]:
    surface = surface if surface is not None else load_map()
    clauses = clauses if clauses is not None else load_clauses()
    code_root, default_module = code_config(surface)
    results: list[Result] = []
    for row in surface["facts"]:
        clause = clauses.get(row["clause"])
        if clause is None:
            raise SurfaceError(f"{row['id']}: no clause {row['clause']} in the NDF")
        ndf_value = extract(clause, row["ndf"])
        code_ref, code_value = resolve_code(row["code"], code_root, default_module)
        verdict = compare(ndf_value, row["relation"], code_value)
        results.append(Result(row, clause, ndf_value, code_ref, code_value, verdict))
    return results


# --------------------------------------------------------------- the reports

def coverage(surface: dict[str, Any] | None = None,
             clauses: dict[str, Clause] | None = None) -> dict[str, Any]:
    """Both directions: clauses with no code row, code symbols with no clause."""
    surface = surface if surface is not None else load_map()
    clauses = clauses if clauses is not None else load_clauses()
    code_root, default_module = code_config(surface)
    triaged = surface["clauses"]
    mapped: set[str] = set()
    for row in surface["facts"]:
        mapped.add(row["clause"])
        mapped.update(row.get("corroborates", []))
    symbols: dict[str, set[str]] = {}
    for module in surface["code_symbols"]:
        symbols[module] = set().union(
            *(symbols_of(row, module, default_module) for row in surface["facts"])
        )
    declared = {
        module: set(module_constants(module, code_root))
        for module in surface["code_symbols"]
    }
    return {
        "clauses_in_tree": set(clauses),
        "clauses_triaged": set(triaged),
        "clauses_bucketed": {
            bucket: sorted(cid for cid, b in triaged.items() if _bucket(b) == bucket)
            for bucket in CLAUSE_BUCKETS
        },
        "clauses_mapped": mapped,
        "symbols_declared": declared,
        "symbols_triaged": {m: set(t) for m, t in surface["code_symbols"].items()},
        "symbols_mapped": symbols,
    }


def _bucket(value: Any) -> str:
    return value["bucket"] if isinstance(value, dict) else value


def render(results: list[Result], fmt: str) -> str:
    columns = ("row", "clause", "fact", "NDF value", "code", "code value", "verdict")
    rows = [
        (
            r.id,
            r.clause.id,
            r.row["fact"],
            r.ndf_text(),
            r.code_ref,
            r.code_text(),
            r.verdict,
        )
        for r in results
    ]
    if fmt == "tsv":
        return "\n".join(["\t".join(columns)] + ["\t".join(row) for row in rows])
    mark = {AGREES: "✅", DIVERGES: "❌", NO_IMPL: "⬛", SPEC_TBD: "⚠️"}
    out = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    for row in rows:
        cells = list(row)
        cells[-1] = f"{mark[cells[-1]]} {cells[-1]}"
        out.append("| " + " | ".join(cell.replace("|", "\\|") for cell in cells) + " |")
    return "\n".join(out)


def untriaged_symbols(cov: dict[str, Any]) -> list[str]:
    return sorted(
        f"{module}.{symbol}"
        for module, declared in cov["symbols_declared"].items()
        for symbol in declared - cov["symbols_triaged"].get(module, set())
    )


def owed(surface: dict[str, Any], cov: dict[str, Any]) -> list[str]:
    """What the map's own triage rule says is missing from it."""
    if surface.get("triage", "clauses") == "symbols":
        return untriaged_symbols(cov)
    return sorted(cov["clauses_in_tree"] - cov["clauses_triaged"])


def summarise(results: list[Result], cov: dict[str, Any],
              map_path: Path | None = None, triage: str = "clauses") -> str:
    counts = {v: sum(1 for r in results if r.verdict == v) for v in VERDICTS}
    stale = [r for r in results if r.verdict != r.recorded]
    lines = [
        f"{len(results)} mapped facts: "
        + ", ".join(f"{counts[v]} {v}" for v in VERDICTS),
        f"{len(cov['clauses_in_tree'])} clauses in the tree, "
        + (f"{len(cov['clauses_mapped'])} compared" if triage == "symbols" else ", ".join(
            f"{len(ids)} {bucket}" for bucket, ids in cov["clauses_bucketed"].items()
        )),
    ]
    for module, declared in sorted(cov["symbols_declared"].items()):
        triaged = cov["symbols_triaged"].get(module, set())
        lines.append(
            f"{module}: {len(declared)} constants, "
            f"{len(cov['symbols_mapped'].get(module, set()))} compared, "
            f"{len(declared - triaged)} untriaged"
        )
    if triage == "symbols":
        missing = untriaged_symbols(cov)
        if missing:
            lines.append(f"UNTRIAGED parameters: {', '.join(missing)}")
            lines.append(
                f"  each needs a bucket under code_symbols in {map_path or 'the surface map'}, "
                f"one of {' | '.join(SYMBOL_BUCKETS)}"
            )
    untriaged = cov["clauses_in_tree"] - cov["clauses_triaged"]
    if untriaged and triage == "clauses":
        lines.append(f"UNTRIAGED clauses: {', '.join(sorted(untriaged))}")
        # The bare ID is not something a reader can act on: it does not say
        # that the fix is a row in the map, nor that the row is a triage claim
        # the clause's author owes, nor what the choices are.
        lines.append(
            f"  each needs a row in {map_path or 'the surface map'}, bucketed as one of "
            f"{' | '.join(CLAUSE_BUCKETS)}; the clause's author owes it"
        )
    if stale:
        lines.append(
            "map is stale for: "
            + ", ".join(f"{r.id} ({r.recorded}→{r.verdict})" for r in stale)
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--format", choices=("md", "tsv"), default="md")
    parser.add_argument("--verdict", choices=VERDICTS, help="only this verdict class")
    parser.add_argument("--coverage", action="store_true", help="inventory only")
    parser.add_argument("--quiet", action="store_true", help="table only, no summary")
    # The map and the tree it measures both move with the design. `--design`
    # names both by the canonical shape every design's paths follow (fir when
    # absent); `--map`/`--ndf` override either, so the flow's `params` stage can
    # name a design's own map instead of measuring one design's clauses against
    # another's code (#60). The remaining half of that — which code root the map
    # imports — is the map's own `code:` block, so naming the map is enough to
    # name the design (#66).
    parser.add_argument("--design", default=DEFAULT_DESIGN, metavar="NAME",
                        help=f"the design whose map and tree to compare (default: {DEFAULT_DESIGN})")
    parser.add_argument("--map", type=Path,
                        help="the clause-to-code map "
                             "(default: designs/<design>/tests/data/ndf_rtl_surface.yaml)")
    parser.add_argument("--ndf", type=Path,
                        help="the NDF tree the map refers to (default: designs/<design>/ndf)")
    # The whole table, every verdict, to a file — whatever this invocation prints.
    # It is what gives the flow's `params` stage an artifact: a box in the report
    # figure, a stamp `--reuse` can read, and a run-to-run record of how much was
    # compared, which a summary line on the console is not (TODO #112).
    # The constants of a `code: {json: ...}` map — a performance model's own
    # account of the parameters it runs with (TODO #150).
    parser.add_argument("--code-json", type=Path, metavar="PATH",
                        help="the JSON a `code: {json: ...}` map reads its constants from")
    parser.add_argument("--tsv", type=Path, metavar="PATH",
                        help="also write the full table, as tsv, to PATH")
    args = parser.parse_args(argv)
    design_root = REPO_ROOT / "designs" / args.design
    if args.map is None:
        args.map = design_root / "tests" / "data" / "ndf_rtl_surface.yaml"
    if args.ndf is None:
        args.ndf = design_root / "ndf"

    if not args.map.is_file():
        print(f"ndf_surface: no surface map at {args.map}", file=sys.stderr)
        return 2
    surface = load_map(args.map)
    clauses = load_clauses(args.ndf)
    if json_module(surface) is not None:
        if args.code_json is None or not args.code_json.is_file():
            print(f"ndf_surface: {args.map} reads its constants from JSON, and "
                  f"--code-json names no file ({args.code_json})", file=sys.stderr)
            return 2
        load_json_constants(json_module(surface), args.code_json)
    elif args.code_json is not None:
        print(f"ndf_surface: --code-json given, but {args.map} imports a module",
              file=sys.stderr)
        return 2
    try:
        results = evaluate(surface, clauses)
    except SurfaceError as error:
        print(f"ndf_surface: {error}", file=sys.stderr)
        return 2
    cov = coverage(surface, clauses)
    if args.tsv:
        args.tsv.parent.mkdir(parents=True, exist_ok=True)
        args.tsv.write_text(render(results, "tsv") + "\n")
    if not args.coverage:
        shown = [r for r in results if args.verdict in (None, r.verdict)]
        print(render(shown, args.format))
        if not args.quiet:
            print()
    if not args.quiet:
        print(summarise(results, cov, args.map, surface.get("triage", "clauses")))
    stale = [r for r in results if r.verdict != r.recorded]
    return 1 if (stale or owed(surface, cov)) else 0


if __name__ == "__main__":
    raise SystemExit(main())
