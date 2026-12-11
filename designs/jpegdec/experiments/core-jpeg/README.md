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

**2026-12-11, at `37125410`.** The gates, the power runs and the table were
produced by `scripts/experiment.py run jpegdec/core-jpeg -- --reuse --points
ref@2500,cj@2500,cjstd@2500` on the workstation. Three layouts were reused:

- `ref@2500` was routed here at `5f25c213`.
- `cj@2500` and `cjstd@2500` were routed at `f1946bd5` on the SLURM cluster
  (job 6612071, `--skip-gate --skip-power`, in the ORFS chroot) and fetched.

Their detailed routes need 49–62 GiB at 16 threads and were OOM-killed twice
on the 91 GB workstation. ORFS, OpenROAD and Yosys 0.63 are the same build on
both hosts.

**Answer.** At this design's clock and settings, `core_jpeg` is 3.4 times
`jpegdec_top`'s area and spends 3.0 times its energy per frame. It finishes a
frame in 26 % fewer cycles, and it has 4 times the timing margin. The area is
the core's flip-flops: it buffers decoded blocks to emit pixels in raster
order and converts them to RGB, and `jpegdec_top` does neither (D-0006,
D-0010). With the standard tables built in (`cjstd`) instead of loaded from
the stream, the core is 2.5 times the area and 2.0 times the energy per frame.

### Gates

| What | Frames | Result |
| --- | ---: | --- |
| `cj` RTL against the model's RGB (`gate-dht1.log`) | 18 (3 pictures × 4:4:4/4:2:0 × q10/75/100) | all within 11 levels, mean ≤ 1.71; 123 756 cycles |
| `cjstd` RTL, the same (`gate-dht0.log`) | 18 | the same pictures; 110 250 cycles |
| `jpegdec_top` RTL against its golden model (`gate-ref.log`) | 18 | every sample equal; 227 376 cycles |
| each routed netlist, gate level, inside power.sh | 3 (4:2:0, q75) | every picture judged as above, all passed |

### Points

Setup is timed at TT and hold at BC. *Achieved* is the target minus the setup
worst slack. Power is VCD-annotated at TT/RVT with the routed SPEF at 2500 ps,
over the three 4:2:0 q75 frames, with 100 % of the pins seeded. Energy per
frame is power × 2500 ps × traced cycles / 3. Every layout has 0 router DRC.

| Point | WNS ps | Achieved ps | Area µm² | Cells | Flops | Power mW | Cycles / frame | Energy nJ / frame | Route peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **ref@2500** (`jpegdec_top`) | +150.7 | 2349 | **9 145** | 74 878 | 9 585 | **10.1** | 7 520 | **189.9** | 21.9 GiB (8 thr.) |
| **cj@2500** (tables from the stream) | +661.2 | 1839 | **30 611** | 238 127 | 40 897 | **40.3** | 5 562 | **560.3** | 61.6 GiB (16 thr.) |
| cjstd@2500 (tables built in) | +614.2 | 1886 | 23 139 | 182 942 | 30 239 | 30.0 | 5 119 | 383.9 | 49.0 GiB (16 thr.) |

### What it says

1. **The core's area is storage that `jpegdec_top` does not have.** Its three
   output reorder buffers declare 32 768 bits: Y 512 × 32, Cb and Cr
   256 × 32 each. Here they are flip-flops, as every store of `jpegdec_top`
   is. `cjstd` keeps 30 239 flops against `jpegdec_top`'s 9 585, and
   sequential cells are 38 % of its area. Loading the Huffman tables from the
   stream adds 10 658 flops and 7 472 µm² (`cj` − `cjstd`). `jpegdec_top`
   loads its tables from the stream too, and fits its whole decoder in 9 145
   µm².
2. **Per frame the core is faster, and pays for it in energy.** It decodes
   in 5 562 cycles per frame against 7 520. `jpegdec_top` reads one
   compressed bit per cycle (CON-RATE-001); the core's input path takes a
   byte. At each design's achieved period a frame takes 10.2 µs (`cj`,
   1839 ps) against 17.7 µs (`ref`, 2349 ps). Power is 4.0 times higher, so
   the energy per frame is 3.0 times higher. The power is the flops':
   registers and clock tree are 37.4 of `cj`'s 40.3 mW and 9.1 of
   `jpegdec_top`'s 10.1 mW. Each grew about 4.1 times, against 4.3 times the
   flops.
3. **Neither worst path is the other's.** `jpegdec_top`'s is inside its pass
   unit (`p1_cnt` → `s1`), the stage D-0012 moved the clock for. Both core
   layouts' worst paths start at the `rst_i` port: its 500 ps input delay
   into the asynchronously reset FIFO pointers of `jpeg_output`/`jpeg_idct`.
   Register to register, the core has more margin still.
4. **The comparison is not like for like in scope.** The core does more:
   upsampling, colour conversion and raster order. It also does less: no
   4:2:2, no restart markers, no greyscale that ends here, and only
   libjpeg-shaped streams (see *The core's input protocol*). On three of the
   nine 4:2:0 gate streams, and on the `noise` frame of the power workload,
   it decodes one MCU row below the picture. Its cycle counts include that
   row. Trimming it to the IDCT was the other option; the user chose the
   shipped block (2026-12-10).
5. **This experiment does not push the core's clock.** It closes at 2500 ps
   with 614–661 ps to spare. A ladder like the aes experiment's would find
   its period. The question here was this design's settings, and those it
   meets.

Evidence (gitignored, wiped by the next run):
`designs/jpegdec/build/experiments/core-jpeg/{gate-*.log,points.tsv,run.log,power-*.log}`,
with the cluster job's own logs in `cluster-6612071/`. The layouts are
`designs/jpegdec/build/pnr/*/asap7/jpegdec_top/cj_*`, and the power runs are in
`designs/jpegdec/build/power/cj_*`.
