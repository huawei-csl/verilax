"""AES-128 encryption accelerator in Spire HDL — ARCH-BLOCK-001, one round per clock.

The same block as `designs/aes/hw/aes128_top.py`, written in a second HDL so the
two front ends can be compared on a wide datapath of table look-ups and XOR
trees. It is aes's Spire variant: `scripts/flow.sh --design aes --hdl spire`
builds it, and `hdl/scripts/gen-rtl.sh` emits it as `aes128_top`. Part for part
it is `hw/`: the four registers (`state`, `rkey`, `rnd`, `out_valid`, 261 bits,
all zero at reset), the round function once (sixteen S-boxes, ShiftRows written
into the slices they read, MixColumns with the round-key XOR folded into its
balanced trees), the key step once (four S-boxes, the prefix XORs beside them),
and `in_ready` as the one combinational path, from `out_ready`. `hw/`'s
docstrings say why each part is what it is; this file says how Spire spells it.

The reset is pyCircuit's, like for like: synchronous, active high, named `rst`
(`rtl-spire.reset: sync` in `../design.yaml`), and it returns every register to
zero (ARCH-RESET-001). No port is held while it is asserted, so there is no
`rtl.in-reset` wrapper.

Spelling, against `hw/`:

* Spire's `cat` takes its parts LOW first, pyCircuit's `ac.concat` high first;
  `cat_hi` below takes them high first, so every concatenation reads as `hw/`'s.
  `x[a:b]` is bits a..b-1 in both, so block byte `n` is `x[120 - 8n:128 - 8n]`
  in both (DEF-BLOCK-001).
* The S-box. `hw/aes_sbox.py` reads a 256-entry constant table indexed by the
  byte, which pyCircuit emits as one part-select and synthesis builds as a
  balanced selection on the byte's bits. Spire has no indexed read of a
  constant, so `sbox` writes that selection out: eight levels of 2:1
  multiplexers, level `i` steered by bit `i`, the 256 constants at the leaves.
  The values are AES-SBOX-001 evaluated here at elaboration time, by the same
  route `hw/aes_sbox.py`'s docstring gives (log and antilog over {03}, then the
  affine map by rotation) — not read from `hw/`'s table and not from the oracle.
* `rcon_of` is `hw/`'s `match` as a chain of comparisons, round 10 outermost.
"""

from __future__ import annotations

import sys
from pathlib import Path

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.expr import Const, Register, cat, mux

# The constants are hw/'s, read from the one file that quotes them from their
# clauses: plain Python, so Spire's interpreter imports it as well.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hw"))
from aes_params import BLOCK_W, KEY_W, ROUND_BITS, ROUNDS  # noqa: E402


def k(value, width):
    return Const(value, UInt(width))


def cat_hi(*parts):
    """Concatenation, most significant part first (pyCircuit's `ac.concat`)."""
    return cat(*reversed(parts))


# ── AES-SBOX-001, evaluated once ────────────────────────────────────────────

def _sbox_values() -> list[int]:
    exp, log, x = [0] * 255, [0] * 256, 1
    for i in range(255):
        exp[i], log[x] = x, i
        x = (x ^ (x << 1) ^ (0x11B if x & 0x80 else 0)) & 0xFF      # x * {03}

    def inv(a):
        return 0 if a == 0 else exp[(255 - log[a]) % 255]

    def rotl(b, n):
        return ((b << n) | (b >> (8 - n))) & 0xFF

    return [inv(a) ^ rotl(inv(a), 1) ^ rotl(inv(a), 2) ^ rotl(inv(a), 3)
            ^ rotl(inv(a), 4) ^ 0x63 for a in range(256)]


SBOX = _sbox_values()
assert (SBOX[0x00], SBOX[0x53], SBOX[0xFF]) == (0x63, 0xED, 0x16)   # AES-SBOX-001's three


