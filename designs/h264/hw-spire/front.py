"""The decoder's front: the NAL stage feeding parse's bit reader (ARCH-NAL-001, ARCH-PARSE-001).

Bytes in (IO-IN-001); out, the current unit's header and the window on its
RBSP, with the bit reader's consume and drop inputs. Two blocks, each a module
of its own (spire_hier): `h264_nal` and `h264_bitreader`.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt

from bitreader import BitReader
from nal import NalStage
from spire_hier import block


class Front(Component):
    def __init__(self):
        self.io = IORecord(
            in_valid=Input(Bool()), in_ready=Output(Bool()), in_data=Input(UInt(8)), in_last=Input(Bool()),
            unit=Output(Bool()), hdr=Output(UInt(8)), win=Output(UInt(64)), avail=Output(UInt(7)),
            ended=Output(Bool()), left=Output(UInt(16)), aligned=Output(Bool()),
            take=Input(Bool()), n=Input(UInt(7)), drop=Input(Bool()),
            eos=Output(Bool()), eos_ack=Input(Bool()),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        nal = block(NalStage, "h264_nal")
        rd = block(BitReader, "h264_bitreader")
        nal.io.in_valid <<= io.in_valid
        nal.io.in_data <<= io.in_data
        nal.io.in_last <<= io.in_last
        io.in_ready <<= nal.io.in_ready
        rd.io.in_valid <<= nal.io.out_valid
        rd.io.in_data <<= nal.io.out_data
        rd.io.in_first <<= nal.io.out_first
        rd.io.in_last <<= nal.io.out_last
        nal.io.out_ready <<= rd.io.in_ready
        io.unit <<= rd.io.unit
        io.hdr <<= rd.io.hdr
        io.win <<= rd.io.win
        io.avail <<= rd.io.avail
        io.ended <<= rd.io.ended
        io.left <<= rd.io.left
        io.aligned <<= rd.io.aligned
        rd.io.take <<= io.take
        rd.io.n <<= io.n
        rd.io.drop <<= io.drop
        # the stream's end, once its last token has left the NAL stage and its last unit the reader
        io.eos <<= nal.io.eos & rd.io.idle
        nal.io.eos_ack <<= io.eos_ack
