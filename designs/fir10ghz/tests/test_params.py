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
    ADDER_CHUNKS,
    ADDER_STAGES,
    ENABLES_PER_CELL,
    STAGE_ROWS,
    VALID_FLIP_FLOPS,
    adder_chunks,
    adder_cuts,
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
    ch = adder_chunks(ACC_W_MIN, ADDER_CHUNKS)
    cands = [w + 1 for w in ch[1:-1]] + [ch[-1]]
    oa_regs = [ch[0], 1] + [c for c in cands for _ in (0, 1)]
    # D-0031: at each cut between the select stages, the bits chosen so far,
    # the carry, and the candidates not yet chosen.
    chosen = ch[0]
    for levels in adder_cuts(len(cands), ADDER_STAGES - 1)[:-1]:
        chosen += sum(ch[1:1 + levels])
        ch, cands = ch[:1] + ch[1 + levels:], cands[levels:]
        oa_regs += [chosen, 1] + [c for c in cands for _ in (0, 1)]
    assert sorted(register_widths("fir6_top")) == sorted(
            [1] * VALID_FLIP_FLOPS + oa_regs + [ACC_W_MIN]), (
        "the top level holds the valid bits, the output adder's registers and the "
        "W-bit output register, and nothing else — ARCH-BLOCK-001")
    # The output register's sign copies are `bit_reg` instances (D-0031).
    copies = re.findall(r"^\s*bit_reg\s+\w+\s*\(", module_body("fir6_top"), re.M)
    assert len(copies) == (RESULT_W - ACC_W_MIN + 4) // 5, (
        "the sign extension is driven by its own copies, five ports each at most")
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
    ch = adder_chunks(ACC_W_MIN, ADDER_CHUNKS)
    want = [ch[0] + 1] + [x for w in ch[1:-1] for x in (w + 1, w + 2)] + [ch[-1], ch[-1] + 1]
    assert widths == sorted(want), (
        "the top level holds the output adder and nothing else that adds: "
        f"{ADDER_CHUNKS} chunks (D-0022, D-0031), all but the low one in both carry "
        f"cases, got {widths} "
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
        half = [width // 2, width - width // 2]
        assert regs == sorted([CW] + [width] * STAGE_ROWS + half + half), (
            f"cell{k} is one {CW}-bit (Booth-encoded, D-0023, D-0027) coefficient register, "
            f"{STAGE_ROWS} {width}-bit stage rows (D-0031) and a {width}-bit (sum, carry) "
            f"pair in halves, and nothing else — MAC-CELL-001")


def test_every_data_connection_is_cell_to_cell():
    """ARCH-CHAIN-001: every connection between the cells is between neighbours.

    Since D-0031 the sample is not broadcast: it enters cell 5 from the port and
    reaches every other cell from its upstream neighbour's sample register, and
    the accumulator enable travels the same way. `c_shift` stays a broadcast --
    every cell's coefficient shifts at the same edge (IO-COEF-001) -- as do
    `clk` and `rst`. `r_up` and `c_in` come from the upstream neighbour, so the
    structure extends to more taps without a crossbar (PRM-TAPS-001). Checked by
    counting how many instantiations tie each port to a top-level input.
    """
    top = module_body("fir6_top")
    assert len(cell_instances()) == N_TAPS
    # DISTINCT modules, because a search for one module's port spelling already
    # finds every instantiation of it.
    modules = list(dict.fromkeys(mod for mod, _ in cell_instances()))

    def sources(key):
        return [h for mod in modules
                for h in re.findall(rf"\.{cell_port(mod, key)}\((\w+)\)", top)]

    c_shift = sources("c_shift")
    assert c_shift == ["c_shift"] * N_TAPS, "c_shift is a broadcast of the port"
    for key, port in (("x_data", "x_data"), ("acc_v", "x_valid")):
        got = sources(key)
        from_cells = [h for h in got if h.startswith("pyc_instance_")]
        assert len(got) == N_TAPS and len(from_cells) == N_TAPS - 1, (
            f"{key}: cell 5 takes it from the top level, the other five from their "
            f"upstream neighbour (D-0031), got {got}")
        assert port not in got or key == "x_data", f"{key} is {port} delayed, not {port}"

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


def test_every_cell_holds_its_own_enable_registers():
    """MAC-CELL-001, D-0019, D-0031: four `acc_en_reg` per cell, one flip-flop each.

    Registers with one input are one register to synthesis, which is why each
    copy is a module instance of its own; `pnr/config.mk` keeps that module's
    hierarchy so the copies survive place-and-route. Here: the module is one
    1-bit register and nothing else, and every cell instantiates it four times.
    """
    assert register_widths("acc_en_reg") == [1], "acc_en_reg is one flip-flop"
    for mod in dict.fromkeys(m for m, _ in cell_instances()):
        insts = re.findall(r"^\s*acc_en_reg\s+\w+\s*\(", module_body(mod), re.M)
        assert len(insts) == ENABLES_PER_CELL, (
            f"{mod} holds {ENABLES_PER_CELL} acc_en_reg, got {len(insts)}")
    config = (Path(__file__).resolve().parents[1] / "pnr" / "config.mk").read_text()
    assert re.search(r"^export\s+SYNTH_KEEP_MODULES\s*=\s*acc_en_reg\s+sample_reg\s+bit_reg\s*$",
                     config, re.M), (
        "pnr/config.mk keeps acc_en_reg's, sample_reg's and bit_reg's hierarchy, "
        "or synthesis merges the copies")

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
    """CON-RES-001: 216 + 1836 + 90 + 24 + 48 + 96 + 21 + 10 = 2341 register bits at W = 18.

    Counted from the netlist rather than from the parameter table, because the
    clause is a statement about the block and not about the generator. Since
    D-0031 a cell holds its pair in halves, seventeen more W-bit rows (the five
    Booth rows, the product stages' four, three and two, stage A's three), the
    coefficient, four enable copies and its sample; the top level the output
    adder's registers, the output register, its sign's three copies and ten
    valid bits. Synthesis prunes the stage rows' constant bits and cell 5's
    constant pair, which `test_ndf_surface.py` compares against the mapped
    netlist separately.
    """
    width = acc_widths()[0]
    by_instance = {inst: mod for mod, inst in cell_instances()}
    cells = [register_widths(by_instance[f"cell{k}"])
             + register_widths("acc_en_reg") * ENABLES_PER_CELL
             + register_widths("sample_reg")
             for k in range(N_TAPS)]
    per_cell = sum(cells[0])
    assert all(sum(c) == per_cell for c in cells)

    assert N_TAPS * (per_cell - CW - ENABLES_PER_CELL - SAMPLE_W) == 216 + 1836, (
        "CON-RES-001: 6 x 2 x 18 = 216 accumulator and 6 x 17 x 18 = 1836 stage bits")
    assert per_cell - CW - ENABLES_PER_CELL - SAMPLE_W == (2 + STAGE_ROWS) * width

    copies = len(re.findall(r"^\s*bit_reg\s+\w+\s*\(", module_body("fir6_top"), re.M))
    total = N_TAPS * per_cell + sum(register_widths("fir6_top")) + copies
    assert total == 2341, (
        f"CON-RES-001 counts 2341 register bits at W = 18, netlist has {total}")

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
    # Since D-0031 the extension is the sign's copies, concatenated above the
    # output register rather than a `sext` of it.
    width = acc_widths(mode)[0]
    if width < RESULT_W:
        copies = re.findall(r"callee = @bit_reg\b", mlir)
        assert len(copies) == (RESULT_W - width + 4) // 5, (
            "the sign extension is driven by its own copies of the sign bit")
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
