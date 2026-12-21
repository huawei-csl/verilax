# Structure

Ten units in one macroblock pipeline, three line buffers inside the block, and
six frame stores outside it ([[D-0005]]). Inside a unit, the arrangement is the
implementation's, held to these clauses and to [[CON-RATE-001]] ([[Q-005]]). The
two clauses at the foot of this file are the projection's, kept as superseded.

## Structure {#ARCH-TOP-002}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-002 depends-on=DEC-PROC-002 -->

The decoder MUST consist of these units, connected only as shown:

```text ndf:normative
nal      bytes in; start codes, emulation prevention, the NAL header; the RBSP
         bytes of slices and parameter sets, the last one marked       ARCH-NAL-001
parse    parameter sets, slice headers, the macroblock layer and the CAVLC
         residual; holds the parameter sets                            ARCH-PS-001
ctx      neighbour context: nC, intra 4x4 modes, motion vectors and P_Skip; holds
         lb_info and the left macroblock's context                     ARCH-CTX-001
resid    dequantisation, the DC transforms, the 4x4 inverse
         transform                                                     ARCH-RESID-001
intra    intra prediction from lb_intra and the left column; holds both
         and writes them with recon's samples                          ARCH-INTRA-001
inter    reference reads on the memory port, luma and chroma interpolation   ARCH-INTER-001
recon    prediction plus residual                                      ARCH-RECON-001
dbf      boundary strengths and edge filters; holds lb_dbf and the
         macroblock to the left; writes the frame on the memory port   ARCH-DBF-002
dpb      frame stores, POC, frame_num, marking, RefPicList0 and the
         announcements                                    ARCH-FS-001, ARCH-DPB-001
mem      the one memory port, shared by inter's reads and dbf's writes   ARCH-PORT-001

nal -> parse        tokens: a unit's header byte, its RBSP bytes, the last marked
parse <-> ctx       per macroblock: its type, modes, ref_idx and mvd; nC requests and
                    TotalCoeff results; per slice its header fields
parse -> resid      coefficient levels per block, QPY and chroma_qp_index_offset;
                    an I_PCM macroblock's samples
parse <-> dpb       slice header fields, list modifications and marking operations;
                    the picture's end, as ctx takes it; go, the slice's data may be read
dpb -> ctx          RefPicList0 by store
ctx -> intra        per macroblock: its kind, its Intra_16x16 and chroma modes, which
                    neighbours' samples are available; Intra_4x4 modes
ctx -> inter        vectors and stores per partition, with the macroblock's column
                    and row
parse -> inter      the frame's size
ctx -> dbf          per 4x4 block: intra, TotalCoeff > 0, vector, store; per
                    macroblock its column and row, its qP and its neighbours', and
                    the slice's filter fields
dpb <-> dbf         the picture's store; the picture written; the picture dropped
resid -> recon      residual samples (an I_PCM macroblock's samples)
intra -> recon      per row of four samples: its prediction, or that inter's is used
inter -> recon      predictions
recon -> intra      reconstructed samples of the macroblock so far
recon -> dbf        the reconstructed macroblock
inter <-> mem, dbf -> mem, dpb -> pic_*, every unit -> err_*
```

Every unit MUST take macroblocks in address order. A unit MAY start a
macroblock while a later unit is still on the one before; no unit holds more
than one macroblock's work beyond what this tree names.

## Every unit a module, every module proven {#ARCH-HIER-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-002 -->

The emitted RTL MUST keep its hierarchy: each unit of [[ARCH-TOP-002]], and
each sub-block a unit is built from, is a Verilog module of its own, instanced
by its parent, so that equivalence is proven module by module and no proof has
to take a whole unit at once ([[D-0010]]). A module SHOULD be small enough for
its own proof to finish; one that is not is split, but for `h264_iplane`,
which stays whole and rests on gate-level simulation ([[D-0020]]). Every
module MUST be:

```text ndf:normative
emitted       as a module of its own (hdl/scripts/spire_hier.py), its parent's
              Verilog only wiring and instance lines for it
proven        the hierarchical emission equal to the flat one from reset
              (VER-HIER-001), and each module's mapped netlist equal to its RTL
              (the lec stage, module by module)
checked       a combinational decoder of a code table proven equal to a circuit
              written from the clause's table, every input (VER-CODES-001); any
              other module simulated against the golden model's own functions
```

## Line buffers {#ARCH-MEM-002}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-002 depends-on=CON-SIZE-001 -->

The block MUST hold exactly these arrays whose size depends on the frame, one
entry per macroblock column, each a single-port synchronous memory — one read
or one write per cycle — that MAY be split by width into several of the same
depth:

```text ndf:normative
lb_intra   128 x 256 bits   the bottom row of the macroblock above, before deblocking:
                            16 luma, 8 Cb, 8 Cr samples                     intra
lb_dbf     128 x 768 bits   the macroblock above after its own and its right
                            neighbour's edges: luma rows 12..15, Cb and Cr rows 6..7  dbf
lb_info    128 x 192 bits   the macroblock above's bottom-row context, ARCH-CTX-001  ctx
```

Each is realised as memory macros of the technology ([[CON-TECH-001]]), not as
flip-flops. Every other storage element of the block is a flip-flop or a memory
of fixed size ([[ARCH-PS-001]]); none holds a frame, and none grows with the
frame beyond these three ([[CON-SIZE-001]]).

## Frame stores {#ARCH-FS-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-002 depends-on=IO-MEM-001,DEC-REF-001 -->

The external memory MUST be laid out as six frame stores `s = 0 .. 5`, each
4 MiB, with these byte addresses:

```text ndf:normative
luma (x, y)        s x 2^22 + 2048 y + x                x < 16W, y < 16H
Cb (x, y)          s x 2^22 + 0x220000 + 2048 y + 2x     x < 8W,  y < 8H
Cr (x, y)          s x 2^22 + 0x220000 + 2048 y + 2x + 1
```

