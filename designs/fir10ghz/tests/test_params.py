"""Structural conformance — IO-SIG-001, ARCH-BLOCK-001, CON-RES-001, PRM-ACCW-001.

The seven VER-* clauses check what the block computes. Four normative MUSTs say
what it *is* — how many signals, how many cells, how many flip-flops, how wide
each accumulator — and carry no acceptance criterion of their own, because
VER-COV-001's deliberate gaps are the glossary and nothing else. They are
checkable against the generated Verilog and against the generator's own
parameter table, so they are checked here.

Everything read below comes from `designs/fir10ghz/build/fir6_top.v`, the artifact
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
    ACC_MINIMUM,
    ACC_TAPERED,
    ACC_UNIFORM,
    ACC_W_DEFAULT,
    ACC_W_MIN,
    COEF_W,
    N_TAPS,
    RESULT_W,
    SAMPLE_W,
    adder_chunks,
    acc_bounds,
    acc_widths,
)

# The coefficient register, Booth-encoded since D-0023: three bits per radix-4
# digit, (Wc + 1) // 2 digits (mac_cell.booth_digits); and since D-0027 three
# more, the sign parities of the first 3:2 layer's row sets (mac_cell.SIGN_SETS).
CW = 3 * ((COEF_W + 1) // 2) + 3

# Everything below reads `designs/fir10ghz/build/fir6_top.v`, so this file needs the `rtl`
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


def test_the_block_is_six_cells_a_valid_pipeline_and_an_output_register():
    """ARCH-BLOCK-001: six cells, the net, the valid pipeline, the adder, the register.

    "There is no control logic beyond that: no state machine, no counter, no
    arbiter, no queue." Six cell instances, and in the top level exactly the
    five one-bit registers of the valid pipeline, the output adder's stage
    register — `W/2` low sum bits, their carry, the pair's two high halves —
    and the `W`-bit output register (D-0015, D-0017), is that statement in the
    netlist.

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
    ch = adder_chunks(ACC_W_MIN)
    oa_regs = [ch[0], 1] + [w + 1 for w in ch[1:-1] for _ in (0, 1)] + [ch[-1]] * 2
    assert sorted(register_widths("fir6_top")) == sorted(
            [1] * 6 + oa_regs + [ACC_W_MIN]), (
        "the top level holds the six valid "
        "bits, the output adder's stage register and the W-bit output register, "
        "and nothing else — ARCH-BLOCK-001")
    # The fourth thing since 2026-10-05 (D-0014): one W-bit adder resolving
    # cell 0's carry-save pair, in the top level — in two stages since
    # D-0017, and a conditional-sum adder cut between its levels since
    # D-0019: three chunks of W/3, the low one added with its carry out
    # ((W/3 + 1) bits), the mid and high ones each added twice, without and
    # with a carry in — the second written with the 1 as both operands' bit 0
    # and bit 0 discarded, one bit wider — the mid ones with their carry outs.
    # No adder wider than a chunk remains.
    top = module_body("fir6_top")
    widths = sorted(int(w) + 1 for w in re.findall(r"wire \[(\d+):0\] pyc_add_\d+;", top))
    want = [ch[0] + 1] + [x for w in ch[1:-1] for x in (w + 1, w + 2)] + [ch[-1], ch[-1] + 1]
    assert widths == sorted(want), (
        "the top level holds the output adder and nothing else that adds: "
        f"four chunks (D-0022), the upper three in both carry cases, got {widths} "
        "— ARCH-BLOCK-001")