def sbox(a):
    """AES-SBOX-001: S(a), one byte, as a balanced selection on a's bits."""
    level = [k(v, 8) for v in SBOX]
    for i in range(8):
        level = [mux(a[i], level[2 * j + 1], level[2 * j]) for j in range(len(level) // 2)]
    (out,) = level
    return out


# ── the round function and the key step, aes_round.py ───────────────────────

def xtime(b):
    """AES-GF-001: {02}·b."""
    red = mux(b[7], k(0x1B, 8), k(0, 8))
    return cat(k(0, 1), b[0:7]) ^ red


def mix_column_add(col, kw):
    """AES-MIX-001 on one column, then AES-ARK-001's XOR with its round-key word;
    each byte one six-input XOR as a balanced tree, as in hw/."""
    s0, s1, s2, s3 = col[24:32], col[16:24], col[8:16], col[0:8]
    d0, d1, d2, d3 = xtime(s0), xtime(s1), xtime(s2), xtime(s3)
    k0, k1, k2, k3 = kw[24:32], kw[16:24], kw[8:16], kw[0:8]
    r0 = ((d0 ^ d1) ^ (s1 ^ s2)) ^ (s3 ^ k0)
    r1 = ((s0 ^ d1) ^ (d2 ^ s2)) ^ (s3 ^ k1)
    r2 = ((s0 ^ s1) ^ (d2 ^ d3)) ^ (s3 ^ k2)
    r3 = ((d0 ^ s0) ^ (s1 ^ s2)) ^ (d3 ^ k3)
    return cat_hi(r0, r1, r2, r3)


# AES-SHIFT-001 after AES-SUB-001: output byte r + 4c is S of input byte
# r + 4((c + r) mod 4), listed for output bytes 0 (most significant) .. 15.
SHIFT_ROWS = [((n % 4) + 4 * ((n // 4 + n % 4) % 4)) for n in range(16)]


def byte(x, n):
    """Block byte n, DEF-BLOCK-001: byte 0 is the most significant."""
    return x[120 - 8 * n:128 - 8 * n]


def sub_shift(x):
    return cat_hi(*[sbox(byte(x, SHIFT_ROWS[n])) for n in range(16)])


def mix_columns_add(x, kk):
    return cat_hi(*[mix_column_add(x[32 * c:32 * c + 32], kk[32 * c:32 * c + 32])
                    for c in (3, 2, 1, 0)])


def key_step(rkey, rcon):
    """ARCH-KEY-001's KeyStep: the prefix XORs of the old words beside the
    S-boxes, each finished by one XOR with t (hw/aes_round.py says why)."""
    w0, w1, w2, w3 = rkey[96:128], rkey[64:96], rkey[32:64], rkey[0:32]
    t = cat_hi(
        sbox(w3[16:24]) ^ rcon,     # a1, with Rcon's one non-zero byte
        sbox(w3[8:16]),             # a2
        sbox(w3[0:8]),              # a3
        sbox(w3[24:32]),            # a0
    )
    p1 = w0 ^ w1
    p2 = p1 ^ w2
    p3 = p2 ^ w3
    return cat_hi(w0 ^ t, p1 ^ t, p2 ^ t, p3 ^ t)


RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36)   # KEY-RCON-001, j = 1 .. 10


def rcon_of(rnd):
    """KEY-RCON-001: Rcon[j] for the round the next edge computes; 00 outside 1 .. 10."""
    out = k(0, 8)
    for j in range(ROUNDS, 0, -1):
        out = mux(rnd == j, k(RCON[j - 1], 8), out)
    return out


class Aes128Top(Component):
    def __init__(self):
        self.io = IORecord(
            in_valid=Input(Bool()),
            key=Input(UInt(KEY_W)),
            pt=Input(UInt(BLOCK_W)),
            out_ready=Input(Bool()),
            in_ready=Output(Bool()),
            out_valid=Output(Bool()),
            ct=Output(UInt(BLOCK_W)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io

        # ── 1-4, the state: 261 bits, all zero at reset (ARCH-RESET-001) ────
        state = Register(UInt(BLOCK_W), init=0, name="state")
        rkey = Register(UInt(KEY_W), init=0, name="rkey")
        rnd = Register(UInt(ROUND_BITS), init=0, name="rnd")
        out_valid = Register(Bool(), init=0, name="out_valid_q")

        # IO-IN-001 / ARCH-CTRL-001.
        idle = rnd == 0
        in_ready = idle & (~out_valid | io.out_ready)
        accept = io.in_valid & in_ready

        # ── 5-6, one round and one key step, every cycle ────────────────────
        next_rkey = key_step(rkey, rcon_of(rnd))
        shifted = sub_shift(state)
        mixed = mix_columns_add(shifted, next_rkey)     # rounds 1 .. 9
        final = shifted ^ next_rkey                     # round 10
        last = rnd == ROUNDS
        busy = ~idle

        # datapath
        state <<= mux(accept, io.pt ^ io.key, mux(busy, mux(last, final, mixed), state))
        rkey <<= mux(accept, io.key, mux(busy, next_rkey, rkey))

        # control
        rnd <<= mux(accept, k(1, ROUND_BITS),
                    mux(last, k(0, ROUND_BITS),
                        mux(busy, (rnd + k(1, ROUND_BITS))[0:ROUND_BITS], rnd)))
        out_valid <<= mux(last, Const(1, Bool()),
                          mux(out_valid & io.out_ready, Const(0, Bool()), out_valid))

        io.in_ready <<= in_ready
        io.out_valid <<= out_valid
        io.ct <<= state