so a row of a macroblock is two aligned words of luma and two of interleaved
chroma. Bytes of a store outside the frame are never written or read. Six is
what the boundary needs: four reference frames ([[DEC-SCOPE-002]]), one frame
awaiting `pic_ready`, and the picture being decoded. A new picture MUST take the
lowest-numbered store that holds no reference frame and no announcement not yet
taken; the picture's store stays its own until marked unused and announced.

## Writing the frame {#ARCH-DBF-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-002 depends-on=DEC-DBF-001,ARCH-FS-001,ARCH-MEM-002 -->

`dbf` MUST filter each macroblock as soon as it is reconstructed, and every
sample of the picture MUST be written to its store exactly once, with its
deblocked value:

```text ndf:normative
macroblock (x, y), luma rows 0..12, Cb and Cr rows 0..6
             written once its own edges and the left edge of (x+1, y) are filtered
             (its own, for x = W - 1)
luma rows 13..15, Cb and Cr row 7
             written once the top edge of (x, y+1) is filtered, or the picture's last
             macroblock is, for y = H - 1
```

Those are the first moments at which each sample is final: the left edge of the
macroblock to the right changes the last three columns, the top edge of the one
below the last three luma rows and the last chroma row. The rows that
macroblock reads across its top edge are kept in `lb_dbf`; the macroblock to
the left is kept whole until its right neighbour's left edge is done.

## The NAL unit stage {#ARCH-NAL-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-002 depends-on=DEF-NAL-001,IO-IN-001 -->

`nal` MUST pass on each NAL unit of type 1 to 5, 7 or 8 whose forbidden bit is
clear, as tokens to `parse`, at most one a cycle, each held until taken:

```text ndf:normative
token      data 8 bits, first, last; out_valid / out_ready
a unit     its header byte, first set; then its RBSP bytes, emulation prevention
           removed; the unit's last byte with last set (the header itself when
           the unit is only a header)
dropped    every other unit, with no token
```

Types 2 to 4 pass so that `parse` refuses them ([[DEC-NALT-001]]). The stage
MUST find a unit's last byte without waiting for more than the start code that
follows it or for `in_last`: it holds back at most the last non-zero byte and
the zero bytes after it, never more than two (a unit holds no `00 00 00`). A
further byte that is not part of a start code releases them — the held byte,
then the zeros — and is held in turn; a start code, a third zero or `in_last`
ends the unit, and the held byte goes out as last. A release sends up to three
tokens for one byte, and `in_ready` is low while it drains. A unit that ends in
`00 00 03` (only CABAC streams have one) ends with no token marked last; the
header token of the next unit is what tells `parse` it ended. Once a byte with
`in_last` is taken, `in_ready` MUST stay low until `parse` has closed the
stream (`h264_eos`, [[ARCH-PARSE-001]]), so no byte of the next stream is taken
before the last one's units are read ([[IO-IN-001]]).

## The parser's blocks {#ARCH-PARSE-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-002 depends-on=ARCH-NAL-001,ARCH-HIER-001,DEF-DESC-001,DEC-BLK-001,IO-IN-001,DEC-ERR-002 -->

`parse` MUST be built from these blocks, each a module ([[ARCH-HIER-001]]):

```text ndf:normative
h264_bitreader   tokens in; the current unit's header and a 64-bit window on its
                 RBSP, bit 63 the next; consumes 1..64 bits a cycle and refills a
                 byte a cycle; once the unit's last byte is in, the bits left
                 before the stop bit (more_rbsp_data, and the class-10 check)
h264_expg        64-bit window -> ue(v): value, length, more than 31 zeros
h264_coeff_token 16-bit window, nC's column -> TrailingOnes, TotalCoeff, length,
                 a code or none                                      DEC-CT-001
h264_level       32-bit window, suffixLength, the +2 case -> level, length, the
                 next suffixLength, level_prefix above 15            DEC-LVL-001
h264_total_zeros 9-bit window, TotalCoeff, chroma DC -> value, length, a code or
                 none                                                DEC-TZ-001
h264_run_before  11-bit window, zerosLeft -> value, length, a code or none
                                                                     DEC-RB-001
h264_eos         the stream's end, once its last token has left nal and its last
                 unit the bit reader, and for two cycles no token has waited in
                 parse's token register and h264_sd has held no unit: class 9
                 when a picture is open and slices are not being
                 discarded (DEC-ERR-002); either way h264_sh discards slices up
                 to the next IDR picture's, its active SPS kept; then nal takes
                 bytes again                                         IO-IN-001
```

The decoders are combinational: one syntax element is decoded and consumed in
a cycle, whatever its length. `parse` sends [[ARCH-SD-001]]'s tokens on
through one register ([[D-0019]]): a token waits in it until `ctx` and `resid`
have both taken it, and `h264_sd`'s next read waits while it is full and not
being emptied, so no read, and no refusal, runs ahead of a token not yet
taken. The slice's end token does not enter it: it goes on directly once the
register is empty, so a slice is not done until all its tokens are taken. nC
is asked, and its answer taken, only while the register is empty, since `ctx`
answers from the tokens it has taken; a refusal empties the register.
The parameter sets are read by [[ARCH-PS-002]]'s
sequencer, the slice header by [[ARCH-SH-001]]'s, the slice data, each
macroblock's layer and its residual's walk by [[ARCH-SD-001]]'s, and one block
of coefficients by [[ARCH-BLK-001]]'s reader.

## Parameter sets {#ARCH-PS-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-002 depends-on=DEC-SPS-001,DEC-PPS-001 -->

`parse` MUST hold 32 SPS entries and 256 PPS entries, each with a usable bit,
in memories of fixed size, and the fields the decoder reads later:

