"""Read facts out of the generated Verilog.

`designs/fir10ghz/build/fir6_top.v` is what `gen-rtl.sh` writes and what `yosys`
elaborates, so the structural clauses — IO-SIG-001's port list, ARCH-BLOCK-001's
cell count, CON-RES-001's flip-flops — are checkable there and only there. A
count taken from the pyCircuit source would confirm the generator agrees with
itself.
"""

from __future__ import annotations

import re

# This run's build root: the design's own, or the one the flow moved it to
# (--build, --hdl) — one derivation, in fir6_build.py.
from fir6_build import BUILD

VERILOG = BUILD / "fir6_top.v"

# The modules a test names, as pyCircuit 6 emits them: `ac_<file>_<Module>`
# for a design module, and `fir6_top` for the wrapper `gen-rtl.sh` puts around
# them to give the ports IO-SIG-001's names. The wrapper is wiring only, so
# every structural clause except the port list is read in `ROOT`.
WRAPPER = "fir6_top"
ROOT = "ac_fir6_top_Fir6Top"
CELL = "ac_mac_cell_MacCell"
ACC_EN_REG = "ac_mac_cell_AccEnReg"
SAMPLE_REG = "ac_mac_cell_SampleReg"
BIT_REG = "ac_mac_cell_BitReg"

# `input wire [7:0] x;` as sv2v writes pyCircuit's ports, and `input [7:0] x;`
# as Spire writes its own.
_DECL = re.compile(r"^\s*(input|output)\s+(?:wire\s+)?(?:\[(\d+):(\d+)\]\s*)?(\w+)\s*;", re.M)
_REG_INST = re.compile(r"^\s*(dffe?_\w+)\s*(?:#\s*\((?:[^()]|\([^()]*\))*\))?\s*pyc_instance_(\w+)\s*\(", re.M)


def source() -> str:
    return VERILOG.read_text()


def module_body(name: str) -> str:
    """Everything from `module <name> (` to its `endmodule`."""
    text = source()
    start = re.search(rf"^module\s+{re.escape(name)}\s*\(", text, re.M)
    if start is None:
        raise KeyError(f"no module {name} in {VERILOG}")
    end = text.index("endmodule", start.end())
    return text[start.start():end]


def verilog_ports(module: str) -> dict[str, tuple[str, int]]:
    """`{name: (direction, width)}` for one module's port declarations."""
    return {name: (direction, int(hi) - int(lo) + 1 if hi else 1)
            for direction, hi, lo, name in _DECL.findall(module_body(module))}


def instances(parent: str, module: str) -> list[str]:
    """The instance names `module` has in `parent`, `pyc_instance_` stripped.

    pyCircuit names an instance `pyc_instance_<name>` after the source binding
    it came from (`cell5 = MacCell(...)`, `en = AccEnReg(...)`).
    """
    return re.findall(rf"^\s*{re.escape(module)}\s+pyc_instance_(\w+)\s*\(",
                      module_body(parent), re.M)


_CELL_INST = re.compile(rf"^\s*({CELL})\s+pyc_instance_(cell\d+)\s*\(", re.M)


def cell_instances() -> list[tuple[str, str]]:
    """`[(module, instance)]` for every cell the design's root instantiates.

    The instance names — `cell0` … `cell5` — carry the chain order DEF-CELL-001
    numbers; `fir6_top.py` binds each cell to that name, and pyCircuit names the
    instance `pyc_instance_<name>`.
    """
    return [(m.group(1), m.group(2)) for m in _CELL_INST.finditer(module_body(ROOT))]


def _cell_blocks() -> list[str]:
    body = module_body(ROOT)
    return [body[m.start():body.index(");", m.end())]
            for m in _CELL_INST.finditer(body)]


def cell_connections(key: str) -> list[str]:
    """What each cell instance in `ROOT` ties its port `key` to, in source order.

    A cell's results are its ports `result_0`, `result_1`, `result_2` — the
    `(s, k, c)` tuple `MacCell` returns, in that order.
    """
    return re.findall(rf"\.{re.escape(key)}\((\w+)\)", "".join(_cell_blocks()))


def adder_widths(module: str) -> list[int]:
    """The result width of every `+` in `module`.

    pyCircuit 6 emits an add as `assign <net> = <a> + <b>;`, with `<net>`
    declared at the operands' width.
    """
    body = module_body(module)
    out = []
    for net in re.findall(r"^\s*assign\s+(\w+)\s*=\s*\w+\s*\+\s*\w+\s*;", body, re.M):
        decl = re.search(rf"^\s*wire\s+(?:\[(\d+):0\]\s+)?{re.escape(net)}\s*;", body, re.M)
        out.append(int(decl.group(1)) + 1 if decl.group(1) else 1)
    return out


def register_widths(module: str) -> list[int]:
    """The width of every register instantiated directly in `module`.

    pyCircuit 6 lowers each state variable to one `dff`/`dffe` storage child,
    which sv2v specialises per payload type (`dff_84278`, …); the width is the
    specialisation's `d` port. This is the flip-flop inventory CON-RES-001
    counts.
    """
    widths = {}
    out = []
    for prim, _inst in _REG_INST.findall(module_body(module)):
        if prim not in widths:
            widths[prim] = verilog_ports(prim)["d"][1]
        out.append(widths[prim])
    return out


