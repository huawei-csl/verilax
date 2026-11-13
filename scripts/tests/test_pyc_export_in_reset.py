"""`pyc_export.py wrapper --in-reset`: the one piece of logic the pyCircuit 6
port wrapper may add — a port held at a value while `rst` is high (TODO #159a)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hdl" / "scripts"))
import pyc_export  # noqa: E402

PORTS = {
    "inputs": [
        {"name": "imem_rdata_i", "wire": "imem_rdata_i", "width": 32},
        {"name": "pyc_clk", "wire": "pyc_7079635f636c6b", "width": 1},
        {"name": "pyc_rst", "wire": "pyc_7079635f727374", "width": 1},
    ],
    "outputs": [
        {"name": "result", "wire": "result", "ordinal": 0, "width": 4, "fields": [
            {"path": ["halt_o"], "low": 3, "width": 1},
            {"path": ["fault_o"], "low": 0, "width": 3},
        ]},
    ],
}


def test_no_in_reset_is_wiring_only():
    text = pyc_export.wrapper(PORTS, "top")
    assert "?" not in text
    assert ".imem_rdata_i(imem_rdata_i)" in text
    assert "assign halt_o = pyc_out_0[3:3];" in text


def test_held_input_and_outputs():
    text = pyc_export.wrapper(PORTS, "top", pyc_export.parse_in_reset(
        "imem_rdata_i=0x00000013 halt_o=0 fault_o=0b000"))
    assert "assign pyc_in_imem_rdata_i = rst ? 32'h13 : imem_rdata_i;" in text
    assert ".imem_rdata_i(pyc_in_imem_rdata_i)" in text
    assert "assign halt_o = rst ? 1'h0 : pyc_out_0[3:3];" in text
    assert "assign fault_o = rst ? 3'h0 : pyc_out_0[2:0];" in text


@pytest.mark.parametrize("spec, says", [
    ("nope_o=0", "no data port"),
    ("rst=0", "no data port"),
    ("fault_o=8", "does not fit"),
])
def test_refusals(spec, says):
    with pytest.raises(SystemExit, match=says):
        pyc_export.wrapper(PORTS, "top", pyc_export.parse_in_reset(spec))


@pytest.mark.parametrize("spec", ["halt_o", "halt_o=x", "halt_o=-1"])
def test_parse_refuses(spec):
    with pytest.raises(SystemExit):
        pyc_export.parse_in_reset(spec)


def test_no_reset_port_refused():
    ports = {**PORTS, "inputs": PORTS["inputs"][:1]}
    with pytest.raises(SystemExit, match="no reset"):
        pyc_export.wrapper(ports, "top", {"halt_o": 0})
