"""What the block IS, read off its source and its emitted Verilog: the ports,
the registers, the S-boxes, the S-box table and the round constants.

Two kinds of test, marked apart (conftest.py):

* `needs_rtl` — read `designs/aes/build/aes128_top.v`, the file `gen-rtl.sh`
  writes: IO-SIG-001's port list and CON-RES-001's register bits. The rtl leg
  only: a netlist of ASAP7 cells has no storage children to count.
* unmarked — read the pyCircuit source under `designs/aes/hw/`, which needs no
  build: the S-box table against the oracle (all 256), the Rcon arms against
  KEY-RCON-001, and CON-RES-001's twenty S-boxes as twenty call sites each
  reached once. pyCircuit inlines helpers, so after emission an S-box is not a
  thing the Verilog names; the source is where the count is a structural fact.

Every number compared comes from `aes_params.py` (held to the clauses by the
surface map) or is read out of a clause here.
"""
from __future__ import annotations

import ast
import os
import re
import sys
from pathlib import Path

import pytest

import aes_model
import aes_ndf

HW = Path(__file__).resolve().parents[1] / "hw"
BUILD = Path(__file__).resolve().parents[1] / "build"
sys.path.insert(0, str(HW))
import aes_params as P  # noqa: E402

VERILOG = Path(os.environ.get("FIR6_VERILOG") or (BUILD / "aes128_top.v"))
CORE = "ac_aes128_top_Aes128Top"
WRAPPER = "aes128_top"


# ── the source ──────────────────────────────────────────────────────────────

def _tree(name: str) -> ast.Module:
    return ast.parse((HW / name).read_text())


def _func(tree: ast.Module, name: str) -> ast.FunctionDef:
    return next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)


def _match_arms(fn: ast.FunctionDef) -> dict[int, int]:
    """`case K: out = V` arms of the one match in a helper."""
    m = next(n for n in ast.walk(fn) if isinstance(n, ast.Match))
    arms = {}
    for case in m.cases:
        (stmt,) = case.body
        arms[case.pattern.value.value] = stmt.value.value
    return arms


def test_the_sbox_table_is_the_oracles_sbox():
    """AES-SBOX-001 at all 256 inputs: the table in aes_sbox.py, read from its
    literal, equals the oracle's S-box computed from the definition — and the
    helper returns the table indexed by its argument, nothing else."""
    fn = _func(_tree("aes_sbox.py"), "sbox")
    (decl,) = [n for n in fn.body if isinstance(n, ast.AnnAssign) and n.target.id == "table"]
    table = [e.value for e in decl.value.elts]
    assert len(table) == 256
    read = next(n for n in fn.body if isinstance(n, ast.AnnAssign) and n.target.id == "out")
    assert ast.unparse(read.value) == "table[a]"
    wrong = [a for a in range(256) if table[a] != aes_model.SBOX[a]]
    assert not wrong, f"S-box entries that differ from AES-SBOX-001: {[hex(a) for a in wrong]}"


def test_rcon_arms_are_key_rcon_001s_table():
    """KEY-RCON-001's table, read from the clause, against rcon_of's arms."""
    block = aes_ndf.normative("KEY-RCON-001").splitlines()
    js = [int(x) for x in next(r for r in block if r.startswith("j ")).split()[1:]]
    xs = [int(x, 16) for x in next(r for r in block if r.startswith("x^")).split()[1:]]
    assert len(js) == P.ROUNDS
    assert _match_arms(_func(_tree("aes_round.py"), "rcon_of")) == dict(zip(js, xs))


def _calls(node: ast.AST, name: str) -> int:
    return sum(1 for n in ast.walk(node)
               if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == name)


def test_twenty_sboxes_each_reached_once():
    """CON-RES-001: 16 S-boxes in SubBytes and 4 in the key step, and the round
    function and the key step each instantiated once (ARCH-BLOCK-001)."""
    rnd = _tree("aes_round.py")
    assert _calls(_func(rnd, "sub_shift"), "sbox") == P.SBOX_ROUND
    assert _calls(_func(rnd, "key_step"), "sbox") == P.SBOX_KEY
    assert _calls(rnd, "sbox") == P.SBOXES, "no S-box outside those two helpers"
    top = _tree("aes128_top.py")
    assert _calls(top, "sub_shift") == 1 and _calls(top, "key_step") == 1
    assert _calls(top, "mix_columns_add") == 1 and _calls(top, "sbox") == 0