def registers(module: str) -> dict[str, tuple[str, int]]:
    """`{state variable: (primitive, width)}` for every register in `module`."""
    out = {}
    for prim, inst in _REG_INST.findall(module_body(module)):
        out[inst] = (prim, verilog_ports(prim)["d"][1])
    return out


# ── either emitter ──────────────────────────────────────────────────────────
#
# The same design has two front ends (designs/fir10ghz/design.yaml, `rtl:` and
# `rtl-spire:`), and the structural clauses are about the block, so they are
# asked of whichever Verilog the run built. pyCircuit keeps the hierarchy — a
# `MacCell` instantiated six times inside `ROOT`, and the copies (`AccEnReg`,
# `SampleReg`, `BitReg`) as modules of their own — and Spire emits one flat
# `fir6_top` in which a cell is the registers `designs/fir10ghz/hw-spire/
# mac_cell.py` names `cell<k>_<state variable>`, and a copy is a register
# marked `keep`. Which file this is is read from the file itself, never from
# the environment: the question is what the test is looking at.
SPIRE_BANNER = "// Generated by Spire HDL"

_SPIRE_REG = re.compile(r"^\s*reg\s+(?:\[(\d+):(\d+)\]\s*)?(\w+)\s*;", re.M)
_SPIRE_BLOCK = re.compile(r"^  ((?:\(\* keep \*\) )?)always @\(([^)]*)\) begin\n(.*?)^  end$", re.S | re.M)
_SPIRE_CELL = re.compile(r"^cell(\d+)_(\w+)$")
_LITERAL = re.compile(r"\d+'[sS]?[bdhoBDHO][0-9a-fA-F_xzXZ]+")


def emitter() -> str:
    """`spire` or `pycircuit` — whichever wrote `VERILOG`."""
    return "spire" if source().lstrip().startswith(SPIRE_BANNER) else "pycircuit"


def spire_registers() -> dict[str, dict]:
    """`{name: {width, reset, keep, next, sens}}` for every register Spire declared.

    `reset` is whether the register has an arm in an `if (rst)` branch, `keep`
    whether its always block carries `(* keep *)`, `next` its next-state
    expression and `sens` its block's sensitivity list. Every declared register
    is assigned in exactly one block, or this refuses.
    """
    body = module_body(WRAPPER)
    regs = {name: {"width": int(hi) - int(lo) + 1 if hi else 1}
            for hi, lo, name in _SPIRE_REG.findall(body)}
    for attr, sens, block in _SPIRE_BLOCK.findall(body):
        arms = re.match(r"\s*if \(!?\w+\) begin\n(.*?)    end else begin\n(.*)    end\n$", block, re.S)
        cleared = set(re.findall(r"(\w+) <=", arms.group(1))) if arms else set()
        for name, rhs in re.findall(r"^\s*(\w+) <= (.*);$", arms.group(2) if arms else block, re.M):
            assert "next" not in regs[name], f"{name} is assigned in two always blocks"
            regs[name].update(reset=name in cleared, keep=bool(attr), next=rhs, sens=sens)
    unassigned = [n for n, r in regs.items() if "next" not in r]
    assert not unassigned, f"registers without a next state: {unassigned}"
    return regs


def spire_cone(name: str) -> set[str]:
    """The registers and ports register `name`'s next state is computed from:
    its next-state expression, followed through every `assign`ed wire."""
    body = module_body(WRAPPER)
    assigns = dict(re.findall(r"^\s*assign\s+(\w+)\s*=\s*(.*);$", body, re.M))
    regs = spire_registers()
    leaves, seen, todo = set(), set(), [regs[name]["next"]]
    while todo:
        for ident in re.findall(r"[A-Za-z_]\w*", _LITERAL.sub(" ", todo.pop())):
            if ident in seen:
                continue
            seen.add(ident)
            if ident in assigns:
                todo.append(assigns[ident])
            else:
                leaves.add(ident)
    return leaves


def spire_cells() -> dict[str, dict[str, dict]]:
    """`{cell<k>: {state variable: register}}` for the six cells of a Spire netlist."""
    out: dict[str, dict[str, dict]] = {}
    for name, reg in spire_registers().items():
        m = _SPIRE_CELL.match(name)
        if m:
            out.setdefault(f"cell{m.group(1)}", {})[m.group(2)] = reg
    return out


def spire_top() -> dict[str, dict]:
    """The registers of the top level — outside every cell."""
    return {n: r for n, r in spire_registers().items() if not _SPIRE_CELL.match(n)}


def spire_adder_widths() -> list[int]:
    """The modular width of every `+`: the width its operands are extended to.

    pyCircuit's `+` is same-width and wrapping, so `adder_widths` reads its
    result net; Spire's `+` is one bit wider than its operands, and the source
    slices the sum back to the operand width (`hw-spire/fir6_top.py`, `_add`),
    so the add modulo 2^w is the operands' w.
    """
    body = module_body(WRAPPER)
    decl = {name: int(hi) + 1 if hi else 1 for hi, name in
            re.findall(r"^\s*wire\s+(?:\[(\d+):0\]\s*)?(\w+)\s*;", body, re.M)}
    return [max(decl[a], decl[b]) for a, b in
            re.findall(r"^\s*assign\s+\w+\s*=\s*\((\w+) \+ (\w+)\);", body, re.M)]
