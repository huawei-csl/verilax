"""The two kinds of ring of ARCH-REF-001: full rings of 8 and of 6 stations.

ARCH-RING-001 / ARCH-HOP-001: station `i`'s clockwise hop register feeds station
`i+1`, its counter-clockwise one station `i-1`, both wrapping, with `H = 1`. A
station's place is the constant `StationCfg` it is given; which stations carry
agents and which bridges is ringnoc_top.py's wiring.

Written for `scripts/ndf2rtl.py`'s gate from `designs/ringnoc/ndf/`. Committed
source, not a build artifact: nothing in the flow regenerates this file, and
`scripts/flow.sh --design ringnoc impl-gate` is the stage that re-measures it.
"""

import pycircuit as ac

from station import NiIn, NiOut, Station, StationCfg


@ac.module
def HRing(n0: NiIn, n1: NiIn, n2: NiIn, n3: NiIn, n4: NiIn, n5: NiIn, n6: NiIn, n7: NiIn, ring: ac.u3) -> tuple[NiOut, NiOut, NiOut, NiOut, NiOut, NiOut, NiOut, NiOut]:
    # PRM-TOPO-001: a horizontal ring, 8 stations
    s0 = Station(s7.cw, s1.ccw, n0, StationCfg(s=0, n=8, ring=ring, vert=0))
    s1 = Station(s0.cw, s2.ccw, n1, StationCfg(s=1, n=8, ring=ring, vert=0))
    s2 = Station(s1.cw, s3.ccw, n2, StationCfg(s=2, n=8, ring=ring, vert=0))
    s3 = Station(s2.cw, s4.ccw, n3, StationCfg(s=3, n=8, ring=ring, vert=0))
    s4 = Station(s3.cw, s5.ccw, n4, StationCfg(s=4, n=8, ring=ring, vert=0))
    s5 = Station(s4.cw, s6.ccw, n5, StationCfg(s=5, n=8, ring=ring, vert=0))
    s6 = Station(s5.cw, s7.ccw, n6, StationCfg(s=6, n=8, ring=ring, vert=0))
    s7 = Station(s6.cw, s0.ccw, n7, StationCfg(s=7, n=8, ring=ring, vert=0))
    return s0.ni, s1.ni, s2.ni, s3.ni, s4.ni, s5.ni, s6.ni, s7.ni


@ac.module
def VRing(n0: NiIn, n1: NiIn, n2: NiIn, n3: NiIn, n4: NiIn, n5: NiIn, ring: ac.u3) -> tuple[NiOut, NiOut, NiOut, NiOut, NiOut, NiOut]:
    # PRM-TOPO-001: a vertical ring, 6 stations
    s0 = Station(s5.cw, s1.ccw, n0, StationCfg(s=0, n=6, ring=ring, vert=1))
    s1 = Station(s0.cw, s2.ccw, n1, StationCfg(s=1, n=6, ring=ring, vert=1))
    s2 = Station(s1.cw, s3.ccw, n2, StationCfg(s=2, n=6, ring=ring, vert=1))
    s3 = Station(s2.cw, s4.ccw, n3, StationCfg(s=3, n=6, ring=ring, vert=1))
    s4 = Station(s3.cw, s5.ccw, n4, StationCfg(s=4, n=6, ring=ring, vert=1))
    s5 = Station(s4.cw, s0.ccw, n5, StationCfg(s=5, n=6, ring=ring, vert=1))
    return s0.ni, s1.ni, s2.ni, s3.ni, s4.ni, s5.ni
