"""Writing H.264 byte streams: the start of VER-STREAM-001's generator.

A bit writer with the descriptors of DEF-DESC-001, NAL framing with emulation
prevention, and writers for the parameter sets, a slice header and the simplest
macroblocks. It is written from the same clauses as the golden model, so a
misreading the two share passes unseen; that is why VER-XDEC-001 exists.

Stdlib only.
"""

from __future__ import annotations


class BitWriter:
    def __init__(self):
        self.bits: list[int] = []

    def u(self, n: int, v: int) -> "BitWriter":
        if not 0 <= v < (1 << n) and n:
            raise ValueError(f"{v} does not fit {n} bits")
        self.bits += [(v >> (n - 1 - i)) & 1 for i in range(n)]
        return self

    def ue(self, v: int) -> "BitWriter":
        z = (v + 1).bit_length() - 1
        return self.u(z, 0).u(z + 1, v + 1)

    def se(self, v: int) -> "BitWriter":
        return self.ue(2 * v - 1 if v > 0 else -2 * v)

    def align_zero(self) -> "BitWriter":
        while len(self.bits) % 8:
            self.bits.append(0)
        return self

    def trailing(self) -> bytes:
        """rbsp_trailing_bits, and the RBSP as bytes."""
        self.bits.append(1)
        self.align_zero()
        return bytes(int("".join(map(str, self.bits[i:i + 8])), 2)
                     for i in range(0, len(self.bits), 8))


def nal(ref_idc: int, nal_type: int, payload: bytes) -> bytes:
    """A NAL unit with its start code, emulation prevention inserted."""
    out = bytearray([0, 0, 0, 1, (ref_idc << 5) | nal_type])
    zeros = 0
    for b in payload:
        if zeros >= 2 and b <= 3:
            out.append(3)
            zeros = 0
        out.append(b)
        zeros = zeros + 1 if b == 0 else 0
    return bytes(out)


def sps(W: int, H: int, sid: int = 0, log2_mfn: int = 4, poc_type: int = 2,
        log2_mpl: int = 4, max_refs: int = 1, crop=(0, 0, 0, 0), profile: int = 66,
        level: int = 30) -> bytes:
    w = BitWriter().u(8, profile).u(8, 0xC0).u(8, level).ue(sid)
    w.ue(log2_mfn - 4).ue(poc_type)
    if poc_type == 0:
        w.ue(log2_mpl - 4)
    w.ue(max_refs).u(1, 0).ue(W - 1).ue(H - 1).u(1, 1).u(1, 1)
    if any(crop):
        w.u(1, 1)
        for c in crop:
            w.ue(c)
    else:
        w.u(1, 0)
    w.u(1, 0)                                    # vui_parameters_present_flag
    return nal(3, 7, w.trailing())


def pps(pid: int = 0, sid: int = 0, init_qp: int = 0, cqo: int = 0, dfc: int = 1,
        cip: int = 0, nrl0: int = 0) -> bytes:
    w = BitWriter().ue(pid).ue(sid).u(1, 0).u(1, 0).ue(0).ue(nrl0).ue(0).u(1, 0).u(2, 0)
    w.se(init_qp).se(0).se(cqo).u(1, dfc).u(1, cip).u(1, 0)
    return nal(3, 8, w.trailing())


def slice_header(w: BitWriter, *, first_mb: int = 0, p: bool = False, idr: bool = True,
                 frame_num: int = 0, log2_mfn: int = 4, ref: bool = True, qp_delta: int = 0,
                 dbf_idc: int = 1, pid: int = 0) -> BitWriter:
    """A slice header for an SPS of poc type 2 and a PPS with dfc = 1."""
    w.ue(first_mb).ue(5 if p else 7).ue(pid).u(log2_mfn, frame_num)
    if idr:
        w.ue(0)                                  # idr_pic_id
    if p:
        w.u(1, 0)                                # num_ref_idx_active_override_flag
        w.u(1, 0)                                # ref_pic_list_modification_flag_l0
    if ref:
        if idr:
            w.u(1, 0).u(1, 0)
        else:
            w.u(1, 0)                            # sliding window
    w.se(qp_delta)
    w.ue(dbf_idc)
    if dbf_idc != 1:
        w.se(0).se(0)
    return w


def pcm_macroblock(w: BitWriter, y: list[int], cb: list[int], cr: list[int], p: bool = False):
    """I_PCM: 256 luma, 64 Cb, 64 Cr samples in raster order."""
    w.ue(30 if p else 25).align_zero()
    for v in list(y) + list(cb) + list(cr):
        w.u(8, v)
