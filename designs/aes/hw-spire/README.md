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

## Result at 660 ps (2026-12-17)

Both layouts come from one commit (`539bbf42`, Spire `393b434`, pyCircuit 6
`3cb1e43`), each from its own Verilog (md5 `fe01df93…` pyCircuit,
`c55890fe…` Spire). Command: `scripts/flow.sh --design aes [--hdl spire] -k
--cores 8`, runs `status_aes_539bbf42` and `status_aes_spire_539bbf42`. `pnr`
is PARTIAL on both sides (pyCircuit's slack is inside its noise floor,
Spire's is negative), so `signoff power ir-em antenna` did not run in those
runs. They were run by name over the same two layouts later: `scripts/flow.sh
--design aes [--hdl spire] signoff power ir-em antenna --cores 8`, at
`43367bbd` (run `status_aes_43367bbd`) and `b44ba4b9`
(`status_aes_spire_b44ba4b9`). Nothing those stages read changed between
`539bbf42` and either commit. Each figure comes from **a single run**. The
floors are aes's own (`../noise.yaml`), measured on pyCircuit's source with
permuted names: 8 seeds for `synth`, 4 for `pnr`.

| 660 ps, ASAP7 RVT | pyCircuit 6 | Spire | floor |
| --- | --- | --- | --- |
| `synth`, hierarchical: area µm² / cells | 931.88 / 10 599 | 855.09 / 9 297 | ±6.18 / ±79 |
| `synth`, flat-mapped: area µm² / cells | 858.15 / 9 404 | 845.92 / 9 359 | not measured |
| flip-flops (`synth`, either map) | 261 | 261 | — |
| ORFS's synthesis, area µm² | 1 610.6 | 1 597.5 | — |
| routed area µm² (utilisation) | 1 766 (50 %) | 1 707 (48 %) | ±77 |
| setup slack TT ps (violations) / Fmax MHz | +38 (0) / 1 608.8 | −22 (8, TNS −0.085 ns) / 1 467.1 | ±42 / ±99.2 |
| hold slack TT / FF ps | +77 / +52 | +64 / +42 | — |
| setup slack SS ps (TNS ns), reported only | −272 (−49.4) | −316 (−55.2) | ±49 |
| router DRC / KLayout DRC, own cells + library | 0 / 0 + 20 | 0 / 0 + 20 | — |
| `conform-rtl`, `conform-synth`, `conform-pnr` | 142 778 of 142 778 each | 142 778 of 142 778 each | — |
| `lec` | 6 of 6 modules | 262 of 262 points, flat | — |
| `glsim` | pass | pass | — |
| power TT, simulated activity, mW | 12.0 | 11.6 | not measured |
| energy per block (power × 660 ps × 11 cycles), pJ | 87.1 | 84.2 | — |
| static IR drop, worst VDD | 1.86 % | 1.71 % | — |
| antenna | ok | ok | — |
| `signoff` | PARTIAL (no LVS deck) | PARTIAL (no LVS deck) | — |

The same layouts against ORFS's own asap7 `aes_cipher_top`, which the
[ORFS-baseline experiment](../experiments/orfs-baseline/README.md) routed with
aes's settings at 660 ps (`b9b9ad40`, point `orfs@660`): 1 687.8 µm²,
+69.1 ps at TT, 562 flip-flops, 12.30 mW, 97.4 pJ per block at 12 cycles per
block. That run is from another commit, and its own pyCircuit point
(`ref@660`, 1 753.2 µm², +16.5 ps) sits within the floor of this one's.

- **The same logic, to within synthesis noise.** Mapped flat, the two front
  ends' netlists differ by 12 µm² (1.4 %) and 45 cells, with the same 261
  flip-flops. ORFS's own yosys puts them 0.8 % apart. The 77 µm² hierarchical
  `synth` gap is pyCircuit 6's primitive module per register, which the
  hierarchical map cannot optimise across (P-0017), as for fir and rv32i.
- **The routed area is the same.** 59 µm² (3.3 %) apart, inside the ±77 µm²
  floor.
- **Spire's layout misses 660 ps; pyCircuit's does not, at the edge.**
  pyCircuit's +38 ps is inside its ±42 ps floor, so it is not counted as
  closed. Spire's −22 ps, with 8 failing endpoints, is 60 ps below it. That
  is outside the floor, and below the worst of pyCircuit's four permuted
  layouts (−9 ps). Fmax shows the same thing: 1 467 MHz is below the 1 496 to
  1 595 MHz those four layouts reached. This is still one Spire layout, and
  Spire's own placement noise has not been measured, so read it as likely
  rather than proven. Spire's worst path (`6_finish.rpt`) starts like
  pyCircuit's does (ORFS-baseline, point 2): a state flip-flop drives a wide
  net into the S-boxes. Here that net is one BUFx24 driving 116 loads, with
  95 ps of wire before the first cell. The S-box written as an 8-level
  multiplexer tree would explain the wider net: each state bit selects one
  level of every S-box it feeds. That explanation is not tested.
- **Power and energy are 3 % lower for Spire.** There is no power floor to
  judge that against. Spire's power is taken at 660 ps, a period its layout
  does not meet.
- **DRC is clean in both front ends' own cells.** The 20 KLayout violations
  are the same 20 inside vendored cells on both sides (`../RESULTS.tsv`'s
  `drc_library`).
- **Not run for the variant:** `backends`, `check-pycc` and `impl-gate`. They
  exist only for a pyCircuit source.
