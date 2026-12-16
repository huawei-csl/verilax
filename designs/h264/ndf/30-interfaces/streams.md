# Interfaces

A byte stream in, one memory port out, an announcement per decoded frame, and
an error report beside them ([[D-0006]]). The signal list at the foot of this
file is the projection's, kept as superseded.

## Signal list {#IO-SIG-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-003 -->

The block MUST present exactly these signals, and no others:

```text ndf:normative
clk             in     1   rising-edge clock; every signal below is synchronous to it
rst             in     1   synchronous reset, active high                 ARCH-RESET-001

in_valid        in     1   a byte is offered in this cycle                IO-IN-001
in_ready        out    1   the block takes a byte offered in this cycle
in_data         in     8   the byte
in_last         in     1   the byte is the last of the stream

mem_req_valid   out    1   a memory request is offered                    IO-MEM-001
mem_req_ready   in     1   the memory takes a request offered in this cycle
mem_req_we      out    1   1 write, 0 read
mem_req_addr    out   22   the 64-bit word's address
mem_req_wdata   out   64   the bytes to write; byte i in bits 8i+7 .. 8i
mem_req_wmask   out    8   bit i set: byte i is written
mem_rsp_valid   in     1   a read's data is returned in this cycle
mem_rsp_data    in    64   the word read

pic_valid       out    1   a decoded frame is announced                   IO-PIC-001
pic_ready       in     1   the consumer takes the announcement in this cycle
pic_store       out    3   the frame store holding it, 0 .. 5             ARCH-FS-001
pic_width       out    8   W, macroblocks across, 1 .. 128
pic_height      out    7   H, macroblocks down, 1 .. 68
pic_crop_left   out   11   the crop of DEC-OUT-002, in luma samples
pic_crop_right  out   11
pic_crop_top    out   11
pic_crop_bottom out   11
pic_poc         out   32   its POC, two's complement
pic_idr         out    1   it is an IDR picture

err_valid       out    1   a one-cycle pulse: the stream is refused       IO-ERR-001
err_code        out    4   the class of refusal, in an err_valid cycle
```

Twenty-seven signals, 277 bits.

## The byte stream {#IO-IN-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-003 depends-on=IO-SIG-002,DEF-NAL-001 -->

A byte is accepted in exactly the cycles in which `in_valid` and `in_ready` are
both high, and `in_data` and `in_last` MUST be read in that cycle and in no
other. `in_ready` MUST depend only on the block's own state. The producer MAY
offer bytes in any pattern. The accepted bytes are one byte stream
([[DEF-NAL-001]]), and `in_last` marks its final byte: it ends the last NAL unit,
and a byte accepted after it begins a new stream, decoded as after a reset but
with the parameter sets kept. The block MUST NOT wait for a byte after
`in_last` to finish decoding and announcing the stream.

## The memory port {#IO-MEM-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-003 depends-on=IO-SIG-002,ARCH-FS-001 -->

A request is taken in exactly the cycles in which `mem_req_valid` and
`mem_req_ready` are both high. Once `mem_req_valid` is raised, it and every
request field MUST stay unchanged until the request is taken, and
`mem_req_valid` MUST NOT depend on `mem_req_ready`. Word `a` holds the bytes at
byte addresses `8a .. 8a + 7`, byte `8a + i` in lane `i`. The memory, outside the
block, is assumed to:

```text ndf:normative
write    store lane i of mem_req_wdata at byte 8a + i for every set bit of mem_req_wmask
read     return word a once, mem_rsp_valid high for one cycle, at least one cycle
         after the request is taken; responses in the order the reads were taken
order    a read taken after a write returns what the write stored
```

`mem_rsp_valid` has no ready: the block MUST accept a response in any cycle, so
it MUST NOT have more reads outstanding than it has room to receive. Every
request's address MUST lie inside a frame store ([[ARCH-FS-001]]); a write MUST
go to the store of the picture being decoded, and a read MUST come from a store
that RefPicList0 of the current slice names.

## Frame announcements {#IO-PIC-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-OUT-002 depends-on=IO-SIG-002,IO-MEM-001,ARCH-FS-001 -->

An announcement is taken in exactly the cycles in which `pic_valid` and
`pic_ready` are both high. For each picture [[DEC-OUT-002]] announces, the block
MUST raise `pic_valid` only after every write of that picture has been taken by
the memory port, with `pic_store` naming the frame store that holds it and the
other `pic_` fields its announcement's values, and MUST hold them unchanged
until taken. Taking it tells the block that the consumer has finished reading
the frame: from the next cycle the store MAY be written again, and until then
it MUST NOT be. The consumer MAY hold `pic_ready` low for any number of cycles;
the block then stops when it needs the store, and nothing is lost.

## Error reports {#IO-ERR-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-ERR-002 depends-on=IO-SIG-002 -->

For each refusal of [[DEC-ERR-002]], `err_valid` MUST be high for exactly one
cycle, with `err_code` the class of the condition that refused:

```text ndf:normative
1   parameter set   a slice names an absent or unusable SPS or PPS, or an SPS that
                    changed since the last IDR picture
2   unsupported     slice type B, SP or SI; NAL unit type 2, 3 or 4; an IDR slice with
                    nal_ref_idc 0; a non-IDR slice in a picture that began with IDR
3   syntax          a value outside its row's range; an Exp-Golomb code too long;
                    a modification or marking loop too long
4   CAVLC           a bit string that is no code; TotalCoeff, total_zeros or
                    run_before beyond its block; level_prefix above 15
5   intra           a prediction mode that reads a sample not available
6   reference       a reference index naming no picture; a list modification or
                    marking operation naming a frame not marked as it requires;
                    more reference frames than max(max_num_ref_frames, 1)
7   frame_num       a gap in frame_num
8   motion vector   a vector outside the range of DEC-SCOPE-002
9   slice address   first_mb_in_slice not the next address; a macroblock or a skip
                    run beyond the frame; a picture unfinished when a new one starts
                    or the stream ends
10  RBSP end        the RBSP ends inside a syntax element
```

Where a stream holds more than one such condition, the class is the model's for
the first; the block MUST report that class at least for a stream that holds
only one ([[VER-ERR-001]]).

---

## Superseded: the projection's interface

## Signal list {#IO-SIG-001}
<!-- ndf: kind=req level=must layer=L1 status=superseded-by=IO-SIG-002 since=0.1 refines=CHR-SCOPE-001 -->

The decoder's boundary MUST be the Bluespec interface `IH264`, which is ten
sub-interfaces:

```text ndf:normative
ioin                    Put     one stream byte (8 bits), or end-of-file
ioout                   Get     one 32-bit word of decoded samples, or end-of-file
mem_clientED            Client  entropy-decoding line memory
mem_clientP_intra       Client  intra-prediction line memory
mem_clientP_inter       Client  inter-prediction line memory
mem_clientD_parameter   Client  deblocking parameter memory
mem_clientD_data        Client  deblocking data memory
buffer_client_load1     Client  frame buffer, read port 1
buffer_client_load2     Client  frame buffer, read port 2
buffer_client_store     Get     frame buffer, write requests
```

The widths of the memory interfaces are [[ARCH-MEM-001]]'s. What these become as
Verilog ports — names, ready/enable signals — is the Bluespec compiler's to
decide and is not stated here until something has been compiled ([[Q-001]]).
