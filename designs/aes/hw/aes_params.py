"""Parameters of the AES-128 accelerator, each quoted from the clause that owns it.

`designs/aes/ndf/` is ground truth. Every number below names its clause, so a
reader can check it against the tree without reading the hardware source, and
`designs/aes/tests/data/ndf_rtl_surface.yaml` reads it back against the clause
on every run (the `params` stage).

Host Python, never captured: pyCircuit admits only literal constants in a
captured file, so `aes128_top.py` and `aes_round.py` repeat the few they need
with the same citation, and the tests hold the emitted Verilog to the numbers
here — which is what holds the copies together.

Written for `scripts/ndf2rtl.py`'s gate from `designs/aes/ndf/`. Committed
source, not a build artifact: nothing in the flow regenerates this file, and
`scripts/flow.sh --design aes impl-gate` is the stage that re-measures it.
"""

from __future__ import annotations

# IO-SIG-001: the three 128-bit ports.
KEY_W = 128         # key
BLOCK_W = 128       # pt and ct

# AES-CIPHER-001: Nr = 10 rounds; AES-LAT-001: L = 11 cycles, one for the load
# (the initial AddRoundKey) and one per round.
ROUNDS = 10
LATENCY = ROUNDS + 1

# ARCH-BLOCK-001 / CON-RES-001: the block's registers.
STATE_BITS = BLOCK_W         # state, which is ct
RKEY_BITS = KEY_W            # rkey, the round key last used
ROUND_BITS = 4               # round, 0 .. 10
OUT_VALID_BITS = 1
CONTROL_BITS = ROUND_BITS + OUT_VALID_BITS
REGISTER_BITS = STATE_BITS + RKEY_BITS + CONTROL_BITS

# ARCH-ROUND-001 / ARCH-KEY-001 / CON-RES-001: the S-boxes.
SBOX_ROUND = 16              # SubBytes, one per state byte
SBOX_KEY = 4                 # SubWord
SBOXES = SBOX_ROUND + SBOX_KEY
MEMORIES = 0
