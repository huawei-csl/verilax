"""The source's structure against ringnoc_params.py, and the emitted top's ports.

pyCircuit admits only literal constants in a captured file, so station.py and
bridge.py repeat the numbers they need; these tests hold each copy to
`ringnoc_params.py`, which the surface map holds to the clauses. The topology —
how many rings, stations and bridges — is read from the source's own calls.
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import pytest

HW = Path(__file__).resolve().parents[1] / "hw"
sys.path.insert(0, str(HW))
import ringnoc_params as P  # noqa: E402

TOP_V = Path(__file__).resolve().parents[1] / "build" / "ringnoc_top.v"


def constants(path: Path) -> dict[str, int]:
    out = {}
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    out[t.id] = node.value.value
    return out


def calls(path: Path, name: str, inside: str | None = None) -> int:
    tree = ast.parse(path.read_text())
    scope = tree
    if inside:
        scope = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == inside)
    return sum(1 for n in ast.walk(scope)
               if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == name)


def test_captured_constants_are_the_parameters():
    st = constants(HW / "station.py")
    assert (st["FLIT_W"], st["QI"], st["QE"], st["TI"]) == (P.FLIT_W, P.QI, P.QE, P.TI)
    assert constants(HW / "bridge.py")["BB"] == P.BB
    assert P.ER == 1, "station.py implements one reservation per direction (D-0007)"
    assert P.H == 1 and P.DIES == 1, "the source is the one-die instance at H = 1 (D-0007)"


def test_topology_is_the_reference_instance():
    top = HW / "ringnoc_top.py"
    assert calls(top, "HRing") == P.RH
    assert calls(top, "VRing") == P.RV
    assert calls(top, "Bridge") == P.BRIDGES
    rings = HW / "rings.py"
    assert calls(rings, "Station", "HRing") == P.NH
    assert calls(rings, "Station", "VRing") == P.NV
    # every agent's node interface appears once among the rings' inputs
    used = sorted(int(i) for i in re.findall(r"ni_in\[(\d+)\]", top.read_text()))
    assert used == list(range(P.AGENTS))
    # a horizontal ring keeps NH - RV stations for responders, a vertical NV - RH
    assert P.RH * (P.NH - P.RV) == P.RESPONDERS
    assert P.RV * (P.NV - P.RH) == P.REQUESTERS


@pytest.mark.needs_rtl
def test_the_emitted_top_is_the_node_interfaces():
    """IO-NI-001's surface: one NiIn and one NiOut per agent, a clock and a reset."""
    if not TOP_V.is_file():
        pytest.fail(f"{TOP_V} is missing: hdl/scripts/gen-rtl.sh --design ringnoc")
    text = TOP_V.read_text()
    m = re.search(r"^module ringnoc_top \((.*?)\);(.*?)^endmodule", text, re.S | re.M)
    assert m, "no ringnoc_top module"
    ports = {name: msb for msb, name in
             re.findall(r"^\s*(?:input|output) wire (?:\[(\d+):0\] )?(\w+);", m.group(2), re.M)}
    width = P.AGENTS * (P.FLIT_W + 2)
    assert ports == {"ni_in": str(width - 1), "clk": "", "rst": "", "ni_out": str(width - 1)}
