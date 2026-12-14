# `designs/aes/hw/` — the implementation

The pyCircuit 6 source of the block, written from
[`../ndf/`](../ndf/README.md) for `scripts/ndf2rtl.py`'s gate. Nothing here is
copied from another AES core: the reference the design is measured beside
([CON-REF-001](../ndf/40-constraints/constraints.md)) stays where it is, in the
place-and-route toolchain's own tree, and was not read while this was written.

| File | What it is | Clauses |
| --- | --- | --- |
| [`aes128_top.py`](aes128_top.py) | the root module `Aes128Top`, emitted as `aes128_top`: the four registers (`state`, `rkey`, `rnd`, `out_valid`; 261 bits), the handshake and the two rules that load them | ARCH-BLOCK-001, ARCH-ROUND-001, ARCH-KEY-001, ARCH-CTRL-001, ARCH-RESET-001, IO-SIG-001, IO-IN-001, IO-BP-001 |
| [`aes_round.py`](aes_round.py) | the combinational round function and key step: SubBytes and ShiftRows as one byte permutation of sixteen S-boxes, MixColumns with the round-key XOR inside its balanced trees, the key step's four S-boxes and its word XORs written as prefixes, and Rcon | AES-SUB-001, AES-SHIFT-001, AES-MIX-001, AES-ARK-001, KEY-EXP-001, KEY-RCON-001 |
| [`aes_sbox.py`](aes_sbox.py) | the S-box as a 256-entry constant table read by indexing with the input byte; the docstring says how the values were derived | AES-SBOX-001 |
| [`aes_params.py`](aes_params.py) | the numbers, each citing its clause; host Python the tests and the surface map read, never captured | IO-SIG-001, AES-LAT-001, CON-RES-001 |
| [`regen/`](regen/README.md) | a second implementation, regenerated on 2026-12-14 from the tree alone by a run that could not read this directory; kept as evidence that `impl` survives a new NDF, never built by the flow | — |

**Two choices the tree left to the implementation**, and why they went this way:

- **The S-box is a table** (ARCH-ROUND-001: "a table, a composite-field
  circuit and anything between them conform alike"). A table hands logic
  synthesis the whole 8-input function to minimise at once; a circuit that
  transcribes the definition fixes an inversion four field multiplications deep
  before synthesis sees it, on the path CON-TIME-001 names. The table's
  values are derived by a route that shares nothing with the oracle and are
  compared with it entry by entry (`../tests/test_aes_structure.py`). It is
  read by indexing, not by a `match`: pyCircuit emits a 256-arm `match` as a
  priority chain of compares, and the first layout (380 ps, RVT) missed by
  223 ps with 276 ps of its critical path in that chain; an indexed read is
  one part-select, which synthesis builds as a balanced selection (275 ps
  against 398 ps for one S-box between two registers, at two thirds of the
  area).
- **The XORs are trees, not chains.** Capture keeps an expression as written,
  and `a ^ b ^ c` is a chain. The key step's word XORs are prefixes
  (`key_step`): `w[4j+i]` is `t` XOR the XOR of the old words `w[4j-4] ..
  w[4j-4+i]`, the same function as KEY-EXP-001's chain of four, so the S-box
  output passes one XOR there rather than four. MixColumns takes the round key
  (`mix_column_add`), so each output byte is one balanced six-input tree, three
  deep, where MixColumns then AddRoundKey was five.

**How it was checked.** `scripts/ndf2rtl.py --design aes --gate-only` — the
source compiles and links, the Verilog emits with one driver per net and
elaborates under yosys, and `pytest designs/aes/tests` is green: every port
every cycle against the cycle reference over the golden model, for VER-GOLD-001's
10 546 requests back to back, the two random stream programs and the eleven
reset runs.
