"""Structure — VER-RES-001: the register count of the elaborated design against
CON-RES-001, and the round states at the `state` register against VER-MODEL-002.

The netlist half reads the Verilog `gen-rtl.sh` emitted, elaborated by yosys
(`proc`, then `flatten` and `opt_clean` for the register count, which merges
nothing a synthesis tool would keep apart and adds nothing):

    state register bits      128  }
    round-key register bits  128  }  261 flip-flop bits in all, CON-RES-001
    control register bits      5  }
    S-box instances           20     16 in SubBytes, 4 in the key step
    memories                   0

and, because VER-RES-001's second half observes "the `state` register" through
the `ct` port, that every bit of `ct` is driven directly by the Q of one 128-bit
flip-flop — that the port *is* the register, as IO-BP-001 says it is, and not a
copy that happens to agree.

The round-state half runs the KAT vectors and records `ct` in the eleven cycles
after each acceptance: they MUST equal the oracle's eleven states, the state
after the AddRoundKey of rounds 0 .. 10 (VER-MODEL-002). That is what tells one
round per clock from any other mechanism with the same ports and latency.

Written by `scripts/ndf2rtl.py`'s clean-room regeneration of `aes` from
`designs/aes/ndf/` alone. Committed source, not a build artifact: nothing in the
flow regenerates this file, and `designs/aes/build/` is where generated files go.
"""

from __future__ import annotations

import json
import random
import shutil
import subprocess

import pytest

import aes_model
import aes_sim
from test_aes_model import FIPS_EXAMPLES

# CON-RES-001.
STATE_BITS = 128
RKEY_BITS = 128
CONTROL_BITS = 5          # round (4) and out_valid (1)
REGISTER_BITS = STATE_BITS + RKEY_BITS + CONTROL_BITS      # 261
SBOX_INSTANCES = 20
MEMORIES = 0

# The emitted module names: pyCircuit's ac_<file>_<Module> (gen-rtl.sh, step 1).
SBOX_MODULE = "ac_aes_sbox_SBox"
ROUND_MODULE = "ac_aes_round_RoundFunction"
KEY_MODULE = "ac_aes_round_KeyStep"

FF_TYPES = {"$dff", "$dffe", "$sdff", "$sdffe", "$sdffce", "$adff", "$adffe", "$aldff",
            "$aldffe", "$dffsr", "$dffsre"}
LATCH_TYPES = {"$dlatch", "$adlatch", "$dlatchsr", "$sr"}
MEMORY_TYPES = {"$mem", "$mem_v2", "$memrd", "$memrd_v2", "$memwr", "$memwr_v2",
                "$meminit", "$meminit_v2"}


def yosys_json(script: str, name: str) -> dict:
    if shutil.which("yosys") is None:
        pytest.fail("yosys is not on PATH — the structure of the netlist cannot be checked")
    out = aes_sim.BUILD / "regen-tests" / f"{name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    full = (f"read_verilog {aes_sim.VERILOG}; hierarchy -top {aes_sim.TOP} -check; proc; "
            f"{script}; write_json {out}")
    proc = subprocess.run(["yosys", "-q", "-p", full], text=True, capture_output=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return json.loads(out.read_text())


@pytest.fixture(scope="module")
def hierarchical():
    return yosys_json("opt_clean", "hierarchy")


@pytest.fixture(scope="module")
def flat():
    return yosys_json("flatten; opt_clean", "flat")


def count_instances(netlist: dict, module: str, of: str) -> int:
    """Instances of `of` anywhere under `module`, through the hierarchy."""
    total = 0
    for cell in netlist["modules"][module]["cells"].values():
        if cell["type"] == of:
            total += 1
        elif cell["type"] in netlist["modules"]:
            total += count_instances(netlist, cell["type"], of)
    return total


def test_sbox_and_round_instances(hierarchical):
    top = aes_sim.TOP
    assert count_instances(hierarchical, top, SBOX_MODULE) == SBOX_INSTANCES
    assert count_instances(hierarchical, top, ROUND_MODULE) == 1, "ARCH-BLOCK-001: one round function"
    assert count_instances(hierarchical, top, KEY_MODULE) == 1, "ARCH-BLOCK-001: one key step"
    assert count_instances(hierarchical, ROUND_MODULE, SBOX_MODULE) == 16
    assert count_instances(hierarchical, KEY_MODULE, SBOX_MODULE) == 4


def test_register_bits_and_no_memory(flat):
    cells = flat["modules"][aes_sim.TOP]["cells"].values()
    ffs = [c for c in cells if c["type"] in FF_TYPES]
    widths = sorted(int(c["parameters"]["WIDTH"], 2) for c in ffs)
    assert sum(widths) == REGISTER_BITS, f"flip-flop widths {widths}"
    assert widths == sorted([STATE_BITS, RKEY_BITS, 4, 1]), f"flip-flop widths {widths}"
    assert not [c for c in cells if c["type"] in LATCH_TYPES], "a latch in the netlist"
    assert len([c for c in cells if c["type"] in MEMORY_TYPES]) == MEMORIES


def test_ct_is_the_state_register(flat):
    mod = flat["modules"][aes_sim.TOP]
    ct_bits = mod["ports"]["ct"]["bits"]
    drivers = {}
    for name, cell in mod["cells"].items():
        if cell["type"] in FF_TYPES:
            for bit in cell["connections"]["Q"]:
                drivers[bit] = name
    owners = {drivers.get(bit) for bit in ct_bits}
    assert None not in owners, "a bit of ct is not driven by a flip-flop"
    assert len(owners) == 1, f"ct is driven by {len(owners)} registers"
    (owner,) = owners
    assert int(mod["cells"][owner]["parameters"]["WIDTH"], 2) == STATE_BITS
    assert mod["cells"][owner]["connections"]["Q"] == ct_bits, "ct is not the register, in order"


def check_round_states(model, pairs):
    drives = aes_sim.back_to_back(pairs)
    samples = aes_sim.simulate(model, drives)
    trace = aes_sim.check_ports(drives, samples)
    assert len(trace.requests) == len(pairs)
    for req in trace.requests:
        want = aes_model.round_states(req.key, req.pt)
        assert req.ct_seen == want, (
            f"round states of key={req.key:032x} pt={req.pt:032x}: first difference after "
            f"round {next(j for j, (a, b) in enumerate(zip(req.ct_seen, want)) if a != b)}")


def test_round_states_kat(model):
    check_round_states(model, [(k, p) for k, p, _ in FIPS_EXAMPLES])


def test_round_states_aesavs(model, aesavs_vectors):
    check_round_states(model, [(v.key, v.pt) for v in aesavs_vectors])


def test_round_states_random(model):
    """Beyond the clause's minimum: the same for 500 random requests."""
    rng = random.Random(0x5747E)
    check_round_states(model, [(rng.getrandbits(128), rng.getrandbits(128)) for _ in range(500)])
