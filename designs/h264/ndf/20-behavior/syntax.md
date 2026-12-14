# Behaviour — the streams decoded, and their syntax

What is decoded, and every syntax element read on the way, in the order read.
Each table is H.264's syntax for the subset inside the boundary, restated so
that the golden model can be written from this file; a row's range is part of
the clause, and a value outside it is outside the boundary.

## The streams inside the boundary {#DEC-SCOPE-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-003 origin=h264#A.2.1.1 origin-status=interpretation -->

A stream is **inside the boundary** when it is a byte stream ([[DEF-NAL-001]])
conforming to H.264's Constrained Baseline profile and, beyond that profile
([[D-0003]]):

```text ndf:normative
profile_idc                66, 77 or 88 in every SPS a slice refers to
picture order count type   0 or 2
max_num_ref_frames         0 .. 4
frame size                 W <= 128, H <= 68, W x H <= 8192 macroblocks
frame_num                  no gap: gaps_in_frame_num_value_allowed_flag is never used
pictures before the first IDR picture   skipped, as after a refusal (DEC-ERR-002)
NAL unit types             only 1, 5, 7 and 8 are decoded; 2 .. 4 refuse the stream;
                           every other type is skipped without effect
level_prefix               at most 15 (the profile's own limit)
motion vectors             horizontal -8192 .. 8191, vertical -2048 .. 2047, in
                           quarter samples (level 4.0's range)
```

The decoder MUST decode every stream inside the boundary by [[DEC-PROC-002]].
What it does with any other stream is [[DEC-ERR-002]]'s. A parameter
set that is outside these limits is not itself refused: it is stored as
unusable, and a slice that refers to it is ([[DEC-SPS-001]], [[DEC-PPS-001]]).

## The decoding process {#DEC-PROC-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-002 depends-on=DEC-SCOPE-002,DEC-SD-001,DEC-RECON-001,DEC-DBF-001,DEC-REF-001,DEC-OUT-002 origin=h264#8 origin-status=paraphrase -->

For a stream inside the boundary the decoder MUST produce exactly the frames
this process defines, in this order:

```text ndf:normative
NAL units      in stream order; SPS and PPS stored by id      DEC-SPS-001, DEC-PPS-001
a picture      begins with a slice whose first_mb_in_slice is 0, ends when its
               W H macroblocks are decoded; its slices follow in address order
a slice        header DEC-SH-001, then macroblocks DEC-SD-001 from first_mb_in_slice
a macroblock   parsed DEC-MBL-001, its residual DEC-CAVLC-001, its prediction and
               reconstruction DEC-RECON-001
the picture    deblocked DEC-DBF-001; then, if a reference picture, marked
               DEC-REF-001; then announced DEC-OUT-002
```

Deblocking is defined on the whole reconstructed picture, macroblock by
macroblock in address order, and intra prediction reads samples before
deblocking; an implementation MAY filter each macroblock as soon as every
sample its edges read is reconstructed, since the result is the same.

## NAL units {#DEC-NALT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-PROC-002 depends-on=DEF-NAL-001 origin=h264#7.4.1 origin-status=paraphrase -->

Each NAL unit MUST be treated according to its header:

```text ndf:normative
forbidden_zero_bit = 1      skipped
nal_unit_type 1             a slice of a non-IDR picture
nal_unit_type 5             a slice of an IDR picture; nal_ref_idc = 0 refuses the stream
nal_unit_type 7             a sequence parameter set           DEC-SPS-001
nal_unit_type 8             a picture parameter set            DEC-PPS-001
nal_unit_type 2, 3, 4       data partitioning: refuses the stream
any other type              skipped (SEI, delimiters, end of sequence or stream,
                            filler, extensions, auxiliary slices, reserved)
```

## Sequence parameter set {#DEC-SPS-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-PROC-002 depends-on=DEF-DESC-001 origin=h264#7.3.2.1.1,7.4.2.1.1 origin-status=paraphrase -->

An SPS RBSP MUST be read as follows, up to and including the frame cropping
fields; what follows them is not read:

