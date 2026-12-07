# `designs/h264/hw/` — the vendored design

The H.264 baseline decoder published by the Computation Structures Group at MIT
CSAIL, in Bluespec SystemVerilog. This design *is* these sources; the NDF tree
beside them describes what they are and generates nothing.

| Path | What it is |
| --- | --- |
| [`upstream/release/`](upstream/release/) | the 53 `.bsv` files of the archive's `release` directory, unmodified, each under the MIT licence it carries. `mkH264.bsv` is the top module |
| [`upstream/readme.txt`](upstream/readme.txt) | upstream's own readme: what is and is not implemented, how it was built, and its warning about the reference model |
| [`fetch-upstream.sh`](fetch-upstream.sh) | fetches the published archive, checks it against the pinned SHA-256 and unpacks it under the build root — for the parts that are **not** vendored |

**The pin** is the archive `h264.tgz` with SHA-256
`3ee753648026ef96302de113833d4c13b82da8f5f455f4785f89d6320e4c6d63`, fetched
2026-12-07. There is no upstream repository and so no commit to name.

**Not vendored**, deliberately: the archive's `test/` directory. It holds sample
video streams whose terms of redistribution are not stated, and a copy of a
standards body's reference decoder that is not under the MIT licence. One editor
backup file in `release/` is also left out.

**Not here yet:** a Bluespec compiler. Upstream built with the 2007 commercial
release and says later ones "may or may not build a functional version"; nothing
in this repository has compiled these sources, and until something does there is
no Verilog for any flow stage to read ([`Q-001`](../ndf/open/Q-001.md)).