def test_the_cells_are_identical_in_composition():
    """MAC-CELL-001: the same five elements in every cell, and one module.

    Every cell holds one coefficient register of `Wc` bits, the stage register
    of four `W`-bit product rows (D-0015), the second of two (D-0017) and the
    two halves of its carry-save pair, `W` bits each — and nothing else. Since D-0014 the
    width is one `W` for every cell, so the six are one `mac_cell` module
    instantiated six times: identical in structure, which is stronger than the
    "identical in composition" the clause asks for.
    """
    width = acc_widths()[0]
    assert acc_widths() == [width] * N_TAPS
    by_instance = {inst: mod for mod, inst in cell_instances()}
    assert set(by_instance.values()) == {"mac_cell"}, (
        "one cell module, instantiated six times — MAC-CELL-001, PRM-ACCW-001")

    for k in range(N_TAPS):
        regs = sorted(register_widths(by_instance[f"cell{k}"]))
        assert regs == sorted([CW] + [width] * 4 + [width] * 2 + [width, width]), (
            f"cell{k} is one {CW}-bit (Booth-encoded, D-0023, D-0027) coefficient register, four and two "
            f"{width}-bit stage rows and a {width}-bit (sum, carry) pair, and "
            f"nothing else — MAC-CELL-001")


def test_the_sample_net_is_the_only_broadcast():
    """ARCH-CHAIN-001: every connection except the sample net is cell-to-cell.

    Each cell's `r_up` and `c_in` come from its upstream neighbour and from
    nowhere else, so the structure extends to more taps without a crossbar
    (PRM-TAPS-001); `x_data`, `x_valid`, `c_shift`, `clk` and `rst` reach all
    six. Checked by counting how many instantiations tie each port to a
    top-level input: six for the broadcast signals, one for `c_in` (cell 5) and
    none for the upstream pair `s_up`/`k_up`, whose only constant source is
    cell 5's zeros.
    """
    top = module_body("fir6_top")
    assert len(cell_instances()) == N_TAPS
    # DISTINCT modules, because a search for one module's port spelling already
    # finds every instantiation of it — and two of the six cells share a shape
    # under the tapered default, `(18,18)` at cells 0 and 1. Iterating the
    # per-instance list would count those two twice.
    modules = list(dict.fromkeys(mod for mod, _ in cell_instances()))

    # Since D-0021 each cell registers the sample in its own `sample_reg`, so
    # the broadcast net ends at six registers.
    for key, driver in (("x_data", "x_data"),
                        ("c_shift", "c_shift")):
        # A cell's ports carry its own module's name, so under the tapered
        # default there is no single port spelling to count across the six —
        # the broadcast is gathered per module and totals the tap count.
        hits = [h for mod in modules
                for h in re.findall(rf"\.{cell_port(mod, key)}\((\w+)\)", top)]
        assert hits == [driver] * N_TAPS, f"{key} is not a broadcast of {driver}"

    # The accumulator enable's source is `v1`, x_valid one cycle late
    # (MAC-CELL-001, D-0019): one net to all six cells, and not the port
    # itself; each cell registers its own copy of it (checked below).
    enables = [h for mod in modules
               for h in re.findall(rf"\.{cell_port(mod, 'acc_v')}\((\w+)\)", top)]
    assert len(enables) == N_TAPS and len(set(enables)) == 1, (
        "acc_v is one broadcast net to all six cells")
    assert enables[0] != "x_valid", "acc_v is x_valid delayed, not x_valid"


    c_in_sources = [h for mod in modules
                    for h in re.findall(rf"\.{cell_port(mod, 'c_in')}\((\w+)\)", top)]
    # Since D-0023 cell 5 takes the c_in port through its Booth encoder, so
    # what is counted is the five that take a neighbour's register and the one
    # that does not.
    from_cells = [h for h in c_in_sources if h.startswith("pyc_instance_")]
    assert len(c_in_sources) == N_TAPS and len(from_cells) == N_TAPS - 1, (
        "only cell 5 takes c_in from the port (encoded); the other five take their "
        "neighbour's coefficient register (IO-COEF-001, D-0003)")

    for key in ("s_up", "k_up"):
        sources = [h for mod in modules
                   for h in re.findall(rf"\.{cell_port(mod, key)}\((\w+)\)", top)]
        assert len(sources) == N_TAPS and not set(sources) & {
            "x_data", "x_valid", "c_shift", "c_in"}, (
            f"{key} comes from the upstream neighbour or cell 5's zero, never a port")