```text ndf:normative
profile_idc                              u(8)
constraint_set0..5_flag, reserved_zero_2bits   u(8)
level_idc                                u(8)
seq_parameter_set_id                     ue(v)   0 .. 31
log2_max_frame_num_minus4                ue(v)   0 .. 12
pic_order_cnt_type                       ue(v)   0 .. 2
 if 0: log2_max_pic_order_cnt_lsb_minus4 ue(v)   0 .. 12
 if 1: not read further: the SPS is unusable
max_num_ref_frames                       ue(v)
gaps_in_frame_num_value_allowed_flag     u(1)
pic_width_in_mbs_minus1                  ue(v)
pic_height_in_map_units_minus1           ue(v)
frame_mbs_only_flag                      u(1)    0: unusable
 if 0: mb_adaptive_frame_field_flag      u(1)
direct_8x8_inference_flag                u(1)
frame_cropping_flag                      u(1)
 if 1: frame_crop_left_offset, frame_crop_right_offset,
       frame_crop_top_offset, frame_crop_bottom_offset     ue(v) each
```

An SPS whose `seq_parameter_set_id` is above 31 is skipped. Any other SPS MUST
be stored under its id, replacing the one before, and is **unusable** when
`profile_idc` is not 66, 77 or 88, a field is outside its range, a limit of
[[DEC-SCOPE-002]] is exceeded, the cropping leaves no sample
(`2 (left + right) >= 16 W` or `2 (top + bottom) >= 16 H`), or the RBSP ends
before the cropping fields. Absent cropping fields are zero. The frame MaxFrameNum
is `2^(log2_max_frame_num_minus4 + 4)`, MaxPicOrderCntLsb is
`2^(log2_max_pic_order_cnt_lsb_minus4 + 4)`.

The SPS an IDR picture's first slice refers to is the **active SPS**, as it was
stored at that moment. Every slice up to the next IDR picture MUST refer to an
SPS with the same id and the same stored content; one that does not refuses the
stream.

## Picture parameter set {#DEC-PPS-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-PROC-002 depends-on=DEF-DESC-001 origin=h264#7.3.2.2,7.4.2.2 origin-status=paraphrase -->

A PPS RBSP MUST be read as follows, up to and including
`redundant_pic_cnt_present_flag`; what follows is not read:

```text ndf:normative
pic_parameter_set_id                       ue(v)   0 .. 255
seq_parameter_set_id                       ue(v)   0 .. 31
entropy_coding_mode_flag                   u(1)    1: unusable
bottom_field_pic_order_in_frame_present_flag u(1)
num_slice_groups_minus1                    ue(v)   above 0: unusable, not read further
num_ref_idx_l0_default_active_minus1       ue(v)   0 .. 15
num_ref_idx_l1_default_active_minus1       ue(v)   0 .. 31
weighted_pred_flag                         u(1)    1: unusable
weighted_bipred_idc                        u(2)
pic_init_qp_minus26                        se(v)   -26 .. 25
pic_init_qs_minus26                        se(v)   -26 .. 25
chroma_qp_index_offset                     se(v)   -12 .. 12
deblocking_filter_control_present_flag     u(1)
constrained_intra_pred_flag                u(1)
redundant_pic_cnt_present_flag             u(1)    1: unusable
```

A PPS whose `pic_parameter_set_id` is above 255 is skipped. Any other MUST be
stored under its id, replacing the one before, and is unusable when a field is
outside its range or the RBSP ends early. A slice uses the PPS stored under its
id when its header is read, so slices of one picture MAY use different ones.

## Slice header {#DEC-SH-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-PROC-002 depends-on=DEC-SPS-001,DEC-PPS-001 origin=h264#7.3.3,7.4.3 origin-status=paraphrase -->

A slice's header MUST be read as follows, with the PPS it names and that PPS's
SPS; a slice that names an absent or unusable one refuses the stream:

