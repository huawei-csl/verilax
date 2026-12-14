# Behaviour — pictures: order counts, references, output, refusal

What happens between pictures: each picture's order count, which decoded frames
stay references, the list a P slice predicts from, what is announced, and what
the decoder does with a stream it cannot decode.

## Picture order count {#DEC-POC-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-OUT-002 depends-on=DEC-SH-001 origin=h264#8.2.1 origin-status=paraphrase -->

Each picture's order count `POC` MUST be computed from its first slice's header:

```text ndf:normative
type 0   prevMsb, prevLsb  = 0, 0 for an IDR picture;
                             after a reference picture with operation 5: 0, and its
                             TopFieldOrderCnt as set by DEC-REF-001;
                             otherwise those of the previous reference picture
         Msb  = prevMsb + MaxLsb   if lsb < prevLsb and prevLsb - lsb >= MaxLsb / 2
                prevMsb - MaxLsb   if lsb > prevLsb and lsb - prevLsb > MaxLsb / 2
                prevMsb            otherwise                      (lsb = pic_order_cnt_lsb)
         Top  = Msb + lsb,   Bottom = Top + delta_pic_order_cnt_bottom
         POC  = min(Top, Bottom)
type 2   offset = 0 for an IDR picture; otherwise prevOffset (0 after a picture with
                  operation 5), plus MaxFrameNum when the previous picture's frame_num
                  exceeds this one's
         POC    = 0 for an IDR picture; 2 (offset + frame_num) for a reference
                  picture; 2 (offset + frame_num) - 1 for a non-reference one
```

`prevOffset` and the previous `frame_num` are those of the previous picture in
decoding order, reference or not. POC fits 32 signed bits inside the boundary.

## frame_num {#DEC-FN-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-REF-001 depends-on=DEC-SH-001 origin=h264#7.4.3,8.2.5.2 origin-status=paraphrase -->

`PrevRefFrameNum` is 0 after an IDR picture or a picture with operation 5, and
otherwise the `frame_num` of the previous reference picture. A non-IDR picture
whose `frame_num` is neither `PrevRefFrameNum` nor
`(PrevRefFrameNum + 1) mod MaxFrameNum` MUST refuse the stream ([[D-0003]]). A
picture with operation 5 counts as having `frame_num` 0 from then on.

## Reference marking {#DEC-REF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-PROC-002 depends-on=DEC-SH-001,DEC-FN-001 origin=h264#8.2.4.1,8.2.5 origin-status=paraphrase -->

After a reference picture is decoded and deblocked, the reference frames MUST be
marked by its first slice's marking fields, in this order:

```text ndf:normative
IDR                every reference frame unused; the picture long-term with
                   LongTermFrameIdx 0 and MaxLongTermFrameIdx 0 if
                   long_term_reference_flag, else short-term with MaxLongTermFrameIdx
                   "none"
sliding window     (adaptive_ref_pic_marking_mode_flag = 0) when the short-term plus
                   long-term frames number max(max_num_ref_frames, 1), the short-term
                   frame with the smallest FrameNumWrap becomes unused; then the
                   picture is short-term
operations         (adaptive flag = 1) each in order, with picNumX = CurrPicNum -
                   (difference_of_pic_nums_minus1 + 1):
  1   the short-term frame with PicNum picNumX becomes unused
  2   the long-term frame with LongTermPicNum long_term_pic_num becomes unused
  3   the short-term frame with PicNum picNumX becomes long-term with
      long_term_frame_idx; a long-term frame already holding that index first
      becomes unused
  4   MaxLongTermFrameIdx = max_long_term_frame_idx_plus1 - 1 ("none" when 0); every
      long-term frame with a larger index becomes unused
  5   every reference frame unused, MaxLongTermFrameIdx "none"; the picture's
      Top and Bottom become Top - min(Top, Bottom) and Bottom - min(Top, Bottom)
  6   the picture becomes long-term with long_term_frame_idx; a long-term frame
      already holding that index first becomes unused
                   then, unless operation 6 made it long-term, the picture is short-term
```

