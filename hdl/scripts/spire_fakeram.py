"""A FakeRAM2.0 single-port memory macro for a Spire design.

    from spire_fakeram import fakeram
    ram = fakeram(128, 256)                  # in a parent's elaborate()
    ram.io.ce_in <<= ...; ram.io.we_in <<= ...; ram.io.addr_in <<= ...
    ram.io.wd_in <<= ...; ram.io.w_mask_in <<= ...; data = ram.io.rd_out

In simulation it is `FakeRam`, a model of the macro's own Verilog as
`hdl/scripts/gen-srams.sh` generates it; when emitting, an instance of
`fakeram7_<depth>x<width>` (`spire_hier.macro`), whose views the design commits
beside its `srams.cfg` and names in design.yaml's `macros:`.

What the model holds a design to, cycle for cycle — the macro's, not a
friendlier memory's:

- one port: a cycle with `ce_in` does a read, and a write too if `we_in`;
- the read is registered: `rd_out` is the word at `addr_in` as it was before
  the cycle's write (the Verilog's non-blocking read), from the next cycle on;
- `rd_out` does NOT hold: after a cycle without `ce_in` the Verilog drives X,
  and the model drives a poison word (alternating bits) in its place, so a
  design that reads `rd_out` anywhere but the cycle after its read sees
  garbage in simulation too;
- the write is masked per byte (`w_mask_in`, one bit a byte, the generator's
  mask granule 8).

Runs under Spire's interpreter. Names no design.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.expr import Const, Register, mux
from spire.primitives.primitive_ram import RamPrimitive

import spire_hier


def macro_name(depth: int, width: int) -> str:
    return f"fakeram7_{depth}x{width}"


class FakeRam(Component):
    """The macro's behaviour, pin for pin (the clock is the design's)."""

    def __init__(self, depth: int, width: int):
        if width % 8:
            raise ValueError(f"spire_fakeram: width {width} is not whole bytes (mask granule 8)")
        self.depth, self.width = depth, width
        self.aw = max(1, (depth - 1).bit_length())
        self.io = IORecord(
            rd_out=Output(UInt(width)),
            addr_in=Input(UInt(self.aw)),
            we_in=Input(Bool()),
            wd_in=Input(UInt(width)),
            w_mask_in=Input(UInt(width // 8)),
            ce_in=Input(Bool()),
        )
        self.elaborate()

    def elaborate(self):
        io, w = self.io, self.width
        mem = RamPrimitive(UInt(w), depth=self.depth, num_read_ports=1, num_write_ports=1,
                           mask_chunks=w // 8, registered_read=True,
                           name=macro_name(self.depth, w) + "_model")
        mem.io.r0_addr <<= io.addr_in
        mem.io.r0_en <<= io.ce_in
        mem.io.w0_addr <<= io.addr_in
        mem.io.w0_data <<= io.wd_in
        mem.io.w0_en <<= io.ce_in & io.we_in
        mem.io.w0_mask <<= io.w_mask_in
        read = Register(Bool(), init=0, name=macro_name(self.depth, w) + "_read")
        read <<= io.ce_in
        poison = Const(int("10" * (w // 2), 2), UInt(w))
        io.rd_out <<= mux(read, mem.io.r0_data, poison)


def fakeram(depth: int, width: int) -> Component:
    """A `fakeram7_<depth>x<width>`: the model in simulation, the macro when emitting."""
    return spire_hier.macro(macro_name(depth, width), lambda: FakeRam(depth, width))
