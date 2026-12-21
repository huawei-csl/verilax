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

import re

import pytest

from fir6_netlist import (
    CELL,
    WRAPPER,
    cell_connections,
    cell_instances,
    cell_modules,
    cell_registers,
    emitter,
    module_body,
    source,
    top_body,
    top_register_widths,
    verilog_ports,
)
from fir_params import (
    ACC_MINIMUM,
    ACC_TAPERED,
    ACC_UNIFORM,
    ACC_W_DEFAULT,
    ACC_W_MIN,
    COEF_W,
    CPA_NETWORK,
    CPA_OPERATOR,
    N_TAPS,
    RESULT_W,
    SAMPLE_W,
    acc_bounds,
    acc_widths,
)

# Everything below reads `designs/fir/build/fir6_top.v`, so this file needs the `rtl`
# stage to have run — and it belongs to the RTL leg alone. A gate netlist of
# ASAP7 cells has no `dff` storage child to count and no eight-signal port list to check,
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
    assert verilog_ports(WRAPPER) == want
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
    this pins which one was built. Every register is a specialisation of
    pyCircuit's `dff`/`dffe` storage primitive, folded into the netlist by
    sv2v, and each is clocked by `posedge clk` alone with the reset inside the
    edge: `q_current` loads `init` when `rst` is high.

    Spire writes every register into one process, so there the same facts are
    one `always @(posedge clk)` whose first branch is `if (rst)` — the style
    `rtl-spire.reset: sync` asks for — and no edge on the reset anywhere.
    """
    if emitter() == "spire":
        body = module_body(WRAPPER)
        procs = re.findall(r"always @\(([^)]*)\)", body)
        assert procs == ["posedge clk"], f"one process on the clock alone, got {procs}"
        assert "posedge rst" not in body and "negedge rst" not in body
        assert re.search(r"always @\(posedge clk\) begin\s+if \(rst\) begin", body)
        return
    prims = re.findall(r"^module (dffe?_\w+) \(", source(), re.M)
    assert prims, "no register primitive in the netlist"
    for name in prims:
        body = module_body(name)
        assert "always @(posedge clk)" in body, name
        assert "posedge rst" not in body and "negedge rst" not in body, name
        assert re.search(r"if \(rst(?: && !pyc_no_reset)?\)\s+q_current <= init;", body), name


def test_the_block_is_six_cells_a_valid_pipeline_and_an_output_register():
    """ARCH-BLOCK-001: six cells, the net, the valid pipeline, the adder, the register.

    "There is no control logic beyond that: no state machine, no counter, no
    arbiter, no queue." Six cell instances, and in the top level exactly the
    three one-bit registers of the valid pipeline and the `W`-bit output
    register (D-0015), is that statement in the netlist.

    The clause said *identical in structure* until 2026-09-18 and this test read
    it as "six instances of one module". Under PRM-ACCW-001's tapered default
    that is false and the block is still conforming: the cells take five width
    shapes, differing in the one integer the clause now excepts (D-0009). What
    is asserted here is what survived the narrowing — six cells, numbered along
    the chain, each a cell module and nothing else.
    """
    assert sorted(cell_registers()) == [
        f"cell{k}" for k in range(N_TAPS)], (
        "six cells, one instance each, numbered along the chain — ARCH-CHAIN-001")
    assert sorted(top_register_widths()) == [1, 1, 1, ACC_W_MIN], (
        "the top level holds the three valid bits and the W-bit output "
        "register, and nothing else — ARCH-BLOCK-001")
    # The fourth thing since 2026-10-05 (D-0014): one W-bit adder resolving
    # cell 0's carry-save pair, combinational, in the top level. Spire's
    # netlist is flat, so there it is one adder in the whole block — the same
    # claim and no weaker: no cell may hold one either.
    # PRM-CPA-001 lets the adder's carries be formed by any network: under
    # `operator` it is the one `+`; under a prefix network written out (D-0016)
    # there is no `+` at all, and the network's widest level, the carry span
    # shifted up by 16, is in the top level and nowhere else.
    body = top_body()
    if CPA_NETWORK[emitter()] == CPA_OPERATOR:
        assert len(re.findall(r" \+ ", body)) == 1, (
            "the top level holds exactly one adder, the output adder — ARCH-BLOCK-001")
    else:
        assert not re.findall(r" \+ ", body) and re.search(r"<< \S*16\b|18'd16\b", body), (
            "the top level holds the output adder as a prefix network and no `+` "
            "— ARCH-BLOCK-001, PRM-CPA-001")


def test_the_cells_are_identical_in_composition():
    """MAC-CELL-001: the same five elements in every cell, and one module.

    Every cell holds one coefficient register of `Wc` bits, the stage register
    of four `W`-bit product rows (D-0015) and the two halves of its carry-save
    pair, `W` bits each — and nothing else. Since D-0014 the
    width is one `W` for every cell, so the six are one `mac_cell` module
    instantiated six times: identical in structure, which is stronger than the
    "identical in composition" the clause asks for. Spire's netlist is flat
    (fir6_netlist.py), so there the composition is what is checked.
    """
    width = acc_widths()[0]
    assert acc_widths() == [width] * N_TAPS
    if emitter() == "pycircuit":
        assert cell_modules() == {CELL}, (
            "one cell module, instantiated six times — MAC-CELL-001, PRM-ACCW-001")

    cells = cell_registers()
    for k in range(N_TAPS):
        regs = sorted(cells[f"cell{k}"])
        assert regs == sorted([COEF_W] + [width] * 4 + [width, width]), (
            f"cell{k} is one {COEF_W}-bit coefficient register, four {width}-bit "
            f"stage rows and a {width}-bit (sum, carry) pair, and nothing else "
            f"— MAC-CELL-001")


def test_the_sample_net_is_the_only_broadcast():
    """ARCH-CHAIN-001: every connection except the sample net is cell-to-cell.

    Each cell's `r_up` and `c_in` come from its upstream neighbour and from
    nowhere else, so the structure extends to more taps without a crossbar
    (PRM-TAPS-001); `x_data`, `x_valid`, `c_shift`, `clk` and `rst` reach all
    six. Checked by counting how many instantiations tie each port to a
    top-level input: six for the broadcast signals, one for `c_in` (cell 5) and
    none for the upstream pair `s_up`/`k_up`, whose only constant source is
    cell 5's zeros.

    pyCircuit only. Spire 0.4.0 inlines every cell into one module, so there is
    no instance whose port connections could be counted — the wiring is still
    there, as nets, but reading it back means tracing the netlist, which this
    reader does not do. Skipped, not passed, so the gap is in every Spire run's
    summary; `hw-spire/fir6_top.py` passes `io.x_data` and `c_shift` to every
    `mac_cell()` call and the upstream pair only from the previous one.
    """
    if emitter() == "spire":
        pytest.skip("Spire emits one flat module: no cell instances to count "
                    "connections on (fir6_netlist.py)")
    assert len(cell_instances()) == N_TAPS

    for key, driver in (("x_data", "x_data"),
                        ("c_shift", "c_shift")):
        hits = cell_connections(key)
        assert hits == [driver] * N_TAPS, f"{key} is not a broadcast of {driver}"

    # The accumulator enable is `v1`, x_valid one cycle late (MAC-CELL-001,
    # D-0015): one net to all six cells, and not the port itself.
    enables = cell_connections("acc_en")
    assert len(enables) == N_TAPS and len(set(enables)) == 1, (
        "acc_en is one broadcast net to all six cells")
    assert enables[0] != "x_valid", "acc_en is x_valid delayed, not x_valid"

    assert cell_connections("c_in").count("c_in") == 1, (
        "only cell 5 takes c_in from the port; the other five take their "
        "neighbour's coefficient register (IO-COEF-001, D-0003)")

    for key in ("s_up", "k_up"):
        sources = cell_connections(key)
        assert len(sources) == N_TAPS and not set(sources) & {
            "x_data", "x_valid", "c_shift", "c_in"}, (
            f"{key} comes from the upstream neighbour or cell 5's zero, never a port")


def test_flip_flop_count_is_con_res_001s_default_column():
    """CON-RES-001: 216 + 48 + 432 + 18 + 3 = 717 register bits at W = 18.

    Counted from the netlist rather than from the parameter table, because the
    clause is a statement about the block and not about the generator. Two
    `W`-bit registers per cell since D-0014 — the carry-save pair — and four
    more since D-0015, the stage register; the output register and the three
    valid bits in the top level. Synthesis prunes the stage rows' constant bits
    and cell 5's constant pair, which `test_ndf_surface.py` compares against
    the mapped netlist separately.
    """
    width = acc_widths()[0]
    by_name = cell_registers()
    cells = [by_name[f"cell{k}"] for k in range(N_TAPS)]
    per_cell = sum(cells[0])
    assert all(sum(c) == per_cell for c in cells)

    assert N_TAPS * (per_cell - COEF_W) == 216 + 432, (
        "CON-RES-001: 6 x 2 x 18 = 216 accumulator and 6 x 4 x 18 = 432 stage bits")
    assert per_cell - COEF_W == 6 * width

    total = N_TAPS * per_cell + sum(top_register_widths())
    assert total == 717, (
        f"CON-RES-001 counts 717 register bits at W = 18, netlist has {total}")
    assert (N_TAPS * 6 * ACC_W_DEFAULT + N_TAPS * COEF_W
            + ACC_W_DEFAULT + 3) == 1235, (
        "and 1235 at the 32-bit explore point — the right-hand column")


def test_arithmetic_is_six_trees_and_one_adder():
    """CON-RES-001: six multiply-add trees, one carry-propagate adder.

    No cell holds a `*` or a `+`: the partial products and the upstream pair go
    into one tree of 3:2 compressors, which is XOR, AND and OR and nothing else,
    and the pair it produces is registered unresolved (MAC-CELL-001). The one
    adder is the top level's, checked in
    `test_the_block_is_six_cells_a_valid_pipeline_and_an_output_register`. A
    multiplier reappearing in a cell would be its own final carry-propagate
    adder coming back, which is the wall D-0014 removed. In Spire's flat
    netlist the cells and the top level are one module: no `*` anywhere, and
    the one `+` is the output adder the test above counts.
    """
    for mod in cell_modules() or ():
        cell = module_body(mod)
        assert not re.search(r" \* ", cell), (
            f"{mod} holds a multiplier — MAC-CELL-001 spells it as a tree")
        assert not re.search(r" \+ ", cell), (
            f"{mod} holds an adder — MAC-CELL-001's pair is never resolved in a cell")
    assert not re.search(r" \* ", top_body())


def test_uniform_widths_are_prm_accw_001s_explore_point():
    """PRM-ACCW-001: "accumulator width W : default=18 explore=32"."""
    assert acc_widths(ACC_UNIFORM) == [ACC_W_DEFAULT] * N_TAPS
    assert ACC_W_DEFAULT == 32
    assert acc_widths() == acc_widths(ACC_MINIMUM) == [ACC_W_MIN] * N_TAPS, (
        "the no-argument default is the clause's default, which moved to one "
        "minimum width for every cell on 2026-10-05 (D-0014)")
    assert ACC_W_MIN == 18 == max(acc_widths(ACC_TAPERED))


def test_tapered_widths_match_prm_accw_001():
    """PRM-ACCW-001's table, cell 5 down to cell 0: 16, 17, 17, 18, 18, 18.

    No longer widths anything is built at (D-0014), but still the per-cell bound
    the clause derives, and its maximum is the default `W`.

    Derived from the clause's formula rather than transcribed, so the `+1`
    inside the log is exercised: the shorthand `ceil(log2(m * 2^14)) + 1` gives
    15, 16, 17, 17, 18, 18 and is one bit short at `m = 1, 2, 4`. A generator
    that used it would size cell 5 at 15 bits and overflow on the single input
    pair `c[5] = x[n] = -128`.
    """
    tapered = acc_widths(ACC_TAPERED)
    assert tapered == [18, 18, 18, 17, 17, 16], "W(k) for k = 0..5"
    assert max(tapered) == ACC_W_MIN, "PRM-ACCW-001: the uniform width is W(0)"

    for k, width in enumerate(tapered):
        lo, hi = acc_bounds(k)
        assert -(1 << (width - 1)) <= lo and hi <= (1 << (width - 1)) - 1, (
            f"W({k}) = {width} does not hold [{lo}, {hi}]")
        assert hi > (1 << (width - 2)) - 1, (
            f"W({k}) = {width} is a bit wider than PRM-ACCW-001's minimum")


def test_the_explore_point_is_not_buildable_from_this_source():
    """PRM-ACCW-001's 32-bit explore point: a column CON-RES-001 states.

    Until pyCircuit 6 the generator took the width as an argument and both
    points built from one source. pyCircuit 6 captures the source instead of
    running it, and a Module that owns state accepts no static parameter ("typed
    transaction modules do not accept static parameters"), so `W` is the literal
    `ACC_W` in `mac_cell.py` and the explore point is a source edit, not a flag.
    Skipped, not deleted, so the gap shows in every run's summary.
    """
    if emitter() == "spire":
        pytest.skip("the Spire source fixes W = 18 as the pyCircuit one does "
                    "(hw-spire/mac_cell.py's ACC_W); Spire elaborates Python and "
                    "could take W as an argument, but nothing builds the 32-bit "
                    "point from it yet")
    pytest.skip("pyCircuit 6: a stateful Module takes no static parameter, so "
                "W = 32 needs its own source; CON-RES-001's right-hand column "
                "cannot be re-measured from the shipped one")


@pytest.mark.parametrize("mode", [ACC_MINIMUM, ACC_UNIFORM, ACC_TAPERED])
def test_accumulator_widths_hold_the_range_proof(mode):
    """Either option satisfies FIR-RANGE-001 exactly — PRM-ACCW-001.

    "tapering removes unused bits, never bits that carry value, so it changes no
    result". Checked as the arithmetic statement it is: every `W(k)` holds the
    whole of `r[k]`'s exact range.
    """
    for k, width in enumerate(acc_widths(mode)):
        lo, hi = acc_bounds(k)
        assert -(1 << (width - 1)) <= lo <= hi <= (1 << (width - 1)) - 1
