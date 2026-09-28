# Top-Level Architecture

The SoC, the tile and the core: what each contains, what crosses its boundary,
and the clock, hart and outward-bus contracts that hold for all of it. Projected
from the Chisel elaborated at `CONFIG=MinimalConfig` ([[CHR-SCOPE-003]]).

## The SoC {#ARCH-TOP-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=xiangshan:src/main/scala/top/Top.scala#L85,xiangshan:src/main/scala/top/Configs.scala#L78
     origin-status=paraphrase -->

`XSTop` MUST consist of exactly one tile wrapper, the last-level cache outside
it, and the SoC-side blocks the tile's interrupt and debug sinks are driven from:

```text ndf:normative
XSTileWrap       one per core         clock/reset wrapper, one tile inside
OpenLLC          4 MB, 8 ways, 4 banks    the CHI-side last-level cache
CLINT                                  machine timer and software interrupts
PLIC                                   external interrupt controller
debug module     JTAG-attached          halt/resume, abstract commands
```

The tile is [[ARCH-TILE-001]]; the last-level cache is [[MEM-LLC-001]]. Exactly
one tile is instantiated at the configuration of record ([[ARCH-HART-001]]), and
every parameter that sizes the tile is bound by the configuration rather than by
the SoC ([[CFG-SEL-001]]).

`XSTop` is not what the measurement ran on. The generator has two entry points —
`top.TopMain` for the tapeout-side top and `top.XiangShanSim` for the
simulation-side one — and the measured campaign used the second
([[SOC-SIM-001]], [[CHR-EVID-001]]). The difference is the SoC around the tile,
not the tile.

## The tile {#ARCH-TILE-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=xiangshan:src/main/scala/xiangshan/XSTile.scala#L34,xiangshan:src/main/scala/xiangshan/XSTile.scala#L39
     origin-status=paraphrase -->

`XSTile` MUST consist of exactly two children and nothing else:

```text ndf:normative
core     XSCore     XSTile.scala:39    frontend, backend, memory block
l2top    L2Top      XSTile.scala:40    L2 cache, bus error unit, interrupt sinks
```

Everything the core's memory block reaches outward goes through `l2top`: the
D-cache client ports, the I-cache node and, unless the page-table walker is in
software, the walker's port ([[MEM-L2-001]], [[MEM-TLB-001]]). The tile's
interrupt sinks — CLINT, PLIC, debug and NMI — are bound on `l2top` and buffered
into the memory block, so the core receives no interrupt that did not cross this
boundary ([[SOC-ABSENT-001]]).

The tile presents one outward bus. Which protocol that bus speaks is a
configuration choice and not a property of the tile ([[ARCH-NOC-001]]).

## The core {#ARCH-CORE-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=ARCH-TILE-001
     origin=xiangshan:src/main/scala/xiangshan/XSCore.scala#L77
     origin-status=interpretation -->

`XSCore` MUST consist of three blocks, and every clause in `20-behavior/` belongs
to exactly one of them:

```text ndf:normative
frontend     prediction, fetch, buffering, decode         20-behavior/frontend.md
backend      rename, dispatch, issue, execute, retire     20-behavior/backend.md
memBlock     load/store pipelines, queues, D-cache, TLB   20-behavior/memory.md
```

The frontend delivers decoded instructions to the backend through the instruction
buffer ([[FE-IBUF-001]], [[FE-DEC-001]]); the backend issues memory operations to
the memory block and receives their completions ([[MEM-LSU-001]]); the memory
block is where the tile's cache and translation ports originate
([[ARCH-TILE-001]]).

## One clock domain {#ARCH-CLK-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000
     origin=xiangshan:src/main/scala/xiangshan/XSTileWrap.scala#L37
     origin-status=interpretation -->

The tile MUST be described in a single clock domain, with reset distributed by
the wrapper that contains it. No clause in this tree may assume a clock-domain
crossing inside the tile, and therefore none may assume a synchronizer between
the frontend, the backend, the memory block or the L2.

This is a statement about the *description*, not about a physical
implementation: there is no floorplan, no clock tree and no operating point for
this design anywhere in this project, so the clause bounds what the clauses may
say rather than what silicon does ([[CON-NOSIGNOFF-001]], [[Q-004]]).

## One hart {#ARCH-HART-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000
     origin=xiangshan:Makefile#L51,xiangshan:src/main/scala/top/Configs.scala#L77
     origin-status=paraphrase -->

The design MUST present exactly one RISC-V hart. `MinimalConfig(n)` tabulates one
`XSCoreParameters` per core with `HartId = i`, and the configuration of record
takes `n = 1`; the generator's `NUM_CORES` is 1 to match.

No clause in this tree may assume a second hart, an inter-hart interrupt, or
hart-to-hart memory ordering ([[CHR-NG-001]], [[SOC-ABSENT-001]]). The parameter
is a declared exploration axis and not a hole ([[PRM-CORES-001]]): a multi-core
elaboration is a different design point, and every number this tree states was
measured at one core.

## The outward bus {#ARCH-NOC-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ARCH-TILE-001
     origin=xiangshan:Makefile#L52,xiangshan:src/main/scala/top/Configs.scala#L78
     origin-status=interpretation -->

The tile's outward bus MUST be read together with the issue string the generator
was given, because the two select different memory hierarchies:

```text ndf:normative
ISSUE = E.b        Makefile:52      the generator's default CHI revision
OpenLLC 4 MB       Configs.scala:78 reached because the configuration is CHI-side
memory_port        XSTile.scala:44  present only when CHI or L2 is absent
```

`XSTile` exposes an outward `memory_port` **only** when CHI and L2 are not both
present; with both present the tile's outward traffic leaves over CHI to the
last-level cache instead. The configuration of record has both, so a clause that
reasoned about this design over a TileLink memory port would be describing a
different elaboration ([[MEM-LLC-001]]).

What this tree does **not** state is which CHI revision the measured campaign
actually elaborated: `ISSUE` has a default and the campaign's record does not
name it among the strings it passed. [[Q-007]] holds that, and it is a question
about evidence rather than about the design.
