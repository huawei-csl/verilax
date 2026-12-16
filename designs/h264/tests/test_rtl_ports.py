"""VER-SIG-001: the emitted Verilog's top module has exactly IO-SIG-002's ports.

The expected list is read out of the clause's normative block, not written
here: name, direction and width of every signal.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import h264_sim

NDF = Path(__file__).resolve().parents[1] / "ndf"


def clause_ports() -> dict[str, tuple[str, int]]:
    text = (NDF / "30-interfaces" / "streams.md").read_text()
    block = text[text.index("{#IO-SIG-002}"):]
    block = block[block.index("```text ndf:normative"):]
    block = block[:block.index("```", 3)]
    ports = {}
    for line in block.splitlines():
        m = re.match(r"(\w+)\s+(in|out)\s+(\d+)\s", line + " ")
        if m:
            ports[m.group(1)] = ("input" if m.group(2) == "in" else "output", int(m.group(3)))
    return ports


def verilog_ports() -> dict[str, tuple[str, int]]:
    text = h264_sim.VERILOG.read_text()
    body = text[text.index("module h264_top ("):]
    body = body[:body.index("endmodule")]
    ports = {}
    for m in re.finditer(r"^\s*(input|output)\s+(?:wire|reg)?\s*(?:\[(\d+):0\])?\s*(\w+)\s*;",
                         body, re.M):
        ports[m.group(3)] = (m.group(1), int(m.group(2)) + 1 if m.group(2) else 1)
    return ports


@pytest.mark.needs_rtl
def test_the_top_module_has_exactly_the_clauses_ports():
    want = clause_ports()
    assert len(want) == 27          # "Twenty-seven signals, 277 bits."
    assert verilog_ports() == want
