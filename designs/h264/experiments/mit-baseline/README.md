# MIT's decoder through this design's flow, beside `h264_top`

**The question.** MIT CSAIL's Bluespec H.264 decoder (vendored under
[`../../hw/upstream/`](../../hw/upstream/), MIT licence) is the baseline the
tree names (D-0002). Compiled with today's `bsc`, with its six faults fixed
([`../../hw/baseline/`](../../hw/baseline/README.md)), and routed with
**this** design's settings at the same clocks as the Spire `h264_top`, how
does it compare in area, cells, slack, cycles and energy per frame?

It is an experiment, not a change: `designs/h264/hw-spire/` and `pnr/` are
untouched, and the flow reads nothing here.

## The block: `mkH264Mit`

Upstream's decoder `mkH264` keeps every memory behind a client port; its
harness `mkTH` puts five line buffers (`mkMemED`, register files) and a frame
buffer of 2^25 words around it. `h264_top` draws the line elsewhere: its line
buffers are on chip, as memory macros, and its frames are in an external
memory (ARCH-MEM-002, D-0017). [`bsv/mkH264Mit.bsv`](bsv/mkH264Mit.bsv) draws
the same line around MIT's decoder:

| Memory | Upstream's size | Here |
| --- | --- | --- |
| `memED` (entropy decoder's neighbour counts) | 256 x 20 | `fakeram7_256x20` |
| `memP_intra` (intra prediction's row above) | 512 x 68 | `fakeram7_512x68` |
| `memP_inter` (inter prediction's row above) | 512 x 32 | `fakeram7_512x32` |
| `memD_data` (deblocking filter's sample rows) | 4096 x 32 | `fakeram7_4096x32` |
| `memD_parameter` (deblocking filter's MB parameters) | 128 x 13 | `fakeram7_128x13` |
| frame buffer | 2^25 x 32 | outside: three client ports (two loads, one store) |

The five buffers hold 194 304 bits (`h264_top`'s three hold 155 648), at
upstream's sizes (`PicWidthSz` 7: pictures up to 128 macroblocks wide, which
covers 1920). The macros come from the generator and process block
`h264_top`'s do ([`pnr/srams.cfg`](pnr/srams.cfg); views beside it, the fast
corner derived the same way). Each is column-muxed: the deep ones so they are
not strips up to 1 mm long, and the narrow ones so each spans the platform's
M5 power stripes (5.4 µm apart), without which the macro power grid has
nothing to connect (a 1.7 µm wide 128 x 13 failed PDN-0233). Every macro is
over 10 µm wide.

A macro reads synchronously, and `mkMemED` read its register file in the
cycle of the request. [`bsv/MemFakeRam.bsv`](bsv/MemFakeRam.bsv) serves the
same `IMemED` interface from a macro: a load is issued from the request FIFO,
its word captured the next cycle, and credits keep the response FIFO from
overflowing, so one load a cycle still flows. A word reaches the decoder one
cycle later than from `mkMemED`. The decoder's ports are latency-insensitive,
and the gate below shows nothing else changed.

[`build.sh`](build.sh) compiles it with the pinned `bsc`: upstream with
`hw/baseline`'s patches and fixes, then `mkH264Mit` and `mkTHMit` (upstream's
harness with `mkH264Mit` in place of the decoder and its buffers).

## Method

```sh
scripts/experiment.py run h264/mit-baseline                         # mit@2500, mit@3600
scripts/experiment.py run h264/mit-baseline -- --points mit@3600    # one point
scripts/experiment.py run h264/mit-baseline -- --reuse              # keep finished layouts
scripts/experiment.py run h264/mit-baseline -- --skip-gate --skip-power   # route only (cluster)
```

**Nothing is measured before it decodes.** The gate is
[`hw/baseline/sim.py`](../../hw/baseline/sim.py) on `mkTHMit` under
Verilator, with the macros' models: `matrix` (every P partition type, 8 seeds
a row) and `subset`. `subset` is VER-STREAM-001's twelve corpus streams within
the subset the baseline decodes, 1920 x 1088 included. Every sample of every
frame must equal the golden model's. [`mit_driver.py`](mit_driver.py) holds
each routed netlist to the same gate at gate level: the matrix at one seed a
row, and the subset without 1920 x 1088, whose 4.2 M cycles the RTL gate
covers. Power re-runs the judgement on the stream it traces.

**Points** are `mit@<ps>`, at h264's target (2500 ps, CON-TIME-001) and at
3600 ps, the exploration `h264_top` routes beside it. Every point uses
[`pnr/config.mk`](pnr/config.mk): `designs/h264/pnr/config.mk` with its paths
pointed here (TT setup, BC hold, RVT, 40 % utilisation, density 0.55, a 5 µm
macro halo, slew and capacitance repaired 20 % inside their limits). Its SDC
is `designs/h264/pnr/constraint.sdc` with the period swapped, `current_design
mkH264Mit` and the clock port `CLK`; I/O delays stay at 20 % of the period.
Each layout is the ORFS variant `mit_clk<ps>ps` under `designs/h264/build/pnr`
(nickname `h264_top`).

**Power** is `hdl/scripts/power.sh --driver mit_driver.py`, VCD-annotated at
TT/RVT with the routed SPEF. It is measured at the target period when the
layout closes and at the achieved one when it does not. The workload is
`qcif-11x9` within the subset: 176 x 144, an IDR and three P pictures. It is
traced from reset to the harness's own end, and every sample is checked.
Energy per frame is power × period × traced cycles / 4.

Evidence lands in `designs/h264/build/experiments/mit-baseline/`: `rtl/` (the
compiled block and its file list), the gate logs, one ORFS log per point,
`power-<variant>.log`, and `points.tsv` ([`table.py`](table.py)).

**Where it runs.** The block is about `h264_top`'s size in cells, and
`h264_top`'s detailed route needs more memory than this host gives a
non-flagship stage, so the routes run on the cluster (`--skip-gate
--skip-power`, the compiled block shipped with them); the gate, power and the
table run here over the layouts with `--reuse`.

## RESULT

Pending: the routes, the gate-level gate, power and signoff.
