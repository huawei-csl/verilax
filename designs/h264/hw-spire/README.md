# `designs/h264/hw-spire/` — the decoder in Spire HDL

The implementation of [`../ndf/`](../ndf/README.md), written in
[Spire HDL](../../../toolchains/README.md#spire--spire-hdl-a-second-front-end)
([`D-0009`](../ndf/decisions/D-0009.md)), one unit of
[`ARCH-TOP-002`](../ndf/10-architecture/structure.md) at a time. Each unit is
held to the golden model in Spire's simulator before the next is written. The
top module `h264_top.py` (`H264Top`, `design.yaml`'s `rtl-spire:`) joins them
([`ARCH-TOP-003`](../ndf/10-architecture/structure.md)) and is held, whole, to
the model's decoded frames and refusals.

Every block is a module of its own ([`ARCH-HIER-001`](../ndf/10-architecture/structure.md),
[`D-0010`](../ndf/decisions/D-0010.md)): a parent writes
`spire_hier.block(Component, "<module>")`, which is the component itself in
simulation and a black-box instance when [`hdl/scripts/spire_export.py`](../../../hdl/scripts/spire_export.py)
emits, so lec proves module by module. [`hdl/scripts/spire_hier_eq.sh`](../../../hdl/scripts/spire_hier_eq.sh)
proves a composition's hierarchical emission equal to its flat one.

| File | Module(s) | What it is | Clauses | Held by | Generic cells |
| --- | --- | --- | --- | --- | ---: |
| [`nal.py`](nal.py) | `h264_nal` | start codes, emulation prevention, the type filter, the held last byte; bytes in, tokens out; after `in_last`, no byte until the stream is closed (`eos`, `eos_ack`) | ARCH-NAL-001 | [`test_nal_spire.py`](../tests/test_nal_spire.py) | 308 |
| [`bitreader.py`](bitreader.py) | `h264_bitreader` | one unit's header and a 64-bit window on its RBSP; 1..64 bits consumed a cycle, a byte refilled a cycle; the bits left before the stop bit | ARCH-PARSE-001 | [`bitreader_sim.py`](../tests/bitreader_sim.py) | 1 782 |
| [`codes.py`](codes.py) | `h264_expg`, `h264_coeff_token`, `h264_level`, `h264_total_zeros`, `h264_run_before` | the combinational code decoders, one syntax element a cycle | ARCH-PARSE-001, DEC-CT/LVL/TZ/RB-001 | [`codes_check.py`](../tests/codes_check.py): three proven against their tables, two against the model | 3 949 (coeff_token), 1 598, 363 |
| [`front.py`](front.py) | `h264_front` | the NAL stage feeding the bit reader | ARCH-NAL-001, ARCH-PARSE-001 | [`test_parse_spire.py`](../tests/test_parse_spire.py): hierarchy equal to flat | 2 081 |
| [`ps.py`](ps.py) | `h264_ps` | the parameter-set sequencer: SPS and PPS read one element a cycle, stored under their id with a usable bit, 32 and 256 entries, one same-cycle read port each | ARCH-PS-001, ARCH-PS-002 | [`ps_sim.py`](../tests/ps_sim.py): every entry equal to the model's `parse_sps` / `parse_pps`, units ending at every read | 19 830, 8 032 of them the two memories' flip-flops |
| [`sh.py`](sh.py) | `h264_sh` | the slice-header sequencer: one read a cycle, the PPS and SPS looked up on `h264_ps`'s ports, refusals with their class, the discarding state and the active SPS, the loops' entries as tokens; types 2 to 4 refused or dropped | ARCH-SH-001 | [`sh_sim.py`](../tests/sh_sim.py): every header, token, refusal and state equal to the model's `read_slice_header`, on generated headers and on corpus streams decoded alongside | 2 443, 255 of them flip-flops |
| [`blk.py`](blk.py) | `h264_blk` | the residual block reader: one block of coefficients, one syntax element a cycle on `h264_coeff_token`, `h264_level`, `h264_total_zeros` and `h264_run_before`; the coefficients out as (position, level) tokens as the runs are read, TotalCoeff at its end, refusals with their class; `abort` when its parent drops the unit | ARCH-BLK-001, DEC-BLK-001 | [`blk_sim.py`](../tests/blk_sim.py): every coefficient, TotalCoeff, bit count and refusal equal to the model's `read_block`, on generated blocks (corrupted and cut short among them) and on blocks drawn from corpus slices, each at the bit the model reads it at; hierarchy (5 modules) equal to flat | 1 223, 307 of them flip-flops (8 173 with its four decoders) |
| [`sd.py`](sd.py) | `h264_sd` | the slice-data sequencer: the slice data, each macroblock's layer and its residual's walk on `h264_blk`, one read a cycle; what each macroblock holds out as tokens on one valid/ready stream, nC asked for before each block, refusals with their class, the picture in progress held for `h264_sh` | ARCH-SD-001 | [`sd_sim.py`](../tests/sd_sim.py): every token, nC request, refusal and picture state equal to what the model reads of each slice, on random streams with slices corrupted and on corpus streams; hierarchy (6 modules) equal to flat | 3 346, 133 of them flip-flops (11 519 with `h264_blk` and its four decoders) |
| [`ctx.py`](ctx.py) | `h264_ctx` | the neighbour-context unit: h264_sd's tokens in; nC answered, each Intra_4x4 mode, each partition's vector and P_Skip's (with the macroblock's column and row, for `inter`) derived from the macroblocks to the left, above, above right and above left; `lb_info` (128 x 192, one read or write a cycle, the read registered) for the row above; the context the filter needs out per 4x4 block, and per macroblock its place, qP and the slice's filter fields (MB); for `intra`, each macroblock's kind, modes and which neighbours' samples are available (MBINFO); classes 5, 6 and 8 refused when the macroblock ends; RefPicList0 by store an input, held by `dpb` | ARCH-CTX-001, ARCH-CTX-002 | [`ctx_sim.py`](../tests/ctx_sim.py): every nC, mode, MBINFO, vector, store, filter context and refusal equal to the model's, on random streams with vectors, reference indices and intra modes corrupted and on corpus streams | 14 044 with `lb_info` kept as one memory (abc, as `intra`'s), 1 450 of them flip-flops; 61 499 with it mapped to flip-flops (`synth`), before the MB token carried the slice's filter fields |
| [`resid.py`](resid.py) | `h264_resid`, `h264_it4` | the residual unit: h264_sd's tokens in; each macroblock's blocks walked from its QP token (P_Skip and I_PCM excepted), levels dequantised as they are taken, the luma and chroma DC transforms, each 4x4 block's row pass in a cycle on four `h264_it4` passes and its rows out a cycle each, the column pass on the way out; 24 blocks a macroblock, a row of four 11-bit samples a beat; at most 122 cycles a macroblock besides its tokens; an I_PCM macroblock's samples passed on four a beat in the order they are read | ARCH-RESID-001 | [`resid_sim.py`](../tests/resid_sim.py): every row of every block equal to the residual the model computes, and every I_PCM row equal to its samples, on random streams with slices corrupted and on corpus streams, every QPY / 6 and QPC / 6; hierarchy (2 modules) equal to flat | 13 425, 587 of them flip-flops (17 153 with its four passes) |
| [`intra.py`](intra.py) | `h264_intra`, `h264_i4pred`, `h264_iplane` | the intra-prediction unit: ctx's MODE tokens in (each Intra_4x4 mode, and per macroblock its kind, modes and which neighbours' samples are available); 96 beats a macroblock to `recon`, each a row of four predicted samples (or inter's to be used), taking back the row `recon` made; `lb_intra` (128 x 256, one read or write a cycle) read at columns x and x + 1 and written at x, the corner and the left column kept; Intra_4x4 from the returned rows, the plane constants in a cycle; refuses nothing | ARCH-INTRA-001 | [`intra_sim.py`](../tests/intra_sim.py) (with `recon`): every row equal to the model's macroblock before deblocking, ctx, resid and inter played from the model, on random streams with slices corrupted and on corpus streams; hierarchy (3 modules) equal to flat | 14 168 with `lb_intra` kept as one memory (abc), 1 314 of them flip-flops; 81 921 with it mapped to flip-flops (`synth`: 73 539, `h264_iplane` 5 256, `h264_i4pred` 3 126) |
| [`recon.py`](recon.py) | `h264_recon` | the reconstruction unit: intra's beats joined with resid's rows and inter's predictions, one a cycle, Clip1(prediction + residual), the row to dbf and back to `intra`; no state | ARCH-RECON-001 | [`intra_sim.py`](../tests/intra_sim.py), with `intra` | 390 |
| [`inter.py`](inter.py) | `h264_inter`, `h264_qpel`, `h264_epel` | the inter-prediction unit: ctx's PART tokens in (each partition's vector and store, with the macroblock's column and row) and the frame's size from the slice's SPS; 32 jobs a macroblock, each 4x4 luma block with its own vector and then the Cb and Cr 2x2 piece it covers, each reading only the window its fractions need (9 x 9 luma, 3 x 3 chroma at most), clipped to the frame, a row of the store a request or two, into one of two windows of flip-flops; a luma row a cycle through `h264_qpel`, a chroma piece a cycle through two `h264_epel`, Cb out a block at a time and Cr after it; 96 beats a macroblock to `recon` in intra's order; a restart drops the macroblock and the reads still to come back, and keeps an offered request on the port until it is taken | ARCH-INTER-001 | [`inter_sim.py`](../tests/inter_sim.py): every row equal to the model's prediction, every read inside the frame of a store the slice reads, held until taken, on random streams with slices corrupted and restarts at random points and on corpus streams; `--rate`: the macroblocks that read most (384 reads) 760 cycles apart against a 32-cycle memory; hierarchy (3 modules) equal to flat | 36 424, 2 700 of them flip-flops: `h264_inter` 13 410, `h264_qpel` 17 500, `h264_epel` 2 757 (two) |
| [`dbf.py`](dbf.py) | `h264_dbf`, `h264_dbfl`, `h264_dbfc` | the deblocking unit: ctx's BLK and MB tokens and recon's rows in, a macroblock whole in flip-flops (and the one to its left, and the rows above from `lb_dbf`, 128 x 768, read and written once a macroblock); each edge a line a cycle, the macroblock rotating past one luma filter (`h264_dbfl`) or two chroma filters (`h264_dbfc`, Cb and Cr together), bS from the BLK tokens, the thresholds in a cycle before each edge; each sample written once, when it is final, a 64-bit word a request held until taken; the picture's store an input, `done` when its last write is taken | ARCH-DBF-001, ARCH-DBF-002 | [`dbf_sim.py`](../tests/dbf_sim.py): every finished picture's store equal to the model's deblocked frame, every word written once, on random streams with slices corrupted and restarts at random points and on corpus streams; hierarchy (3 modules) equal to flat | 46 366 with `lb_dbf` kept as one memory, 7 860 of them flip-flops: `h264_dbf` 41 916, `h264_dbfl` 2 720, `h264_dbfc` 865 (two) |
| [`lbuf.py`](lbuf.py) | `h264_lb_intra`, `h264_lb_dbf`, `h264_lb_info` | a line buffer on the technology's memory macros: the unit's read and write port pair on single-port `fakeram7_*` (one address, the write's when it writes), `lb_dbf`'s 768 bits on three 128 x 256; in simulation each macro is a model of its own Verilog, whose read does not hold ([`spire_fakeram.py`](../../../hdl/scripts/spire_fakeram.py)) | ARCH-MEM-002, D-0017 | the benches of `ctx`, `intra` and `dbf` on that model, and `conform-rtl` on the macros' Verilog models | — (the macros and an address multiplexer) |
| [`dpb.py`](dpb.py) | `h264_dpb` | the picture unit: `h264_sh`'s tokens kept as they come (a picture's first slice's marking operations, each P slice's list modifications, 16 each), each header taken once; at a picture's first slice, once the picture before it is announced, frame_num checked, the lowest free store taken and POC computed in a cycle; RefPicList0 built in a cycle and modified one modification a cycle; `go` for the slice's data; the marking at `pic_end`, an operation a cycle, the reference frames four slots in the order they became references; one announcement register, loaded at `done`; classes 6 and 7 refused; a refusal drops only the picture being decoded (`drop`) | ARCH-DPB-001 | [`dpb_sim.py`](../tests/dpb_sim.py): every refusal, `go`, RefPicList0, store, `drop` and announcement equal to what the model's `_begin`, `_reflist` and `_mark` do, on random scenarios of headers, refusals and pictures and on corpus streams decoded alongside | 16 297, 2 493 of them flip-flops (1 616 the two token memories') |
| [`mem.py`](mem.py) | `h264_mem` | the memory unit: `inter`'s reads and `dbf`'s writes on the one memory port, each request on the port in the cycle its source offers it and kept there until taken; when both offer, the one not taken last; a write with every byte, a read with wdata and wmask 0; every response to `inter` | ARCH-PORT-001 | [`mem_sim.py`](../tests/mem_sim.py): the port held to IO-MEM-001 (its valid and fields the same whatever its ready, unchanged until taken), each source's requests once and in order, the turns, every response to `inter`, at random rates and with a slow memory filling `inter`'s 36 reads | 104, 3 of them flip-flops |
| [`parse.py`](parse.py) | `h264_parse` | `parse`: the front, `h264_expg` on its window, `h264_ps`, `h264_sh`, `h264_sd` with `h264_blk`, `h264_eos`; a slice's data read once dpb's `go` comes, its unit kept meanwhile; the macroblock tokens and the nC requests out, to the top | ARCH-TOP-002, ARCH-PARSE-001 | [`test_parse_spire.py`](../tests/test_parse_spire.py): hierarchy (14 modules) equal to flat | — |
| [`eos.py`](eos.py) | `h264_eos` | the stream's end: once the last unit is read and `h264_sd` has offered no token for two cycles, class 9 if a picture is open and slices are not being discarded, `h264_sh` and `h264_sd` restarted either way, the NAL stage released | ARCH-PARSE-001, D-0016 | [`top_sim.py`](../tests/top_sim.py), with the top | 6, 1 of them a flip-flop |
| [`tee.py`](tee.py) | `h264_tee` | `h264_sd`'s token stream to `ctx` and `resid`, each taking it at its own pace, gone once both have | ARCH-TOP-003 | [`top_sim.py`](../tests/top_sim.py), with the top | 12, 2 of them flip-flops |
| [`h264_top.py`](h264_top.py) | `h264_top` | the decoder: IO-SIG-002's ports; parse, the tee, ctx, resid, intra, inter, recon, dbf, dpb and mem joined; ctx's tokens split by kind; dpb's `go` and `pic_end`; refusals out on `err_*`, and to the units after ctx only as dpb's `drop` | ARCH-TOP-002, ARCH-TOP-003, D-0016 | [`top_sim.py`](../tests/top_sim.py): every announcement and the frame read from its store, and every refusal, equal to the model's `decode`, bytes, memory and consumer at random rates | — |
| [`tables.py`](tables.py) | — | the tree's tables for the generators, through the same reader as the model | — | — | — |
| [`pipe.py`](pipe.py) | — | register stages on a valid/ready stream, inline in the module that owns it: a two-entry skid buffer (both directions from registers) and a one-entry stage; what `parse`, `resid` and `inter` use to start and end their deep paths at a register ([`D-0019`](../ndf/decisions/D-0019.md)) | D-0019 | the benches of the modules that use them | — |

The line buffers were Spire memories until D-0017; the counts below that mention
one "kept as one memory" or "mapped to flip-flops" are from then. Now each is
a module of macros (`lbuf.py`) and no stage maps it to flip-flops.

The cell counts are yosys `synth` with generic cells, hierarchy kept — a size
to compare blocks by, not an ASAP7 figure. `h264_qpel` is the largest leaf
(it computes the 24 horizontal six-tap sums of a row's J from the window each
cycle, where they could be kept per window row as it comes in) and, with
`h264_coeff_token`, the first candidate for a smaller structure. `h264_dbf`'s
combinational logic is mostly the bS lookup of two of its 24 BLK words a cycle
and the sample arrays' load decoding; its flip-flops (the macroblock, the one
to the left, the rows above) all reset, which they need not
(ARCH-RESET-001). `h264_ctx`'s figure with `lb_info` mapped to flip-flops is
from before its PART token carried the macroblock's column and row.

