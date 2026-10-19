# `designs/xiangshan/hw/` — the design this tree projects

Vendored hardware source for XiangShan Kunminghu, plus the one hand-written file
that turns it into a gate. Generated files never land here;
`designs/xiangshan/build/` is where a flow stage writes.

| Path | What it is | Whose |
| --- | --- | --- |
| `xiangshan/` | Git submodule for [OpenXiangShan/XiangShan][xs] at **`a355c552`** (branch `kunminghu-v3`, 2026-09-01) — the commit the measurement of record was taken at | upstream |
| `xiangshan/rocket-chip/` + `cde/` | Nested, at `a2df1a42` / `52768c97`. Carried because [`CFG-PREC-001`](../ndf/10-architecture/configuration.md) rests on cde's `++` precedence rule and a reader should be able to open the line | upstream |
| `xiangshan/XSCache/` | Nested, at `e491e177` — CoupledL2's `L2Param`, which [`MEM-L2-001`](../ndf/20-behavior/memory.md) and the default-column gate read | upstream |
| `xiangshan/difftest/` | Nested, at `45638f51` — the co-simulation harness [`VER-DIFF-001`](../ndf/50-verification/acceptance.md) names | upstream |
| `xiangshan/ready-to-run/` | Nested, at `e884041b` — the **prebuilt** NEMU golden model ([`VER-MODEL-001`](../ndf/50-verification/model.md)) and upstream's own bare-metal images, 45 MB of binaries | upstream |
| [`xs_params.py`](xs_params.py) | The reader: parses the Chisel above at import and exposes the configuration of record and the case-class defaults, so the surface map can compare each against the clause that states it | ours |
| [`elaborate.sh`](elaborate.sh) | Upstream's `make verilog` with the pinned toolchain: `XSTop` at `MinimalConfig` to `build/rtl/`, measured | ours |
| [`sim/emu.sh`](sim/emu.sh) | Upstream's `make sim-verilog` + `make -C difftest emu`, capped and measured: the DiffTest simulator, and one program run on it | ours |
| [`syn/`](syn/gen-sources.sh) | `synth`'s source hook: elaborates if needed, derives the memory inventory (macros per D-0008, stubs per D-0010) and the fakeram views, and writes the one-file source set `pnr/config.mk` reads | ours |

**The SoC is in there.** `XSTop` is the tapeout-side top and `SimTop` the
simulation one; [`ARCH-TOP-001`](../ndf/10-architecture/topology.md) and
[`SOC-SIM-001`](../ndf/30-interfaces/soc.md) are which is which and which the
measurement used. Nothing about this design's SoC is written in this repository,
because upstream ships it.

Nothing generated is here.

**For reading**, four nested submodules are enough — the ones a clause cites:

```sh
git submodule update --init designs/xiangshan/hw/xiangshan
git -C designs/xiangshan/hw/xiangshan submodule update --init \
    rocket-chip XSCache difftest ready-to-run
git -C designs/xiangshan/hw/xiangshan/rocket-chip submodule update --init cde
.githooks/protect-submodule.sh designs/xiangshan/hw/xiangshan
```

**For elaborating**, every nested submodule upstream's `make init` fetches —
`utility`, `yunsuan`, `ChiselAIA`, `ChiselIOPMP`, `rocket-chip/hardfloat`,
`XSCache/OpenNCB` as well — because `build.mill` compiles all of them. All are
pinned by the XiangShan commit itself, so this is no new pin:

```sh
git -C designs/xiangshan/hw/xiangshan submodule update --init --recursive
```

## Elaborating it (TODO #120, Q-003 reading 2)

```sh
hdl/scripts/chisel-toolchain.sh install            # once per host; see toolchains/README.md
designs/xiangshan/hw/elaborate.sh                  # -> designs/xiangshan/build/rtl/
```

[`elaborate.sh`](elaborate.sh) is upstream's `make verilog` — `top.TopMain`
with its release arguments, the tapeout-side `XSTop` with no difftest, perf
prints or debug databases — spelled out so that the JDK, Mill and firtool are
the pinned ones and the command is on record. It refuses a tree that is off the
pin or modified, runs inside a systemd scope with a `MemoryMax`, and writes
`elaborate.tsv` beside the Verilog: wall time, the scope's anonymous-memory
peak, every tool version and the exact command.