```text ndf:normative
first_mb_in_slice                          ue(v)   = macroblocks decoded so far in the picture
slice_type                                 ue(v)   0 or 5: P;  2 or 7: I;  others refuse
pic_parameter_set_id                       ue(v)   0 .. 255
frame_num                                  u(log2 MaxFrameNum)     0 in an IDR picture
if IDR:            idr_pic_id              ue(v)   0 .. 65535
if poc type 0:     pic_order_cnt_lsb       u(log2 MaxPicOrderCntLsb)
  and if bottom_field_pic_order_in_frame_present_flag:
                   delta_pic_order_cnt_bottom   se(v)
if P:              num_ref_idx_active_override_flag   u(1)
  if 1:            num_ref_idx_l0_active_minus1       ue(v)   0 .. 15
                   (else the PPS's default)
if P:              ref_pic_list_modification_flag_l0  u(1)
  if 1: repeat     modification_of_pic_nums_idc       ue(v)   0 .. 3
                     0 or 1: abs_diff_pic_num_minus1  ue(v)   0 .. MaxFrameNum - 1
                     2:      long_term_pic_num        ue(v)
                   until modification_of_pic_nums_idc = 3     DEC-RPL-001
if nal_ref_idc != 0:
  if IDR:          no_output_of_prior_pics_flag       u(1)
                   long_term_reference_flag           u(1)
  else:            adaptive_ref_pic_marking_mode_flag u(1)
    if 1: repeat   memory_management_control_operation ue(v)  0 .. 6
                     1 or 3: difference_of_pic_nums_minus1    ue(v)
                     2:      long_term_pic_num                ue(v)
                     3 or 6: long_term_frame_idx              ue(v)
                     4:      max_long_term_frame_idx_plus1    ue(v)
                   until memory_management_control_operation = 0   DEC-REF-001
slice_qp_delta                             se(v)   SliceQPY = 26 + pic_init_qp_minus26
                                                   + slice_qp_delta in 0 .. 51
if deblocking_filter_control_present_flag:
                   disable_deblocking_filter_idc      ue(v)   0 .. 2
  if not 1:        slice_alpha_c0_offset_div2         se(v)   -6 .. 6
                   slice_beta_offset_div2             se(v)   -6 .. 6
```

Absent deblocking fields are zero. A modification loop MUST end within
`num_ref_idx_l0_active_minus1 + 2` codes, and a marking loop within 17 codes
(16 operations and the closing 0), or the stream is refused. In a picture whose first slice is IDR every slice
MUST be IDR, and a reference picture's marking is the one its first slice
carries.

## Slice data {#DEC-SD-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-PROC-002 depends-on=DEC-SH-001,DEC-MBL-001 origin=h264#7.3.4 origin-status=paraphrase -->

After the header, the slice's macroblocks MUST be read as follows, starting at
`a = first_mb_in_slice`:

```text ndf:normative
repeat:
    if the slice is P:
        mb_skip_run                    ue(v)   a + mb_skip_run <= W H, else class 9
        the next mb_skip_run macroblocks are P_Skip, a advancing past them
        if mb_skip_run > 0 and not more_rbsp_data(): stop
    macroblock_layer at address a      a < W H              DEC-MBL-001
    a = a + 1
until not more_rbsp_data()
```

A P_Skip macroblock has no syntax: its prediction is [[DEC-SKIP-001]]'s, its
residual zero, its QPY the previous macroblock's.

## Macroblock layer {#DEC-MBL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-SD-001 depends-on=DEC-MBT-001,DEC-CBP-001,DEC-CAVLC-001 origin=h264#7.3.5,7.3.5.1,7.3.5.2 origin-status=paraphrase -->

One macroblock MUST be read as follows:

