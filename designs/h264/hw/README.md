# `designs/h264/hw/` — the implementation, and the baseline beside it

**The implementation** is written from [`../ndf/`](../ndf/README.md) alone
([`D-0002`](../ndf/decisions/D-0002.md)) in Spire HDL, under
[`../hw-spire/`](../hw-spire/README.md) ([`D-0009`](../ndf/decisions/D-0009.md)).
The pyCircuit `rtl:` block `design.yaml` still declares, rooted here at
`h264_top.py`, is not written.

**The baseline** is the H.264 baseline decoder published by the Computation
Structures Group at MIT CSAIL, in Bluespec SystemVerilog, vendored unmodified.
It is not this design: it is what this design's area, energy and rate are to be
measured beside, and a second transcription of the standard's tables that the
tree is checked against ([`VER-TAB-001`](../ndf/50-verification/acceptance.md)).

| Path | What it is |
| --- | --- |
| [`upstream/release/`](upstream/release/) | the 53 `.bsv` files of the archive's `release` directory, unmodified, each under the MIT licence it carries. `mkH264.bsv` is its top module |
| [`upstream/readme.txt`](upstream/readme.txt) | upstream's own readme: what is and is not implemented, how it was built, and its warning about the reference model |
| [`baseline/`](baseline/README.md) | the patches today's open-source `bsc` needs, the fixes to upstream's faults, `build.sh`, which applies them to a copy and compiles it to Verilog, Bluesim and (the Verilog) Verilator, and `sim.py`, which holds it to the golden model and states the subset it decodes |
| [`fetch-upstream.sh`](fetch-upstream.sh) | fetches the published archive, checks it against the pinned SHA-256 and unpacks it under the build root — for the parts that are **not** vendored |

**The pin** is the archive `h264.tgz` with SHA-256
`3ee753648026ef96302de113833d4c13b82da8f5f455f4785f89d6320e4c6d63`, fetched
2026-12-07. There is no upstream repository and so no commit to name.

**Not vendored**, deliberately: the archive's `test/` directory. It holds sample
video streams whose terms of redistribution are not stated, and a copy of a
standards body's reference decoder that is not under the MIT licence. One editor
backup file in `release/` is also left out.

**Compiled** with the open-source `bsc` 2026.07.1
([`hdl/scripts/bsc-toolchain.sh`](../../../hdl/scripts/bsc-toolchain.sh)) after
four classes of patch, none of which changes a value
([`baseline/`](baseline/README.md)). Upstream built with the 2007 commercial
release and says later ones "may or may not build a functional version": that it
compiles says nothing yet about whether it decodes ([`Q-002`](../ndf/open/Q-002.md)).