# ── the emitted Verilog ─────────────────────────────────────────────────────

def _module(name: str) -> str:
    text = VERILOG.read_text()
    m = re.search(rf"^module {re.escape(name)} \((.*?)^endmodule", text, re.S | re.M)
    assert m, f"no module {name} in {VERILOG}"
    return m.group(1)


def _ports(body: str) -> dict[str, tuple[str, int]]:
    out = {}
    for d, hi, name in re.findall(r"^\s*(input|output) wire (?:\[(\d+):0\] )?(\w+);", body, re.M):
        out[name] = (d, int(hi) + 1 if hi else 1)
    return out


@pytest.mark.needs_rtl
def test_port_list_is_exactly_io_sig_001():
    """IO-SIG-001: "The block MUST present exactly these signals, and no others",
    name for name and width for width, read from the clause's table."""
    want = {}
    for row in aes_ndf.normative("IO-SIG-001").splitlines():
        f = row.split()
        if len(f) >= 3 and f[1] in ("in", "out"):
            want[f[0]] = ("input" if f[1] == "in" else "output", int(f[2]))
    assert len(want) == 9
    assert _ports(_module(WRAPPER)) == want
    assert want["key"][1] == P.KEY_W and want["ct"][1] == P.BLOCK_W


@pytest.mark.needs_rtl
def test_registers_are_con_res_001s():
    """CON-RES-001 / ARCH-BLOCK-001: state 128, rkey 128, round 4, out_valid 1
    — 261 register bits and no other register in the block."""
    core = _module(CORE)
    regs = {name: prim for prim, name in re.findall(r"^\s*(dffe?_\w+) pyc_instance_(\w+)\(", core, re.M)}
    widths = {}
    for name, prim in regs.items():
        body = _module(prim)
        hi = re.search(r"output wire \[(\d+):0\] q;", body)
        widths[name] = int(hi.group(1)) + 1 if hi else 1
    assert widths == {"state": P.STATE_BITS, "rkey": P.RKEY_BITS,
                      "rnd": P.ROUND_BITS, "out_valid": P.OUT_VALID_BITS}
    assert sum(widths.values()) == P.REGISTER_BITS
    # and no register outside the core: the wrapper is wiring
    assert not re.search(r"^\s*dffe?_\w+ ", _module(WRAPPER), re.M)


@pytest.mark.needs_rtl
def test_reset_is_synchronous():
    """IO-SIG-001: `rst` is a synchronous reset, active high: every register
    primitive is clocked by `posedge clk` alone, and loads its initial value
    when `rst` is high."""
    prims = re.findall(r"^module (dffe?_\w+) \(", VERILOG.read_text(), re.M)
    assert prims
    for name in prims:
        body = _module(name)
        assert "always @(posedge clk)" in body, name
        assert "posedge rst" not in body and "negedge rst" not in body, name
        assert re.search(r"if \(rst(?: && !pyc_no_reset)?\)\s+q_current <= init;", body), name


def test_every_register_resets_to_zero_in_the_source():
    """ARCH-RESET-001: idle, out_valid low, state and rkey all zero. The state
    declarations of Aes128Top are its only registers (pyCircuit allocates one
    per module-scope annotation), and each is initialised to 0, which is what
    the synchronous reset loads. `rkey` is not a port, so this is the one place
    its reset value is checked; `state` is also checked on `ct` in every
    reset run of test_aes_rtl.py."""
    top = _func(_tree("aes128_top.py"), "Aes128Top")
    decls = {n.target.id: n.value for n in top.body
             if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)}
    assert set(decls) == {"state", "rkey", "rnd", "out_valid"}
    assert all(isinstance(v, ast.Constant) and v.value == 0 for v in decls.values())