## Registers between the units, for 2.5 ns (2026-12-21)

Timed again at TT with its own parasitics, the 2.5 ns layout of `4e4264dc`
fails only by paths that cross units, aside from its error outputs. The worst
are `h264_inter` into `h264_dbf` (−552 ps), the parser into every unit
downstream (−485 to −313 ps), and the parse loop (−389 ps). Inside one unit,
nothing fails by more than 62 ps. [`D-0019`](../ndf/decisions/D-0019.md)
starts or ends each crossing at a register: `parse`'s tokens go through
`pipe.py`'s one-entry stage, with every read of `h264_sd` and `h264_blk`
waiting on it; `ctx` holds a vector token for a cycle; `resid`'s rows leave
through a skid buffer, and `inter`'s through a register before `h264_qpel`
and a skid buffer after it. `h264_expg` keeps each count's value side by
side. The deepest path over the mapped hierarchy, counted in cells, falls
from 102 to 55. The decoder still matches the golden model: `conform-rtl`
compares 2 585 of 2 585 results over 67 streams, in 28 226 862 cycles
(+0.18 %). The layout at 2.5 ns is not measured yet.

## Through the flow to `conform-synth`

At `b44ba4b9` (TODO #167g), the Spire source reaches `conform-synth`. Its
Verilog satisfies the acceptance suite at `conform-rtl`, 100 % matched (run
`status_h264_spire_b44ba4b9`, this host). Cluster job 6633706 then ran
`-k synth lec conform-synth` on the same tree (identity
`b44ba4b9 8cc5d172…`, yosys 0.69, verilator 5.044) and gave these results:

- **`synth`**: ASAP7 TT/RVT, hierarchy kept, macros outside the count. 176 352
  cells and 26 777 µm², 34.9 % of it sequential. Flattened before mapping,
  166 482 cells and 25 831 µm². No timing: the job had no OpenSTA.
- **`lec`**: PARTIAL. 35 of 36 modules are proven. `h264_iplane` is TIMEOUT
  after 7 214 s ([P-0029](../../../PROBLEMS.md), the user's call of
  2026-12-17), so `h264_top` is proven but not transitively. Six rows are
  `-sec`: ABC decided equivalence after reset rather than any-state
  induction. They are `h264_mem`, `h264_tap16`, `h264_tap21`, `h264_epel`,
  `h264_intra` and `h264_dpb`. The qpel split ([D-0018](../ndf/decisions/D-0018.md))
  proves in 19 s, with `h264_tap16`/`h264_tap21` beneath it.
- **`conform-synth`**: the mapped netlist satisfies the acceptance suite.
  80 tests passed, and 2 585 of 2 585 results matched the golden model. That
  covers 67 streams, 1 493 frames, 16 224 768 samples and 71 refusals in
  classes 1–10, over 28 176 267 cycles.

## Place and route at 2.5 ns (2026-12-18)

At `4e4264dc` (Spire at the same pin), the command
`scripts/flow.sh --design h264 --hdl spire -k pnr drift conform-pnr signoff
power ir-em antenna` ran on the cluster (run `status_h264_spire_4e4264d`,
yosys 0.69, OpenROAD 26Q1, line buffers as FakeRAM macros). Every figure comes
from **a single run**. No noise floor has been measured for this design.

- **`pnr`**: PARTIAL. The layout **routes, but it misses the clock**. Routed
  area is 32 399 µm² at 42 % utilisation, with 0 DRC violations in
  `5_route_drc.rpt`. Setup slack at TT is −1 060 ps, TNS −2 073 ns, with
  4 850 violating endpoints. That is an Fmax of 280.9 MHz, against the
  400 MHz [CON-TIME-001](../ndf/40-constraints/constraints.md) states.
  FF setup is −187 ps. Hold is met at TT (+43 ps) and FF (+21 ps). There are
  71 max-slew violations. Peak memory was 55.9 GiB, and the run took 3.2 hours.
  The worst path starts at a register in `h264_sd` and runs through about 100
  cells, with no register in between, to the output `err_code`, which carries
  a 500 ps output delay. Timing repair already reported −994 ps before
  placement, so the depth is in the logic, not in the layout.
- **`drift`**: routed area is 1.21 times `synth`'s, within its [0.5, 1.5]
  limit.
- **`conform-pnr`**: the routed netlist satisfies the acceptance suite. 80
  tests passed, and 2 585 of 2 585 results matched over 67 streams.
- `signoff`, `power`, `ir-em` and `antenna` did not run. They do not act on a
  `pnr` that its own stage returned as PARTIAL.

## Place and route at 3.6 ns, an exploration (2026-12-18)

At `dea68610`, `scripts/flow.sh --design h264 --hdl spire --clock-ns 3.6 -k
pnr drift conform-pnr signoff power ir-em antenna` ran on the cluster (run
`status_h264_spire_clk3600ps_dea6861`, variant `clk3600ps`; 2.5 ns stays the
target). A single run.

- **`pnr`**: PARTIAL again. Routed area is 31 342 µm² at 41 %, 0 DRC
  violations. Setup at TT is −179.76 ps (an Fmax of 264.6 MHz, below the
  2.5 ns run's), FF +692 ps; 5 setup, 47 hold and 4 max-slew violations.
  Peak memory 57.1 GiB. The worst path is the 2.5 ns run's: `h264_sd`'s
  state to the port `err_code[3]`, arriving at 3 060 ps against 2 880 ps
  required, the output delay being 20 % of the period. The worst internal
  path, `h264_dbf` into `lb_dbf`'s macro, is −9.49 ps (at 2.5 ns the worst
  internal one is `h264_inter` into `h264_dbf`, −552 ps).
- **`conform-pnr`**: 2 585 of 2 585 results matched.
- `signoff`, `power`, `ir-em` and `antenna` did not run.

**Since then `err_valid` and `err_code` leave `h264_top` through a register**
(the user's call of 2026-12-19): IO-ERR-001 sets no latency for the error
report, and the units still hear each other's refusals in the cycle they
happen. `conform-rtl` matches 2 585 of 2 585 with it, over two cycles more in
all (28 176 269).

## 3.6 ns with the error outputs registered: closed, not signed off (2026-12-20)

The first rerun at `7bfbd92f` (registered outputs) met setup at TT (+59 ps) and
hold. It stayed PARTIAL on 46 max-slew pins, worst 374 ps against 320 ps. All
46 were loads of one BUFx10 that placement put on `h264_inter`'s half adder.
`SLEW_MARGIN` went from 20 to 40 (`e5df1f17`, as cva6-ara's). Signoff DRC
became jpegdec's split deck (`21afc360`), because the full deck does not
finish on a GDS this size.

At `21afc360`, `scripts/flow.sh --design h264 --hdl spire --clock-ns 3.6 -k
pnr drift conform-pnr signoff power ir-em antenna` ran on the cluster (run
`status_h264_spire_clk3600ps_21afc36`, OpenROAD 26Q1 and ORFS's yosys 0.63 in
the cluster's chroot). The RTL was the same Verilog as `7bfbd92f`'s (md5
`27fad1fe…`). This is a single run, and 2.5 ns stays the target.

- **`pnr`**: ok. **Every constraint ORFS measures is met at 3 600 ps.** TT
  setup is +39.35 ps with TNS 0, so the achieved period is 3 561 ps
  (280.8 MHz). FF setup is +1 093 ps. Hold is +22.4 ps at FF. There are no
  setup, hold, max-slew, max-fanout or max-capacitance violations, and 0 router
  DRC (`5_route_drc.rpt`). Area is 31 432 µm² at 41 % utilisation, 198 640
  instances in `6_final.v` with five macros. Route peak was 58.1 GB and the
  stage took 2.6 h. The worst setup path starts at `h264_bitreader`'s
  `pending` register in the parser and ends at a register of `h264_dbf`.
  No slack floor is measured, so whether +39 ps is outside the tool's noise
  is not known.
- **`drift`**: routed area is 1.17 times `synth`'s, inside [0.5, 1.5].
  PARTIAL only because `synth` states no fmax to compare against.
- **`conform-pnr`**: the routed netlist satisfies the acceptance suite. 80
  tests passed, and 2 585 of 2 585 results matched over 67 streams,
  16 224 768 samples and 28 176 269 cycles.
- **`signoff`**: PARTIAL, **not signed off**.
  - Gate-level sim passes. It is `conform-pnr`'s run, with the netlist's 27
    ports equal to the RTL's.
  - LVS is unsupported on ASAP7, an accepted gap
    ([`hdl/README.md`](../../../hdl/README.md)).
  - DRC on the split deck (266 of 266 rules) finds the background that
    jpegdec's and MIT's layouts carry
    ([`../experiments/mit-baseline/README.md`](../experiments/mit-baseline/README.md)).
    The metal deck (tiled, counted per instance) has 203 361. Of those,
    167 342 are the power grid's via arrays (`V4.M5.AUX.2` 102 946,
    `V2.M3.AUX.2` 48 921, `V5.M6.AUX.2` 15 475). The other 36 019 come from
    routing, mostly `V1.S.4` (26 460), `M4.S.5` (4 664), `M1.S.2` (2 812)
    and `M1.S.6` (1 382). The router does not check these rules, because the
    config does not opt into the tech-LEF rules.
  - The front-end deck has 24, **all inside vendored ASAP7 cells** (tie
    cells, `AO211x2`, three flip-flops), and none in `h264_top`'s own
    shapes. The latch-up deck has 0.
- **`ir-em`**: FAIL by 1 mV. The worst static, vectorless drop on VDD is
  36.0 mV (5.14 % of 0.70 V) against
  [CON-IR-001](../ndf/40-constraints/constraints.md)'s 5 %. VSS is 4.40 %.
  The analysis uses ORFS's default activity, not a simulated one
  ([P-0033](../../../PROBLEMS.md)).
- **`antenna`**: ok, no violation after the final repair.
- **`power`**: MISSING in this run, because the design had no activity
  driver yet. It has one now, [`../tests/power_driver.py`](../tests/power_driver.py).

## Power at 3.6 ns, beside MIT's baseline (2026-12-20)

At `a541c6f2`, on the cluster over the layout above, `scripts/flow.sh --design
h264 --hdl spire --clock-ns 3.6 power` ran (run
`status_h264_spire_clk3600ps_a541c6f`), then `FLOW_BUILD_ROOT=designs/h264/build/spire
hdl/scripts/power.sh --design h264 --variant clk3600ps --workload qcif-11x9`.
Both run [`../tests/power_driver.py`](../tests/power_driver.py) on the routed
netlist with its SPEF, at TT/RVT and 3 600 ps. The driver checks every frame
against the golden model before it reports, and the trace seeds 99.7 % of the
netlist's pins. Records: `designs/h264/build/spire/power/clk3600ps/power.txt`
and `.../clk3600ps/qcif-11x9/power.txt`. These are single runs.

| workload | power | internal / switching / leakage | traced cycles | energy per frame |
| --- | ---: | --- | ---: | ---: |
| `qcif-11x9-subset` (the flow's default: the bytes MIT's power run traces) | 22.3 mW | 17.7 / 3.96 / 0.671 mW | 170 367 | 3.42 µJ |
| `qcif-11x9` (the corpus stream) | 22.4 mW | 17.7 / 4.02 / 0.670 mW | 170 535 | 3.44 µJ |

Energy per frame is power × period × traced cycles / 4, as in
[`../experiments/mit-baseline/README.md`](../experiments/mit-baseline/README.md).
On the same bytes, MIT's decoder at 3.6 ns spends 2.01 µJ a frame, so
`h264_top` spends **1.70 times as much**. It takes 1.52 times the cycles
(170 367 against 112 160) and draws 1.12 times the power (22.3 against
19.9 mW). Of the 22.3 mW, the clock tree is 8.72, flip-flops 8.41, the five
macros 4.38 (FakeRAM's flat per-edge model, the same as MIT's five) and
combinational logic 0.80.

Running a unit by hand:

```sh
hdl/scripts/spire-toolchain.sh python designs/h264/tests/nal_sim.py 1 <stream.264> ...
hdl/scripts/spire-toolchain.sh python hdl/scripts/spire_export.py --root designs/h264/hw-spire \
    --entry designs/h264/hw-spire/nal.py --module NalStage --top h264_nal --reset sync -o h264_nal.v
```
