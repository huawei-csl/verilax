# The Configuration of Record

Which XiangShan this tree describes, how a configuration is selected, how the
composition resolves when two terms set the same key, and the three parameter
sets in this project that all answer to the name.

## The pin {#CFG-PIN-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002
     origin=soc-workspace:hw/vendor/AGENTS.md#L30,xiangshan:src/main/scala/top/Configs.scala#L77
     origin-status=verbatim -->

Every `origin=` in this tree that names an `xiangshan:` path MUST be resolved at:

```text ndf:normative
revision    a355c552              commit a355c5525a87981a89f50020ef4ddba8a29884df
branch      kunminghu-v3          there is no master branch at this upstream
dated       2026-09-01
checkout    shallow, 11 nested    rocket-chip, cde, hardfloat, XSCache, OpenNCB,
                                  difftest, utility, yunsuan, ChiselAIA, ChiselIOPMP,
                                  ready-to-run
```

The checkout is the SoC workspace's, not this repository's ([[D-0003]],
[`../../hw/README.md`](../hw/README.md)). A clause citing an `xiangshan:` path is
citing this revision of it; a pin move MUST be treated as a change to this
tree's inputs, recorded in `NDF_changes.md`, and MUST NOT be applied by editing
a clause's number without re-reading the source ([[CHR-SCOPE-002]]).

Two facts about the pin are worth stating because they falsify readings that were
current before it was taken. There is **no `master` branch** at this upstream, so
a citation to one names nothing. And the build is `build.mill` with Mill 0.12.17,
not the `build.sc` a reader of older documentation would look for.

## Selecting a configuration {#CFG-SEL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-003
     origin=xiangshan:Makefile#L50,xiangshan:src/main/scala/top/Configs.scala#L77
     origin-status=verbatim -->

The configuration MUST be named explicitly on every generator invocation and
quoted beside every number derived from one:

```text ndf:normative
CONFIG ?= DefaultConfig     Makefile:50    the generator's default — NOT this design
CONFIG = MinimalConfig      Configs.scala:77  the configuration of record
SIM_TOP = SimTop            Makefile:37    the simulation top the measurement used
SIMTOP  = top.XiangShanSim  Makefile:40    the generator main that emits it
FPGATOP = top.TopMain       Makefile:39    the tapeout-side main, not used here
```

The default matters more than a default usually does. `DefaultConfig` is the full
Kunminghu core, and it differs from the configuration of record at nearly every
number this tree states ([[CFG-DIVERGE-001]]). A command that omits `CONFIG=`
therefore does not produce a slightly different machine — it produces the other
one, silently, and the resulting figure would be attributed to this tree's
clauses by anyone reading only the design name ([[CON-IPC-001]]).

## Composition precedence {#CFG-PREC-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=CFG-SEL-001
     origin=xiangshan:rocket-chip/cde/cde/src/chipsalliance/rocketchip/config.scala#L118,xiangshan:src/main/scala/top/Configs.scala#L78
     origin-status=interpretation -->

A parameter's value MUST be read under cde's precedence rule and not from the
first assignment a reader meets in the file:

```text ndf:normative
a orElse b        config.scala:119   settings in 'a' overrule settings in 'b'
a ++ b            config.scala:127   defined as a.orElse(b)
a ++ b ++ c ++ d  left-associative   precedence runs a > b > c > d
```

`MinimalConfig` is written as four terms in that order:

```text ndf:normative
1  OpenLLCConfig("4MB", ways = 8, banks = 4)            Configs.scala:78
2  L2CacheConfig("128KB", inclusive = true, banks = 1)  Configs.scala:79
3  WithNKBL1D(32, ways = 4)                             Configs.scala:80
4  new BaseConfig(n).alter(...)                         Configs.scala:81
```

So term 3 overrules term 4 for any key both set. The keys both set are not
hypothetical: term 4's `alter` block assigns `dcacheParametersOpt`, and so does
term 3 ([[MEM-DC-002]]). A reader who took the D-cache from the `alter` block —
which is where every other core parameter in this configuration is written, and
which carries an explanatory comment — would take the losing value.

This clause states the rule, not the outcome. What the elaboration actually built
has not been read out of a netlist by anything in this project, and [[Q-001]]
holds that gap rather than this clause closing it.

## Two parameter sets, one name {#CFG-DIVERGE-001}
<!-- ndf: kind=info layer=L1 status=draft since=0.1
     origin=xiangshan:src/main/scala/xiangshan/Parameters.scala#L114,xiangshan:src/main/scala/top/Configs.scala#L103
     origin-status=interpretation -->

Two parameter sets answer to the name XiangShan, and they agree on the pipeline
widths and on almost nothing else. Stating the spread is the single most useful
thing this tree does for a reader, because the name alone selects neither:

```text ndf:normative
                          MinimalConfig   pin defaults
decode / rename width     8               8
reorder buffer entries    48              352
rename buffer entries     96              352
issue queue depth         10              20
integer physical regs     64              224
virtual load queue        24              120
load queue RAR            24              96
store queue entries       32              128
store buffer entries      4               16
fetch block bytes         32              64
L1 instruction cache KB   16              64
L1 data cache KB          32              64
L2 cache KB               128             32
fetch target queue        8               64
instruction buffer        24              48
```

The first column is the configuration of record ([[CHR-SCOPE-003]]); the second
is the value the same parameter carries before any configuration overrides it.
**Both columns are read out of the vendored Chisel on every flow run** — neither
is transcribed here, and `designs/xiangshan/hw/xs_params.py` is the reader
([[VER-PARAM-001]]). A pin move that changes either turns a row red.

The spread is the point. A reorder buffer of 48 against 352 is not a variant of
one machine, it is two; and a reader handed a number with no configuration
string beside it has been handed an unidentified machine ([[CFG-SEL-001]],
[[CON-IPC-001]]).

**Two rows of the second column are weaker than the other thirteen, and say so
here rather than in a footnote a reader may miss.** `RobSize` and its neighbours
are `XSCoreParameters` fields with case-class defaults that a configuration
overrides one at a time, so for those the second column is both "what the source
declares" and "what `DefaultConfig` elaborates". The two cache capacities are
not: the L1 data cache is always set through `WithNKBL1D` and the L2 always
through `L2CacheConfig`, so what appears in the second column for them — 64 KiB
from `DCacheParameters`' own 128 sets by 8 ways, 32 KiB from `L2Param`'s 128 sets
by 4 ways — is a case-class default **no configuration in this project elaborates
bare**. What `DefaultConfig` itself composes is different again: 64 KiB of L1
data cache, **2 MiB** of L2 and **32 MiB** of last-level cache
([[PRM-L1D-001]], [[PRM-L2-001]], [[PRM-LLC-001]] carry those, and
`xs_params.py` reads them too).

This clause is `kind=info` on purpose. It states what is the case across two
readings of one pinned source; it does not require anything of either, and
choosing between them is [[D-0001]]'s work.
