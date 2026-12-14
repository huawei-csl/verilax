"""AES-128 encryption accelerator, one round per clock — top level, ARCH-BLOCK-001.

    ct = Cipher(pt, KeyExpansion(key))       FIPS-197, Nk = 4, Nb = 4, Nr = 10

one request (a key and a plaintext block) accepted under `in_valid`/`in_ready`,
its ciphertext presented under `out_valid`/`out_ready` `L` = 11 cycles later
(CHR-INTENT-001, AES-LAT-001, IO-SIG-001).

ARCH-BLOCK-001 says the block MUST consist of exactly six parts, and this file
is those six:

  1. `state`, 128 bits — the cipher state, one value per round (ARCH-ROUND-001);
     it is also the `ct` port (IO-BP-001, Q-002 closed on that reading);
  2. `rkey`, 128 bits — the round key last used (ARCH-KEY-001);
  3. `round`, 4 bits — the round the next clock edge computes, and the whole of
     the control state (ARCH-CTRL-001);
  4. `out_valid`, 1 bit — a result is on `ct` and not yet taken (ARCH-CTRL-001);
  5. one `RoundFunction` — SubBytes, ShiftRows, MixColumns, AddRoundKey;
  6. one `KeyStep` — RotWord, SubWord, Rcon and the four-word XOR chain.

261 register bits (CON-RES-001) and twenty S-boxes, sixteen in 5 and four in 6.

Cycle by cycle, a request accepted in cycle `t` — the edge at the end of `t`
loads `state <= pt ^ key` (the initial AddRoundKey, which costs no cycle of its
own), `rkey <= key` and `round <= 1`; the edges at the end of `t+1 .. t+10`
compute rounds 1 .. 10, each feeding `rkey` through the key step and `state`
through the round function with the key step's output; the last of them sets
`out_valid`, so the ciphertext is on `ct` with `out_valid` high from `t+11` until
the first cycle `out_ready` is high (AES-LAT-001, IO-OUT-001). Taking it frees
the block in that same cycle (IO-BP-001), so a consumer that never stalls sees
one acceptance every eleven cycles (CON-RATE-001).

The ports are the nine IO-SIG-001 lists. pyCircuit 6 owns the clock and reset
and names them `pyc_clk`/`pyc_rst`, and emits the `AesResult` Struct as one
packed port; `hdl/scripts/gen-rtl.sh` wraps the design in an `aes128_top` that
calls them `clk`/`rst`, `in_ready`, `out_valid` and `ct` — wiring, no logic.

Written by `scripts/ndf2rtl.py`'s clean-room regeneration of `aes` from
`designs/aes/ndf/` alone. Committed source, not a build artifact: nothing in the
flow regenerates this file, `designs/aes/build/` is where generated files go,
and `hdl/scripts/gen-rtl.sh --design aes` is what compiles it.
"""

# ruff: noqa: F823 -- the Rules below update Module-owned state.
import pycircuit as ac

from aes_round import BLOCK_W, KeyStep, RoundFunction

ROUND_W = 4         # ARCH-BLOCK-001 / CON-RES-001: `round` is a 4-bit register
NR = 10             # CHR-INTENT-001: Nr = 10 rounds; round 10 is the final round (DEF-ROUND-001)


@ac.struct
class AesResult:
    """IO-SIG-001's three outputs: the request side's ready, and the result with its strobe."""

    in_ready: ac.u1
    out_valid: ac.u1
    ct: ac.bits[BLOCK_W]


@ac.module
def Aes128Top(in_valid: ac.u1, key: ac.bits[BLOCK_W], pt: ac.bits[BLOCK_W],
              out_ready: ac.u1) -> AesResult:
    # ── 1-4. State ───────────────────────────────────────────────────
    # All four reset to zero (ARCH-RESET-001): idle, no result, and no key or
    # plaintext material left in `state` or `rkey` — the clause asks for the
    # last two even though both are loaded before they are read (CHR-SCOPE-003).
    # pyCircuit's reset is synchronous and active high, IO-SIG-001's `rst`; a
    # write proposed in a reset cycle is lost, so a request offered in one is
    # not taken — Q-004's reading 1, which this block implements and no
    # clause yet states.
    state: ac.bits[BLOCK_W] = 0
    rkey: ac.bits[BLOCK_W] = 0
    round: ac.bits[ROUND_W] = 0
    out_valid: ac.u1 = 0

    # ── 6. The key step: round key `round` from `rkey` (ARCH-KEY-001) ─
    next_rkey = KeyStep(rkey, round)

    # ── 5. The round function, keyed by the key step (ARCH-ROUND-001) ─
    # MixColumns is omitted exactly in round NR = 10 (AES-CIPHER-001).
    final = round == NR
    next_state = RoundFunction(state, next_rkey, final)

    # ── The request handshake (IO-IN-001, ARCH-CTRL-001) ─────────────
    # in_ready = idle AND (NOT out_valid OR out_ready): state and `out_ready`
    # only — never `in_valid`, `key` or `pt`. The combinational path from
    # `out_ready` is D-0004's price for accepting in the cycle a result is taken.
    idle = round == 0
    in_ready = idle & (~out_valid | out_ready)
    accept = in_valid & in_ready

    # `state` and `rkey` load at exactly the edges ARCH-ROUND-001 and
    # ARCH-KEY-001 list, and hold at every other: the acceptance edge loads the
    # request (key read here and in no other cycle, IO-IN-001), and an edge with
    # round = 1 .. 10 loads the round function's and the key step's outputs.
    # A waiting result is never overwritten: `accept` is low while out_valid is
    # high and out_ready low (IO-BP-001).
    @ac.rule
    def datapath() -> None:
        busy = round != 0
        if accept:
            state = pt ^ key
            rkey = key
        elif busy:
            state = next_state
            rkey = next_rkey

    # ARCH-CTRL-001's two registers. `last` and `take` are read from the
    # committed values before either is written. The edge with round = 10 sets
    # out_valid; the edge at which the result is taken clears it; the two never
    # coincide, because out_valid is high only with round = 0.
    @ac.rule
    def control() -> None:
        last = round == NR
        busy = round != 0
        take = out_valid & out_ready
        if accept:
            round = 1
        elif last:
            round = 0
        elif busy:
            round = round + 1
        if take:
            out_valid = 0
        if last:
            out_valid = 1

    return AesResult(in_ready=in_ready, out_valid=out_valid, ct=state)
