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

import re
from pathlib import Path

import pytest

from fir6_netlist import (
    ACC_EN_REG,
    BIT_REG,
    CELL,
    ROOT,
    SAMPLE_REG,
    WRAPPER,
    adder_widths,
    cell_connections,
    cell_instances,
    emitter,
    instances,
    module_body,
    register_widths,
    registers,
    source,
    spire_adder_widths,
    spire_cells,
    spire_cone,
    spire_registers,
    spire_top,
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

    Spire writes registers into always blocks of its own (`hw-spire/`): every
    one is clocked by `posedge clk` alone, and every reset arm is the first
    branch, `if (rst)` — the style `rtl-spire.reset: sync` asks for.
    """
    if emitter() == "spire":
        body = module_body(WRAPPER)
        procs = set(re.findall(r"always @\(([^)]*)\)", body))
        assert procs == {"posedge clk"}, f"every process on the clock alone, got {procs}"
        assert "posedge rst" not in body and "negedge rst" not in body
        arms = re.findall(r"always @\(posedge clk\) begin\s+if \((!?\w+)\) begin", body)
        assert arms and set(arms) == {"rst"}, f"every reset arm is `if (rst)`, got {set(arms)}"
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

    Spire's netlist is flat (`fir6_netlist.py`): there a cell is its
    `cell<k>_*` registers, the top level is every other register, and a copy
    pyCircuit puts in a `BitReg` is a top-level register marked `keep`.
    """
    spire = emitter() == "spire"
    names = sorted(spire_cells()) if spire else sorted(inst for _, inst in cell_instances())
    assert names == [f"cell{k}" for k in range(N_TAPS)], (
        "six cells, one instance each, numbered along the chain — ARCH-CHAIN-001")
    ch = adder_chunks(ACC_W_MIN, ADDER_CHUNKS)
    cands = [w + 1 for w in ch[1:-1]] + [ch[-1]]
    # Each adder stage is one packed register in pyCircuit 6 (`oa`, `oc0`,
    # `oc1`): stage 1's low chunk, its carry and every candidate; then, at each
    # cut between the select stages (D-0031), the bits chosen so far, the
    # carry, and the candidates not yet chosen.
    stages = [ch[0] + 1 + 2 * sum(cands)]
    chosen = ch[0]
    for levels in adder_cuts(len(cands), ADDER_STAGES - 1)[:-1]:
        chosen += sum(ch[1:1 + levels])
        ch, cands = ch[:1] + ch[1 + levels:], cands[levels:]
        stages.append(chosen + 1 + 2 * sum(cands))
    if spire:
        top = spire_top()
        top_widths = [r["width"] for r in top.values() if not r["keep"]]
        copies = [r for r in top.values() if r["keep"]]
        assert all(r["width"] == 1 for r in copies)
    else:
        top_widths = register_widths(ROOT)
        copies = instances(ROOT, BIT_REG)
    assert sorted(top_widths) == sorted(
            [1] * VALID_FLIP_FLOPS + stages + [ACC_W_MIN, COEF_W]), (
        "the top level holds the valid bits, the output adder's registers, the "
        "W-bit output register and the registered c_in (D-0032), and nothing "
        "else — ARCH-BLOCK-001")
    # The output register's sign copies are `BitReg` instances (D-0031), and so
    # are the six registered copies of `c_shift` (D-0032).
    assert len(copies) == (RESULT_W - ACC_W_MIN + 4) // 5 + N_TAPS, (
        "the sign extension is driven by its own copies, five ports each at most, "
        "and every cell's shift enable by its own copy of c_shift")
    # The fourth thing since 2026-10-05 (D-0014): one W-bit adder resolving
    # cell 0's carry-save pair, in the top level — in two stages since
    # D-0017, and a conditional-sum adder cut between its levels since
    # D-0019: three chunks of W/3, the low one added with its carry out
    # ((W/3 + 1) bits), the mid and high ones each added twice, without and
    # with a carry in — the second written with the 1 as both operands' bit 0
    # and bit 0 discarded, one bit wider — the mid ones with their carry outs.
    # No adder wider than a chunk remains.
    # Spire's `+` is one bit wider than its operands; its modular width is
    # theirs (fir6_netlist.spire_adder_widths), which is what pyCircuit's
    # same-width `+` declares as its result.
    widths = sorted(spire_adder_widths() if spire else adder_widths(ROOT))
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
    "identical in composition" the clause asks for. Spire's netlist is flat, so
    there the composition is what is checked: the same state variables, each
    the same width, in every cell, the copies (`en*`, `x`) apart as pyCircuit
    has them in modules of their own.
    """
    width = acc_widths()[0]
    assert acc_widths() == [width] * N_TAPS
    if emitter() == "spire":
        cells = spire_cells()
        shapes = {k: {v: r["width"] for v, r in regs.items()} for k, regs in cells.items()}
        assert all(shape == shapes["cell0"] for shape in shapes.values()), (
            "the six cells hold the same registers — MAC-CELL-001")
        own = {k: [r["width"] for r in regs.values() if not r["keep"]] for k, regs in cells.items()}
    else:
        by_instance = {inst: mod for mod, inst in cell_instances()}
        assert set(by_instance.values()) == {CELL}, (
            "one cell module, instantiated six times — MAC-CELL-001, PRM-ACCW-001")
        own = {f"cell{k}": register_widths(by_instance[f"cell{k}"]) for k in range(N_TAPS)}

    for k in range(N_TAPS):
        regs = sorted(own[f"cell{k}"])
        half = [width // 2, width - width // 2]
        assert regs == sorted([CW] + [width] * STAGE_ROWS + half + half), (
            f"cell{k} is one {CW}-bit (Booth-encoded, D-0023, D-0027) coefficient register, "
            f"{STAGE_ROWS} {width}-bit stage rows (D-0031) and a {width}-bit (sum, carry) "
            f"pair in halves, and nothing else — MAC-CELL-001")


def test_every_data_connection_is_cell_to_cell():
    """ARCH-CHAIN-001: every connection between the cells is between neighbours.

    Since D-0031 the sample is not broadcast: it enters cell 5 from the port and
    reaches every other cell from its upstream neighbour's sample register, and
    the accumulator enable travels the same way. `c_shift` reaches every cell
    at the same edge (IO-COEF-001) but, since D-0032, through six registered
    copies, one a cell, and not as the port; `clk` and `rst` are broadcast. `r_up` and `c_in` come from the upstream neighbour, so the
    structure extends to more taps without a crossbar (PRM-TAPS-001). Checked by
    counting how many instantiations tie each port to a top-level input.

    Spire's netlist has no instances to count, so there the same statement is
    checked on what each cell register's next state is computed from
    (`fir6_netlist.spire_cone`): a cell reads its own registers, its upstream
    neighbour's and its own copy of `c_shift`; cell 5 reads the ports and the
    top level's last valid bit and registered `c_in` instead of a neighbour.
    """
    if emitter() == "spire":
        _spire_cell_to_cell()
        return
    assert len(cell_instances()) == N_TAPS
    c_shift = cell_connections("c_shift")
    assert len(c_shift) == N_TAPS and len(set(c_shift)) == N_TAPS and "c_shift" not in c_shift, (
        "each cell's shift enable is its own registered copy of c_shift (D-0032)")
    # A cell's results are `(s, k, c, x, en)`: ports result_0 .. result_4.
    for key, result, port in (("x_data", "result_3", "x_data"), ("acc_v", "result_4", "x_valid")):
        got = cell_connections(key)
        from_cells = set(got) & set(cell_connections(result))
        assert len(got) == N_TAPS and len(from_cells) == N_TAPS - 1, (
            f"{key}: cell 5 takes it from the top level, the other five from their "
            f"upstream neighbour (D-0031), got {got}")
        assert port not in got or key == "x_data", f"{key} is {port} delayed, not {port}"

    # Since D-0023 cell 5 takes the c_in port through its Booth encoder, so
    # what is counted is the five that take a neighbour's register — a cell's
    # third result, `result_2` — and the one that does not.
    c_in_sources = cell_connections("c_in")
    neighbours = set(cell_connections("result_2"))
    from_cells = [h for h in c_in_sources if h in neighbours]
    assert len(c_in_sources) == N_TAPS and len(from_cells) == N_TAPS - 1, (
        "only cell 5 takes c_in from the port (encoded); the other five take their "
        "neighbour's coefficient register (IO-COEF-001, D-0003)")
    assert "c_in" not in c_in_sources, "cell 5's c_in is the encoded port, not the port"

    for key, result in (("s_up", "result_0"), ("k_up", "result_1")):
        sources = cell_connections(key)
        assert len(sources) == N_TAPS and not set(sources) & {
            "x_data", "x_valid", "c_shift", "c_in"}, (
            f"{key} comes from the upstream neighbour or cell 5's zero, never a port")
        assert len(set(sources) & set(cell_connections(result))) == N_TAPS - 1, (
            f"five cells take {key} from their upstream neighbour's {result}")


def _spire_cell_to_cell() -> None:
    cells = spire_cells()
    top = spire_top()
    for k in range(N_TAPS):
        own = {f"cell{k}_{v}" for v in cells[f"cell{k}"]}
        if k + 1 < N_TAPS:
            upstream = {f"cell{k + 1}_{v}" for v in cells[f"cell{k + 1}"]}
        else:
            upstream = {"x_data", "v4", "c_in_q"}
        for var in cells[f"cell{k}"]:
            cone = spire_cone(f"cell{k}_{var}")
            stray = cone - own - upstream - {f"sh{k}"}
            assert not stray, f"cell{k}_{var} reads {sorted(stray)}: not its own cell, its neighbour or sh{k}"
    # The chained edges, by name: the sample, the enable, the coefficient, the pair.
    for k in range(N_TAPS - 1):
        assert spire_cone(f"cell{k}_x") == {f"cell{k + 1}_x"}
        for e in ("en", "en1", "en2", "en3"):
            assert spire_cone(f"cell{k}_{e}") == {f"cell{k + 1}_en"}
        assert spire_cone(f"cell{k}_coef") == {f"cell{k}_coef", f"cell{k + 1}_coef", f"sh{k}"}
        assert spire_cone(f"cell{k}_kd") == {f"cell{k + 1}_k_lo", f"cell{k + 1}_k_hi"}
        assert {f"cell{k + 1}_s_lo", f"cell{k + 1}_s_hi"} <= spire_cone(f"cell{k}_a0")
    assert spire_cone("cell5_x") == {"x_data"}
    assert spire_cone("cell5_en") == {"v4"}
    assert spire_cone("cell5_coef") == {"cell5_coef", "c_in_q", "sh5"}, (
        "only cell 5 takes the coefficient from the (registered, encoded) port")
    assert spire_cone("cell5_kd") == set(), "cell 5's upstream pair is the constant zero"
    # Each cell's shift enable is its own registered copy of c_shift (D-0032).
    for k in range(N_TAPS):
        assert spire_cone(f"sh{k}") == {"c_shift"} and top[f"sh{k}"]["keep"]


def test_every_cell_holds_its_own_enable_registers():
    """MAC-CELL-001, D-0019, D-0031: four `AccEnReg` per cell, one flip-flop each.

    Registers with one input are one register to synthesis, which is why each
    copy is a module instance of its own; `pnr/config.mk` keeps that module's
    hierarchy so the copies survive place-and-route. Here: the module is one
    1-bit register and nothing else, and every cell instantiates it four times.

    Spire's netlist is flat, so there is no hierarchy to keep: each copy is a
    register written in a `(* keep *)` always block of its own, which Yosys
    carries onto the flip-flop so that `opt_merge` leaves it alone
    (`hw-spire/mac_cell.py`).
    """
    if emitter() == "spire":
        for k, regs in spire_cells().items():
            kept = {v: (r["width"], r["reset"]) for v, r in regs.items() if r["keep"]}
            assert kept == {"en": (1, True), "en1": (1, True), "en2": (1, True),
                            "en3": (1, True), "x": (SAMPLE_W, False)}, (
                f"{k} keeps {ENABLES_PER_CELL} reset enable copies and its sample register "
                f"apart, and nothing else, got {kept}")
        body = module_body(WRAPPER)
        for name, reg in spire_registers().items():
            if reg["keep"]:
                assert re.search(rf"\(\* keep \*\) always @\([^)]*\) begin\n(?:\s*if \(rst\) begin\n)?"
                                 rf"\s*{name} <=", body), f"{name} is not in a (* keep *) block of its own"
        return
    assert register_widths(ACC_EN_REG) == [1], "AccEnReg is one flip-flop"
    assert register_widths(SAMPLE_REG) == [SAMPLE_W], "SampleReg is one Wx-bit register"
    for mod in dict.fromkeys(m for m, _ in cell_instances()):
        insts = instances(mod, ACC_EN_REG)
        assert len(insts) == ENABLES_PER_CELL, (
            f"{mod} holds {ENABLES_PER_CELL} AccEnReg, got {len(insts)}")
        assert len(instances(mod, SAMPLE_REG)) == 1, f"{mod} holds one SampleReg"
    assert register_widths(BIT_REG) == [1], "BitReg is one flip-flop"
    config = (Path(__file__).resolve().parents[1] / "pnr" / "config.mk").read_text()
    assert re.search(rf"^export\s+SYNTH_KEEP_MODULES\s*=\s*{ACC_EN_REG}\s+{SAMPLE_REG}\s+{BIT_REG}\s*$",
                     config, re.M), (
        "pnr/config.mk keeps AccEnReg's, SampleReg's and BitReg's hierarchy, "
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


# Which registers reset (ARCH-RESET-001): the valid pipeline and the enable
# copies, and nothing else since D-0028 (the data registers) and D-0029 (the
# coefficient). Keyed by the module that owns them and the state variable's
# name, which pyCircuit 6 carries into the instance name.
RESET_REGS = {
    ROOT: {"x_valid_q", "v1", "v2", "v3", "v4", "v_o0", "v_o1", "v_o2", "v_o3", "y_valid_q"},
    ACC_EN_REG: {"q"},
}
NO_RESET_D0028 = {
    ROOT: {"oa", "oc0", "oc1", "y_q"},
    CELL: {"s_lo", "s_hi", "k_lo", "k_hi", "r0", "r1", "r2", "r3", "r4", "p0", "p1", "p2",
           "p3", "o0", "o1", "o2", "q0", "q1", "a0", "a1", "kd"},
    SAMPLE_REG: {"q"},
    BIT_REG: {"q"},     # D-0031's sign copies, read only under y_valid
}
NO_RESET_D0029 = {CELL: {"coef"}}


# The same registers in Spire's flat netlist (`hw-spire/`): a module's state
# variable is `cell<k>_<var>` in each cell for CELL, a top-level name for ROOT,
# and the copies by the names the Spire source gives them.
_SPIRE_NAMES = {
    ACC_EN_REG: lambda var: [f"cell{k}_{e}" for k in range(N_TAPS) for e in ("en", "en1", "en2", "en3")],
    SAMPLE_REG: lambda var: [f"cell{k}_x" for k in range(N_TAPS)],
    BIT_REG: lambda var: [f"sh{k}" for k in range(N_TAPS)] + [f"ysign{i}" for i in range(3)],
    CELL: lambda var: [f"cell{k}_{var}" for k in range(N_TAPS)],
    ROOT: lambda var: [var],
}


def _check_resets(table: dict, want: bool, why: str) -> None:
    """Every register `table` names resets (`want`) or does not, whichever emitter."""
    if emitter() == "spire":
        regs = spire_registers()
        for module, names in table.items():
            for var in names:
                for name in _SPIRE_NAMES[module](var):
                    assert name in regs, f"no register {name}"
                    assert regs[name]["reset"] == want, f"{name}: {why}"
        return
    for module, regs in table.items():
        assert set(registers(module)) >= regs
        for reg in regs:
            assert _resets(module, reg) == want, f"{module}.{reg}: {why}"


def _resets(module: str, reg: str) -> bool:
    """Whether register `reg` of `module` is reset by the block's `rst`.

    A register has no reset when its storage primitive has no `rst` port, is a
    `pyc_no_reset` specialisation, or when its instance ties that port to a
    constant zero; otherwise `rst` reaches it.
    """
    prim, _ = registers(module)[reg]
    if "rst" not in verilog_ports(prim):
        return False
    # pyCircuit 6's spelling: state declared without an initializer is a
    # register whose `pyc_no_reset` is 1, specialised by gen-rtl.sh into its
    # own `*_no_reset1` module; its `rst` port is wired and never read.
    if re.search(r"parameter \[0:0\] pyc_no_reset = 1;", module_body(prim)):
        return False
    body = module_body(module)
    inst = re.search(rf"pyc_instance_{re.escape(reg)}\s*\((.*?)\);", body, re.S)
    tie = re.search(r"\.rst\(([^)]*)\)", inst.group(1))
    return not re.fullmatch(r"\s*(1'b0|1'd0|0)\s*", tie.group(1))


def test_the_valid_bits_and_the_enable_copies_reset():
    """ARCH-RESET-001, FIR-RESET-001: reset clears the valid pipeline and every
    cell's enable copy, so a sample in flight at a reset is never accumulated
    and never presented."""
    _check_resets(RESET_REGS, True, "has no reset")


def test_the_data_registers_have_no_reset():
    """D-0028: the pair, both product stage registers, the sample registers,
    the output adder's stage register and the output register have no reset —
    each is read only under a valid bit, which reset clears."""
    _check_resets(NO_RESET_D0028, False, "is reset (D-0028)")


def test_the_coefficient_registers_have_no_reset():
    """D-0029: the coefficient register has no reset — a load after every reset
    (IO-COEF-001) defines it; its reset gate sat on `c_shift`'s path to its
    enable, the one that bound 153.8 ps."""
    _check_resets(NO_RESET_D0029, False, "is reset (D-0029)")


def test_flip_flop_count_is_con_res_001s_default_column():
    """CON-RES-001: 216 + 1836 + 90 + 24 + 48 + 96 + 21 + 10 + 14 = 2355 register bits at W = 18.

    Counted from the netlist rather than from the parameter table, because the
    clause is a statement about the block and not about the generator. Since
    D-0031 a cell holds its pair in halves, seventeen more W-bit rows (the five
    Booth rows, the product stages' four, three and two, stage A's three), the
    coefficient, four enable copies and its sample; the top level the output
    adder's registers, the output register, its sign's three copies and ten
    valid bits; since D-0032 also the registered `c_in` and `c_shift`'s six
    copies, one a cell. Synthesis prunes the stage rows' constant bits and cell 5's
    constant pair, which `test_ndf_surface.py` compares against the mapped
    netlist separately.
    """
    width = acc_widths()[0]
    if emitter() == "spire":
        sc = spire_cells()
        cells = [[r["width"] for r in sc[f"cell{k}"].values()] for k in range(N_TAPS)]
    else:
        by_instance = {inst: mod for mod, inst in cell_instances()}
        cells = [register_widths(by_instance[f"cell{k}"])
                 + register_widths(ACC_EN_REG) * ENABLES_PER_CELL
                 + register_widths(SAMPLE_REG)
                 for k in range(N_TAPS)]
    per_cell = sum(cells[0])
    assert all(sum(c) == per_cell for c in cells)

    assert N_TAPS * (per_cell - CW - ENABLES_PER_CELL - SAMPLE_W) == 216 + 1836, (
        "CON-RES-001: 6 x 2 x 18 = 216 accumulator and 6 x 17 x 18 = 1836 stage bits")
    assert per_cell - CW - ENABLES_PER_CELL - SAMPLE_W == (2 + STAGE_ROWS) * width

    if emitter() == "spire":
        top = spire_top()
        n_copies = sum(1 for r in top.values() if r["keep"])
        total = N_TAPS * per_cell + sum(r["width"] for r in top.values())
    else:
        n_copies = len(instances(ROOT, BIT_REG))
        copies = sum(register_widths(BIT_REG)) * n_copies
        total = N_TAPS * per_cell + sum(register_widths(ROOT)) + copies
    assert n_copies == 3 + N_TAPS, (
        "D-0031's three sign copies and D-0032's six c_shift copies")
    assert total == 2355, (
        f"CON-RES-001 counts 2355 register bits at W = 18, netlist has {total}")

def test_arithmetic_is_six_trees_and_one_adder():
    """CON-RES-001: six multiply-add trees, one carry-propagate adder.

    No cell holds a `*` or a `+`: the partial products and the upstream pair go
    into one tree of 3:2 compressors, which is XOR, AND and OR and nothing else,
    and the pair it produces is registered unresolved (MAC-CELL-001). The one
    adder is the top level's, checked in
    `test_the_block_is_six_cells_a_valid_pipeline_and_an_output_register`. A
    multiplier reappearing in a cell would be its own final carry-propagate
    adder coming back, which is the wall D-0014 removed.

    In Spire's flat netlist the cells and the top level are one module: no `*`
    anywhere, and every `+` is the output adder's, which the test above counts
    — the same claim, since no `+` can then be a cell's.
    """
    if emitter() == "spire":
        body = module_body(WRAPPER)
        assert not re.search(r" \* ", body)
        assert len(re.findall(r" \+ ", body)) == len(spire_adder_widths())
        return
    for mod in {mod for mod, _ in cell_instances()} | {ACC_EN_REG, SAMPLE_REG}:
        cell = module_body(mod)
        assert not re.search(r" \* ", cell), (
            f"{mod} holds a multiplier — MAC-CELL-001 spells it as a tree")
        assert not re.search(r" \+ ", cell), (
            f"{mod} holds an adder — MAC-CELL-001's pair is never resolved in a cell")
    assert not re.search(r" \* ", module_body(ROOT))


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
    points built from one source (`--acc-mode uniform`), and the tapered mode
    was refused by the generator (D-0014). pyCircuit 6 captures the source
    instead of running it, and a Module that owns state accepts no static
    parameter ("typed transaction modules do not accept static parameters"), so
    `W` is the literal `ACC_W` in `mac_cell.py` — with the output adder's chunk
    widths and the Booth constant derived from it by hand — and the explore
    point is a source edit, not a flag. Tapering stays unbuildable for D-0014's
    reason, now with no flag to refuse. Skipped, not deleted, so the gap shows
    in every run's summary.
    """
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
