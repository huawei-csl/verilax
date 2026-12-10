# `core_jpeg` through this design's flow, against `jpegdec_top`

**The question.** [`ultraembedded/core_jpeg`](https://github.com/ultraembedded/core_jpeg)
is a baseline JPEG decoder in Verilog-2001, written for an FPGA Motion-JPEG
player: 32-bit AXI-Stream in, 24-bit RGB pixels out in 8 x 8 blocks,
greyscale, 4:4:4 and 4:2:0. It is the reference TODO #166 names. Routed with
**this** design's settings, at the same clock and on the same pictures, how
does it compare with [`jpegdec_top`](../../hw/) in area, cells, slack, cycles
and energy per frame?

It is an experiment and not a change: `designs/jpegdec/hw/` and `pnr/` are
untouched, and nothing the flow reads moves.

## The RTLs

| RTL | What it is | Scope |
| --- | --- | --- |
| `ref` | the pyCircuit `jpegdec_top`, as `gen-rtl.sh` emitted it into the build root | bytes in, samples out in block rows, coding order (D-0006); front end and inverse DCT only (D-0010); no colour conversion, no upsampling, no output buffer; greyscale, 4:4:4, 4:2:2, 4:2:0, restart markers |
| `cj` | `jpeg_core` read in place from the submodule [`core_jpeg/`](core_jpeg/) at `bb03cce` (every `src_v/*.v`), `SUPPORT_WRITABLE_DHT=1`: Huffman tables loaded from the stream, as `jpegdec_top` loads them | the same decoding **plus** chroma upsampling (replication), YCbCr → RGB and output buffers that reorder blocks into pixel order; no 4:2:2, no restart markers |
| `cjstd` | the same RTL at the core's own default, `SUPPORT_WRITABLE_DHT=0`: the standard example tables built in, DHT segments ignored | as `cj`, for streams coded with the standard tables only |

So the core does more than `jpegdec_top` (the colour stage and the reorder
buffers) and less (no 4:2:2, no restart markers). The comparison is the two
blocks as shipped, with that difference stated, not trimmed to match (the
user's choice, 2026-12-10).

## Method

```sh
scripts/experiment.py run jpegdec/core-jpeg                               # ref, cj, cjstd at 2500 ps
scripts/experiment.py run jpegdec/core-jpeg -- --points cj@1500,cj@1000   # other points
scripts/experiment.py run jpegdec/core-jpeg -- --reuse                    # keep finished layouts
```

**The streams are libjpeg's.** `jpegdec`'s tests code their pictures with flat
Huffman tables of their own and one table pair for every component
(`tests/jpeg_streams.py`). The core cannot read that: it looks Cb and Cr up in
table 1 whatever the scan header selects (`jpeg_mcu_proc.v`), and with the
tables copied into slot 1 it still never ended one 4:2:0 frame in three. Every
libjpeg-coded file tried ended, so both decoders here read the same bytes:
VER-XDEC-001's three pictures (ramp, noise, edges; 41 x 27) coded by Pillow's
libjpeg with the standard tables, at 4:4:4 and 4:2:0, quality 10, 75 and 100:
18 streams, 31 073 bytes.

**Nothing is measured before it decodes.** [`cj_driver.py`](cj_driver.py)
drives the core's RTL at both parameter settings through all 18 streams and
holds every picture to jpegdec's golden model: the model's planes, chroma
replicated as the core does, converted to RGB by T.871. That is within 12
levels on every sample and a mean of 2.0 per frame. The core's own inverse
DCT is not libjpeg's, so no bit-exact oracle exists. Measured at `bb03cce`,
the worst sample is 11 levels off and the worst mean 1.71; a lost or
misplaced block is tens of levels off. [`ref_driver.py`](ref_driver.py)
decodes the same streams on `jpegdec_top`'s RTL, sample for sample against
the model. Power re-runs both judgements on every routed netlist (the two
scripts are `hdl/scripts/power.sh`'s `--driver`).

**The core's input protocol, as measured** ([`sim/cj_sim.cpp`](sim/cj_sim.cpp)):

- Each stream is one AXI-Stream packet, little-endian, with `last` on its
  final word.
- The core finishes a picture only if its packet carries bytes after EOI.
  Without them it holds the last MCU and never raises `idle_o`. One zero word
  is enough.
- An SOI before the previous frame's end flushes that frame, so back-to-back
  frames lose their last blocks. Each stream therefore waits for `idle_o`,
  which rises when the frame's end-of-frame token leaves the output stage.
- The core ends a frame at the first block-row boundary after EOI reaches its
  input. On three of the nine 4:2:0 streams it decodes one more MCU row below
  the picture first. The gate counts those pixels but does not judge them;
  the cycle counts include them.
- Its greyscale path never ends a frame here: output runs on past the
  picture, on Pillow's own greyscale files too. The gate and the workload
  therefore have no greyscale stream.

**Points** are `<rtl>@<ps>`. Every point uses `designs/jpegdec/pnr/config.mk`
unchanged (TT setup, BC hold, RVT, 45 % utilisation, density 0.60, slew and
capacitance repaired 20 % inside their limits) and its SDC with the period
swapped, I/O delays at 20 % of it. `cj` and `cjstd` change `DESIGN_NAME`,
`VERILOG_FILES`, `VERILOG_TOP_PARAMS`, `SYNTH_MEMORY_MAX_BITS` and
`SYNTH_HDL_FRONTEND`. `SYNTH_MEMORY_MAX_BITS` is raised because the core's
output buffers (16 384 bits the largest) must become flip-flops, as every
store of `jpegdec_top` is (D-0010). `SYNTH_HDL_FRONTEND` is `slang` because
`jpeg_dht.v` uses two registers before it declares them, which Yosys's own
`read_verilog` refuses at `SUPPORT_WRITABLE_DHT=1`; both core points read
through slang, as mempool's RTL does. Their SDC names
`jpeg_core` and its clock `clk_i`. Each layout is the ORFS variant
`cj_<rtl>_clk<ps>ps` under `designs/jpegdec/build/pnr`, beside `base`. Power
is VCD-annotated at TT/RVT with the routed SPEF over the power workload: the
three pictures at 4:2:0, quality 75, the subset `tests/power_driver.py` uses,
here in libjpeg's coding. It is measured at the target period when the
layout closes and at the achieved one when it does not. Energy per frame is
power × period × traced cycles / 3.

Evidence lands in `designs/jpegdec/build/experiments/core-jpeg/`: the three
`gate-*.log`, one ORFS log per point, `power-<variant>.log`, and
`points.tsv`.

## RESULT

Not yet run.
