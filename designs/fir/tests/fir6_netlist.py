"""Read facts out of the generated Verilog.

`designs/fir/build/fir6_top.v` is what `gen-rtl.sh` writes and what `yosys`
elaborates, so the structural clauses — IO-SIG-001's port list, ARCH-BLOCK-001's
cell count, CON-RES-001's flip-flops — are checkable there and only there. A
count taken from the pyCircuit source would confirm the generator agrees with
itself.
"""

from __future__ import annotations

import re
from pathlib import Path

# The design's own build root, derived from this file's place in the design
# tree rather than written out: designs/fir/tests/ -> designs/fir/build/. It is
# what `build:` in designs/fir/design.yaml names, and deriving it here is what
# keeps the two from drifting when a design is renamed or moved.
BUILD = Path(__file__).resolve().parents[1] / "build"
VERILOG = BUILD / "fir6_top.v"

# The three modules a test names, as pyCircuit 6 emits them: `ac_<file>_<Module>`
# for a design module, and `fir6_top` for the wrapper `gen-rtl.sh` puts around
# them to give the ports IO-SIG-001's names. The wrapper is wiring only, so
# every structural clause except the port list is read in `ROOT`.
WRAPPER = "fir6_top"
ROOT = "ac_fir6_top_Fir6Top"
CELL = "ac_mac_cell_MacCell"

_DECL = re.compile(r"^\s*(input|output)\s+wire\s+(?:\[(\d+):(\d+)\]\s+)?(\w+)\s*;", re.M)
_REG_INST = re.compile(r"^\s*(dffe?_\w+)\s*(?:#\s*\((?:[^()]|\([^()]*\))*\))?\s*pyc_instance_(\w+)\s*\(", re.M)


def source() -> str:
    return VERILOG.read_text()


def module_body(name: str) -> str:
    """Everything from `module <name> (` to its `endmodule`."""
    text = source()
    start = re.search(rf"^module\s+{re.escape(name)}\s*\(", text, re.M)
    if start is None:
        raise KeyError(f"no module {name} in {VERILOG}")
    end = text.index("endmodule", start.end())
    return text[start.start():end]


def verilog_ports(module: str) -> dict[str, tuple[str, int]]:
    """`{name: (direction, width)}` for one module's port declarations."""
    return {name: (direction, int(hi) - int(lo) + 1 if hi else 1)
            for direction, hi, lo, name in _DECL.findall(module_body(module))}


_CELL_INST = re.compile(rf"^\s*({CELL})\s+pyc_instance_(cell\d+)\s*\(", re.M)


def cell_instances() -> list[tuple[str, str]]:
    """`[(module, instance)]` for every cell the design's root instantiates.

    The instance names — `cell0` … `cell5` — carry the chain order DEF-CELL-001
    numbers; `fir6_top.py` binds each cell to that name, and pyCircuit names the
    instance `pyc_instance_<name>`.
    """
    return [(m.group(1), m.group(2)) for m in _CELL_INST.finditer(module_body(ROOT))]


def cell_connections(key: str) -> list[str]:
    """What each cell instance in `ROOT` ties its port `key` to, in source order."""
    return re.findall(rf"\.{re.escape(key)}\((\w+)\)",
                      "".join(m for m in _cell_blocks()))


def _cell_blocks() -> list[str]:
    body = module_body(ROOT)
    return [body[m.start():body.index(");", m.end())]
            for m in _CELL_INST.finditer(body)]


def register_widths(module: str) -> list[int]:
    """The width of every register instantiated directly in `module`.

    pyCircuit 6 lowers each state variable to one `dff`/`dffe` storage child,
    which sv2v specialises per payload type (`dff_84278`, …); the width is the
    specialisation's `d` port. This is the flip-flop inventory CON-RES-001
    counts.
    """
    widths = {}
    out = []
    for prim, _inst in _REG_INST.findall(module_body(module)):
        if prim not in widths:
            widths[prim] = verilog_ports(prim)["d"][1]
        out.append(widths[prim])
    return out
