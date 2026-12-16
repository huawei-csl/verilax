"""The hardware's numbers, read out of the Spire source — host Python, not hardware.

`data/ndf_rtl_surface.yaml` (the `params` stage) compares each constant here
with the value read out of the clause that owns it. Unlike jpegdec's params
module, nothing here is restated by hand: every value is read from
`designs/h264/hw-spire/` (and the clock from `design.yaml`) when this module is
imported, so the map compares a clause with the hardware itself and there is no
third copy to drift.

The source is parsed, never imported: Spire elaborates by running Python, and
this must load in the plain environment the `params` stage runs in, without
Spire. What is read:

* a port's width, from the `IORecord` a class builds (`Bool()` is 1 bit);
* a memory's depth and word width, from the `RamPrimitive` / `MemoryPrimitive`
  call that names it;
* a module's top-level constant, evaluated from its own literals and the
  constants above it (`LB_BITS = sum(...)` over `LB_WORD`).

A source edited so that one of these is no longer found raises here, and the
`params` stage fails on the import rather than comparing against nothing.
"""

from __future__ import annotations

import ast
from pathlib import Path

import yaml

DESIGN = Path(__file__).resolve().parents[1]
HW = DESIGN / "hw-spire"

_SAFE = {"__builtins__": {"sum": sum, "range": range, "len": len}}


def _tree(name: str) -> ast.Module:
    return ast.parse((HW / name).read_text(encoding="utf-8"))


def _constants(name: str) -> dict[str, object]:
    """A module's top-level assignments that evaluate from literals and each other."""
    env: dict[str, object] = {}
    for node in _tree(name).body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        try:
            value = eval(compile(ast.Expression(node.value), name, "eval"), _SAFE, dict(env))
        except Exception:                      # a call into Spire, an import: not a constant
            continue
        if isinstance(target, ast.Name):
            env[target.id] = value
        elif isinstance(target, ast.Tuple) and isinstance(value, tuple) \
                and len(target.elts) == len(value):
            for elt, v in zip(target.elts, value):
                if isinstance(elt, ast.Name):
                    env[elt.id] = v
    return env


def _width(call: ast.AST, env: dict[str, object]) -> int:
    """`UInt(w)` / `SInt(w)` -> w, `Bool()` -> 1, inside `Input(...)` / `Output(...)` or bare."""
    if isinstance(call, ast.Call) and getattr(call.func, "id", "") in ("Input", "Output"):
        call = call.args[0]
    assert isinstance(call, ast.Call), ast.dump(call)
    kind = getattr(call.func, "id", "")
    if kind == "Bool":
        return 1
    if kind in ("UInt", "SInt"):
        return int(eval(compile(ast.Expression(call.args[0]), "<width>", "eval"), _SAFE, dict(env)))
    raise ValueError(f"not a width: {ast.dump(call)}")


def ports(name: str, cls: str) -> dict[str, int]:
    """The widths of the `IORecord` class `cls` of module `name` builds, by port."""
    env = _constants(name)
    for node in ast.walk(_tree(name)):
        if isinstance(node, ast.ClassDef) and node.name == cls:
            for call in ast.walk(node):
                if isinstance(call, ast.Call) and getattr(call.func, "id", "") == "IORecord":
                    return {kw.arg: _width(kw.value, env) for kw in call.keywords}
    raise LookupError(f"{name}: class {cls} builds no IORecord")


def memory(name: str, mem: str) -> tuple[int, int]:
    """(depth, word width) of the memory primitive `mem` that module `name` builds."""
    env = _constants(name)
    for call in ast.walk(_tree(name)):
        if not (isinstance(call, ast.Call)
                and getattr(call.func, "id", "") in ("RamPrimitive", "MemoryPrimitive")):
            continue
        kws = {kw.arg: kw.value for kw in call.keywords}
        if isinstance(kws.get("name"), ast.Constant) and kws["name"].value == mem:
            word = call.args[0]
            depth = eval(compile(ast.Expression(kws["depth"]), name, "eval"), _SAFE, dict(env))
            try:
                width = _width(word, env)
            except Exception:                  # UInt(width(SPS_WORD)): a helper's sum
                width = -1
            return int(depth), width
    raise LookupError(f"{name}: no memory named {mem!r}")


# ------------------------------------------------------------------ IO-SIG-002
# The top's ports, by name. Spire adds `clk` and `rst` itself (design.yaml's
# `rtl-spire: reset: sync`), one bit each.
_TOP = ports("h264_top.py", "H264Top")
for _port, _w in _TOP.items():
    globals()[f"TOP_{_port.upper()}_W"] = _w
TOP_PORT_BITS = sum(_TOP.values()) + 2

# ------------------------------------------------------------------ ARCH-MEM-002
LB_INTRA_DEPTH, LB_INTRA_WIDTH = memory("intra.py", "lb_intra")
LB_DBF_DEPTH, LB_DBF_WIDTH = memory("dbf.py", "lb_dbf")
LB_INFO_DEPTH, LB_INFO_WIDTH = memory("ctx.py", "lb_info")

# ------------------------------------------------------------------ ARCH-CTX-001
_CTX = _constants("ctx.py")
_LB_FIELDS = dict(_CTX["LB_WORD"])
CTX_LB_BITS = _CTX["LB_BITS"]                  # the entry's fields, before padding
CTX_MVX_W = _LB_FIELDS["mvx0"]                 # a kept vector's horizontal component
CTX_MVY_W = _LB_FIELDS["mvy0"]                 # ... and its vertical

# ------------------------------------------------------------------ ARCH-PS-001
SPS_ENTRIES = memory("ps.py", "sps_mem")[0]
PPS_ENTRIES = memory("ps.py", "pps_mem")[0]

# ------------------------------------------------------------------ ARCH-DPB-001, ARCH-FS-001
_DPB = _constants("dpb.py")
DPB_SLOTS = _DPB["SLOTS"]                      # reference frames kept
DPB_STORES = _DPB["STORES"]                    # frame stores
DPB_MARK_ENTRIES = memory("dpb.py", "dpb_mark_mem")[0]
DPB_MOD_ENTRIES = memory("dpb.py", "dpb_mod_mem")[0]

# ------------------------------------------------------------------ ARCH-PARSE-001
BITREADER_WIN_W = ports("bitreader.py", "BitReader")["win"]
EXPG_WIN_W = ports("codes.py", "ExpGolomb")["win"]
COEFF_TOKEN_WIN_W = ports("codes.py", "CoeffToken")["win"]
LEVEL_WIN_W = ports("codes.py", "Level")["win"]
TOTAL_ZEROS_WIN_W = ports("codes.py", "TotalZeros")["win"]
RUN_BEFORE_WIN_W = ports("codes.py", "RunBefore")["win"]

# ------------------------------------------------------------------ CON-TIME-001
# No designs/h264/pnr/constraint.sdc yet: synth.sh reads design.yaml's clock-ns.
CLOCK_PS = round(1000 * float(yaml.safe_load((DESIGN / "design.yaml").read_text())["clock-ns"]))

del _port, _w
