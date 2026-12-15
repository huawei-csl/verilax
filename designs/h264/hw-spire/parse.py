"""The `parse` unit as far as it is written (ARCH-TOP-002, ARCH-PARSE-001, ARCH-PS-002).

Bytes in (IO-IN-001). The front (NAL stage and bit reader), parse's one
Exp-Golomb decoder on the window, and the parameter-set sequencer, each a
module of its own (spire_hier). A unit that is neither an SPS nor a PPS is
dropped as soon as it is current: the slice sequencers are not written yet.
The parameter-set memories' read ports are the outputs.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt

from codes import ExpGolomb
from front import Front
from ps import PPS_WORD, SPS_WORD, ParamSets, width
from spire_hier import block


class Parse(Component):
    def __init__(self):
        self.io = IORecord(
            in_valid=Input(Bool()), in_ready=Output(Bool()), in_data=Input(UInt(8)), in_last=Input(Bool()),
            sps_rd=Input(UInt(5)), sps_word=Output(UInt(width(SPS_WORD))), sps_usable=Output(Bool()),
            pps_rd=Input(UInt(8)), pps_word=Output(UInt(width(PPS_WORD))), pps_usable=Output(Bool()),
            busy=Output(Bool()),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        fr = block(Front, "h264_front")
        eg = block(ExpGolomb, "h264_expg")
        ps = block(ParamSets, "h264_ps")
        fr.io.in_valid <<= io.in_valid
        fr.io.in_data <<= io.in_data
        fr.io.in_last <<= io.in_last
        io.in_ready <<= fr.io.in_ready
        eg.io.win <<= fr.io.win
        ps.io.unit <<= fr.io.unit
        ps.io.hdr <<= fr.io.hdr
        ps.io.win <<= fr.io.win
        ps.io.avail <<= fr.io.avail
        ps.io.ended <<= fr.io.ended
        ps.io.left <<= fr.io.left
        ps.io.ue_value <<= eg.io.value
        ps.io.ue_length <<= eg.io.length
        ps.io.ue_too_long <<= eg.io.too_long
        fr.io.take <<= ps.io.take
        fr.io.n <<= ps.io.n
        fr.io.drop <<= ps.io.drop | (fr.io.unit & ~ps.io.mine)
        ps.io.sps_rd <<= io.sps_rd
        ps.io.pps_rd <<= io.pps_rd
        io.sps_word <<= ps.io.sps_word
        io.sps_usable <<= ps.io.sps_usable
        io.pps_word <<= ps.io.pps_word
        io.pps_usable <<= ps.io.pps_usable
        io.busy <<= fr.io.unit
