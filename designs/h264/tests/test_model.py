"""The golden model, against what can be checked without an independent decoder.

Hand-written streams whose frames are known by construction (I_PCM pictures and
the all-skip P pictures that copy them), refusals of the classes IO-ERR-001
names, the arithmetic of the descriptors and the transforms, and — when the
vendored archive's sample streams have been fetched (hw/fetch-upstream.sh) — a
run over them that pins the model's own output.

That last pin is a regression check on this file and nothing more: the frames
were inspected by eye, not compared with a conforming decoder. VER-XDEC-001 is
the comparison, and it waits on Q-003.
"""

from __future__ import annotations

import hashlib
import random
from pathlib import Path

import h264_model as M
import h264_stream as S
import pytest

ARCHIVE = Path(__file__).resolve().parents[1] / "build" / "upstream" / "h264" / "test" / "h264"


def _pcm_picture(W, H, seed, p=False, frame_num=0):
    rnd = random.Random(seed)
    w = S.BitWriter()
    S.slice_header(w, p=p, idr=not p, frame_num=frame_num)
    planes = ([0] * (256 * W * H), [0] * (64 * W * H), [0] * (64 * W * H))
    for a in range(W * H):
        mbx, mby = a % W, a // W
        if p:
            w.ue(0)                                       # mb_skip_run
        y = [rnd.randrange(256) for _ in range(256)]
        cb = [rnd.randrange(256) for _ in range(64)]
        cr = [rnd.randrange(256) for _ in range(64)]
        S.pcm_macroblock(w, y, cb, cr, p=p)
        for i, v in enumerate(y):
            planes[0][(16 * mby + i // 16) * 16 * W + 16 * mbx + i % 16] = v
        for plane, vals in ((planes[1], cb), (planes[2], cr)):
            for i, v in enumerate(vals):
                plane[(8 * mby + i // 8) * 8 * W + 8 * mbx + i % 8] = v
    return w.trailing(), planes


def _stream(W=2, H=2, pictures=1, skip_after=0):
    out = S.sps(W, H) + S.pps()
    expect = []
    body, planes = _pcm_picture(W, H, 1)
    out += S.nal(3, 5, body)
    expect.append(planes)
    for k in range(skip_after):
        w = S.BitWriter()
        S.slice_header(w, p=True, idr=False, frame_num=k + 1)
        w.ue(W * H)                                       # every macroblock skipped
        out += S.nal(2, 1, w.trailing())
        expect.append(planes)
    return out, expect


# --------------------------------------------------------------- descriptors

def test_exp_golomb_round_trip():
    rnd = random.Random(7)
    vals = [0, 1, 2, 3, 254, 255, 2 ** 16, 2 ** 31] + [rnd.randrange(10 ** 6) for _ in range(200)]
    signed = [0, 1, -1, 25, -26] + [rnd.randrange(-10 ** 5, 10 ** 5) for _ in range(200)]
    w = S.BitWriter()
    for v in vals:
        w.ue(v)
    for v in signed:
        w.se(v)
    b = M.Bits(w.trailing())
    assert [b.ue() for _ in vals] == vals
    assert [b.se() for _ in signed] == signed
    assert not b.more()


def test_reading_the_stop_bit_is_a_class_10_refusal():
    b = M.Bits(S.BitWriter().u(3, 0b101).trailing())
    assert b.u(3) == 0b101 and not b.more()
    with pytest.raises(M.Refused) as e:
        b.u(1)
    assert e.value.code == M.E_RBSP


def test_an_exp_golomb_code_of_32_zeros_is_class_3():
    b = M.Bits(bytes(5) + b"\x80")
    with pytest.raises(M.Refused) as e:
        b.ue()
    assert e.value.code == M.E_SYNTAX


def test_emulation_prevention_round_trip():
    payload = bytes([0, 0, 0, 0, 1, 0, 0, 2, 0, 0, 3, 7, 0, 0])
    unit = S.nal(3, 8, payload + b"\x80")
    assert b"\x00\x00\x00" not in unit[4:] and b"\x00\x00\x01" not in unit[4:]
    assert M.rbsp(M.nal_units(unit)[0]) == payload + b"\x80"


def test_nal_units_split_at_start_codes_and_drop_trailing_zeros():
    s = b"\x00\x00\x00\x01\x67\xAA\x00\x00\x01\x68\xBB\x00\x00\x00\x00\x01\x65\xCC\x00"
    assert M.nal_units(s) == [b"\x67\xAA", b"\x68\xBB", b"\x65\xCC"]


# ---------------------------------------------------------------- transforms

def test_the_inverse_transform_of_a_dc_alone_is_flat():
    for dc in (-2048, -64, 0, 64, 640, 4096):
        d = [[dc, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]
        r = M.itrans(d)
        assert all(v == (dc + 32) >> 6 for row in r for v in row)


def test_the_dc_transforms_invert_up_to_their_scale():
    # Hadamard twice is 16 times (luma) and 4 times (chroma) the identity.
    c = [3, -1, 0, 2, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 5]
    assert len(M.luma_dc(c, 0)) == 4 and all(len(r) == 4 for r in M.luma_dc(c, 0))
    assert M.chroma_dc([4, 0, 0, 0], 0) == [20, 20, 20, 20]      # v(0,0,0) = 10: 4 x 10 / 2


# ---------------------------------------------------------- known pictures

def test_an_i_pcm_picture_is_its_samples():
    stream, expect = _stream(W=3, H=2)
    events = M.golden(stream)
    assert [type(e) for e in events] == [M.Announce]
    f = events[0]
    assert (f.width, f.height, f.idr, f.poc) == (3, 2, True, 0)
    assert [list(f.y), list(f.cb), list(f.cr)] == [list(p) for p in expect[0]]


def test_an_all_skip_p_picture_copies_its_reference():
    stream, expect = _stream(W=2, H=2, skip_after=3)
    events = M.golden(stream)
    assert [type(e) for e in events] == [M.Announce] * 4
    for e, planes in zip(events, expect):
        assert [list(e.y), list(e.cb), list(e.cr)] == [list(p) for p in planes]
    assert [e.poc for e in events] == [0, 2, 4, 6]               # type 2: 2 frame_num


def test_slices_before_the_first_idr_are_skipped_silently():
    w = S.BitWriter()
    S.slice_header(w, p=True, idr=False, frame_num=1)
    w.ue(4)
    stream, _ = _stream()
    events = M.golden(S.sps(2, 2) + S.pps() + S.nal(2, 1, w.trailing()) + stream)
    assert [type(e) for e in events] == [M.Announce]


# ----------------------------------------------------------------- refusals

def _codes(stream):
    return [e.code for e in M.golden(stream) if isinstance(e, M.Refusal)]


def test_a_slice_naming_an_absent_pps_is_class_1():
    idr_slice = S.BitWriter().ue(0).ue(7).ue(7).trailing()        # first_mb 0, I, PPS 7
    assert _codes(S.sps(2, 2) + S.pps() + S.nal(3, 5, idr_slice)) == [M.E_PARAM]


def test_data_partitioning_is_class_2_and_decoding_resumes_at_the_next_idr():
    stream, _ = _stream()
    events = M.golden(stream + S.nal(2, 2, b"\x80") + stream)
    assert [type(e) for e in events] == [M.Announce, M.Refusal, M.Announce]
    assert events[1].code == M.E_UNSUP


def test_a_b_slice_is_class_2():
    sps = S.sps(2, 2) + S.pps()
    w = S.BitWriter().ue(0).ue(6).ue(0)
    assert _codes(sps + S.nal(3, 5, w.trailing())) == [M.E_UNSUP]


def test_a_picture_cut_short_is_class_9_at_the_end_of_the_stream():
    sps = S.sps(2, 2) + S.pps()
    rnd = random.Random(5)
    w = S.BitWriter()
    S.slice_header(w)
    S.pcm_macroblock(w, [rnd.randrange(256) for _ in range(256)], [0] * 64, [0] * 64)
    assert _codes(sps + S.nal(3, 5, w.trailing())) == [M.E_ADDR]


def _p_header(mods: list[int], ops: list[int], nrl0: int = 1):
    """read_slice_header on a non-IDR P slice after an IDR picture: `mods` the
    modification codes before the closing 3, `ops` the marking operations (each
    with one argument, 0 for op 5) before the closing 0."""
    sid, sps_f = M.parse_sps(M.Bits(M.rbsp(M.nal_units(S.sps(2, 2))[0])))
    pid, pps_f = M.parse_pps(M.Bits(M.rbsp(M.nal_units(S.pps(nrl0=nrl0))[0])))
    w = S.BitWriter().ue(0).ue(5).ue(0).u(4, 1).u(1, 0).u(1, 1)
    for idc in mods:
        w.ue(idc).ue(0)
    w.ue(3).u(1, 1)
    for op in ops:
        w.ue(op)
        if op != 5:
            w.ue(0)
    w.ue(0).se(0).ue(1)
    return M.read_slice_header(M.Bits(w.trailing()), False, 2, {sid: sps_f}, {pid: pps_f},
                               None, (sid, sps_f), False)


def test_the_header_loops_end_within_their_bounds():
    # DEC-SH-001: num_ref_idx_l0_active_minus1 + 1 modifications, 16 operations
    h = _p_header([0, 1], [1] * 16)
    assert h.n_ref == 2 and len(h.mods) == 2 and len(h.marking[1]) == 16
    for mods, ops in (([0, 1, 0], []), ([], [1] * 17)):
        with pytest.raises(M.Refused) as e:
            _p_header(mods, ops)
        assert e.value.code == M.E_SYNTAX


def test_a_frame_num_gap_is_class_7():
    stream, _ = _stream(skip_after=1)
    w = S.BitWriter()
    S.slice_header(w, p=True, idr=False, frame_num=5)
    w.ue(4)
    assert _codes(stream + S.nal(2, 1, w.trailing())) == [M.E_FRAMENUM]


def test_an_unusable_sps_is_stored_and_refuses_its_slices():
    # profile 100 is outside the boundary: the SPS is unusable, not a refusal
    assert M.golden(S.sps(2, 2, profile=100) + S.pps()) == []
    stream, _ = _stream()
    tail = stream[len(S.sps(2, 2) + S.pps()):]
    assert _codes(S.sps(2, 2, profile=100) + S.pps() + tail) == [M.E_PARAM]


def test_a_frame_too_wide_makes_the_sps_unusable():
    sid, f = M.parse_sps(M.Bits(M.rbsp(M.nal_units(S.sps(129, 1))[0])))
    assert sid == 0 and not f["usable"]
    sid, f = M.parse_sps(M.Bits(M.rbsp(M.nal_units(S.sps(128, 64))[0])))
    assert f["usable"] and (f["W"], f["H"]) == (128, 64)


# -------------------------------------------------- the vendored sample streams

# sha256 over every announced frame's y, cb and cr, and the refusal count: the
# model's own output at this commit, frames inspected by eye (see the docstring).
PINNED = {
    "intraforeman_qcif1-5.264": (5, "ceb0c044a8496634eec8aafb3196bf0a5662f0de7d1fed15eb2944b68c83ce53"),
    "x264foreman_qcif1-5.264": (5, "76bb2cbe5083941d72ad887c62727f5d76d1ff74dcd3df852146bb5372afc34d"),
    "foreman_qcif1-5_no_deblock.264": (5, "6e0d95a7cb0f75175db74012ad32b779d497f0e75e98edee976c3484e163ec50"),
}


@pytest.mark.parametrize("name", sorted(PINNED))
def test_the_sample_streams_decode_without_refusal(name):
    path = ARCHIVE / name
    if not path.exists():
        pytest.skip("the vendored archive's sample streams are not fetched (hw/fetch-upstream.sh)")
    events = M.golden(path.read_bytes())
    frames = [e for e in events if isinstance(e, M.Announce)]
    assert not [e for e in events if isinstance(e, M.Refusal)]
    assert len(frames) == PINNED[name][0]
    digest = hashlib.sha256(b"".join(f.y + f.cb + f.cr for f in frames)).hexdigest()
    assert digest == PINNED[name][1]
