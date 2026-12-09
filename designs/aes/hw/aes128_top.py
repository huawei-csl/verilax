"""AES-128 encryption accelerator — top level, ARCH-BLOCK-001.

    ct = Cipher(pt, KeyExpansion(key))        FIPS-197, Nk = 4, Nb = 4, Nr = 10

for one 128-bit key and one 128-bit plaintext block per request, one round per
clock, the ciphertext presented L = 11 cycles after the request is accepted
(CHR-INTENT-001, AES-LAT-001, D-0002) and held until it is taken (IO-BP-001,
D-0004).

ARCH-BLOCK-001 says the block MUST consist of exactly six parts, and this file
is those six:

  1. `state`, 128 bits — the cipher state, one value per round; it is `ct`
     (ARCH-ROUND-001, IO-OUT-001);
  2. `rkey`, 128 bits — the round key last used (ARCH-KEY-001);
  3. `rnd`, 4 bits — the round the next edge computes, 0 when idle
     (ARCH-CTRL-001; the clause calls it `round`, a Python builtin);
  4. `out_valid`, 1 bit — a result is on `ct` and not yet taken (ARCH-CTRL-001);
  5. the round function, once: `sub_shift`, and `mix_columns_add` — MixColumns
     with the round-key XOR folded into its trees (aes_round.py) — sixteen
     S-boxes;
  6. the key step, once: `key_step` (aes_round.py), four S-boxes.

261 register bits and twenty S-boxes (CON-RES-001), and no other state: no
output register (D-0004 (b) rejected one), no stored schedule (ARCH-KEY-001).

Cycle by cycle (ARCH-ROUND-001, ARCH-KEY-001, ARCH-CTRL-001):

    edge that accepts           state <= pt ^ key           rkey <= key   rnd <= 1
    edge with rnd = j, 1..9     state <= MC(SR(SB(state))) ^ next_rkey    rnd <= j + 1
    edge with rnd = 10          state <=    SR(SB(state))  ^ next_rkey    rnd <= 0, out_valid <= 1
    edge with out_valid and out_ready                                     out_valid <= 0

with `next_rkey = KeyStep(rkey, Rcon[j])` and `rkey <= next_rkey` at every
round edge. A request is accepted when `in_valid` and `in_ready` are high, and

    in_ready = (rnd == 0) AND (NOT out_valid OR out_ready)          IO-IN-001

the one combinational path through the block, from `out_ready` (D-0004).
While a result waits `in_ready` is low, nothing is accepted, `state` is not
loaded, and `ct` holds (IO-BP-001).

Reset: pyCircuit owns the clock and a synchronous active-high reset, which
returns every state declaration below to its initial value — idle, `out_valid`
low, `state` and `rkey` zero (ARCH-RESET-001). `hdl/scripts/gen-rtl.sh` names
them `clk` and `rst` and emits the `AesResult` fields as `in_ready`,
`out_valid` and `ct`, so the ports are IO-SIG-001's nine.

Written for `scripts/ndf2rtl.py`'s gate from `designs/aes/ndf/`. Committed
source, not a build artifact: nothing in the flow regenerates this file,
`designs/aes/build/` is where generated files go, and `scripts/flow.sh --design
aes impl-gate` is the stage that re-measures it.
"""

# ruff: noqa: F823 -- the Rules below update Module-owned state.
import pycircuit as ac

from aes_round import key_step, mix_columns_add, rcon_of, sub_shift

ROUNDS = 10         # AES-CIPHER-001: Nr = 10; ARCH-CTRL-001: rnd runs 1 .. 10


@ac.struct
class AesResult:
    """IO-SIG-001's three outputs."""

    in_ready: ac.u1
    out_valid: ac.u1
    ct: ac.bits[128]


@ac.module
def Aes128Top(in_valid: ac.u1, key: ac.bits[128], pt: ac.bits[128],
              out_ready: ac.u1) -> AesResult:
    # ── 1-4, the state: 261 bits, all zero at reset (ARCH-RESET-001) ─────
    state: ac.bits[128] = 0
    rkey: ac.bits[128] = 0
    rnd: ac.u4 = 0
    out_valid: ac.u1 = 0

    # IO-IN-001 / ARCH-CTRL-001: idle, and no result held that is not being
    # taken in this cycle.
    in_ready = (rnd == 0) & ((out_valid == 0) | out_ready)
    accept = in_valid & in_ready

    # Module-scope names without an annotation are wires; an annotated one
    # would be a register.

    # ── 5-6, one round and one key step, every cycle ──────────────────
    # Computed from whatever `state`, `rkey` and `rnd` hold; kept only at a
    # round edge. Round 10 omits MixColumns (AES-CIPHER-001).
    next_rkey = key_step(rkey, rcon_of(rnd))
    shifted = sub_shift(state)
    mixed = mix_columns_add(shifted, next_rkey)     # rounds 1 .. 9
    final = shifted ^ next_rkey                     # round 10
    last = rnd == ROUNDS

    @ac.rule
    def datapath() -> None:
        if accept:
            state = pt ^ key                    # the initial AddRoundKey is the load
            rkey = key                          # round key 0
        elif rnd != 0:
            if last:
                state = final
            else:
                state = mixed
            rkey = next_rkey

    @ac.rule
    def control() -> None:
        if accept:
            rnd = 1
        elif last:
            rnd = 0
        elif rnd != 0:
            rnd = rnd + 1
        # Set by the edge with rnd = 10, cleared by the edge that hands the
        # result over; the two never coincide, because out_valid is high only
        # with rnd = 0 (ARCH-CTRL-001).
        if last:
            out_valid = 1
        elif out_valid & out_ready:
            out_valid = 0

    return AesResult(in_ready=in_ready, out_valid=out_valid, ct=state)