```text ndf:normative
SPS   log2 MaxFrameNum, picture order count type, log2 MaxPicOrderCntLsb,
      max_num_ref_frames, W, H, the four crop offsets, gaps_in_frame_num_value_allowed_flag
PPS   seq_parameter_set_id, bottom_field_pic_order_in_frame_present_flag,
      num_ref_idx_l0_default_active_minus1, pic_init_qp_minus26,
      chroma_qp_index_offset, deblocking_filter_control_present_flag,
      constrained_intra_pred_flag
```

The active SPS is copied out at an IDR picture's first slice, so that a later
SPS with its id can be compared against it ([[DEC-SPS-001]]).

## The parameter-set sequencer {#ARCH-PS-002}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-PS-001 depends-on=ARCH-PARSE-001,DEC-SPS-001,DEC-PPS-001,ARCH-RESET-001 -->

The parameter sets MUST be read and held by one module, `h264_ps`, on the bit
reader's window and on the `ue(v)` that `parse`'s one `h264_expg` decodes from
it. While the current unit is of type 7 or 8 it reads the syntax of
[[DEC-SPS-001]] or [[DEC-PPS-001]], one read a cycle:

```text ndf:normative
a read        one ue(v) or se(v), or adjacent u(n) fields taken as one: an SPS's
              first three bytes as u(24), frame_mbs_only_flag to frame_cropping_flag
              as u(3), a PPS's two flags after its SPS id as u(2),
              weighted_pred_flag with weighted_bipred_idc as u(3), its last three
              flags as u(3)
it waits      while the read is longer than the bits the window holds and the
              unit's last byte is not in
it ends       the unit, at once, when the read runs past the stop bit, an
              Exp-Golomb code has more than 31 leading zeros, or a field is out of
              range: before the id is known the unit is skipped; after it the
              entry is stored unusable
the SPS       one cycle more after its last read, for the cropping and frame-size
              limits; the entry is then written
the PPS       its entry is written in the cycle of its last read
```

The unit is dropped as the entry is written, whatever follows in it. The
memories are one entry a word, 32 of the SPS fields and 256 of the PPS fields,
with one read port each that answers in the same cycle; the usable bits are
flip-flops that reset clears ([[ARCH-RESET-001]]).

## The slice-header sequencer {#ARCH-SH-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-002 depends-on=ARCH-PARSE-001,ARCH-PS-002,DEC-SH-001,DEC-ERR-002,DEC-NALT-001,ARCH-RESET-001 -->

A slice's header MUST be read by one module, `h264_sh`, the way
[[ARCH-PS-002]] reads a parameter set: one read a cycle on the window and on
`parse`'s one `h264_expg`, waiting while a read is longer than the window holds
and the unit's last byte is not in. It reads [[DEC-SH-001]] in its order, and
holds what the slices of a picture share:

```text ndf:normative
a read         one ue(v) or se(v), one u(n), or no bits: the PPS the slice names,
               then that PPS's SPS, each looked up on h264_ps's read port in a
               cycle of its own; no_output_of_prior_pics_flag with
               long_term_reference_flag as u(2)
it refuses     at the first read that runs past the stop bit (class 10), has more
               than 31 leading zeros (class 3), or breaks a row of DEC-SH-001 or
               of DEC-ERR-002; the unit is dropped, err_valid pulses once with the
               class, and refusal's state follows (below)
it discards    while discarding: a type 1 unit, and a type 5 unit whose
               first_mb_in_slice is unreadable or not 0, dropped with no error
types 2 to 4   dropped while discarding, refused (class 2) otherwise (DEC-NALT-001)
it holds       whether slices are discarded, and the active SPS (its id and its
               word, ARCH-PS-001): taken at the first slice of an IDR picture,
               compared with the stored one at every other slice
the loops      each modification and each marking operation goes out as one token
               on op_valid / op_ready in the cycle of the read that completes it:
               the code, its first argument, and long_term_frame_idx of an
               operation 3; the read waits for op_ready
at its end     hdr_valid; the header's fields, its PPS and the active SPS held
               until the next slice's first read; discarding ends; the unit is
               left to the slice-data sequencer
```

A refusal, its own or one `parse` is told of between units (`restart`), MUST
leave slices discarded and no SPS active ([[DEC-ERR-002]]); reset does the
same ([[ARCH-RESET-001]]). The picture in progress — whether one is open, its
macroblocks decoded so far, whether it is IDR — is an input, held by the units
that read slice data.

## The residual block reader {#ARCH-BLK-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-PARSE-001 depends-on=DEC-BLK-001,DEC-CT-001,DEC-LVL-001,DEC-TZ-001,DEC-RB-001,IO-ERR-001 -->

One block of coefficients MUST be read by one module, `h264_blk`, built on
`h264_coeff_token`, `h264_level`, `h264_total_zeros` and `h264_run_before`,
one read a cycle on the bit reader's window, each read waiting while it is
longer than the window holds and the unit's last byte is not in. Started
while idle with the block's `nC` (0 to 16) or as a chroma DC block, and its
count (4, 15 or 16), it reads [[DEC-BLK-001]] in its order:

```text ndf:normative
a read         coeff_token; the trailing ones' signs as one u(TrailingOnes); one
               level; total_zeros; one run_before
the tokens     in each cycle after total_zeros, one coefficient out on
               c_valid / c_ready: its position in the block's list and its level,
               the highest position first, the first at TotalCoeff + total_zeros - 1
               and each next run_before + 1 below; the read waits for c_ready
it ends        with done and TotalCoeff, in the cycle of its last coefficient,
               or of a coeff_token with TotalCoeff 0
it refuses     at the first read that runs past the stop bit (class 10), whose
               code is none of its table's, a level_prefix above 15, or a
               TotalCoeff, total_zeros or run_before beyond the clause's bound
               (class 4); err_valid pulses once and it is idle again
```

