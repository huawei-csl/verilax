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

**The SoC is in there.** `XSTop` is the tapeout-side top and `SimTop` the
simulation one; [`ARCH-TOP-001`](../ndf/10-architecture/topology.md) and
[`SOC-SIM-001`](../ndf/30-interfaces/soc.md) are which is which and which the
measurement used. Nothing about this design's SoC is written in this repository,
because upstream ships it.

Two things are deliberately absent. The remaining nested submodules upstream's
own `make init` fetches — `hardfloat`, `OpenNCB`, `utility`, `yunsuan`,
`ChiselAIA`, `ChiselIOPMP` — are **declared, not fetched**: no clause cites one,
and they cost bandwidth for nothing until something elaborates. And nothing
generated is here.

```sh
git submodule update --init designs/xiangshan/hw/xiangshan
git -C designs/xiangshan/hw/xiangshan submodule update --init \
    rocket-chip XSCache difftest ready-to-run
git -C designs/xiangshan/hw/xiangshan/rocket-chip submodule update --init cde
.githooks/protect-submodule.sh designs/xiangshan/hw/xiangshan
```

## What this repository can and cannot do with it

**Cannot: build any of it.** Elaborating the Chisel needs Mill 0.12.17, Scala
2.13.17, Chisel 7.13.0 and firtool 1.149.0; building the simulator needs that
plus Verilator and 45 GiB. None of it is here. That is
[`Q-003`](../ndf/open/Q-003.md), and vendoring did not touch it —
[`D-0006`](../ndf/decisions/D-0006.md) says so in as many words.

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