Measured 2026-10-05 on the local host, `MinimalConfig`, pin `a355c552`, JVM heap
10 GiB: **299 s wall, 15.38 GiB anonymous peak** (Mill, the forked elaborator
and firtool together), 1,805 files, 2.13 M lines. [`CON-HOST-001`](../ndf/40-constraints/constraints.md)'s
29.6 GiB is `SimTop` with difftest under upstream's 40 GiB heap; the tapeout
top under a smaller heap costs half. The Scala compile before it, once per
checkout: 151 s, 5.0 GiB.

What the elaboration does not do: build a simulator (`SimTop`, Verilator,
45 GiB — `rtlsim`, [`Q-006`](../ndf/open/Q-006.md)). That is the next section.

## The simulator (TODO #120i, Q-006)

```sh
designs/xiangshan/hw/sim/emu.sh build                  # SimTop + difftest -> build/sim/xs/build/emu
designs/xiangshan/hw/sim/emu.sh run --image <bin> --diff   # one program, NEMU at every commit
designs/xiangshan/sim/verif/verify_isa.sh --design xiangshan   # the corpus against NEMU
```

[`sim/emu.sh`](sim/emu.sh) is upstream's `make sim-verilog` then `make -C
difftest emu`, spelled out the way `elaborate.sh` spells out `make verilog`:
`top.XiangShanSim` with `--enable-difftest`, the Makefile's two `sed`s over
the output, then Verilator and g++ at
[`CON-HOST-001`](../ndf/40-constraints/constraints.md)'s `OPT_FAST=-O1 -j3`,
each step in its own capped systemd scope (36 GiB, then 48 GiB), measured into
`build.tsv`. `NOOP_HOME` is the design's build root, so nothing is written
into the vendored tree. `run` exits 0/1/2/3 for a good trap, a bad trap or
divergence, a cycle limit, and a model that died; `classify` is that reading
alone, and `tests/test_emu_classify.py` holds it.

**Not run yet.** By the user's choice (2026-10-06) the 45 GiB build waits
until after GDS, so it never shares the host with `synth` and `pnr`; binding it
into the flow's `rtlsim`/`conform-rtl`/`isa` rows is TODO #120m. The build also
needs every nested submodule (§ Elaborating), plus the `xiangshan.test`
sources' own dependencies, which the tapeout-side elaboration never compiled.

## What this repository can and cannot do with it

**Can: elaborate it**, above. **Has not yet: simulated it.** The drivers are
written (§ The simulator); the 45 GiB build runs after GDS
([`Q-006`](../ndf/open/Q-006.md), TODO #120m).

**Can: read it, on every run.** [`xs_params.py`](xs_params.py) parses the
sources and the surface map holds every parameter clause against what it finds:

```sh
python3 designs/xiangshan/hw/xs_params.py          # every value, as parsed
scripts/ndf_surface.py --map designs/xiangshan/tests/data/ndf_rtl_surface.yaml \
                       --ndf designs/xiangshan/ndf --format tsv
scripts/flow.sh --design xiangshan --to params
```

41 comparisons, all agreeing. They are expected to stay that way: a divergence
means a clause and the Chisel it projects have come apart, not that a finding
needs recording ([`VER-PARAM-001`](../ndf/50-verification/acceptance.md)).

## The reader parses; it never transcribes

`xs_params.py` holds **no parameter values**. Every constant is the result of a
lookup into the vendored source, and `designs/xiangshan/tests/test_ndf_surface.py`
asserts that structurally — an assignment of a literal to a compared constant
fails the suite. The reason is the one the surface map's header gives: a
transcribed number would make its row compare a clause against a copy of itself,
which agrees forever, including after a pin move that changed the design.

Two parsing rules earned their place and are worth knowing before editing it:

- **Scope every lookup to its owning block.** The same key name appears in
  several parameter classes. `coupledL2/L2Param.scala` is the case that proved
  it — `L1Param` declares `sets`/`ways` thirty lines above `L2Param`, and an
  unscoped read made the L2 16 KiB instead of 32.
- **Read the term that wins, not the one that reads best.** `MinimalConfig` sets
  `dcacheParametersOpt` twice, and cde's `++` gives the helper precedence over
  the `alter` block that carries the explanatory comment
  ([`CFG-PREC-001`](../ndf/10-architecture/configuration.md),
  [`Q-001`](../ndf/open/Q-001.md)).

## Moving the pin

A pin move is a change to this tree's inputs
([`CHR-SCOPE-002`](../ndf/00-charter/charter.md)) and gets a `NDF_changes.md`
entry **even when no clause moves**, because a clause that did not move may have
stopped being true. The gate is what tells you which: re-run `params` and read
the rows that went red.

[xs]: https://github.com/OpenXiangShan/XiangShan