A bit string that is no code of its table counts as 16 bits long, the most
the golden model reads of one before it refuses: one that meets the stop bit
within those 16 is refused with class 10, the model's class for it
([[IO-ERR-001]]). Every read, and so every refusal, waits for `c_ready`, as
[[ARCH-SD-001]]'s do ([[D-0019]]). Every position of the
block that no token names is 0. What becomes of the unit after a refusal is
the parent's to decide; `abort` makes the reader idle at once, whatever it is
reading, when the parent drops the unit for a refusal made elsewhere.

## The slice-data sequencer {#ARCH-SD-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-PARSE-001 depends-on=DEC-SD-001,DEC-MBL-001,DEC-MBT-001,DEC-CBP-001,DEC-CAVLC-001,ARCH-SH-001,ARCH-BLK-001,IO-ERR-001,DEC-ERR-002 -->

A slice's data MUST be read by one module, `h264_sd`, which takes the unit
from [[ARCH-SH-001]]'s sequencer at `hdr_valid` and reads [[DEC-SD-001]] and
each macroblock's layer of [[DEC-MBL-001]] in their order, one read a cycle on
the window and on `parse`'s one `h264_expg`, each read waiting while it is
longer than the window holds and the unit's last byte is not in. A
macroblock's residual is walked in [[DEC-CAVLC-001]]'s order, each coded
block read by [[ARCH-BLK-001]]'s reader, a module of its own inside it:

```text ndf:normative
a read         one ue(v), se(v) or te(v); an Intra_4x4 block's mode as one read
               of 1 bit (prev_intra4x4_pred_mode_flag set) or 4; one
               pcm_alignment_zero_bit; one I_PCM sample, u(8)
more data      more_rbsp_data() waits until the window holds a bit or the unit's
               last byte is in
the tokens     on one valid/ready stream, one in the cycle of the read that
               completes it and the read waits for it: the slice's first
               macroblock and whether it opens a picture; each P_Skip
               macroblock's address; mb_type with the address; each Intra_4x4
               mode; intra_chroma_pred_mode; each sub_mb_type, ref_idx_l0 that
               is read and mvd_l0 component (saturated to -65536 .. 65535);
               the coded_block_pattern codeNum maps to; QPY, for every
               macroblock but P_Skip; each block's coefficients as h264_blk
               sends them, then its TotalCoeff; each I_PCM sample; the
               macroblock's end; the slice's end with the macroblocks of the
               picture decoded so far and whether that is all of it
nC             asked for each coded block but a chroma DC one before it is
               read, naming the block; the read waits for the answer
it refuses     at the first read that runs past the stop bit (class 10), has more
               than 31 leading zeros, breaks a range of DEC-MBL-001 or reads a
               pcm_alignment_zero_bit of 1 (class 3),
               a macroblock address at or past W H or an mb_skip_run running
               past it (class 9), or that h264_blk refuses (its class); the unit
               is dropped, err_valid pulses once with the class
it holds       the picture in progress, ARCH-SH-001's input: opened by a slice
               when none is open, its macroblocks decoded so far set at each
               slice's end, closed when they reach W H
```

Every read but nC's wait, whether it completes a token or not, waits for
`t_ready`, so that behind `parse`'s token register ([[ARCH-PARSE-001]]) a read
and its refusal never run ahead of a token not yet taken ([[D-0019]]).
A refusal, its own or one `parse` is told of (`restart`), MUST drop the unit
if this module holds it and leave no picture open ([[DEC-ERR-002]]); `parse`
tells each of its two sequencers of the other's refusals. The refusals that
need what `parse` does not hold — a reference index naming no picture, a
motion vector out of range, an intra prediction reading a sample that is not
available, a frame_num gap, a marking or list operation naming no frame —
are made by the units that hold it and reach this module as `restart`.

## Neighbour context {#ARCH-CTX-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-002 depends-on=DEC-NC-001,DEC-I4MODE-001,DEC-PART-001,DEC-BS-001,ARCH-MEM-002 -->

`ctx` MUST keep, for the macroblock above (from `lb_info`), the one to the left
and the one above left, what later macroblocks read of them:

```text ndf:normative
per macroblock     intra; Intra_4x4; I_PCM; QPY                          1 + 1 + 1 + 6
per bottom-row     Intra_4x4 mode                                     4 x 4 bits
  4x4 block        nN of DEC-NC-001 (luma)                            4 x 5 bits
                   motion vector, horizontal and vertical             4 x 26 bits
per bottom 8x8     reference index                                    2 x 5 bits
                   reference store                                    2 x 3 bits
chroma             nN of the bottom two blocks of Cb and of Cr        4 x 5 bits
                                                         185 bits, in 192
```

