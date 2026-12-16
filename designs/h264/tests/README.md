# h264 — verification harness

| File | What it is | harness.yaml role |
| --- | --- | --- |
| [`h264_model.py`](h264_model.py) | the golden model [VER-MODEL-002](../ndf/50-verification/model.md) binds: a transcription of the behaviour clauses, `golden(stream)` → announcements and refusals; it also counts, in `Model.cover`, what a stream reaches of [VER-STREAM-001](../ndf/50-verification/acceptance.md)'s rows | `oracle` |
| [`h264_ndf.py`](h264_ndf.py) | the one reader of the tree's tables: code tables, thresholds, QPC, zig-zag, block positions, dequantisation factors, out of the clauses' normative blocks | — |
| [`h264_stream.py`](h264_stream.py) | writing byte streams: a bit writer, NAL framing with emulation prevention, parameter sets, a slice header, I_PCM | — |
| [`h264_gen.py`](h264_gen.py) | [VER-STREAM-001](../ndf/50-verification/acceptance.md)'s generator: a configuration and a seed → a conforming stream of random syntax — slices, macroblock types, modes, coefficients, vector differences, list modifications, marking operations — tracking only what the syntax depends on | — |
| [`h264_corpus.py`](h264_corpus.py) | the corpus: twelve configurations and seeds, 1 x 1 to 1920 x 1088, and VER-STREAM-001's rows as the items the model counts; run it for the count per row, or `--sweep SEED N` to hold N random configurations to `ffmpeg` | — |
| [`test_corpus.py`](test_corpus.py) | every row of VER-STREAM-001 reached by the corpus, every frame of it equal to `ffmpeg`'s ([VER-XDEC-001](../ndf/50-verification/acceptance.md)), the CAVLC writer against the model's reader, and [Q-006](../ndf/open/Q-006.md)'s disagreement pinned | — |
| [`test_model.py`](test_model.py) | the model on streams whose frames are known by construction, on one refusal per class it can be made to show, on the descriptors and transforms, and — when the archive is fetched — on three of its sample streams, whose output is pinned | — |
| [`test_xdec.py`](test_xdec.py) | [VER-XDEC-001](../ndf/50-verification/acceptance.md): every frame of the archive's sample streams, model against `ffmpeg`, sample for sample (three short streams by default, all twelve with `H264_XDEC_ALL=1`) | — |
| [`nal_sim.py`](nal_sim.py), [`test_nal_spire.py`](test_nal_spire.py) | the Spire NAL stage ([`../hw-spire/nal.py`](../hw-spire/nal.py)) simulated under Spire's interpreter with stalled handshakes, every token against the model's framing | — |
| [`codes_check.py`](codes_check.py), [`bitreader_sim.py`](bitreader_sim.py), [`ps_sim.py`](ps_sim.py), [`sh_sim.py`](sh_sim.py), [`blk_sim.py`](blk_sim.py), [`sd_sim.py`](sd_sim.py), [`test_parse_spire.py`](test_parse_spire.py) | the parser's Spire blocks: three code decoders proven equal to their clauses' tables and two held to the model (VER-CODES-001), the bit reader held to the model's RBSP, the parameter-set sequencer to the model's parameter sets (ARCH-PS-002), the slice-header sequencer to the model's `read_slice_header` on generated headers and corpus streams (ARCH-SH-001), the residual block reader to the model's `read_block` on generated blocks and on blocks drawn from corpus slices (ARCH-BLK-001), the slice-data sequencer to what the model reads of each slice's data, decoding random streams (slices corrupted among them) and corpus streams alongside (ARCH-SD-001), the parser's hierarchy proven equal to its flat emission (VER-HIER-001) | — |
| [`ctx_sim.py`](ctx_sim.py), [`test_ctx_spire.py`](test_ctx_spire.py) | the Spire neighbour-context unit ([`../hw-spire/ctx.py`](../hw-spire/ctx.py)) fed the slice-data sequencer's tokens of each slice the model decodes, with random gaps: every nC answer, Intra_4x4 mode, partition vector and store, the context sent for the filter and every refusal against the model, on random streams (vectors and reference indices corrupted among them) and corpus streams (ARCH-CTX-002) | — |
| [`resid_sim.py`](resid_sim.py), [`test_resid_spire.py`](test_resid_spire.py) | the Spire residual unit ([`../hw-spire/resid.py`](../hw-spire/resid.py)) fed the slice-data sequencer's tokens of each slice the model decodes, with random gaps and a random `r_ready`: every row of every residual block against the residual the model computes, on random streams (slices corrupted among them) and corpus streams; its hierarchy proven equal to its flat emission (ARCH-RESID-001) | — |
| [`intra_sim.py`](intra_sim.py), [`test_intra_spire.py`](test_intra_spire.py) | the Spire intra-prediction and reconstruction units ([`../hw-spire/intra.py`](../hw-spire/intra.py), [`../hw-spire/recon.py`](../hw-spire/recon.py)) wired as the top wires them, with ctx's tokens, resid's rows and inter's predictions played from what the model does with each macroblock, random gaps and a random `d_ready`: every row out against the model's macroblock before deblocking, on random streams (slices corrupted among them) and corpus streams; intra's hierarchy proven equal to its flat emission (ARCH-INTRA-001, ARCH-RECON-001) | — |
| [`inter_sim.py`](inter_sim.py), [`test_inter_spire.py`](test_inter_spire.py) | the Spire inter-prediction unit ([`../hw-spire/inter.py`](../hw-spire/inter.py)) fed ctx's PART tokens of each P and P_Skip macroblock the model predicts, the reference frames in six frame stores behind a memory that answers in 1 to 32 cycles, with random gaps, a random `m_ready` and `o_ready`, and restarts at random points: every row out against the model's prediction, every read inside the frame of a store the slice reads and held on the port until taken, the reads outstanding at a restart dropped; on random streams (slices corrupted among them) and corpus streams; with `--rate`, the macroblocks that read most within ARCH-INTER-001's 800 cycles; its hierarchy proven equal to its flat emission (ARCH-INTER-001) | — |
| [`dbf_sim.py`](dbf_sim.py), [`test_dbf_spire.py`](test_dbf_spire.py) | the Spire deblocking unit ([`../hw-spire/dbf.py`](../hw-spire/dbf.py)) fed ctx's BLK and MB tokens and recon's rows of each macroblock the model decodes, the picture's store as dpb would hold it, with random gaps, a random `w_ready` and restarts at random points: every write inside the frame of a picture in flight and none written twice, `done` once per finished picture, and then every word of its store equal to the model's deblocked frame; on random streams (slices corrupted among them) and corpus streams; with `--rate`, the cycles between macroblocks with every handshake ready; its hierarchy proven equal to its flat emission (ARCH-DBF-002) | — |
| [`h264_oracle.py`](h264_oracle.py) | the driver for [VER-XDEC-001](../ndf/50-verification/acceptance.md)'s independent decoder: runs a conforming H.264 decoder (`ffmpeg`, if one is installed) on a stream and returns its frames as 4:2:0 planes, cropped exactly as the stream says | — |
| [`h264_bsv.py`](h264_bsv.py) | the vendored Bluespec decoder's tables, computed from its source: a small interpreter for the functions that hold its CAVLC codes, and readers for its flat tables | — |
| [`test_tables.py`](test_tables.py) | [VER-TAB-001](../ndf/50-verification/acceptance.md): every code and table entry of the tree's normative blocks against the vendored design's | — |
| [`test_h264_oracle.py`](test_h264_oracle.py) | the driver's frame arithmetic and its refusal when no decoder exists; [VER-PIN-001](../ndf/50-verification/acceptance.md): the vendored sources against their pinned digest, and the licence notice on every vendored file | — |
| [`conftest.py`](conftest.py) | puts this directory on `sys.path` | — |

**What the model has decoded.** Every sample stream of the vendored archive,
fetched under the build root by `hw/fetch-upstream.sh` and never committed —
twelve streams from QCIF to 1080p, 300 P pictures among them — and every frame
equals `ffmpeg`'s ([`test_xdec.py`](test_xdec.py)). Those streams reach what
their encoders used. The generated corpus reaches the rest: every item of every
row of VER-STREAM-001, in twelve streams of 290 pictures, every frame equal to
`ffmpeg`'s ([`test_corpus.py`](test_corpus.py); [Q-003](../ndf/open/Q-003.md),
closed).

**What the corpus leaves out.** Inverse-transform values of 32736 .. 32767:
conforming, but `ffmpeg` adds its rounding term in 16 bits and decodes them
wrong, so the generator stays below. A non-reference picture straight after
one with marking operation 5 under POC type 0: `ffmpeg` gives it the POC from
before the reset and outputs it late, so the generator writes none. Operation 3
or 4 after operation 6 in one
picture's marking: the model and `ffmpeg` read it differently
([Q-006](../ndf/open/Q-006.md)), so the generator puts operation 6 last.

**Without `ffmpeg`** the comparisons skip as a gap and the driver raises rather
than return nothing; the counts of VER-STREAM-001 need only the model.