def test_every_cell_holds_its_own_enable_register():
    """MAC-CELL-001, D-0019: one `acc_en_reg` per cell, one flip-flop in it.

    Six registers with one input are one register to synthesis, which is why
    the copy is a module of its own; `pnr/config.mk` keeps that module's
    hierarchy so the six survive place-and-route. Here: the module is one
    1-bit register and nothing else, and every cell instantiates it once.
    """
    assert register_widths("acc_en_reg") == [1], "acc_en_reg is one flip-flop"
    for mod in dict.fromkeys(m for m, _ in cell_instances()):
        insts = re.findall(r"^\s*acc_en_reg\s+\w+\s*\(", module_body(mod), re.M)
        assert len(insts) == 1, f"{mod} holds one acc_en_reg, got {len(insts)}"
    config = (Path(__file__).resolve().parents[1] / "pnr" / "config.mk").read_text()
    assert re.search(r"^export\s+SYNTH_KEEP_MODULES\s*=\s*acc_en_reg\s+sample_reg\s*$", config, re.M), (
        "pnr/config.mk keeps acc_en_reg's hierarchy, or synthesis merges the six copies")

def test_the_rst_port_is_io_rst_001s_n_cycle_path():
    """IO-RST-001, D-0026: the SDC times `rst` as an N-cycle path, N the clause's.

    `-setup N` moves the capture to the Nth edge and `-hold N-1` the hold check
    back to the launch edge; one without the other is a different constraint
    (a hold check N - 1 edges late), so both are asserted, against N as the
    clause states it rather than a number copied here.
    """
    text = (Path(__file__).resolve().parents[1] / "ndf" / "30-interfaces"
            / "streaming.md").read_text(encoding="utf-8")
    body = text.split("{#IO-RST-001}", 1)[1].split("\n## ", 1)[0]
    n = int(re.search(r"^N\s+(\d+) cycles", body, re.M).group(1))
    sdc = (Path(__file__).resolve().parents[1] / "pnr" / "constraint.sdc").read_text()
    stated = re.search(r"^set\s+rst_cycles\s+(\d+)\s*$", sdc, re.M)
    assert stated and int(stated.group(1)) == n, "constraint.sdc's rst_cycles is IO-RST-001's N"
    assert re.search(r"^set_multicycle_path\s+-setup\s+\$rst_cycles\s+-from\s+\[get_ports rst\]\s*$", sdc, re.M)
    assert re.search(r"^set_multicycle_path\s+-hold\s+\[expr\s+\{\$rst_cycles\s*-\s*1\}\]\s+-from\s+\[get_ports rst\]\s*$", sdc, re.M)


def test_flip_flop_count_is_con_res_001s_default_column():
    """CON-RES-001: 216 + 90 + 648 + 6 + 48 + 36 + 18 + 6 = 1068 register bits at W = 18.

    Counted from the netlist rather than from the parameter table, because the
    clause is a statement about the block and not about the generator. Two
    `W`-bit registers per cell since D-0014 — the carry-save pair — four more
    since D-0015, the stage register, and two more since D-0017; one enable
    flip-flop per cell since D-0019, in its own `acc_en_reg`; the output
    adder's stage register, the output register and the five valid bits in the
    top level. Synthesis prunes the stage rows' constant bits
    and cell 5's constant pair, which `test_ndf_surface.py` compares against
    the mapped netlist separately.
    """
    width = acc_widths()[0]
    by_instance = {inst: mod for mod, inst in cell_instances()}
    cells = [register_widths(by_instance[f"cell{k}"]) + register_widths("acc_en_reg")
             + register_widths("sample_reg")
             for k in range(N_TAPS)]
    per_cell = sum(cells[0])
    assert all(sum(c) == per_cell for c in cells)

    assert N_TAPS * (per_cell - CW - 1 - SAMPLE_W) == 216 + 648, (
        "CON-RES-001: 6 x 2 x 18 = 216 accumulator and 6 x 6 x 18 = 648 stage bits")
    assert per_cell - CW - 1 - SAMPLE_W == 8 * width

    total = N_TAPS * per_cell + sum(register_widths("fir6_top"))
    assert total == 1068, (
        f"CON-RES-001 counts 1068 register bits at W = 18, netlist has {total}")
    w32 = ACC_W_DEFAULT
    assert (N_TAPS * 8 * w32 + N_TAPS * CW + N_TAPS
            + (2 * w32 - adder_chunks(w32)[0] + 5) + w32 + N_TAPS * SAMPLE_W + 6) == 1779, (
        "and 1779 at the 32-bit explore point — the right-hand column")