The macroblock above left is the entry of column `x - 1` as it was before the
macroblock to the left overwrote it, so `ctx` keeps that entry when it reads it
for the macroblock to the left; the same holds for `lb_intra`'s corner sample.
The left macroblock's right column of context is held in flip-flops. I_PCM is
kept because the filter takes `qPp = 0` across an I_PCM macroblock's edge
([[DEC-BS-001]]'s neighbour), which QPY alone does not say.

## The neighbour-context unit {#ARCH-CTX-002}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-CTX-001 depends-on=ARCH-SD-001,DEC-NC-001,DEC-I4MODE-001,DEC-IAVAIL-001,DEC-PART-001,DEC-MVP-001,DEC-SKIP-001,DEC-RPL-001,ARCH-FS-001,IO-ERR-001,DEC-ERR-002 -->

`ctx` MUST be one module, `h264_ctx`, that takes [[ARCH-SD-001]]'s token
stream as it is sent and keeps the context of [[ARCH-CTX-001]] from it, in
macroblock address order:

```text ndf:normative
lb_info        at a macroblock's first token, column x + 1 read (kept as the next
               macroblock's above); column x as well at the start of a row or a
               slice; column x - 1's entry kept from the macroblock before as above
               left; column x written once, after the macroblock's last token
nC             answered in the cycle h264_sd asks, once the macroblock's neighbours
               are in: DEC-NC-001 on the TotalCoeff tokens so far and the neighbours
modes          each Intra_4x4 block's mode (DEC-I4MODE-001), out with its I4 token
for intra      per macroblock, before its residual: its kind (Intra_4x4,
               Intra_16x16, I_PCM, P, P_Skip), address and column, its
               Intra_16x16 and intra_chroma_pred_mode, and whether the samples of
               the macroblocks A, B, C and D are available to intra prediction
               (DEC-IAVAIL-001): out with the CHROMA token of an intra
               macroblock, the MB token of a P or I_PCM one, after the
               macroblock's end for P_Skip (ARCH-INTRA-001)
vectors        each partition's and sub-partition's vector (DEC-PART-001,
               DEC-MVP-001), out with the token of its vertical mvd; P_Skip's
               (DEC-SKIP-001), out with its SKIP token; each with its reference
               store and the macroblock's column and row (ARCH-INTER-001)
RefPicList0    an input held by dpb for the slice: per index, whether it names a
               picture and the store that holds it (ARCH-FS-001)
for dbf        after a macroblock's last token, per 4x4 block its vector, store,
               TotalCoeff > 0 and intra; the same for the bottom row above and the
               right column to the left where they are in the picture; then the
               macroblock's column and row, whether it is the last of either, qP
               of DEC-DBT-001 (QPY, 0 for I_PCM) of the macroblock and of those
               two, whether the macroblock and its edges 0 are filtered
               (DEC-DBF-001, availability as DEF-NB-001 has it), and the slice's
               offsets and chroma_qp_index_offset (ARCH-DBF-002)
it refuses     a vector outside DEC-SCOPE-002's range (class 8) or a reference
               index naming no picture (class 6), the first of a macroblock's
               partitions to break either; an intra macroblock whose Intra_4x4,
               Intra_16x16 or chroma mode reads a sample not available
               (DEC-IAVAIL-001, class 5): in the cycle it takes the macroblock's
               last token (MBEND, or SKIP for P_Skip), so a refusal of parse's
               within the residual comes first, as in the golden model
```

A token whose output is taken waits for it; no other token waits for anything
but a macroblock's first, which waits for `lb_info`, and a token that carries
a vector (a vertical mvd, SKIP), which waits one cycle while its prediction
and, for P_Skip, its reference's verdict are held in registers ([[D-0019]]).
A refusal, its own or
one it is told of (`restart`), MUST drop the macroblock it holds; the next
slice it takes opens a picture ([[DEC-ERR-002]]).

## The residual unit {#ARCH-RESID-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-002 depends-on=ARCH-SD-001,DEC-CAVLC-001,DEC-QP-001,DEC-DQ-001,DEC-IT-001,DEC-RECON-001,DEC-ERR-002 -->

`resid` MUST be one module, `h264_resid`, that takes [[ARCH-SD-001]]'s token
stream as it is sent, with the slice's `chroma_qp_index_offset` taken with its
SLICE token, and computes each macroblock's residual ([[DEC-QP-001]],
[[DEC-DQ-001]], [[DEC-IT-001]]); each pass of the 4x4 inverse transform over
four values is a module of its own, `h264_it4`:

```text ndf:normative
the walk       for every macroblock but P_Skip and I_PCM, from its QP token:
               DEC-CAVLC-001's blocks in order, which of them are coded known
               from mb_type and coded_block_pattern
a coded block  its COEF tokens taken one a cycle, each level dequantised as it
               is taken and placed by the zig-zag order (a DC block's as read),
               its TC token ending it
DC blocks      the luma DC block's f in two cycles after its TC, each chroma DC
               block's in the cycle of its TC; scaled when their 4x4 block is
               transformed
a 4x4 block    coded or not, one cycle for the row pass with its DC in place,
               then out a row a cycle, the column pass and its rounding computed
               on the way out
what goes out  for each such macroblock its 24 blocks, the 16 luma by
               luma4x4BlkIdx, then Cb's 4 and Cr's 4 by chroma4x4BlkIdx: a row of
               four samples a beat on one valid/ready stream, with the
               macroblock's address, the block and the row; a block DEC-RECON-001
               leaves at zero goes out all zero
I_PCM          its samples, in the order they are read, four a beat on the same
               stream: a luma row of 16 as four beats, then Cb's and Cr's rows of
               8 as two, each with its block and row (ARCH-INTRA-001's order)
widths         16 bits for each level, dequantised value, DC transform result and
               row pass result, the bound DEC-IT-001 states; the column pass 18
               bits, its (h + 32) >> 6 not wrapping, each sample 11 bits
```

While it walks, the unit takes only the COEF and TC tokens of the block it is
at; every other token waits until the walk ends, and none waits otherwise. It
refuses nothing. A refusal anywhere, told to it as `restart`, MUST drop the
macroblock it holds ([[DEC-ERR-002]]). A macroblock costs it 5 cycles a
4x4 block and 2 more for the luma DC, 122 at most, besides the cycles its
tokens arrive in. Its rows leave through a two-entry skid buffer, so neither
the column pass nor an I_PCM token reaches `recon` in the cycle it is made,
and `recon`'s ready reaches it from a register ([[D-0019]]).

## The intra-prediction unit {#ARCH-INTRA-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-002 depends-on=ARCH-CTX-002,ARCH-MEM-002,DEC-RECON-001,DEC-IAVAIL-001,DEC-I4-001,DEC-I16-001,DEC-ICH-001,DEC-ERR-002 -->

`intra` MUST be one module, `h264_intra`, that takes [[ARCH-CTX-002]]'s
tokens for it and, for every macroblock in address order, sends `recon` one
beat per row of four samples, 96 a macroblock, and takes back in the same cycle
the row `recon` made of it ([[ARCH-RECON-001]]); the 4x4 prediction and the
plane constants are modules of their own, `h264_i4pred` and `h264_iplane`:

