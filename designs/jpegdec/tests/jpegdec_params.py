"""The decoder's numbers, each beside the clause that owns it — host Python, not hardware.

pyCircuit 6 captures `designs/jpegdec/hw/` rather than running it, and admits
only literal constants there, so the hardware states these numbers as literals
(widths in its annotations, the twelve multipliers as constants). This module
restates them once, citing their clauses, for two readers:

* `data/ndf_rtl_surface.yaml` (the `params` stage) compares each with the value
  read out of its clause, so a clause edited later is caught;
* `test_params.py` finds each in the hardware source, so the source edited
  later is caught.

Nothing here is imported by the hardware or by the golden model.
"""

# DEC-IDCT-001: the twelve multipliers, round(c x 2^13), and the scale itself.
K_0_298631336 = 2446
K_0_390180644 = 3196
K_0_541196100 = 4433
K_0_765366865 = 6270
K_0_899976223 = 7373
K_1_175875602 = 9633
K_1_501321110 = 12299
K_1_847759065 = 15137
K_1_961570560 = 16069
K_2_053119869 = 16819
K_2_562915447 = 20995
K_3_072711026 = 25172
CONST_SCALE = 8192
PASS1_SHIFT = 11              # DEC-IDCT-001: s in pass 1
PASS2_SHIFT = 18              # DEC-IDCT-001: s in pass 2

# DEC-RANGE-001: a dequantised coefficient.
COEF_NEG = 2048               # the least is minus this (the map compares magnitudes)
COEF_MAX = 2047

# DEC-SCOPE-001 (D-0008): the largest Huffman tables.
DC_SYMBOLS_MAX = 12
AC_SYMBOLS_MAX = 162

# ARCH-FE-001: the symbol store and the code limits.
SYMBOL_STORE = 348
CODE_END_BITS = 17
CODE_OFF_BITS = 9

# ARCH-XF-001: the transform's widths.
COEF_BITS = 12                # the coefficient buffer
G_BITS = 17                   # the transposition array
PASS_BITS = 33                # the pass unit's arithmetic
P_BITS = 15                   # pass 2's result before the clamp

# IO-SIG-001: the port widths the hardware's result Struct states.
IN_DATA_W = 8
OUT_DATA_W = 64
COORD_W = 16
ERROR_CODE_W = 4

# CON-TIME-001: the clock period, as designs/jpegdec/pnr/constraint.sdc states it.
CLOCK_PS = 1000