Numbering, for the picture being decoded with `CurrPicNum = frame_num`:
a short-term frame's `FrameNumWrap` (= `PicNum`) is its `frame_num`, less
MaxFrameNum when that exceeds CurrPicNum; a long-term frame's `LongTermPicNum`
is its LongTermFrameIdx. An operation naming a frame that is not marked as it
requires, an index above MaxLongTermFrameIdx, or a result of more than
`max(max_num_ref_frames, 1)` reference frames refuses the stream.

## The reference list {#DEC-RPL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-MC-001 depends-on=DEC-REF-001,DEC-SH-001 origin=h264#8.2.4.2.1,8.2.4.3 origin-status=paraphrase -->

Each P slice MUST predict from RefPicList0 of `n = num_ref_idx_l0_active_minus1 + 1`
entries, built from the reference frames as marked before the current picture:

```text ndf:normative
initial     the short-term frames by descending PicNum, then the long-term frames
            by ascending LongTermPicNum; cut to n entries; entries past the
            frames are "no picture"
modified    (ref_pic_list_modification_flag_l0 = 1) with pred = CurrPicNum and
            idx = 0, for each code until 3:
  0, 1      noWrap = pred - (abs_diff_pic_num_minus1 + 1)   for 0, +MaxFrameNum if < 0
                     pred + (abs_diff_pic_num_minus1 + 1)   for 1, -MaxFrameNum if >= MaxFrameNum
            pred = noWrap;  picNum = noWrap - MaxFrameNum if noWrap > CurrPicNum, else noWrap
            insert the short-term frame with PicNum picNum
  2         insert the long-term frame with LongTermPicNum long_term_pic_num
  insert    shift entries idx .. n-1 down by one (the list is briefly n + 1 long),
            put the frame at idx, idx = idx + 1, then remove the first later entry
            that is the same frame; keep n entries
```

A code that names a frame not marked as it requires refuses the stream.

## The decoded frame, and its announcement {#DEC-OUT-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-002 depends-on=DEC-PROC-002,DEC-POC-001 origin=h264#7.4.2.1.1,C.4 origin-status=interpretation -->

Each decoded picture MUST be announced once, after it is deblocked and before
the next picture is announced, in decoding order, with ([[D-0003]]):

```text ndf:normative
the frame      16W x 16H luma samples and 8W x 8H of each chroma plane, deblocked
crop           left 2 frame_crop_left_offset, right 2 frame_crop_right_offset,
               top 2 frame_crop_top_offset, bottom 2 frame_crop_bottom_offset,
               in luma samples; the output frame is the rest
POC            DEC-POC-001, after operation 5 if the picture had it
idr            whether it is an IDR picture
size           W and H
```

The standard outputs frames in ascending POC within each run that starts at an
IDR picture or after operation 5; a consumer that needs that order reorders by
POC. An announcement is never withdrawn.

## Streams that are refused {#DEC-ERR-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-SCOPE-002 depends-on=IO-ERR-001,DEC-OUT-002 origin=h264#8 origin-status=interpretation -->

A stream is refused exactly when the golden model raises an error for it
([[VER-MODEL-002]]): at a condition a clause of this tree names as refusing, at
a value outside a row's range, at an RBSP that ends inside a syntax element, or
at the end of the stream inside a picture. On refusal the decoder MUST
([[D-0007]]):

```text ndf:normative
report       one error, with its class (IO-ERR-001)
the picture  being decoded is not announced
references   every reference frame marked unused and its store released; a store
             awaiting pic_ready stays untouched until taken (IO-PIC-001)
afterwards   slice NAL units discarded up to the first slice of an IDR picture,
             where decoding starts again; parameter sets are stored as ever, and
             nothing but a slice is discarded
```

After a reset the decoder is in the same state as after a refusal, with no
parameter set stored, and discards slices up to the first IDR picture without
reporting an error.