```text ndf:normative
the beats      the 16 luma 4x4 blocks by luma4x4BlkIdx, then Cb's 4 and Cr's 4 by
               chroma4x4BlkIdx, four rows each, with the macroblock's address, the
               block and the row; an I_PCM macroblock's in the order its samples
               are read (ARCH-RESID-001)
a beat says    its row's prediction (DEC-I4-001, DEC-I16-001, DEC-ICH-001; 0 for
               I_PCM), or that inter's is used (P, P_Skip); and whether a row of
               resid's comes with it (every kind but P_Skip)
lb_intra       column x read when macroblock x starts, then column x + 1 (four luma
               samples kept, above right); column x written when it ends: its
               bottom row, 16 luma, 8 Cb, 8 Cr samples
the corner     column x - 1's entry as it was before x - 1 wrote it, kept from the
               macroblock before
the left       the right column of the macroblock to the left, 16 + 8 + 8 samples,
               in flip-flops
Intra_4x4      each block's prediction from the rows recon returned for the blocks
               before it: the latest bottom row and right column of 4x4 blocks
               and the bottom-right sample of each of the first nine; a block's
               right column taken in when its last row is
plane, DC      a, b and c of DEC-I16-001's or DEC-ICH-001's plane, and
               Intra_16x16's DC, in one cycle before the luma and before each
               chroma plane
availability   per neighbour as ctx says it; a sample that is not available never
               enters a prediction (DC's cases and the copy of p[3, -1] go by it)
```

A macroblock costs it the beats, two reads, a write and four cycles more; it
takes the next macroblock's tokens once it has written `lb_intra`. It refuses
nothing: a prediction that reads a sample not available is `ctx`'s refusal. A
refusal anywhere, told to it as `restart`, MUST drop the macroblock it holds
([[DEC-ERR-002]]).

## The reconstruction unit {#ARCH-RECON-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-002 depends-on=ARCH-INTRA-001,ARCH-RESID-001,DEC-RECON-001 -->

`recon` MUST be one module, `h264_recon`, holding no state, that joins
`intra`'s beats with `resid`'s rows and `inter`'s predictions, one beat a
cycle:

```text ndf:normative
a beat goes    when intra's beat, the row of resid's it says comes with it, the
               prediction of inter's it says is used, and dbf's room for the row
               are all there; it takes each of them in that cycle
each sample    Clip1( prediction + residual ), DEC-RECON-001: the prediction
               intra's or inter's, the residual resid's 11-bit value or 0
the row        to dbf, with the macroblock's address, the block and the row; and to
               intra in the same cycle
```

## The inter-prediction unit {#ARCH-INTER-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-002 depends-on=ARCH-CTX-002,ARCH-INTRA-001,ARCH-FS-001,IO-MEM-001,DEC-MC-001,DEC-ERR-002 -->

`inter` MUST be one module, `h264_inter`, that takes [[ARCH-CTX-002]]'s PART
tokens — each partition's vector and store, with its macroblock's column and
row — and the frame's size, and for every P and P_Skip macroblock in address
order sends `recon` 96 beats, a row of four predicted samples each
([[DEC-MC-001]]), in the order of [[ARCH-INTRA-001]]'s beats; the
interpolation of a luma row and of a chroma 2x2 piece are modules of their
own, `h264_qpel` and `h264_epel` ([[D-0012]]), and so is `h264_qpel`'s
six-tap filter, `h264_tap16` on samples and `h264_tap21` on the centre's
first-stage sums ([[D-0018]]):

```text ndf:normative
the frame      W and H from the SPS h264_sh holds for the slice, read with each
               PART token
the jobs       32 a macroblock: its 16 luma 4x4 blocks by luma4x4BlkIdx, then the
               Cb and Cr 2x2 piece each of them covers, in the same order; each
               with its block's vector and store, started once that block's
               partition is in
the window     a job reads what its prediction needs and no more, a row of the
               store at a time, one word a request and a second when the row's
               columns straddle a word boundary:
                 luma    rows Y-2 .. Y+6, only Y .. Y+3 when my & 3 = 0; columns
                         X-2 .. X+6, only X .. X+3 when mx & 3 = 0
                 chroma  rows Y .. Y+2, only Y .. Y+1 when my & 7 = 0; columns
                         X .. X+2, only X .. X+1 when mx & 7 = 0; Cb and Cr from
                         the same words
               every row and column clipped to the frame as DEC-MC-001 clips
               them, so that no read names a byte outside it (ARCH-FS-001)
the windows    two, in flip-flops; a job's reads go out only once one is free for
               it, so each response has its place when it comes and none is
               refused (IO-MEM-001); at most 36 reads outstanding
luma           a job's four rows out one a cycle once its window is in, each
               through h264_qpel: the six-tap sums, their rounding and the
               averages of DEC-MC-001's table, for a row of four; what
               h264_qpel filters is held in a register before it, and every row
               out in a two-entry skid buffer after it (D-0019)
chroma         a job in one cycle once its window is in, through two h264_epel;
               Cb's 2x2 into a block of 16 samples that goes out, a row a beat,
               when the block's fourth piece is in; Cr's into four such blocks
               that go out after Cb's last
```

