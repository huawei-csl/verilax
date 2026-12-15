"""ringnoc_top — ARCH-REF-001's one-die reference instance.

    rings      Rh = 2 horizontal (ids 0, 1), Rv = 4 vertical (ids 2-5), all full
    stations   8 per horizontal ring, 6 per vertical ring, H = 1
    bridges    8 RBRG-L1, one per crossing (h, v): horizontal station 2v,
               vertical station 3h (D-0007's placement)
    agents     16 requesters on the vertical rings, at stations 1, 2, 4, 5;
               8 responders on the horizontal rings, at stations 1, 3, 5, 7

The surface is IO-NI-001's: one node interface per agent, 24 in all, as one
Table each way. Agent `k < 16` is the requester at vertical ring `k / 4`,
station `{1, 2, 4, 5}[k % 4]`; agent `16 + k` the responder at horizontal ring
`k / 4`, station `{1, 3, 5, 7}[k % 4]` — the same numbering as the cycle-level
model. `hdl/scripts/gen-rtl.sh` names the ports `ni_in` and `ni_out` (with `clk`
and `rst`); element 0 is the most significant.

No agent and no carried protocol is in the network (CHR-SCOPE-001): IO-NI-001's
drain bound and IO-OUT-001's `Kout = 5` are the agents' to keep.

Written for `scripts/ndf2rtl.py`'s gate from `designs/ringnoc/ndf/`. Committed
source, not a build artifact: nothing in the flow regenerates this file, and
`scripts/flow.sh --design ringnoc impl-gate` is the stage that re-measures it.
"""

import pycircuit as ac

from bridge import Bridge
from rings import HRing, VRing
from station import NiIn, NiOut


@ac.struct
class NetOut:
    ni_out: ac.table[24, NiOut]


@ac.module
def RingnocTop(ni_in: ac.table[24, NiIn]) -> NetOut:
    b00_h, b00_v = Bridge(h0_0, v0_0)
    b01_h, b01_v = Bridge(h0_2, v1_0)
    b02_h, b02_v = Bridge(h0_4, v2_0)
    b03_h, b03_v = Bridge(h0_6, v3_0)
    b10_h, b10_v = Bridge(h1_0, v0_3)
    b11_h, b11_v = Bridge(h1_2, v1_3)
    b12_h, b12_v = Bridge(h1_4, v2_3)
    b13_h, b13_v = Bridge(h1_6, v3_3)
    h0_0, h0_1, h0_2, h0_3, h0_4, h0_5, h0_6, h0_7 = HRing(b00_h, ni_in[16], b01_h, ni_in[17], b02_h, ni_in[18], b03_h, ni_in[19], 0)
    h1_0, h1_1, h1_2, h1_3, h1_4, h1_5, h1_6, h1_7 = HRing(b10_h, ni_in[20], b11_h, ni_in[21], b12_h, ni_in[22], b13_h, ni_in[23], 1)
    v0_0, v0_1, v0_2, v0_3, v0_4, v0_5 = VRing(b00_v, ni_in[0], ni_in[1], b10_v, ni_in[2], ni_in[3], 2)
    v1_0, v1_1, v1_2, v1_3, v1_4, v1_5 = VRing(b01_v, ni_in[4], ni_in[5], b11_v, ni_in[6], ni_in[7], 3)
    v2_0, v2_1, v2_2, v2_3, v2_4, v2_5 = VRing(b02_v, ni_in[8], ni_in[9], b12_v, ni_in[10], ni_in[11], 4)
    v3_0, v3_1, v3_2, v3_3, v3_4, v3_5 = VRing(b03_v, ni_in[12], ni_in[13], b13_v, ni_in[14], ni_in[15], 5)
    return NetOut(ni_out=(
        v0_1, v0_2, v0_4, v0_5, v1_1, v1_2, v1_4, v1_5,
        v2_1, v2_2, v2_4, v2_5, v3_1, v3_2, v3_4, v3_5,
        h0_1, h0_3, h0_5, h0_7, h1_1, h1_3, h1_5, h1_7,
    ))
