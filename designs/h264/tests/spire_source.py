"""A Spire module's constants, read out of its source — without Spire.

Spire elaborates by running Python, so a hardware module of `../hw-spire/`
imports Spire on its first line and cannot be imported where Spire is not
installed: the plain environment of the `params` stage and of the Verilator
harness (h264_sim.py). What those need of a module is its constants — the
token numbers, the field lists, the sizes — and those are literals in the
source. This evaluates a module's top-level assignments from its own literals
and the constants above them, and skips the rest (an import, a call into
Spire): `T_SLICE, ... = range(15)`, `LB_BITS = sum(w for _, w in LB_WORD)`.
"""

from __future__ import annotations

import ast
import types
from functools import cache
from pathlib import Path

HW = Path(__file__).resolve().parents[1] / "hw-spire"
SAFE = {"__builtins__": {"sum": sum, "range": range, "len": len, "enumerate": enumerate,
                         "list": list, "tuple": tuple, "dict": dict, "zip": zip}}


@cache
def tree(name: str) -> ast.Module:
    return ast.parse((HW / name).read_text(encoding="utf-8"))


def evaluate(node: ast.AST, env: dict, name: str = "<expr>"):
    return eval(compile(ast.Expression(node), name, "eval"), SAFE, dict(env))


@cache
def constants(name: str) -> dict[str, object]:
    """The top-level assignments of hw-spire/`name` that evaluate from literals and each other."""
    env: dict[str, object] = {}
    for node in tree(name).body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        try:
            value = evaluate(node.value, env, name)
        except Exception:                      # a call into Spire, an import: not a constant
            continue
        if isinstance(target, ast.Name):
            env[target.id] = value
        elif isinstance(target, ast.Tuple):
            try:
                values = list(value)
            except TypeError:
                continue
            if len(values) == len(target.elts):
                for elt, v in zip(target.elts, values):
                    if isinstance(elt, ast.Name):
                        env[elt.id] = v
    return env


def namespace(name: str) -> types.SimpleNamespace:
    """`constants(name)` as attributes: what `import <module> as X` gives of its constants."""
    return types.SimpleNamespace(**constants(name))