```text ndf:normative
mb_type                                ue(v)   I slice 0 .. 25, P slice 0 .. 30   DEC-MBT-001
I_PCM:   pcm_alignment_zero_bit        f(1)    up to the next byte boundary
         256 luma samples, then 64 Cb, then 64 Cr, raster order    u(8) each
         (nothing further)
P_8x8, P_8x8ref0:                      sub_mb_pred, below
otherwise:                             mb_pred, below
unless Intra_16x16: coded_block_pattern  me(v)  codeNum 0 .. 47     DEC-CBP-001
if CodedBlockPatternLuma > 0 or CodedBlockPatternChroma > 0 or Intra_16x16:
         mb_qp_delta                   se(v)   -26 .. 25
         residual                                                  DEC-CAVLC-001

mb_pred:
  Intra_4x4:  for luma4x4BlkIdx 0 .. 15:
                 prev_intra4x4_pred_mode_flag   u(1)
                 if 0: rem_intra4x4_pred_mode   u(3)
  Intra_4x4 or Intra_16x16:  intra_chroma_pred_mode   ue(v)   0 .. 3
  inter:      for each partition:  ref_idx_l0   te(v), cMax = num_ref_idx_l0_active_minus1,
                                                only when that is above 0 (else 0)
              for each partition:  mvd_l0 x, mvd_l0 y   se(v) each

sub_mb_pred:
  for mbPartIdx 0 .. 3:  sub_mb_type   ue(v)   0 .. 3
  for mbPartIdx 0 .. 3:  ref_idx_l0    te(v), as above; not read for P_8x8ref0 (0)
  for mbPartIdx 0 .. 3, for each sub-partition:  mvd_l0 x, mvd_l0 y   se(v) each
```

`QPY = (QPY,pred + mb_qp_delta + 52) mod 52`, where QPY,pred is the QPY of the
previous macroblock in decoding order in the slice, and SliceQPY for the first;
a macroblock without `mb_qp_delta` takes QPY,pred. An I_PCM macroblock's QPY is
QPY,pred too; only deblocking treats it as 0 ([[DEC-DBT-001]]). A `ref_idx_l0`
above `num_ref_idx_l0_active_minus1` refuses the stream.

## Macroblock and sub-macroblock types {#DEC-MBT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-MBL-001 origin=h264#7.4.5,7.4.5.2 origin-status=paraphrase -->

`mb_type` MUST mean, in an I slice:

```text ndf:normative
0          I_NxN = Intra_4x4
m = 1..24  Intra_16x16, prediction mode (m - 1) mod 4,
           CodedBlockPatternChroma ((m - 1) / 4) mod 3,
           CodedBlockPatternLuma 15 if m >= 13 else 0
25         I_PCM
```

and in a P slice:

```text ndf:normative
0          P_L0_16x16      one 16x16 partition
1          P_L0_L0_16x8    two 16x8: 0 top, 1 bottom
2          P_L0_L0_8x16    two 8x16: 0 left, 1 right
3          P_8x8           four 8x8 in raster order, each with a sub_mb_type
4          P_8x8ref0       as P_8x8, every ref_idx_l0 0
m = 5..30  the I-slice mb_type m - 5
```

`sub_mb_type` MUST mean, for the 8x8 partition it belongs to:

```text ndf:normative
0          P_L0_8x8        one 8x8
1          P_L0_8x4        two 8x4: 0 top, 1 bottom
2          P_L0_4x8        two 4x8: 0 left, 1 right
3          P_L0_4x4        four 4x4 in raster order
```

## Coded block pattern {#DEC-CBP-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-MBL-001 origin=h264#9.1.2 origin-status=verbatim -->

`coded_block_pattern` MUST map its codeNum to a value `cbp`, with
`CodedBlockPatternLuma = cbp mod 16` (bit `i` set: the 8x8 quadrant `i` carries
residual) and `CodedBlockPatternChroma = cbp / 16` (0 none, 1 DC only, 2 DC and
AC), by codeNum `0 .. 47` in order:

```text ndf:normative
Intra_4x4   47 31 15  0 23 27 29 30  7 11 13 14 39 43 45 46
            16  3  5 10 12 19 21 26 28 35 37 42 44  1  2  4
             8 17 18 20 24  6  9 22 25 32 33 34 36 40 38 41
inter        0 16  1  2  4  8 32  3  5 10 12 15 47  7 11 13
            14  6  9 31 35 37 42 44 33 34 36 40 39 43 45 46
            17 18 20 24 19 21 26 28 23 27 29 30 22 25 38 41
```

This is the standard's table for 4:2:0, held against the vendored design's own
transcription by [[VER-TAB-001]].
