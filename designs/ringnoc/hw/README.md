# `designs/ringnoc/hw/` — the implementation

The pyCircuit 6 source of [`ARCH-REF-001`](../ndf/10-architecture/topology.md)'s
one-die reference instance, written from [`../ndf/`](../ndf/README.md) and held
to the cycle-level model ([`../model/`](../model/README.md)) cycle for cycle
([`D-0007`](../ndf/decisions/D-0007.md)). `hdl/scripts/gen-rtl.sh --design
ringnoc` emits it as `ringnoc_top`.

| File | What it is | Clauses |
| --- | --- | --- |
| [`station.py`](station.py) | the cross station and its node interface: the hop registers of both directions, the inject and eject queues, ejection with the E-tag's reservations, injection with the I-tag, and the route a pushed flit takes | ARCH-XS-001, ARCH-HOP-001, XS-NOBUF-001, XS-INJ-001, XS-PRI-001, XS-EJ-001, XS-SIM-001, TAG-I-001, TAG-E-001, RTE-DIR-001, RTE-XY-001, IO-NI-001, IO-FLIT-001 |
| [`bridge.py`](bridge.py) | RBRG-L1: two turns, each a transfer buffer between one ring's eject channel and the other's inject channel; no reserve and no SWAP | RBR-L1-001, DLK-L1-001 |
| [`rings.py`](rings.py) | the two ring kinds, 8 and 6 stations, wired into full rings | ARCH-RING-001, ARCH-HOP-001 |
| [`ringnoc_top.py`](ringnoc_top.py) | the instance: 2 horizontal and 4 vertical rings, 8 bridges, 24 node interfaces as the top's two ports | ARCH-REF-001, ARCH-MESH-001, ARCH-PLACE-001, IO-NI-001 |
| [`ringnoc_params.py`](ringnoc_params.py) | the numbers, each citing its clause; host Python the tests and the surface map read, never captured | PRM-*, ARCH-REF-001, IO-OUT-001 |

**What the source is not.** It is the reference instance, not the family: the
depths, widths and thresholds are constants, and half rings, `H > 1`, `Er > 1`
and the two-die network (RBRG-L2, SWAP, the die link) are not implemented
(D-0007). A station learns its place — index, ring, ring length — from constant
inputs that synthesis folds, because the pinned pyCircuit rejects a module's
static parameters in expressions. `rings.py` and the top were written out once
by a short script and are maintained by hand.

**The surface.** The top has two ports besides `clk` and `rst`: `ni_in`, one
`{push, flit, take}` per agent, and `ni_out`, one `{ready, ej_valid, ej_flit}`
per agent, agent 0 in the most significant bits, the first field of each most
significant. A flit is `dst[523:518]`, `src[517:512]`, `payload[511:0]`, an
address being a 3-bit ring id and a 3-bit station. The agent numbering is the
model's and is written out in `ringnoc_top.py`'s docstring.

**How it was checked.** `pytest designs/ringnoc/tests` — the surface map, the
source's structure, every lockstep replay of the model and the short VER-OUT-001
campaigns ([`../tests/README.md`](../tests/README.md)).

**The layout.** The instance does not place and route flat. Its clock tree over
every flip-flop came out 24 buffers deep, and hold could not be repaired
([`D-0009`](../ndf/decisions/D-0009.md)). So it is laid out hierarchically. Each
ring kind is a hardened block with its own clock tree: `ac_rings_VRing`, placed
four times, and `ac_rings_HRing`, placed twice. A top holds the eight bridges and
reads the blocks' abstracts. [`pnr/harden.sh`](pnr/harden.sh) `VRing|HRing` takes
one block from the generated netlist to its abstract. Its configuration, SDC and
pin regions are in [`../pnr/VRing/`](../pnr/VRing/) and
[`../pnr/HRing/`](../pnr/HRing/). Each block's node interfaces sit on the edge
that faces their neighbour in the mesh. [`../pnr/config.mk`](../pnr/config.mk) is
the flat layout, which the flow's `pnr` stage still reads.
