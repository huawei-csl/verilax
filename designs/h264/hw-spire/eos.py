"""The stream's end in `parse` (`h264_eos`; IO-IN-001, DEC-ERR-002), in Spire HDL.

The front says `eos` once a stream's last byte (`in_last`) has been taken, its
last token has left the NAL stage and its last unit the bit reader; no byte of
the next stream is taken until `ack`. The end is acted on once, and only when
no token has been in flight in parse for two cycles (`t_valid`: h264_sd holds
a unit or parse's token register is full, D-0019), so that every refusal the stream's
own slices make (ctx's at the macroblock's end among them) comes first:

- a picture still open and slices not being discarded: a refusal, class 9
  (the stream ends inside a picture), `err_valid` for a cycle;
  the refusal restarts h264_sh and h264_sd, as any of parse's does;
- either way `discard` to h264_sh, so slices are discarded up to the next IDR
  picture's (the next stream is decoded as after a reset, its parameter sets
  kept, as the golden model goes on), and `ack` to the front.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.expr import Const, Register

E_ADDR = 9


class Eos(Component):
    def __init__(self):
        self.io = IORecord(
            eos=Input(Bool()), t_valid=Input(Bool()), pic_open=Input(Bool()), discarding=Input(Bool()),
            ack=Output(Bool()), discard=Output(Bool()),
            err_valid=Output(Bool()), err_code=Output(UInt(4)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        quiet = io.eos & ~io.t_valid
        was = Register(Bool(), init=0, name="eos_quiet")      # quiet in the cycle before
        fire = quiet & was
        was <<= quiet & ~fire
        io.ack <<= fire
        io.discard <<= fire
        io.err_valid <<= fire & io.pic_open & ~io.discarding
        io.err_code <<= Const(E_ADDR, UInt(4))
