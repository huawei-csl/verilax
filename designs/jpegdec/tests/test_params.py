"""jpegdec_params.py against the hardware source and the SDC: each number is where it should be.

The surface map (test_ndf_surface.py) holds `jpegdec_params.py` to the clauses;
this holds the hardware to `jpegdec_params.py`, so the two together reach from
a clause to the literal pyCircuit captured. The hardware source is read as
text, never imported: pyCircuit captures it rather than running it.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import jpegdec_params as P
import pytest

HW = Path(__file__).resolve().parents[1] / "hw"
SDC = Path(__file__).resolve().parents[1] / "pnr" / "constraint.sdc"
TRANSFORM = (HW / "transform.py").read_text()
FRONTEND = (HW / "frontend.py").read_text()
TOP = (HW / "jpegdec_top.py").read_text()


def top_level_ints(text: str) -> dict[str, int]:
    out = {}
    for node in ast.parse(text).body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and isinstance(node.value, ast.Constant) and isinstance(node.value.value, int)):
            out[node.targets[0].id] = node.value.value
    return out


@pytest.mark.parametrize("name", [n for n in dir(P) if n.startswith("K_")])
def test_the_multipliers_are_the_transforms(name):
    assert top_level_ints(TRANSFORM)[name] == getattr(P, name)


def test_the_transform_widths_and_shifts():
    assert f"(d.d0 + d.d4) << {P.CONST_SCALE.bit_length() - 1}" in TRANSFORM
    assert f"half: ac.bits[{P.PASS_BITS}] = {1 << (P.PASS1_SHIFT - 1)}" in TRANSFORM
    assert f"half = {1 << (P.PASS2_SHIFT - 1)}" in TRANSFORM
    assert f"[{P.PASS1_SHIFT}:{P.PASS1_SHIFT + P.G_BITS}]" in TRANSFORM       # g = o >> 11
    assert f"o[{P.PASS2_SHIFT}:{P.PASS_BITS}]" in TRANSFORM                   # p = o >> 18
    assert P.PASS_BITS - P.PASS2_SHIFT == P.P_BITS
    assert f"p: ac.bits[{P.P_BITS}]" in TRANSFORM
    assert f"coef: ac.table[64, ac.bits[{P.COEF_BITS}]]" in TRANSFORM
    assert f"arr0: ac.bits[{8 * P.G_BITS}]" in TRANSFORM


def test_the_front_end_tables_and_range():
    assert f"hval: ac.table[{P.SYMBOL_STORE}, ac.u8]" in FRONTEND
    assert f"hend: ac.table[64, ac.bits[{P.CODE_END_BITS}]]" in FRONTEND
    assert f"hoff: ac.table[64, ac.bits[{P.CODE_OFF_BITS}]]" in FRONTEND
    assert 2 * P.DC_SYMBOLS_MAX + 2 * P.AC_SYMBOLS_MAX == P.SYMBOL_STORE
    assert f"limit: ac.bits[12] = {P.DC_SYMBOLS_MAX}" in FRONTEND
    assert f"limit = {P.AC_SYMBOLS_MAX}" in FRONTEND
    # in_range: -2048 <= f <= 2047 as f + 2048 < 4096
    assert P.COEF_MAX + 1 == P.COEF_NEG
    assert f"g = f + {P.COEF_NEG}" in FRONTEND
    assert f"if g < {P.COEF_NEG + P.COEF_MAX + 1}:" in FRONTEND


def test_the_port_widths():
    assert f"in_data: ac.u{P.IN_DATA_W}" in TOP
    assert f"out_data: ac.bits[{P.OUT_DATA_W}]" in TOP
    assert f"out_x: ac.u{P.COORD_W}" in TOP and f"out_y: ac.u{P.COORD_W}" in TOP
    assert f"error_code: ac.u{P.ERROR_CODE_W}" in TOP


def test_the_sdc_states_the_clock():
    m = re.search(r"^set\s+clk_period\s+(\d+)", SDC.read_text(), re.M)
    assert m and int(m.group(1)) == P.CLOCK_PS


# ── the Spire source (hw-spire/, the `rtl-spire:` variant) ─────────────────
# Read as text too: its constants are top-level names, each held to the same
# number of jpegdec_params.py as hw/'s literal is.
HW_SPIRE = Path(__file__).resolve().parents[1] / "hw-spire"
SPIRE_NAMES = {
    "transform.py": ("PASS_BITS", "COEF_BITS", "G_BITS", "PASS1_SHIFT", "PASS2_SHIFT"),
    "frontend.py": ("CODE_END_BITS", "CODE_OFF_BITS", "SYMBOL_STORE", "DC_SYMBOLS_MAX",
                    "AC_SYMBOLS_MAX", "COEF_NEG", "COEF_MAX"),
}


@pytest.mark.parametrize("name", [n for n in dir(P) if n.startswith("K_")])
def test_the_spire_multipliers_are_the_transforms(name):
    assert top_level_ints((HW_SPIRE / "transform.py").read_text())[name] == getattr(P, name)


@pytest.mark.parametrize("file,name", [(f, n) for f, ns in SPIRE_NAMES.items() for n in ns])
def test_the_spire_widths_and_bounds(file, name):
    assert top_level_ints((HW_SPIRE / file).read_text())[name] == getattr(P, name)


def test_the_spire_p_bits():
    assert "P_BITS = PASS_BITS - PASS2_SHIFT" in (HW_SPIRE / "transform.py").read_text()
    assert P.PASS_BITS - P.PASS2_SHIFT == P.P_BITS