A macroblock's vectors are held until its last job has started; the next
macroblock's PART tokens wait until then, and no token waits otherwise. It
refuses nothing: a vector out of range or a reference index naming no picture
is `ctx`'s refusal. A refusal anywhere, told to it as `restart`, MUST drop the
macroblock it holds; a read already taken is received and dropped when it
comes, and a request offered and not yet taken stays on the port, unchanged,
until it is. With every handshake ready and every read answered in 32 cycles
([[CON-RATE-001]]'s memory), its macroblocks MUST follow one another at most 800
cycles apart; a macroblock takes at most 384 reads, 18 a luma job and 6 a
chroma one.

## The deblocking unit {#ARCH-DBF-002}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-DBF-001 depends-on=ARCH-CTX-002,ARCH-RECON-001,ARCH-MEM-002,ARCH-FS-001,IO-MEM-001,DEC-DBF-001,DEC-BS-001,DEC-DBT-001,DEC-DBFL-001,DEC-ERR-002 -->

`dbf` MUST be one module, `h264_dbf`, that takes [[ARCH-CTX-002]]'s tokens
for it and [[ARCH-RECON-001]]'s rows, filters each macroblock's edges in the
order of [[DEC-DBF-001]] and writes the picture to its store as
[[ARCH-DBF-001]] says, one 64-bit word a request ([[IO-MEM-001]]); the filter
of a luma line and of a chroma line are modules of their own, `h264_dbfl` and
`h264_dbfc` ([[D-0013]]):

```text ndf:normative
a macroblock   taken whole before it is filtered: its BLK and MB tokens and its 96
               rows, each row placed by its block and row; the picture's store,
               an input held by dpb, read with its MB token
the samples    the macroblock in flip-flops, 16 x 16 luma and 8 x 8 of each chroma
               component; the macroblock to the left kept whole in the same
               layout; the one above's luma rows 12..15 and chroma rows 6..7 read
               from lb_dbf (column x) once the macroblock is in
an edge        its 16 lines (8 for chroma) one a cycle: the macroblock rotates by
               a row for a vertical edge, by a column for a horizontal one, the
               line at its head through the filter into its tail; the left
               macroblock's last four (two) columns rotate with edge 0's rows,
               above's rows with edge 0's columns; Cb's and Cr's lines together
bS             per line from the BLK tokens (DEC-BS-001); alpha, beta and the
               row of tC0 (DEC-DBT-001) in a cycle before each edge
edges 0        filtered when ctx says so; none of the macroblock's when its slice
               has disable_deblocking_filter_idc 1
the writes     after the macroblock's edges: the rows of above that are final
               (luma 13..15, chroma 7), then the left macroblock's rows 0..12 and
               chroma rows 0..6 (every row in the frame's last row) and its rows
               12..15 and chroma rows 6..7 into lb_dbf column x - 1 (but in the
               last row); then the macroblock becomes the left one, and in the
               frame's last column it is written at once as a left one is
done           a pulse to dpb in the cycle the memory takes the picture's last
               write
```

A request offered stays unchanged until it is taken. With every handshake
ready and every write taken in the cycle it is offered, a macroblock costs at
most 282 cycles besides the 96 its rows take. The unit holds the macroblocks
of one picture: the next picture's slice data is not decoded until `done`
([[D-0013]]). It refuses nothing. A refusal, told to it as `restart`, MUST
drop the macroblock it holds and the one to the left; a write offered and not
yet taken stays on the port until it is.

## The picture unit {#ARCH-DPB-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-002 depends-on=ARCH-SH-001,ARCH-FS-001,ARCH-DBF-002,DEC-POC-001,DEC-FN-001,DEC-REF-001,DEC-RPL-001,DEC-OUT-002,DEC-ERR-002,IO-PIC-001,IO-ERR-001,ARCH-RESET-001 -->

`dpb` MUST be one module, `h264_dpb`, that holds what lies between pictures
— the reference frames, each with its store, `frame_num`, whether it is
long-term and its LongTermFrameIdx, kept in the order the frames became
references; MaxLongTermFrameIdx; the previous pictures' values of
[[DEC-POC-001]] and [[DEC-FN-001]]; the picture being decoded; the one
announced — and acts on [[ARCH-SH-001]]'s header fields and tokens
([[D-0014]]):

```text ndf:normative
the tokens     taken as they come, op_ready low only while a marking runs: a
               marking operation kept (16 at most) when no picture is being
               decoded, so only a picture's first slice's are; each list
               modification kept (16 at most) until its slice's list is built
a header       taken once while hdr_valid is high: for a picture's first slice,
               not before the picture before it is announced (so after its
               done, D-0013); then in a cycle frame_num against DEC-FN-001
               (class 7), the lowest store holding no reference frame and no
               announcement not yet taken, and the picture's order count
the list       for a P slice, the initial RefPicList0 in a cycle, the short-term
               frames by descending PicNum and the long-term ones by ascending
               index, ties in the order they became references; then each
               modification in a cycle (DEC-RPL-001; class 6); out on rpl, held
               until the next P slice's is built
go             high from then until hdr_valid falls: the slice's data may be read
the end        pic_end, when the picture's last macroblock has left parse and
               ctx: the marking of DEC-REF-001 by the first slice's fields, an
               operation, the sliding window or an IDR picture's a cycle (class
               6), the picture appended in a cycle, the previous values set
the store      the picture's, on store, from its first slice until the next
               picture's
announced      once the picture's last write is taken (done) and the announcement
               before it has been: pic_* held until taken (IO-PIC-001)
```

The stores the rule names are never all taken: at most four reference frames,
the picture announced and the one being decoded. A refusal, its own
(`err_valid`) or one it is told of (`restart`), MUST leave no reference frame,
MaxLongTermFrameIdx "none" and the previous values 0 ([[DEC-ERR-002]]), and
drops the picture being decoded (`drop`, to `dbf`); a picture whose last
macroblock has left `ctx` without a refusal is not dropped and is announced, as
the golden model announces it before any refusal that follows. A `restart`
while the marking runs takes effect when the marking ends. Values wider than
the fields hold — POC and the previous offsets — wrap at 32 bits.

## The top {#ARCH-TOP-003}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-002 depends-on=ARCH-SD-001,ARCH-CTX-002,ARCH-RESID-001,ARCH-DPB-001,ARCH-DBF-002,ARCH-PORT-001,IO-SIG-002,IO-ERR-001,DEC-ERR-002 -->

The top module MUST be `h264_top`, with [[IO-SIG-002]]'s ports, instancing
`h264_parse` (`h264_front`, `h264_expg`, `h264_ps`, `h264_sh`, `h264_sd`,
`h264_eos`),
`h264_tee`, `h264_ctx`, `h264_resid`, `h264_intra`, `h264_inter`,
`h264_recon`, `h264_dbf`, `h264_dpb` and `h264_mem`, and joining them as
[[ARCH-TOP-002]] draws, with these and no other gates of its own ([[D-0016]]):

```text ndf:normative
the tee        h264_sd's token stream to ctx and resid: offered to each until it
               has taken it, gone once both have; a bit per consumer, cleared
               when the token goes or is withdrawn
ctx's out      by kind: MODE to intra, PART to inter, BLK and MB to dbf; ready
               the one destination's
go             h264_sd takes the header at hdr_valid and dpb's go; the slice's
               unit is kept while hdr_valid is high without it, and dropped if
               parse is told of a refusal meanwhile (ARCH-SD-001's unit)
pic_end        ctx takes the slice-end token whose b says the picture is whole
refusals       err_valid any of parse's, ctx's and dpb's, err_code the one
               refusing (dpb's, then ctx's, then parse's); parse told of ctx's
               and dpb's, dpb of parse's and ctx's, ctx of every one; resid,
               intra, inter and dbf of none but dpb's drop
```

A refusal between pictures — a header refused while the picture before it is
still on its way through `resid`, `intra`, `inter`, `recon` and `dbf` — leaves
that picture to finish and be announced, as the golden model announced it
before refusing; only a refusal that drops the picture being decoded reaches
the units after `ctx`.

## The memory unit {#ARCH-PORT-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-002 depends-on=IO-MEM-001,ARCH-INTER-001,ARCH-DBF-002,ARCH-RESET-001 -->

`mem` MUST be one module, `h264_mem`, that puts [[ARCH-INTER-001]]'s reads and
[[ARCH-DBF-002]]'s writes on the one memory port of [[IO-MEM-001]] and adds
nothing to either: no request is delayed by a cycle, reordered within its
source, or held anywhere but at its source ([[D-0015]]):

```text ndf:normative
the choice     a request offered on the port stays there until it is taken; when
               none is, a source with a request offered is chosen, and when both
               have one, the one not taken last: each waits at most one request
               of the other
the request    the chosen source's, in the same cycle: a read with we 0 and
               wdata and wmask 0; a write with we 1 and every byte of its word
               (wmask all ones); the source's ready is the port's when chosen,
               low otherwise
the responses  every mem_rsp_valid cycle to inter, with its data
```

Each source holds an offered request unchanged until it is taken, through a
refusal too, so the port's request does as [[IO-MEM-001]] requires, and its
`mem_req_valid` depends on no `mem_req_ready`. Only `inter` reads, so every
response is its own and in its order; `inter` keeps no more reads outstanding
than it has room for. A read never meets a write of its own store: `inter`
reads only reference frames, and the next picture's slice data waits for the
last write of the picture before it ([[D-0013]]).

## Reset {#ARCH-RESET-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-002 depends-on=IO-SIG-002 -->

`rst` is synchronous and active high, and one cycle of it is enough. After it
the decoder MUST be looking for a start code, with no parameter set usable, no
reference frame, no announcement pending, no memory request offered, no read
outstanding and no pulse on `err_valid`. The line buffers, the parameter-set
memories' contents and the frame stores MAY keep any value across a reset:
each is written before it is read, and whether it has been is held in state
that reset clears.

---

## Superseded: the projection's structure

## Structure {#ARCH-TOP-001}
<!-- ndf: kind=arch level=must layer=L1 status=superseded-by=ARCH-TOP-002 since=0.1 origin=mit-h264#mkH264.bsv origin-status=paraphrase -->

The decoder is the module `mkH264`: six sub-modules in one pipeline, and no
memory.

```text ndf:normative
mkNalUnwrap      bytes in; removes the NAL framing            -> mkEntropyDec
mkEntropyDec     parses headers, decodes the entropy coding   -> mkInverseTrans, mkPrediction
mkInverseTrans   inverse quantisation and inverse transform   -> mkPrediction
mkPrediction     intra and inter prediction, adds the residual-> mkDeblockFilter
mkDeblockFilter  the in-loop deblocking filter                -> mkBufferControl
mkBufferControl  stores decoded frames, serves reference
                 samples to mkPrediction, emits the output    -> out
```

The connections are exactly those seven, the seventh being
`mkPrediction`'s request path back to `mkBufferControl` for reference samples.

## Memories are outside the decoder {#ARCH-MEM-001}
<!-- ndf: kind=arch level=must layer=L1 status=superseded-by=ARCH-MEM-002 since=0.1 origin=mit-h264#mkTH.bsv origin-status=interpretation -->

`mkH264` contains no storage array: every memory it uses is reached through a
request/response interface at its boundary ([[IO-SIG-001]]), and upstream's
test harness `mkTH` supplies them — five line memories and one frame buffer.

```text ndf:normative
used by                    address bits         data bits
entropy decoding           PicWidthSz + 1 = 8      20
intra prediction           PicWidthSz + 2 = 9      68
inter prediction           PicWidthSz + 2 = 9      32
deblocking, parameters     PicWidthSz     = 7      13
deblocking, data           PicWidthSz + 5 = 12     32
frame buffer               FrameBufferSz  = 25     (two load ports, one store port)
```

`PicWidthSz = 7` is upstream's constant for the bits of a macroblock's
horizontal position. That the memories belong outside is this tree's reading of
the harness; it is what a physical flow has to honour, since it decides which
arrays become macros beside the block and not cells inside it.
