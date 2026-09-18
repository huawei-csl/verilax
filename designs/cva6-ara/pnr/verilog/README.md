# `pnr/verilog/` — the SRAM macros' behavioural bodies

The third view of the same seven macros. [`lef/`](../lef) is what OpenROAD
places, [`lib/`](../lib) is what it times against, and these are what a
*simulator* reads — the gate-level firmware run (`conform-synth`, `conform-pnr`)
needs a body for every `fakeram7_*` the netlist instantiates, and a black box
has none. `hw/syn/fakeram_bb.sv` has said so since it was written: *"The
behavioural bodies live in `verilog/fakeram7_*.v` … used for gate-level sim."*

All three views come out of one `gen-srams.sh` run and are committed together,
so the flow runs offline. Regenerate the set with:

```sh
designs/cva6-ara/hw/syn/gen-srams.sh        # -> pnr/{lef,lib,verilog}
```

## The one thing that is not the generator's output

FakeRAM2.0 emits its write as an OR, into a macro that has no write mask at all:

```verilog
mem[addr_in] <= (wd_in) | (mem[addr_in]);      // create_verilog.py:74
//mem[addr_in] <= (wd_in & w_mask_in) | (mem[addr_in] & ~w_mask_in);   // :75
```

Two defects in two lines, and the second line is the fix for both — commented
out, along with every `w_mask_in` port in all three views. A bit set once can
never be cleared, and with no mask a sub-word write takes the whole word with
it. Both are invisible to the LEF/LIB flow these macros were generated for —
nothing simulated them — and fatal to the firmware run that does:
`fakeram7_32768x64` holds this SoC's stack, heap and `.data`.

So `gen-srams.sh` restores the masked write **and** the port it needs, as patch
(d) for the Verilog and (e)/(f) for the LEF and LIB, beside the three geometry
patches it already carried. `w_mask_in` is `tc_sram`'s `be_i` under the
generator's name: one bit per byte, `ceil(BITS/8)` wide, the top bit covering a
partial byte at 46 and 47 bits, and `tc_sram.sv` wires one straight to the
other. A regeneration cannot quietly put either defect back.

It is not a refinement. `be_i` is driven, not decorative — CVA6 write-throughs a
`sw` as a 4-byte AXI strobe, its dcache data array is `BYTE_ACCESS(1)`, and
Ara's VRF banks write under a mask — so with the mask dropped every one of those
clobbered the bytes beside it. That is what `conform-synth` caught: a netlist
disagreeing with firmware the `rtl` leg passes, with exactly half the FP
elements wrong, each even one overwritten by the store to the odd one next to
it.

Carrying the mask costs pins, and one macro grew for them:
`fakeram7_64x256`'s 32 mask pins push it past its pin-fit height floor, 25.200
→ 28.000 um. The other six are unchanged.

## What a backdoor load targets

The firmware is loaded into `mem` by hierarchical path, and the RTL hierarchy
survives into both netlists — yosys flattens to one module but keeps the path in
the instance name, and P&R does not rename it:

| | path to the ROM array |
| --- | --- |
| RTL | `…dut.i_rom.i_tc_sram` (the wrapper's own array) |
| synth, P&R | `…dut.<impl>.\i_rom.i_tc_sram.g_rom.i_macro .mem` |

Identical in `1_2_yosys.v` and `6_final.v`, which is why one path serves both
gate legs.
