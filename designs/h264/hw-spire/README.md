# `designs/h264/hw-spire/` — the decoder in Spire HDL

The implementation of [`../ndf/`](../ndf/README.md), written in
[Spire HDL](../../../toolchains/README.md#spire--spire-hdl-a-second-front-end)
([`D-0009`](../ndf/decisions/D-0009.md)), one unit of
[`ARCH-TOP-002`](../ndf/10-architecture/structure.md) at a time. Each unit is
held to the golden model in Spire's simulator before the next is written. The
top module `h264_top.py` (`H264Top`, `design.yaml`'s `rtl-spire:`) does not
exist yet, so the flow's `--hdl spire` run reports MISSING at `impl`.

Every block is a module of its own ([`ARCH-HIER-001`](../ndf/10-architecture/structure.md),
[`D-0010`](../ndf/decisions/D-0010.md)): a parent writes
`spire_hier.block(Component, "<module>")`, which is the component itself in
simulation and a black-box instance when [`hdl/scripts/spire_export.py`](../../../hdl/scripts/spire_export.py)
emits, so lec proves module by module. [`hdl/scripts/spire_hier_eq.sh`](../../../hdl/scripts/spire_hier_eq.sh)
proves a composition's hierarchical emission equal to its flat one.

| File | Module(s) | What it is | Clauses | Held by | Generic cells |
| --- | --- | --- | --- | --- | ---: |
| [`nal.py`](nal.py) | `h264_nal` | start codes, emulation prevention, the type filter, the held last byte; bytes in, tokens out | ARCH-NAL-001 | [`test_nal_spire.py`](../tests/test_nal_spire.py) | 299 |
| [`bitreader.py`](bitreader.py) | `h264_bitreader` | one unit's header and a 64-bit window on its RBSP; 1..64 bits consumed a cycle, a byte refilled a cycle; the bits left before the stop bit | ARCH-PARSE-001 | [`bitreader_sim.py`](../tests/bitreader_sim.py) | 1 782 |
| [`codes.py`](codes.py) | `h264_expg`, `h264_coeff_token`, `h264_level`, `h264_total_zeros`, `h264_run_before` | the combinational code decoders, one syntax element a cycle | ARCH-PARSE-001, DEC-CT/LVL/TZ/RB-001 | [`codes_check.py`](../tests/codes_check.py): three proven against their tables, two against the model | 3 949 (coeff_token), 1 598, 363 |
| [`front.py`](front.py) | `h264_front` | the NAL stage feeding the bit reader | ARCH-NAL-001, ARCH-PARSE-001 | [`test_parse_spire.py`](../tests/test_parse_spire.py): hierarchy equal to flat | 2 081 |
| [`ps.py`](ps.py) | `h264_ps` | the parameter-set sequencer: SPS and PPS read one element a cycle, stored under their id with a usable bit, 32 and 256 entries, one same-cycle read port each | ARCH-PS-001, ARCH-PS-002 | [`ps_sim.py`](../tests/ps_sim.py): every entry equal to the model's `parse_sps` / `parse_pps`, units ending at every read | 19 830, 8 032 of them the two memories' flip-flops |
| [`sh.py`](sh.py) | `h264_sh` | the slice-header sequencer: one read a cycle, the PPS and SPS looked up on `h264_ps`'s ports, refusals with their class, the discarding state and the active SPS, the loops' entries as tokens; types 2 to 4 refused or dropped | ARCH-SH-001 | [`sh_sim.py`](../tests/sh_sim.py): every header, token, refusal and state equal to the model's `read_slice_header`, on generated headers and on corpus streams decoded alongside | 2 443, 255 of them flip-flops |
| [`blk.py`](blk.py) | `h264_blk` | the residual block reader: one block of coefficients, one syntax element a cycle on `h264_coeff_token`, `h264_level`, `h264_total_zeros` and `h264_run_before`; the coefficients out as (position, level) tokens as the runs are read, TotalCoeff at its end, refusals with their class; `abort` when its parent drops the unit | ARCH-BLK-001, DEC-BLK-001 | [`blk_sim.py`](../tests/blk_sim.py): every coefficient, TotalCoeff, bit count and refusal equal to the model's `read_block`, on generated blocks (corrupted and cut short among them) and on blocks drawn from corpus slices, each at the bit the model reads it at; hierarchy (5 modules) equal to flat | 1 223, 307 of them flip-flops (8 173 with its four decoders) |
| [`sd.py`](sd.py) | `h264_sd` | the slice-data sequencer: the slice data, each macroblock's layer and its residual's walk on `h264_blk`, one read a cycle; what each macroblock holds out as tokens on one valid/ready stream, nC asked for before each block, refusals with their class, the picture in progress held for `h264_sh` | ARCH-SD-001 | [`sd_sim.py`](../tests/sd_sim.py): every token, nC request, refusal and picture state equal to what the model reads of each slice, on random streams with slices corrupted and on corpus streams; hierarchy (6 modules) equal to flat | 3 346, 133 of them flip-flops (11 519 with `h264_blk` and its four decoders) |
| [`ctx.py`](ctx.py) | `h264_ctx` | the neighbour-context unit: h264_sd's tokens in; nC answered, each Intra_4x4 mode, each partition's vector and P_Skip's derived from the macroblocks to the left, above, above right and above left; `lb_info` (128 x 192, one read or write a cycle, the read registered) for the row above; the context the filter needs out per 4x4 block; for `intra`, each macroblock's kind, modes and which neighbours' samples are available (MBINFO); classes 5, 6 and 8 refused when the macroblock ends; RefPicList0 by store an input until `dpb` exists | ARCH-CTX-001, ARCH-CTX-002 | [`ctx_sim.py`](../tests/ctx_sim.py): every nC, mode, MBINFO, vector, store, filter context and refusal equal to the model's, on random streams with vectors, reference indices and intra modes corrupted and on corpus streams | 61 499 with `lb_info` mapped to flip-flops (`synth`; 61 125 before MBINFO and class 5), 12 989 with it kept as one memory (abc, as `intra`'s) |
| [`resid.py`](resid.py) | `h264_resid`, `h264_it4` | the residual unit: h264_sd's tokens in; each macroblock's blocks walked from its QP token (P_Skip and I_PCM excepted), levels dequantised as they are taken, the luma and chroma DC transforms, each 4x4 block's row pass in a cycle on four `h264_it4` passes and its rows out a cycle each, the column pass on the way out; 24 blocks a macroblock, a row of four 11-bit samples a beat; at most 122 cycles a macroblock besides its tokens; an I_PCM macroblock's samples passed on four a beat in the order they are read | ARCH-RESID-001 | [`resid_sim.py`](../tests/resid_sim.py): every row of every block equal to the residual the model computes, and every I_PCM row equal to its samples, on random streams with slices corrupted and on corpus streams, every QPY / 6 and QPC / 6; hierarchy (2 modules) equal to flat | 13 425, 587 of them flip-flops (17 153 with its four passes) |
| [`intra.py`](intra.py) | `h264_intra`, `h264_i4pred`, `h264_iplane` | the intra-prediction unit: ctx's MODE tokens in (each Intra_4x4 mode, and per macroblock its kind, modes and which neighbours' samples are available); 96 beats a macroblock to `recon`, each a row of four predicted samples (or inter's to be used), taking back the row `recon` made; `lb_intra` (128 x 256, one read or write a cycle) read at columns x and x + 1 and written at x, the corner and the left column kept; Intra_4x4 from the returned rows, the plane constants in a cycle; refuses nothing | ARCH-INTRA-001 | [`intra_sim.py`](../tests/intra_sim.py) (with `recon`): every row equal to the model's macroblock before deblocking, ctx, resid and inter played from the model, on random streams with slices corrupted and on corpus streams; hierarchy (3 modules) equal to flat | 14 168 with `lb_intra` kept as one memory (abc), 1 314 of them flip-flops; 81 921 with it mapped to flip-flops (`synth`: 73 539, `h264_iplane` 5 256, `h264_i4pred` 3 126) |
| [`recon.py`](recon.py) | `h264_recon` | the reconstruction unit: intra's beats joined with resid's rows and inter's predictions, one a cycle, Clip1(prediction + residual), the row to dbf and back to `intra`; no state | ARCH-RECON-001 | [`intra_sim.py`](../tests/intra_sim.py), with `intra` | 390 |
| [`parse.py`](parse.py) | `h264_parse` | `parse` as far as it is written: the front, `h264_expg` on its window, `h264_ps`, `h264_sh`, `h264_sd` with `h264_blk`; the macroblock tokens and the nC requests are its outputs until `ctx` and `resid` exist | ARCH-TOP-002, ARCH-PARSE-001 | [`test_parse_spire.py`](../tests/test_parse_spire.py): hierarchy (13 modules) equal to flat | — |
| [`tables.py`](tables.py) | — | the tree's tables for the generators, through the same reader as the model | — | — | — |

The cell counts are yosys `synth` with generic cells, hierarchy kept — a size
to compare blocks by, not an ASAP7 figure. `h264_coeff_token` is the largest
leaf and the first candidate for a smaller structure.

Running a unit by hand:

```sh
hdl/scripts/spire-toolchain.sh python designs/h264/tests/nal_sim.py 1 <stream.264> ...
hdl/scripts/spire-toolchain.sh python hdl/scripts/spire_export.py --root designs/h264/hw-spire \
    --entry designs/h264/hw-spire/nal.py --module NalStage --top h264_nal --reset sync -o h264_nal.v
```
