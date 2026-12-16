# `designs/aes/hw-spire/` — the same AES-128 block, in Spire HDL

aes's second front end. [`../hw/`](../hw/README.md) is the block written in
pyCircuit 6; this directory is the same block written in
[Spire HDL](../../../toolchains/README.md#spire--spire-hdl-a-second-front-end),
so the two front ends can be compared on a wide datapath of table look-ups and
XOR trees, after fir's arithmetic and rv32i's control. It is a *variant of
aes*, not a second design: it has aes's NDF, top module, ports, tests,
constraints, clock and `flow:` table, and only the source and how it is emitted
differ.

```sh
scripts/flow.sh --design aes --hdl spire            # the whole flow, into designs/aes/build/spire/
scripts/flow.sh --design aes --hdl spire --to rtl   # just the Verilog: designs/aes/build/spire/aes128_top.v
```

`--hdl spire` selects the `rtl-spire:` block of [`../design.yaml`](../design.yaml)
(`root`, `entry`, `module`, `reset: sync`). `impl-gate`, `backends` and
`check-pycc` are `n/a` for it (they exist only for a pyCircuit source); every
other stage runs on Spire's Verilog. It needs Spire at its pin
(`toolchains/spire`).

| File | What it is | Clauses |
| --- | --- | --- |
| [`aes128_top.py`](aes128_top.py) | `Aes128Top`, a `spire.Component`: the four registers, the round function (sixteen S-boxes, ShiftRows in the slices, MixColumns with the round-key XOR), the key step (four S-boxes), the round counter and `in_ready` | `ARCH-BLOCK-001`, `ARCH-ROUND-001`, `ARCH-KEY-001`, `ARCH-CTRL-001`, `ARCH-RESET-001`, `IO-*`, `AES-*`, `KEY-*` |

The widths and the round count are `../hw/aes_params.py`'s, imported rather
than repeated: it is plain Python, so Spire's interpreter reads the same file.

## The same block, part for part

It is `../hw/` written in Spire's words: the same 261 register bits (`state`,
`rkey`, `rnd`, and `out_valid` — `out_valid_q` here, since a Spire register
cannot share its output port's name), all zero at a synchronous `rst`; the
same round function and key step, once each; the same balanced XOR trees in
MixColumns and the same prefix XORs beside the key step's S-boxes; and
`in_ready` as the one path from an input to an output. Two things needed
saying differently:

- **The S-box.** `../hw/aes_sbox.py` indexes a 256-entry constant table, which
  pyCircuit emits as one part-select that synthesis builds as a balanced
  selection on the byte's bits. Spire has no indexed read of a constant, so
  `sbox` writes that selection out: eight levels of 2:1 multiplexers, level `i`
  steered by bit `i`, the 256 values at the leaves. The values are computed
  when the module elaborates, by the route `../hw/aes_sbox.py`'s docstring
  gives (log and antilog over {03}, then the affine map), not copied from
  either the pyCircuit table or the oracle.
- **Loops instead of sixteen lines.** pyCircuit inlines helpers as written, so
  `../hw/` spells out the sixteen S-box calls and the four columns; Spire
  elaborates Python, so `sub_shift` is one call in a loop over `SHIFT_ROWS`,
  the ShiftRows permutation as a 16-entry list.

## What holds the two together

- **Sequential equivalence with the pyCircuit RTL from reset.**
  `hdl/scripts/frontend_eq.sh --gold designs/aes/build/aes128_top.v --gate
  designs/aes/build/spire/aes128_top.v --top aes128_top --out <dir>`
  (`miter -equiv` of the two flattened designs, `rst` forced in cycle 0 and the
  outputs compared from cycle 1, `rst` free afterwards, every latch from zero,
  ABC `dprove`) proves every output equal in every cycle for every input
  sequence, in 2.7 s. Two controls fail it as they must: one S-box leaf
  changed from `1b` to `1a` in the Spire Verilog (counterexample at frame 8),
  and `state`'s reset value changed from 0 to 1 (frame 1).
- **aes's tests**, run on the Spire Verilog: `conform-rtl` and `conform-synth`
  each compare 142 778 port vectors against the cycle reference over the
  oracle (15 streams, 145 943 cycles), all matched. The structural tests ask
  their question of whichever front end wrote the file (`test_aes_structure.py`):
  IO-SIG-001's nine ports, CON-RES-001's 261 register bits, a synchronous
  reset that zeroes every register. The source tests run on both sources: the
  Spire S-box values against the oracle at all 256 inputs, its Rcon against
  KEY-RCON-001, `SHIFT_ROWS` against the oracle's ShiftRows, and the twenty
  S-boxes.
- **`lec`** proves the mapped netlist flat: 262 of 262 points.