def test_arithmetic_is_six_trees_and_one_adder():
    """CON-RES-001: six multiply-add trees, one carry-propagate adder.

    No cell holds a `pyc.mul` or a `pyc.add`: the partial products and the
    upstream pair go into one tree of 3:2 compressors, which is XOR, AND and OR
    and nothing else, and the pair it produces is registered unresolved
    (MAC-CELL-001). The one adder is the top level's, checked in
    `test_the_block_is_six_cells_and_one_flip_flop`. A `pyc.mul` reappearing in
    a cell would be the multiplier's own final carry-propagate adder coming back,
    which is the wall D-0014 removed.
    """
    for mod in {mod for mod, _ in cell_instances()}:
        cell = module_body(mod)
        assert not re.search(r"pyc_mul_\d+", cell), (
            f"{mod} holds a multiplier — MAC-CELL-001 spells it as a tree")
        assert not re.search(r"pyc_add_\d+", cell), (
            f"{mod} holds an adder — MAC-CELL-001's pair is never resolved in a cell")
    top = module_body("fir6_top")
    assert not re.search(r"pyc_mul_\d+", top)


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


def test_tapered_mode_is_refused():
    """PRM-ACCW-001 no longer admits tapering, and the generator says so.

    A carry-save pair cannot be sign-extended half by half (D-0014), so a
    tapered chain would compute the wrong sums rather than fail to build. The
    generator refuses it instead of quietly building something else.
    """
    from pycircuit import compile_cycle_aware
    from fir6_top import fir6_top

    with pytest.raises(ValueError, match="D-0014"):
        compile_cycle_aware(fir6_top, eager=True, name="fir6_top",
                            hierarchical=True, acc_mode=ACC_TAPERED)


@pytest.mark.parametrize("mode", [ACC_MINIMUM, ACC_UNIFORM])
def test_both_widths_elaborate_as_one_cell_module(mode):
    """Both points of PRM-ACCW-001 build, each as one module called six times.

    The 32-bit explore point is a column CON-RES-001 states, so it has to stay
    buildable or that column is a number nobody can re-measure.
    """
    from pycircuit import compile_cycle_aware
    from fir6_top import fir6_top

    circuit = compile_cycle_aware(fir6_top, eager=True, name="fir6_top",
                                  hierarchical=True, acc_mode=mode)
    mlir = circuit.emit_mlir()
    assert "func.func @fir6_top" in mlir
    assert set(re.findall(r"func\.func @(mac_cell\w*)\(", mlir)) == {"mac_cell"}
    assert len(re.findall(r"callee = @mac_cell\w*", mlir)) == N_TAPS

    # D-0004: the result port stays 32 bits whichever width is chosen — the
    # surplus is combinational sign extension, not storage.
    width = acc_widths(mode)[0]
    if width < RESULT_W:
        assert re.search(rf"pyc\.sext %\w+ : i{width} -> i{RESULT_W}", mlir)
    assert f"-> (i1, i{RESULT_W})" in mlir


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
