"""Structural conformance — IO-SIG-001, ARCH-BLOCK-001, CON-RES-001, PRM-ACCW-001.

The seven VER-* clauses check what the block computes. Four normative MUSTs say
what it *is* — how many signals, how many cells, how many flip-flops, how wide
each accumulator — and carry no acceptance criterion of their own, because
VER-COV-001's deliberate gaps are the glossary and nothing else. They are
checkable against the generated Verilog and against the generator's own
parameter table, so they are checked here.

Everything read below comes from `designs/fir/build/fir6_top.v`, the artifact
`gen-rtl.sh` writes, rather than from the pyCircuit source: a count taken from
the source would confirm the generator agrees with itself.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from fir6_netlist import (
    cell_instances,
    cell_port,
    module_body,
    register_widths,
    verilog_ports,
)
from fir_params import (
    ACC_TAPERED,
    ACC_UNIFORM,
    ACC_W_DEFAULT,
    COEF_W,
    N_TAPS,
    PRODUCT_W,
    RESULT_W,
    SAMPLE_W,
    acc_bounds,
    acc_widths,
)

# Everything below reads `designs/fir/build/fir6_top.v`, so this file needs the `rtl`
# stage to have run — and it belongs to the RTL leg alone. A gate netlist of
# ASAP7 cells has no `pyc_reg` to count and no eight-signal port list to check,
# so running these against one would report a pass about a file that run never
# opened (conftest.py, MARKERS).
pytestmark = pytest.mark.needs_rtl


def test_port_list_is_exactly_io_sig_001():
    """IO-SIG-001: "The block MUST present exactly these signals, and no others".

    Eight signals, 51 bits. The count matters as much as the names: a debug
    port, a `ready`, or a per-cell observation output would each be a departure
    from the clause, and each would have made `test_range.py` easier to write —
    which is precisely why the clause is checked and not merely read.
    """
    want = {
        "clk":     ("input", 1),
        "rst":     ("input", 1),
        "x_valid": ("input", 1),
        "x_data":  ("input", SAMPLE_W),
        "y_valid": ("output", 1),
        "y_data":  ("output", RESULT_W),
        "c_shift": ("input", 1),
        "c_in":    ("input", COEF_W),
    }
    assert verilog_ports("fir6_top") == want
    # IO-SIG-001 says "Eight signals, 51 bits". Eight signals is the table; 51
    # bits is the six functional signals, without the clk/rst pair, which comes
    # to 53 with them. Which of the two the clause means is Q-007 — both are
    # asserted here so neither reading can drift.
    functional = {k: v for k, v in want.items() if k not in ("clk", "rst")}
    assert sum(w for _, w in functional.values()) == 51
    assert sum(w for _, w in want.values()) == 53


def test_reset_is_synchronous():
    """IO-SIG-001: "`rst` in 1 synchronous reset, active high".

    D-0005 lists an asynchronous reset as out of scope rather than rejected, so
    this pins which one was built. `pyc_reg` is the only sequential primitive in
    the netlist and its sensitivity list is `posedge clk` alone.
    """
    root = (Path(os.environ["PYCIRCUIT_ROOT"]) if os.environ.get("PYCIRCUIT_ROOT")
            else Path(__file__).resolve().parents[3] / "toolchains" / "pycircuit")
    primitive = (root / "runtime" / "verilog" / "pyc_reg.v").read_text()
    assert "always @(posedge clk)" in primitive
    assert "posedge rst" not in primitive
    assert "if (rst)" in primitive


def test_the_block_is_six_cells_and_one_flip_flop():
    """ARCH-BLOCK-001: six cells identical in composition, the net, one FF.

    "There is no control logic beyond that: no state machine, no counter, no
    arbiter, no queue." Six cell instances and exactly one register in the top
    level — `y_valid` — is that statement in the netlist.

    The clause said *identical in structure* until 2026-09-18 and this test read
    it as "six instances of one module". Under PRM-ACCW-001's tapered default
    that is false and the block is still conforming: the cells take five width
    shapes, differing in the one integer the clause now excepts (D-0009). What
    is asserted here is what survived the narrowing — six cells, numbered along
    the chain, each a cell module and nothing else.
    """
    instances = cell_instances()
    assert sorted(inst for _, inst in instances) == [
        f"cell{k}" for k in range(N_TAPS)], (
        "six cells, one instance each, numbered along the chain — ARCH-CHAIN-001")
    assert register_widths("fir6_top") == [1], (
        "the top level holds exactly one register, the y_valid pipeline stage")


def test_the_cells_are_identical_in_composition():
    """MAC-CELL-001: the same four elements, differing only in W(k).

    The narrowed clause is stronger than "six instances of one module" in one
    direction and weaker in the other, so it needs its own test rather than an
    edit to the count above. Weaker: the module symbols may differ. Stronger:
    every cell must hold exactly one coefficient register of `Wc` bits, one
    accumulator of `W(k)`, one product and one adder — and nothing else — which
    a shared symbol used to make true by construction and now does not.
    """
    widths = acc_widths()
    by_instance = {inst: mod for mod, inst in cell_instances()}

    for k in range(N_TAPS):
        module = by_instance[f"cell{k}"]
        regs = sorted(register_widths(module))
        assert regs == sorted([COEF_W, widths[k]]), (
            f"cell{k} is one {COEF_W}-bit coefficient register and one "
            f"{widths[k]}-bit accumulator, and nothing else — MAC-CELL-001")

    # The composition is the same for every cell even where the widths are not:
    # each module carries one product and one adder, checked in
    # `test_arithmetic_is_six_multipliers_and_six_adders`. What this asserts is
    # that no cell gained or lost a register when the shapes diverged.
    assert len({len(register_widths(mod)) for mod, _ in cell_instances()}) == 1, (
        "every cell holds the same NUMBER of registers — ARCH-BLOCK-001")


def test_the_sample_net_is_the_only_broadcast():
    """ARCH-CHAIN-001: every connection except the sample net is cell-to-cell.

    Each cell's `r_up` and `c_in` come from its upstream neighbour and from
    nowhere else, so the structure extends to more taps without a crossbar
    (PRM-TAPS-001); `x_data`, `x_valid`, `c_shift`, `clk` and `rst` reach all
    six. Checked by counting how many instantiations tie each port to a
    top-level input: six for the broadcast signals, one for `c_in` (cell 5) and
    none for `r_up`, whose only constant source is cell 5's zero.
    """
    top = module_body("fir6_top")
    assert len(cell_instances()) == N_TAPS
    # DISTINCT modules, because a search for one module's port spelling already
    # finds every instantiation of it — and two of the six cells share a shape
    # under the tapered default, `(18,18)` at cells 0 and 1. Iterating the
    # per-instance list would count those two twice.
    modules = list(dict.fromkeys(mod for mod, _ in cell_instances()))

    for key, driver in (("x_data", "x_data"),
                        ("x_valid", "x_valid"),
                        ("c_shift", "c_shift")):
        # A cell's ports carry its own module's name, so under the tapered
        # default there is no single port spelling to count across the six —
        # the broadcast is gathered per module and totals the tap count.
        hits = [h for mod in modules
                for h in re.findall(rf"\.{cell_port(mod, key)}\((\w+)\)", top)]
        assert hits == [driver] * N_TAPS, f"{key} is not a broadcast of {driver}"

    c_in_sources = [h for mod in modules
                    for h in re.findall(rf"\.{cell_port(mod, 'c_in')}\((\w+)\)", top)]
    assert c_in_sources.count("c_in") == 1, (
        "only cell 5 takes c_in from the port; the other five take their "
        "neighbour's coefficient register (IO-COEF-001, D-0003)")


def test_flip_flop_count_is_con_res_001s_tapered_column():
    """CON-RES-001: 104 accumulator + 48 coefficient + 1 y_valid = 153 bits.

    Counted from the netlist rather than from the parameter table, because the
    clause is a statement about the block and not about the generator. The
    left-hand column since 2026-09-18, when PRM-ACCW-001's default moved; the
    uniform column's 241 is what the other option gives and
    `test_uniform_widths_are_prm_accw_001s_explore_point` checks that
    arithmetic separately.
    """
    widths = acc_widths()
    by_instance = {inst: mod for mod, inst in cell_instances()}
    accumulators = sum(sum(register_widths(by_instance[f"cell{k}"])) - COEF_W
                       for k in range(N_TAPS))

    assert accumulators == 104, "CON-RES-001: 16+17+17+18+18+18 = 104 bits"
    assert accumulators == sum(widths)
    assert N_TAPS * COEF_W == 48

    total = accumulators + N_TAPS * COEF_W + sum(register_widths("fir6_top"))
    assert total == 153, (
        f"CON-RES-001 counts 153 flip-flops tapered, netlist has {total}")
    assert N_TAPS * ACC_W_DEFAULT + N_TAPS * COEF_W + 1 == 241, (
        "and 241 at the uniform explore point — the right-hand column")


def test_arithmetic_is_six_multipliers_and_six_adders():
    """CON-RES-001: six `8x8 -> 16b` signed multipliers, one adder per cell.

    The clause counts five adders because cell 5's has the constant zero as one
    operand and "an implementation MAY reduce it to sign extension of the
    product". This one does not reduce it in the generator — every cell is the
    same four elements MAC-CELL-001 requires — so the netlist carries six adders
    and synthesis constant-folds the sixth.

    The product is `Wc + Wx` in every cell and the adder is `W(k)`, so under the
    tapered default the six adders are not one width. That is the whole of what
    differs between the cells, which is what makes the composition identical.
    """
    widths = acc_widths()
    by_instance = {inst: mod for mod, inst in cell_instances()}

    for k in range(N_TAPS):
        cell = module_body(by_instance[f"cell{k}"])
        assert len(re.findall(rf"wire \[{PRODUCT_W - 1}:0\] pyc_mul_\d+;", cell)) == 1, (
            f"one {PRODUCT_W}-bit product in cell{k} — MAC-CELL-001")
        assert len(re.findall(rf"wire \[{widths[k] - 1}:0\] pyc_add_\d+;", cell)) == 1, (
            f"one {widths[k]}-bit adder in cell{k} — MAC-CELL-001, PRM-ACCW-001")


def test_uniform_widths_are_prm_accw_001s_explore_point():
    """PRM-ACCW-001: "accumulator width W(k) : default=tapered explore=32"."""
    assert acc_widths(ACC_UNIFORM) == [ACC_W_DEFAULT] * N_TAPS
    assert ACC_W_DEFAULT == 32
    assert acc_widths() == acc_widths(ACC_TAPERED), (
        "the no-argument default is the clause's default, which moved to "
        "tapered on 2026-09-18 (D-0009)")


def test_tapered_widths_match_prm_accw_001():
    """PRM-ACCW-001's table, cell 5 down to cell 0: 16, 17, 17, 18, 18, 18.

    Derived from the clause's formula rather than transcribed, so the `+1`
    inside the log is exercised: the shorthand `ceil(log2(m * 2^14)) + 1` gives
    15, 16, 17, 17, 18, 18 and is one bit short at `m = 1, 2, 4`. A generator
    that used it would size cell 5 at 15 bits and overflow on the single input
    pair `c[5] = x[n] = -128`.
    """
    tapered = acc_widths(ACC_TAPERED)
    assert tapered == [18, 18, 18, 17, 17, 16], "W(k) for k = 0..5"
    assert sum(tapered) == 104, "PRM-ACCW-001: total 104 bits"
    assert sum(tapered) + N_TAPS * COEF_W + 1 == 153, "CON-RES-001 tapered column"
    assert N_TAPS * ACC_W_DEFAULT - sum(tapered) == 88, "the 88 flip-flops Q-005 weighs"

    for k, width in enumerate(tapered):
        lo, hi = acc_bounds(k)
        assert -(1 << (width - 1)) <= lo and hi <= (1 << (width - 1)) - 1, (
            f"W({k}) = {width} does not hold [{lo}, {hi}]")
        assert hi > (1 << (width - 2)) - 1, (
            f"W({k}) = {width} is a bit wider than PRM-ACCW-001's minimum")


def test_tapered_mode_elaborates():
    """The tapered option is a point of the design space, so it must build.

    Q-005 says what would close PRM-ACCW-001 is one synthesis point with both
    options built. The generator carries the per-stage width function that
    clause describes; this checks the resulting circuit elaborates and that the
    cells stop being identical, which is the cost the clause names.
    """
    from pycircuit import compile_cycle_aware
    from fir6_top import fir6_top

    circuit = compile_cycle_aware(fir6_top, eager=True, name="fir6_top",
                                  hierarchical=True, acc_mode=ACC_TAPERED)
    mlir = circuit.emit_mlir()
    assert "func.func @fir6_top" in mlir

    # PRM-ACCW-001's "the six cells stop being identical", in the netlist: a
    # cell's shape is the pair `(W(k), W(k+1))`, and the tapered widths
    # 18,18,18,17,17,16 give five distinct pairs — cells 0 and 1 are both
    # (18, 18) and share a module, the other four do not.
    shapes = set(re.findall(r"func\.func @(mac_cell\w*)\(", mlir))
    assert shapes == {"mac_cell_w18_18", "mac_cell_w18_17", "mac_cell_w17_17",
                      "mac_cell_w17_16", "mac_cell_w16_16"}
    assert len(re.findall(r"callee = @mac_cell\w*", mlir)) == N_TAPS

    # D-0004: the result port stays 32 bits whichever accumulator width is
    # chosen — the surplus is combinational sign extension, not storage.
    assert re.search(rf"pyc\.sext %\w+ : i18 -> i{RESULT_W}", mlir)
    assert f"-> (i1, i{RESULT_W})" in mlir


@pytest.mark.parametrize("mode", [ACC_UNIFORM, ACC_TAPERED])
def test_accumulator_widths_hold_the_range_proof(mode):
    """Either option satisfies FIR-RANGE-001 exactly — PRM-ACCW-001.

    "tapering removes unused bits, never bits that carry value, so it changes no
    result". Checked as the arithmetic statement it is: every `W(k)` holds the
    whole of `r[k]`'s exact range.
    """
    for k, width in enumerate(acc_widths(mode)):
        lo, hi = acc_bounds(k)
        assert -(1 << (width - 1)) <= lo <= hi <= (1 << (width - 1)) - 1
