# Architecture — the compiled configuration

## The configuration as compiled {#PRM-CFG-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#serial_link/main/src/regs/slink_reg_pkg.sv origin-status=verbatim -->

The design MUST be compiled with these parameters. The first block is
`slink_reg_pkg`'s, generated with the register file; the second is `slink`'s
defaults, which the wrapper does not override; the third is the wrapper's bus
types (`pulp_benchmark_serial_link_pkg`).

```text ndf:normative
NumChannels              1
NumLanes                 8
EnDdr                    1
Log2MaxClkDiv            10
Log2RawModeTXFifoDepth   3
EnChAlloc                0
FlushCounterWidth        8
```

```text ndf:normative
NumCredits               8
NoRegCdc                 0
```

```text ndf:normative
AXI address bits         32
AXI data bits            64
AXI ID bits              4
AXI user bits            1
APB address bits         32
APB data bits            32
```

## What the configuration derives {#PRM-DER-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=PRM-CFG-001
     origin=pulp-suite#serial_link/main/src/slink.sv origin-status=interpretation -->

`slink` derives its widths and depths from [[PRM-CFG-001]] by the formulas in
its source. Elaborated, they MUST be:

```text ndf:normative
MaxAxiChannelBits        74     widest of the AW, W, B, AR, R channel structs (W)
NumBitsPerCycle          16     NumLanes * (1 + EnDdr)
BandWidth                16     NumChannels * NumBitsPerCycle
PayloadSplits            6      ceil(payload bits / BandWidth)
RecvFifoDepth            48     NumCredits * PayloadSplits
StreamDataBytes          12     ceil(payload bits / 8)
RawModeFifoDepth         8      2 ** Log2RawModeTXFifoDepth
MaxClkDiv                1024   2 ** Log2MaxClkDiv
ForceSendThresh          4      NumCredits - 4
```

The values are read from Verilator's elaboration of the synthesis file list,
not computed by hand ([[VER-ELAB-001]]). The payload is
`MaxAxiChannelBits + 1 + $bits(b_chan_t) + 4 + $bits(credit_t)` = 74 + 1 + 7 + 4
+ 4 = 90 bits, which is consistent with both rows that depend on it.
