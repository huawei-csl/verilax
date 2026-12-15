"""Parameters of the ringnoc reference instance, each quoted from the clause that owns it.

`designs/ringnoc/ndf/` is ground truth. Every number below names its clause, so a
reader can check it against the tree without reading the hardware source, and
`designs/ringnoc/tests/data/ndf_rtl_surface.yaml` reads it back against the clause
on every run (the `params` stage).

Host Python, never captured: pyCircuit admits only literal constants in a
captured file, so station.py and bridge.py repeat the few they need with the same
citation, and `designs/ringnoc/tests/test_ringnoc_structure.py` holds the copies
to the numbers here.

Written for `scripts/ndf2rtl.py`'s gate from `designs/ringnoc/ndf/`. Committed
source, not a build artifact: nothing in the flow regenerates this file, and
`scripts/flow.sh --design ringnoc impl-gate` is the stage that re-measures it.
"""

from __future__ import annotations

# PRM-TOPO-001 / ARCH-REF-001: the rings
RH = 2              # horizontal rings
RV = 4              # vertical rings
NH = 8              # stations per horizontal ring
NV = 6              # stations per vertical ring
H = 1               # PRM-HOP-001: register stages per hop
DIES = 1            # PRM-DIES-001

# ARCH-REF-001 / ARCH-MESH-001: one RBRG-L1 per crossing, and the agents
BRIDGES = RH * RV
REQUESTERS = 16     # on the vertical rings
RESPONDERS = 8      # on the horizontal rings
AGENTS = REQUESTERS + RESPONDERS

# PRM-FLIT-001 / IO-FLIT-001: the flit at a node interface
PAYLOAD_W = 512
ADDR_W = 6          # ring (3 bits, 6 rings) and station (3 bits, at most 8)
FLIT_W = PAYLOAD_W + 2 * ADDR_W

# PRM-QD-001, PRM-BRG-001, PRM-THR-001
QI = 4              # inject queue depth
QE = 4              # eject queue depth
ER = 1              # E-tag reservations per eject queue and direction
BB = 4              # RBRG-L1 transfer buffer per turn
TI = 1              # I-tag threshold, cycles

# IO-OUT-001: the most requests a requester keeps outstanding on this instance;
# kept by the agents (the test harness), never by the network
KOUT = 5
