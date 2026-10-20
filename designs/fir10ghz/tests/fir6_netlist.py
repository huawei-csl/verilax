"""Read facts out of the generated Verilog.

`designs/fir10ghz/build/fir6_top.v` is what `gen-rtl.sh` writes and what `yosys`
elaborates, so the structural clauses — IO-SIG-001's port list, ARCH-BLOCK-001's
cell count, CON-RES-001's flip-flops — are checkable there and only there. A
count taken from the pyCircuit source would confirm the generator agrees with
itself.
"""

from __future__ import annotations

import re
from pathlib import Path

# The design's own build root, derived from this file's place in the design
# tree rather than written out: designs/fir10ghz/tests/ -> designs/fir10ghz/build/. It is
# what `build:` in designs/fir10ghz/design.yaml names, and deriving it here is what
# keeps the two from drifting when a design is renamed or moved.
BUILD = Path(__file__).resolve().parents[1] / "build"
VERILOG = BUILD / "fir6_top.v"

_MODULE = re.compile(r"^module\s+(\w+)\s*\((.*?)\);", re.S | re.M)
_PORT = re.compile(r"(input|output)\s+(?:\[(\d+):(\d+)\]\s+)?(\w+)")


def source() -> str:
    return VERILOG.read_text()


def module_body(name: str) -> str:
    """Everything from `module <name>` to the next module, or to the end."""
    text = source()
    start = text.index(f"module {name}")
    rest = text[start + 1:]
    following = re.search(r"^module\s+\w+", rest, re.M)
    return rest[:following.start()] if following else rest


def verilog_ports(module: str) -> dict[str, tuple[str, int]]:
    """`{name: (direction, width)}` for one module's port list."""
    header = {m.group(1): m.group(2) for m in _MODULE.finditer(source())}
    return {name: (direction, int(hi) - int(lo) + 1 if hi else 1)
            for direction, hi, lo, name in _PORT.findall(header[module])}


_CELL_INST = re.compile(r"^(mac_cell\w*)\s+(cell\d+)\s*\(", re.M)


def cell_instances() -> list[tuple[str, str]]:
    """`[(module, instance)]` for every cell the top level instantiates.

    One helper rather than a literal `mac_cell` in each test, because
    PRM-ACCW-001's two options differ in exactly this: under the tapered default
    the six cells take five width shapes and each carries its own module name
    (`mac_cell_w18_17`), under the uniform explore point there is one module
    instantiated six times. ARCH-BLOCK-001 requires the cells be identical in
    composition, not that they share a symbol, so a test that asserts the symbol
    is asserting more than the clause.

    The instance names — `cell0` … `cell5` — are the same under both, and they
    are what carries the chain order DEF-CELL-001 numbers.
    """
    return [(m.group(1), m.group(2)) for m in _CELL_INST.finditer(source())]


def cell_port(module: str, key: str) -> str:
    """The port name cell module `module` gives signal `key`.

    `mac_cell()` prefixes every port with the module's own name, so the width
    shape is visible at the instantiation as well as in the module header.
    """
    return f"{module}_{key}"


def register_widths(module: str) -> list[int]:
    """The width of every `pyc_reg` instantiated directly in `module`.

    `pyc_reg` is the only sequential primitive pycc emits for this design, so
    this is the flip-flop inventory CON-RES-001 counts.
    """
    return [int(w) for w in
            re.findall(r"pyc_reg #\(\.WIDTH\((\d+)\)\)", module_body(module))]
