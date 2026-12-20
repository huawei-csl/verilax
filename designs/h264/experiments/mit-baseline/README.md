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
Energy per frame is power × period × traced cycles / 4. The five macros'
liberty is this experiment's [`pnr/lib`](pnr/lib) (`power.sh --macros-from`).

Evidence lands in `designs/h264/build/experiments/mit-baseline/`: `rtl/` (the
compiled block and its file list), the RTL gate's logs (`gate-rtl-*.log`),
one ORFS log per point, the gate-level gate's (`gate-<variant>.log`; a
netlist that does not pass gets no power), `power-<variant>.log`, and
`points.tsv` ([`table.py`](table.py), its `glsim` column read from those logs).

**Where it runs.** The block is about `h264_top`'s size in cells, and
`h264_top`'s detailed route needs more memory than this host gives a
non-flagship stage, so the routes run on the cluster (`--skip-gate
--skip-power`, the compiled block shipped with them); the gate, power and the
table run here over the layouts with `--reuse`.

## RESULT

MIT's decoder places, routes and decodes at both points, at gate level too.
It closes setup at h264's 2.5 ns target, which `h264_top` has not yet done.
Hold at the fast (BC) corner misses by a few picoseconds, and the drawn-shape DRC
has the ASAP7 background jpegdec's layout carries too. Each figure is from
**a single run**: no noise floor has been measured for this design.

**Provenance.** Layouts: `experiment.py run h264/mit-baseline -- --skip-gate
--skip-power` at `4c644fd5`, on the cluster (identity `4c644fd5`, OpenROAD
26Q1 in the cluster's chroot, ORFS's yosys 0.63), fetched here. Gate, power and table:
`scripts/experiment.py run h264/mit-baseline -- --reuse` in the main checkout,
the gate-level gate at `0ac1d768` and power at `0193ebc0` (`-- --reuse
--skip-build`, 2026-12-20). Drawn-shape DRC:
`hdl/scripts/signoff.sh --design h264 --variant mit_clk<ps>ps --only drc` at
`9a6e298c`, on the cluster. Records:
`designs/h264/build/experiments/mit-baseline/` (`points.tsv`, `run.log`,
`gate-*.log`, `power-*.log`), `designs/h264/build/power/mit_clk<ps>ps/power.txt`
and `designs/h264/build/signoff/mit_clk<ps>ps/signoff.txt`.

| | mit@2500 | mit@3600 |
| --- | ---: | ---: |
| TT setup worst slack | +53.8 ps (TNS 0) | +869.2 ps |
| achieved period | 2 446 ps (408.8 MHz) | 2 731 ps |
| hold worst slack, BC (fast) corner | −4.3 ps (6 pins) | −7.2 ps (20 pins) |
| instance area: the five macros 6 450.2 µm² + standard cells | 28 075.8 µm² (21 625.6 cells) | 28 047.0 µm² |
| instances / flip-flops | 178 383 / 21 018 | 178 131 / 21 018 |
| router DRC (`5_route_drc.rpt`) | 0 | 0 |
| RTL gate (`mkTHMit`, Verilator, `gate-rtl-*.log`) | matrix 8 of 8 rows (8 seeds each), subset 12 of 12 streams, 1920 x 1088 included | the same RTL |
| gate-level gate (`mit_driver.py`, `gate-mit_clk<ps>ps.log`) | 19 of 19: matrix 8 rows at one seed, subset 11 streams | 19 of 19 |
| power, TT/RVT, VCD-annotated, `qcif-11x9` | 28.30 mW at 2 500 ps | 19.90 mW at 3 600 ps |
| of which internal / switching / leakage | 22.1 / 5.55 / 0.663 mW | 15.4 / 3.87 / 0.663 mW |
| of which the five macros | 6.03 mW | 4.38 mW |
| traced cycles (4 pictures, 176 x 144) | 112 160 | 112 160 |
| energy per frame | 1.984 µJ | 2.009 µJ |
| drawn-shape DRC, split deck (266 rules) | metal 171 837 (tiled, per instance), front 20, lup 0 | metal 171 597, front 20, lup 0 |

