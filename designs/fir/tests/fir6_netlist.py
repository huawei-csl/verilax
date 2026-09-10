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


def register_widths(module: str) -> list[int]:
    """The width of every `pyc_reg` instantiated directly in `module`.

    `pyc_reg` is the only sequential primitive pycc emits for this design, so
    this is the flip-flop inventory CON-RES-001 counts.
    """
    return [int(w) for w in
            re.findall(r"pyc_reg #\(\.WIDTH\((\d+)\)\)", module_body(module))]
