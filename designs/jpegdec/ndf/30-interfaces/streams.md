# Interfaces

A byte stream in, rows of samples out, and the frame's status beside them
([[D-0006]]).

## Signal list {#IO-SIG-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 -->

The block MUST present exactly these signals, and no others:

```text ndf:normative
clk           in     1   rising-edge clock; every signal below is synchronous to it
rst           in     1   synchronous reset, active high              ARCH-RESET-001

in_valid      in     1   a byte is offered in this cycle             IO-IN-001
in_ready      out    1   the block takes a byte offered in this cycle
in_data       in     8   the byte

out_valid     out    1   a row is presented in this cycle            IO-OUT-001
out_ready     in     1   the consumer takes a row presented in this cycle
out_data      out   64   eight samples; sample i in bits 8i+7 .. 8i
out_comp      out    2   the row's component, 0..2 in frame-header order
out_x         out   16   the plane column of sample 0
out_y         out   16   the plane row of the eight samples
out_mask      out    8   bit i set when sample i lies inside the plane

frame_done    out    1   a one-cycle pulse: a frame is complete      IO-STAT-001
frame_error   out    1   a one-cycle pulse: a stream is refused      DEC-ERR-001
error_code    out    4   the class of refusal, in a frame_error cycle
frame_width   out   16   the frame header's width
frame_height  out   16   the frame header's height
frame_ncomp   out    2   its component count, 1 or 3
frame_h0      out    2   the first component's sampling factors as decoded,
frame_v0      out    2     1 or 2 each (1 x 1 for one component)
```

Twenty signals, 164 bits.

## The byte stream {#IO-IN-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 depends-on=IO-SIG-001 -->

A byte is accepted in exactly the cycles in which `in_valid` and `in_ready` are
both high, and `in_data` MUST be read in that cycle and in no other. `in_ready`
MUST depend only on the block's own state, never on `in_valid`, `in_data` or
`out_ready`. The producer MAY raise and lower `in_valid` in any
cycle and in any pattern; a byte offered while `in_ready` is low is not
accepted and has no effect.

The accepted bytes are one sequence of streams, each from its SOI to its EOI
([[DEC-SCOPE-001]]); bytes that are not part of a stream — before the first,
between two, after a refused one — are discarded up to the next SOI
([[DEC-ERR-001]]). That is Motion-JPEG: frames back to back, nothing carried
from one to the next ([[CHR-INTENT-001]]).

## The rows of samples {#IO-OUT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-OUT-001 depends-on=IO-SIG-001,DEC-PROC-001 -->

A row is taken in exactly the cycles in which `out_valid` and `out_ready` are
both high. For a stream inside the boundary, the rows taken MUST be exactly:

```text ndf:normative
order      the blocks in coding order (DEC-PROC-001: MCU by MCU, component by
           component, a component's V rows of H blocks row by row); within a
           block its rows y = 0..7, top to bottom
a row      out_comp  = the block's component
           out_x     = 8 x (the block's column in its component's block grid)
           out_y     = 8 x (the block's row in that grid) + y
           out_data  = the block's samples [y][0..7], sample i at 8i+7 .. 8i
           out_mask  = bit i set when out_x + i < the plane's width
sent       only when out_y < the plane's height and out_x < its width
```

The plane's width and height are [[DEC-OUT-001]]'s. Every sample of every plane
is therefore carried by exactly one row, at a set mask bit, and no masked-off
sample belongs to a plane. `out_valid` MUST stay high, and every output named
above MUST stay unchanged, from the cycle a row is first presented up to and
including the cycle it is taken; only a refusal withdraws a row not yet taken
([[DEC-ERR-001]]). `out_valid` MUST NOT depend on `out_ready`.

The consumer MAY hold `out_ready` low for any number of cycles, in any pattern;
the decoder then stops, and no row is lost or reordered.

## Frame status {#IO-STAT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-OUT-001 depends-on=IO-SIG-001,IO-OUT-001 -->

For every stream inside the boundary `frame_done` MUST be high for exactly one
cycle, after the stream's EOI has been accepted and after its last row has been
taken, and before any row of a later stream is presented. In that cycle, and
from the end of the frame header until the next SOI is accepted, the frame
outputs MUST hold the frame header's values:

```text ndf:normative
frame_width, frame_height   X and Y of SOF0
frame_ncomp                 Nf, 1 or 3
frame_h0, frame_v0          H and V of the first component as DEC-SCOPE-001
                            takes them: 1 and 1 when Nf = 1
```

`frame_error` and `error_code` are [[DEC-ERR-001]]'s. After a reset, and until
the first frame header, the frame outputs are zero.