- **Timing.** At 2.5 ns the worst setup path is inside the inter
  prediction's interpolator, from `work8x8Done` to its result register file.
  At 3.6 ns it is in the same block. Setup holds at TT. Hold at the BC corner misses after
  ORFS's own repair, by at most 4.3 ps on 6 pins at 2.5 ns, and by 7.2 ps on
  20 pins at 3.6 ns. Nothing further was tried.
- **Power and energy.** Power is annotated from 100 % of the netlist's pins.
  Energy per frame is nearly the same at both periods (1.98 and 2.01 µJ), as
  it should be for the same work. Leakage is 2.3 % at 2.5 ns, nearly all of
  it in the macros.
- **The first power figures left the macros out.** Until `0193ebc0`,
  `power.sh` read the macros' liberty only from `designs/h264/pnr/lib`, which
  has h264's two macros and none of these five. OpenROAD counted the five
  as 0 W with no warning, so the figures at `19e43fc4` (22.30 and 15.50 mW,
  1.563 and 1.565 µJ per frame) are withdrawn. `power.sh` now refuses a
  layout with a macro that has no liberty. The macros' row comes from
  FakeRAM's model, a flat energy per clock edge that does not depend on the
  macro's size or on whether it is accessed. So five macros cost the same
  here as `h264_top`'s five do at the same period.
- **DRC.** The router reports none. KLayout's deck finds the same metal rules
  jpegdec's does (`designs/jpegdec/build/signoff/`). They are the power-grid via arrays (`V2.M3.AUX.2`,
  `V4.M5.AUX.2`, `V5.M6.AUX.2`; 144 803 of the 2.5 ns layout's 171 837),
  plus V1.S.4, M1.S.2, M4.S.5 and M1.S.6 from routing. The tech-LEF
  rules of [`hdl/README.md`](../../../../hdl/README.md) would let the router
  check those routing rules, but neither this config nor `h264_top`'s opts in.
  The 20 front-end items are all inside vendored ASAP7 cells (flip-flops,
  tie cells, `AO211x2`).
  So the layout is **not signed off**, for the same reasons as jpegdec. LVS
  is unsupported on ASAP7, an accepted gap ([`hdl/README.md`](../../../../hdl/README.md)).
- **Settings.** `pnr/config.mk` still has `SLEW_MARGIN` 20, while
  `h264_top`'s moved to 40 (`e5df1f17`) for one buffer net of its own. MIT's
  layouts have no slew or capacitance violations at 20, so the copy was left
  as it was routed.

**Beside `h264_top`.** The two do not decode the same thing. The baseline
decodes a narrower Baseline subset ([`hw/baseline/README.md`](../../hw/baseline/README.md):
no second PPS, no I_PCM, …), and `h264_top` decodes the tree's whole
Constrained Baseline. Their memory budgets also differ (194 304 bits of line
buffer here against 155 648). With that said, from
[`hw-spire/README.md`](../../hw-spire/README.md): `h264_top` at 2.5 ns routes
to 32 399 µm² and misses the clock by 1 060 ps, its worst path ending at the
unregistered error output. That output has since been registered. At 3.6 ns,
`h264_top` now closes at TT with +39.35 ps on 31 432 µm² (`21afc360`), against
mit@3600's +869.2 ps on 28 047 µm². On this experiment's power workload
(the same bytes, traced by `h264_top`'s own driver at `a541c6f2`), `h264_top` at
3.6 ns draws 22.3 mW over 170 367 cycles: **3.42 µJ per frame, 1.70 times
mit@3600's 2.01 µJ**. Most of that is cycles, 1.52 times the baseline's
112 160. The rest is power, 1.12 times at the same period: more in
flip-flops (8.41 against 6.71 mW) and the clock tree (8.72 against 7.20 mW),
less in combinational logic (0.80 against 1.60 mW), the same in the macros
(4.38 mW).
