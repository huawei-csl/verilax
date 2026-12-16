# Toolchains

`toolchains/` pins the external tools the hardware flow depends on, as git
submodules. It will grow into a more formal toolchain packaging and integration
area over time.

## Current Contents

| Path | Purpose |
| --- | --- |
| `pycircuit6/` | Git submodule for pyCircuit 6 (PTO-ISA): the hardware language and its compiler, which every pyCircuit design uses — see below (pyCircuit 4 is retired) |
| `openroad/` | Git submodule for OpenROAD-flow-scripts (RTL→GDS) and the ASAP7 PDK — see below |
| `spire/` | Git submodule for Spire HDL: a Python RTL DSL with ABC/mockturtle logic optimisation built in, the second front end beside pyCircuit (TODO #168; the toolchain so far, no design yet) — see below |
| *(none)* — eqy | Not a submodule: YosysHQ's equivalence checker, built host-locally against ORFS's yosys for the `diff-equiv` stage — see below |
| *(none)* — Chisel | Not a submodule: JDK, Mill and firtool at pinned versions, installed host-locally by [`hdl/scripts/chisel-toolchain.sh`](../hdl/scripts/chisel-toolchain.sh) — see below |
| *(none)* — Bluespec | Not a submodule: B-Lang-org's open-source `bsc` at a pinned release, installed host-locally by [`hdl/scripts/bsc-toolchain.sh`](../hdl/scripts/bsc-toolchain.sh), for the `h264` baseline — see below |

The submodules are not populated by a plain `git clone`. Fetch them with:

```sh
git submodule update --init toolchains/pycircuit6 toolchains/openroad
```

**In a git worktree** (`scripts/wt.sh new`) the submodules stay uninitialised,
and that is fine: `hdl/scripts/toolchains.sh`, which `scripts/flow.sh` and every
`hdl/scripts/*.sh` source, resolves `PYCIRCUIT_ROOT` (`toolchains/pycircuit6`),
`OPENROAD_ROOT`, `ORFS_DIR` and `SPIRE_ROOT` to the checkout's own
`toolchains/<name>` when it is populated and to the main checkout's otherwise.
The tools are only read, so one built compiler and one ORFS serve every
worktree. A run's provenance records the path and revision
it used next to the gitlink, so a main checkout whose submodule has moved off
the pin shows up in the report. An explicit `PYCIRCUIT_ROOT` / `ORFS_DIR` still
wins.

`--init` without a path is also fine, but do **not** add `--recursive`: ORFS
keeps its compilers as nested submodules and this repository deliberately leaves
them uninitialized (see [`openroad/`](#openroad--the-physical-flow) below).

**Neither is needed to read, lint or test a specification.** The NDF trees, the
linter and the golden models run on a Python venv alone; only generating RTL and
taking it to a netlist needs anything under this directory. What that costs is
an LLVM/MLIR prefix — 22.1.8 for pyCircuit 6 — below.

## One pyCircuit, and the retired one

Every pyCircuit design here is written in pyCircuit 6 and names its root
Module in its manifest:

```yaml
rtl:
  module: Fir6Top        # the root @ac.module in rtl.entry
```

(`rtl.pycircuit: 6`, which said so while pyCircuit 4 sat beside it, is still
accepted and means nothing more; `4` is refused.) `hdl/scripts/gen-rtl.sh`,
`gen-backends.sh` and `hdl/verif/verify_rtl.py` (check-pycc) are the one route;
`deps` probes the toolchain of a design that names an `rtl.module`, and a run's
record names it (`pycircuit_root`, `pycircuit_pin`). `<top>.ir` links to
`<top>.ac`, the linked design both backends lower, which is harness.yaml's `ir`.
`PYCIRCUIT6_ROOT`, the variable's name while two pyCircuits were pinned, is
still read when `PYCIRCUIT_ROOT` is unset.

pyCircuit 6 source cannot read its reset, so a clause about a port *while*
reset is asserted — before the edge that resets the state — cannot be met in
the design. `rtl.in-reset: <port>=<value> ...` names such ports and the
generated wrapper (`hdl/scripts/pyc_export.py --in-reset`) holds each at its
value while `rst` is high, one 2:1 mux a port; `rv32i` is the user.
Without it the wrapper is wiring only.

**pyCircuit 4 is retired.** Its JIT frontend (`CycleAwareDomain`) and `pycc`
backend were what this repository's designs were first written in; every one
has been ported. Its last pin, `1afc298a` on the fork's `pnr` branch, is kept as
the tag [`legacy/pyc4-pnr`][pyc4tag] on `huawei-csl/pyCircuit`. A design that
still needs the pyCircuit 4 frontend for its own purposes — the design kept in
its own clone records its unit tests with pyc4's `CycleAwareTb` and proves its
port against its pyc4 source — pins it itself, in its own repository.

[pyc4tag]: https://github.com/huawei-csl/pyCircuit/tree/legacy/pyc4-pnr

## `pycircuit6/` — pyCircuit 6, the hardware language and its compiler

`pycircuit6/` pins [`PTO-ISA/pyCircuit`][pyc] — pyCircuit 6 — on the
`huawei-csl` fork: upstream `main` at `24fa898` plus this repository's own
commits on top (listed below). It replaced pyCircuit 4 (a Python JIT frontend
and the `pycc` backend; retired, see above): a design is now *captured* — parsed, never run — compiled one source file per
published unit, linked into one verified design, and emitted to C++ or Verilog
from that one artifact. Every pyCircuit design here is written in it
(`designs/fir/hw/` is the worked example).

The pin is also the default the bootstrap resolves. `PYCIRCUIT_ROOT` overrides
it, on purpose: pointing the flows at another checkout is how a candidate
pyCircuit gets measured without moving the pin.

### This repository's commits on the pin

| Commit | What | Why it is here |
| --- | --- | --- |
| `c27f4af` `fix(verilog): primitives elaborate under yosys with SYNTHESIS defined` | `include/verilog/*.v` | every primitive declared `input tri1`, which neither yosys frontend reads, so physical RTL could not be synthesised at all |
| `2e6d093` `fix(verilog): dff/dffe synthesis branch without a function call` | `include/verilog/dff{,e}.v` | yosys left `next_q()`'s result undriven in a clocked process: 186 `check` problems on fir |
| `02b9b93` `fix(verilog): no register initial value under SYNTHESIS` | `include/verilog/dff{,e}.v` | an `initial` became an init attribute the mapped flop lacks, a different start state to LEC |
| `b1cefee` `feat(state): declarations without an initializer have no reset` | frontend, MLIR, both emitters, primitives | `name: T` with no `= value` is a register with no reset (was the old fork's `pyc.no_reset`); fir10ghz D-0028/D-0029, rv32i's register file |
| `21cd3c3` `fix(verilog): refuse to emit a net with more than one driver` | Verilog emitter | the old fork's guarantee (F13), now a hard check in the emitter |
| `54cfeb4` `test(source): int Table lanes and identity slices` | tests | the old fork's `vec()`/`trunc` fixes, shown to hold in the new language |
| `f0f1bec` `feat(driver): per-pass IR dump on compile and link` | driver, docs | the old fork's per-pass IR dump: `--dump-pass-ir DIR` on `pycircuit compile`/`link` |
| `0d3acba` `fix(budgets): raise the fixed analysis budgets about x1024` | 16 files under `compiler/` | pyCircuit 6 bounds its source analyses with compile-time constants; the transaction state analysis's 1 Mi units cover the whole linked package, which one 64-entry reservation station of the design in its own clone exceeds at `link` (TODO #159c). Fork-local: upstream rules out raising limits as their fix, so it is not a PR candidate. fir, fir10ghz and rv32i emit byte-identical Verilog across it |
| `3cb1e43` `fix(budgets): HardwareSourceCheckLimits.maxWorkUnits 1 Gi -> 16 Gi` | `HardwareAnalysis.h` | the same package-wide budget, once more: with the clone's tile free list as 1 792 registers (a Table write lowers to a whole-table update, TODO #159c), its top passes 1 Gi in the sampled wiring writers phase at `link`. Fork-local, as above; fir, fir10ghz and rv32i emit byte-identical Verilog across it |

The pin is branch `pyc6` on `huawei-csl/pyCircuit` (pushed 2026-11-13, TODO #159d;
`0d3acba` pushed 2026-11-15, `3cb1e43` 2026-11-26, both TODO #159c),
so a fresh clone and the cluster can check it out.

**Upstream PRs, prepared and not submitted** (TODO #159d). Two of the commits
above are rebased, each alone, onto `PTO-ISA/pyCircuit` `main` at `ccbd637`
(#409, 12 commits past the pin's base), as local branches in this submodule's
module store:

| Branch | From | Adapted for upstream | Checked |
| --- | --- | --- | --- |
| `pr/reset-less-state` (`6aef327`) | `b1cefee` | hardware-state materialization moved to `Conversion/GFIRToHWIR/LowerTransactions.cpp`; the new original-source proof in `ACIRToGFIR/RouteTransactions.cpp` compares the whole attribute dictionary, so `gfir.state` now carries `ac.no_reset` too; `dff.v`/`dffe.v` keep upstream's `next_q()` form, which already reads `pyc_no_reset` | built; `Source/state-no-reset.test` passes |
| `pr/single-driver-check` (`b18300b`) | `21cd3c3` | none — applies as is | built; `Source/rule-sequential-writes.test` passes |

Both were checked by running the test's own RUN line by hand: `PYC_BUILD_TESTING=ON`
needs GTest, which this host does not have, so the full lit suite was not run.
Neither branch is pushed. Before a PR is opened, push it to `huawei-csl` and run the
suite where GTest exists.

### The route `hdl/scripts/gen-rtl.sh` takes

```
pycircuit compile   one unit per file of the entry's import closure, dependency order
pycircuit link      the closure at rtl.module            -> <build>/<top>.ac
pycircuit emit      --target verilog --rtl-mode physical -> <build>/<top>.pyc/verilog/
pyc_export.py       a <top> wrapper: clk, rst, each result Struct field
sv2v -DSYNTHESIS    all of it, primitives included      -> <build>/<top>.v (Verilog-2005)
```

`--rtl-mode physical` is the clock-edge export; the default (managed) RTL is
a host simulation lifecycle with phase/commit ports, not hardware. sv2v is
there because pyCircuit emits SystemVerilog (packages, packed-struct ports,
type-parameterised primitives) and the downstream tools — yosys's own
frontend, ORFS, eqy, the gate-level legs — read Verilog; flattening once keeps
every one of them reading what it always read.

### Building it

Like `openroad/`, this submodule is source only — the compiler is build output
and nothing tracks it. Build it in the checkout the flow will use (the install
step needs `patchelf`; the conda prefix below can carry it):

```sh
export PATH=$MLIR_PREFIX/bin:$PATH LLVM_CONFIG=$MLIR_PREFIX/bin/llvm-config
PYC_BUILD_TESTING=OFF CMAKE_BUILD_PARALLEL_LEVEL=16 \
CC=$MLIR_PREFIX/bin/clang CXX=$MLIR_PREFIX/bin/clang++ \
PYC_PYTHON_EXECUTABLE=$MLIR_PREFIX/bin/python3 \
    bash toolchains/pycircuit6/tools/pyc build
# -> toolchains/pycircuit6/.pycircuit_out/toolchain/install/bin/pycircuit
```

About a minute on this host. The installed tools find `libLLVM.so.22.1` beside
themselves and the C++ runtime through their RPATH, so nothing has to be on
`LD_LIBRARY_PATH` afterwards. `gen-rtl.sh` warns when the checkout's HEAD is
not the gitlink, because the compiler installs its own capture package and a
checkout moved after the build is a pair nothing tests.

If CMake stops with `The link interface of target "LLVMSupport" contains:
ZLIB::ZLIB`, the prefix ships only `libz.so.1` and FindZLIB misses it. Seed the
cache before `pyc build`, which keeps it across its own configure:

```sh
mkdir -p toolchains/pycircuit6/.pycircuit_out/toolchain/build
printf 'ZLIB_LIBRARY:FILEPATH=%s\nZLIB_INCLUDE_DIR:PATH=/usr/include\n' "$MLIR_PREFIX/lib/libz.so.1" \
    > toolchains/pycircuit6/.pycircuit_out/toolchain/build/CMakeCache.txt
```

`sv2v` is a host prerequisite like verilator: a single static binary from
[its releases][sv2v] on `PATH` (or `SV2V=` in `hdl/scripts/local.env`).

### Verifying the pyCircuit pin

```sh
git submodule update --init toolchains/pycircuit6
hdl/scripts/gen-rtl.sh --check      # compile -> link -> physical RTL -> sv2v -> yosys elaboration
.venv/bin/python -m pytest -q designs/fir/tests
```

Elaboration is the cheap check: it proves the compiler and the sources agree
and that the netlist is well formed. The design's own suite is the one that
says the netlist computes what the NDF says.

[pyc]: https://github.com/PTO-ISA/pyCircuit
[sv2v]: https://github.com/zachjs/sv2v/releases

### `MLIR_PREFIX` for pyCircuit 6 — LLVM/MLIR 22.1.8

**Most work in this repository does not need this.** An LLVM/MLIR prefix is a
**build-time** dependency of pyCircuit and nothing else — no flow stage reads
one at run time. You need one when the compiler has never been built in this
checkout, or when the pin moves.

It must be **22.1.8** exactly (`toolchains/pycircuit6/toolchains/llvm.lock.json`;
the build refuses anything else). conda-forge packages it, with a matching
clang, cmake and ninja:

```sh
conda create -p <prefix> -c conda-forge 'mlir==22.1.8' 'llvmdev==22.1.8' clangxx 'cmake>=3.25' ninja patchelf 'python=3.12'
<prefix>/bin/llvm-config --version     # 22.1.8
```

Put it anywhere outside the repository (it is ~2 GB of third-party binaries)
and point `MLIR_PREFIX` at it. The command above is linux-64; check before
assuming another platform has the same packages.

## `openroad/` — the physical flow

`openroad/` pins [`The-OpenROAD-Project/OpenROAD-flow-scripts`][orfs] (ORFS) at
tag **`26Q2`** = commit `036d1062`. It is the RTL→GDS half of the hardware
flow whose front half lives in `hdl/`: `gen-rtl.sh` emits a design's Verilog
under `hdl/build/<design>/`, ORFS takes it to a floorplan.

Two things it is worth being explicit about, because both cost real time when
rediscovered:

**The PDK is inside it.** ASAP7 ships with ORFS at
`openroad/flow/platforms/asap7/` — LEF, GDS, liberty, tech rules, the lot.
There is no separate PDK submodule or download step. One inherited trap: the
liberty files are shipped **gzipped** (`*.lib.gz`). yosys reads those
transparently, `abc` does not, and it fails with a misleading *"Can't open ABC
output file"* naming the temp dir rather than the unreadable input. Decompress
before any explicit `abc -liberty`.

**It carries no binaries, and we do not build them.** ORFS keeps its
`tools/install/` gitignored and its compilers as nested submodules
(`tools/OpenROAD`, `tools/yosys`, …) — those are deliberately left
**uninitialized** here, so `git submodule update --init` on this repository
stays cheap and no `sudo`-requiring source build is implied. Point the flow at
existing binaries instead, via the git-ignored `hdl/scripts/local.env`:

```sh
export OPENROAD_EXE=/path/to/OpenROAD/bin/openroad
export OPENSTA_EXE=/path/to/OpenROAD/bin/sta
export YOSYS_EXE=/path/to/yosys/bin/yosys
export KLAYOUT_CMD=/path/to/klayout          # 0.28.x; ORFS's PATH fallback may find a newer one
```

Without those, ORFS looks under `openroad/tools/install/` and reports the tool
as "not found or not executable" (`flow/Makefile`). A binary whose RUNPATH was
baked against a since-moved Python prefix instead dies mid-stage with **exit
127** — that is a lost `libpython`, not a flow bug; repair the installation
rather than rebuilding it.

Build outputs are not committed, here or anywhere else in this repository. ORFS
writes into `flow/{logs,objects,reports,results}`, all four gitignored
upstream; a run can also be redirected wholesale with `WORK_HOME` — which is
also how to keep this submodule's work tree clean, since the superproject
otherwise reports it as modified with untracked content.

### Verifying the pin

ORFS ships its own reference designs; the ASAP7 `gcd` one takes the whole flow
RTL→GDS in well under a minute and is the cheapest proof that the submodule,
the PDK and the external binaries agree:

```sh
. hdl/scripts/local.env                       # OPENROAD_EXE, YOSYS_EXE, …
make -C toolchains/openroad/flow \
     DESIGN_CONFIG=./designs/asap7/gcd/config.mk \
     WORK_HOME=/tmp/orfs-smoke
```

Verified 2026-08-17 at ORFS `26Q2` with openroad `26Q1-2938-g0e2d771c5e`,
yosys 0.63 and KLayout 0.28.12: all 19 substages exit 0 through `6_1_merge`
(the KLayout GDS merge, historically the fragile one), 31 s of tool time,
**4189 MB** peak RSS in detailed routing, `6_final.gds` written, 0 DRC
violations. Timing is *not* clean — `wns max -16.49` ps against ORFS's
own 310 ps default clock — and that is the upstream reference's own
characteristic, not a symptom of this vendoring.

[orfs]: https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts

## `spire/` — Spire HDL, a second front end

`spire/` pins [`huawei-csl/spire-hdl`][spire] at **`393b434`**: upstream
`main` at `9e0cd85` (2026-09-09, "Bump version to 0.4.0"; upstream has no tags,
and `main` had not moved by 2026-12-14) plus this repository's two commits on
top, on branches `verilax/reset-style` and `verilax/register-reset-keep`, the
second stacked on the first (below). Spire is an embedded Python RTL DSL: a design subclasses
`Component`, assigns with `<<=`, and lowers to a flat netlist and an AIG, which
ABC and mockturtle can optimise inside the generator before it emits Verilog.
It has a cycle-accurate Python simulator and AIG equivalence checking, but no
C++ model and no preserved hierarchy.

It is a second front end a design can be written in beside pyCircuit (TODO
#168). `toolchains.sh` resolves it and one script installs and checks it. A
design declares a Spire source as a `rtl-spire:` block in its `design.yaml`,
beside the pyCircuit `rtl:` block, and `scripts/flow.sh --design <name> --hdl
spire` builds that variant through the whole flow into `<build>/spire/`, its
record and report kept there ([`docs/ndf-harness`](../docs/ndf-harness/README.md)
D-0030):

- `deps` runs `spire-toolchain.sh check` in place of the pyCircuit probe;
- `rtl` runs `hdl/scripts/spire_export.py` under Spire's venv: it imports the
  block's `entry`, instantiates its `module` and emits it as the design's top
  with the clock and the reset style `reset:` names (`sync|async [active-low]
  [port=<name>]`, a `spire.Reset`) — one flat Verilog module, no IR on disk, no
  wrapper, no sv2v — then the same multi-driver gate and yosys elaboration as a
  pyCircuit design;
- `impl-gate`, `backends` and `check-pycc` are `n/a`, derived: they exist only
  for a pyCircuit source (there is no C++ model, and nothing a dataflow design
  runs needs one);
- every other stage — Verilator simulation, conformance, coverage, synth, LEC,
  pnr, signoff, power — runs on Spire's Verilog unchanged;
- the run record names Spire's checkout, revision and pin in pyCircuit's place.

**Hierarchy.** Spire inlines every sub-component, so a design comes out as one
module and `lec` has one proof to make. A design that needs its blocks kept as
modules writes them as `spire_hier.block(Component, "<module>")`
([`hdl/scripts/spire_hier.py`](../hdl/scripts/spire_hier.py)): the component
itself in simulation, a black-box instance when `spire_export.py` emits, and the
module emitted once beside the top. `hdl/scripts/spire_hier_eq.sh` proves the
hierarchical emission equal to the flat one from reset. h264 is the first
design to use it ([`designs/h264/hw-spire/`](../designs/h264/hw-spire/README.md)).

fir is the first design with one: [`designs/fir/hw-spire/`](../designs/fir/hw-spire/README.md).
Before it, the FIR comparison [`designs/fir/experiments/spire/`](../designs/fir/experiments/spire/README.md)
(TODO #158) measured Spire from a script the flow did not run, and found it no
better than pyCircuit on the same circuit.

```sh
git submodule update --init toolchains/spire
hdl/scripts/spire-toolchain.sh install     # venv + pinned deps, then check
hdl/scripts/spire-toolchain.sh check       # the pins, read back, and a smoke counter
hdl/scripts/spire-toolchain.sh python my_design.py   # Spire's interpreter, Spire on its path
eval "$(hdl/scripts/spire-toolchain.sh env)"         # SPIRE_ROOT, SPIRE_PYTHON, SPIRE_PYTHONPATH
```

**What it resolves.** `hdl/scripts/toolchains.sh` sets `SPIRE_ROOT` the way it
sets the pyCircuits: the checkout's own `toolchains/spire` when populated, the
main checkout's otherwise, an explicit value always. `SPIRE_VENV` defaults to
`${XDG_DATA_HOME:-~/.local/share}/verilax/spire-venv`, outside the repository
and shared by every worktree. `SPIRE_PYTHON` is that venv's interpreter.

**Spire needs a venv of its own.** It needs Python ≥ 3.12 and exact pins of two
native-wheel packages (`pyosys==0.58`, `aigverse==0.0.24`), so it never uses
the shared `.venv`. `install` builds the venv from the base interpreter (not
from whichever venv leads `PATH`). It then installs the `==` lines of the
checkout's own `requirements.txt`, binary wheels only (`--only-binary=:all:`),
so nothing is compiled and no sdist's build code runs. A pin move that changes
those lines changes what is installed and checked, with no edit here.

**Spire itself is not installed into the venv.** Every caller runs with
`PYTHONPATH=$SPIRE_ROOT/src`, which wins over site-packages. A `pip install -e`
would bind the venv to the one checkout it ran in, and a worktree's own
`toolchains/spire`, or a candidate named by `SPIRE_ROOT`, would then silently
import the main checkout's.

**What `check` refuses.**

- a checkout whose HEAD is not the gitlink. When `SPIRE_ROOT` was set by the
  caller, this is a warning instead: that is how a candidate Spire is measured
  without moving the pin.
- an interpreter older than 3.12.
- any `==` pin not what is installed, and a wheel that installed but will not
  import.
- a `spire` imported from anywhere but `$SPIRE_ROOT/src`.

It then elaborates an 8-bit counter with pyCircuit's reset (`Reset.sync()`:
synchronous, active high, `rst`) and simulates it. Five enabled cycles count to 5 and three disabled ones hold
it. A bare assertion leaves it at 5, and the next edge clears it. It then emits
Verilog, checks that the reset is outside the sensitivity list, and has the
flow's yosys (`YOSYS_EXE`, from `hdl/scripts/local.env`) read it through
`hierarchy -check; proc; check -assert`. A pin without the configurable reset
fails here: `9e0cd85` cannot import `Reset`. Beside the counter the smoke design
holds a register outside the reset that synthesis must keep (`reset=False,
keep=True`): it must count on through the reset and be emitted in a `(* keep *)`
clock-only block, so a pin without the register options fails here too
(`a55e665`: "unexpected keyword argument 'reset'", shown 2026-12-14). Each refusal was shown to fire on 2026-12-08: the shared
`.venv` as the interpreter, `aigverse` 0.0.23, the checkout one commit off the
pin.
A fresh `install` takes about 4 s on this host.

### This repository's commits on the pin

| Commit | What | Why it is here |
| --- | --- | --- |
| `a55e665` `feat(reset): configurable reset style — sync or async, either polarity, any port name` | `src/spire/reset.py` (new), the emitter, component IO, simulator, AIGER export, both FIFO primitives, both testbench generators, design_db; `testing/test_reset_style.py`; docs | Spire 0.4.0 emitted only an asynchronous, active-high `rst` and reserved the name `rst` for it (problem P-0011). The NDF trees here specify their resets: fir and fir10ghz synchronous and active high, rv32i asynchronous assertion and active-low `rst_ni` (its Q-009). pyCircuit can only produce the first. A configurable reset lets one Spire design be emitted with pyCircuit's reset, for a like-for-like comparison, and with what rv32i's spec asks for (TODO #168d). |
| `393b434` `feat(register): per-register options — reset=False (out of the reset) and keep=True (synthesis keeps the flop)` | `Register(..., reset=False, keep=False)`, the emitter's three kinds of always block, simulator, AIGER export; `testing/test_register_options.py`; docs | fir10ghz's 113 ps RTL depends on two things Spire could not say (TODO #168g). Its data and coefficient registers have no reset (D-0028, D-0029: a synchronous reset's gate was ~12 ps of every accumulate path). And it copies one value into several registers on purpose, each driving part of a fan-out (the enable copies, D-0019/D-0031; the `c_shift` and sign copies): pyCircuit keeps each copy in a module whose hierarchy ORFS keeps, but a flat Spire module has no hierarchy, and yosys's `opt_merge` folds flip-flops with the same input, even with `(* keep *)` on the `reg` (measured). `(* keep *)` on the `always` process stops it, since yosys carries a process's attributes onto the flip-flops it infers. |

`with_reset=` takes a `spire.Reset` wherever it took `True`:

```python
Reset()                                     # always @(posedge clk or posedge rst)    if (rst)     — True, 0.4.0's
Reset.sync()                                # always @(posedge clk)                   if (rst)     — pyCircuit's
Reset.asynchronous(active_low=True)         # always @(posedge clk or negedge rst_n)  if (!rst_n)
Reset.sync(active_low=True, name="rst_ni")
```

The simulator follows the kind: an asynchronous assertion loads the init values
at once, and a synchronous one at the next edge. Only `clk` and the style's port name
are reserved, so a design whose reset is `rst_ni` may have a data port called
`rst`. The AIGER export keys its latch reset mux on the asserted level. It has
no asynchronous latch, so it exports an asynchronous reset in its synchronous
form, as 0.4.0 did.

How it was checked:

- Spire's own suite: 948 passed, 31 of them new. Three tests in
  `design_db/test_s3_sim_harness.py` fail at `9e0cd85` without the change, and
  fail the same way with it.
- Each style's emitted RTL is replayed under Verilator 5.044 against the Python
  simulator's trace, with a reset asserted mid-run to tell the kinds apart. A
  mutant, a synchronous design emitted with an asynchronous sensitivity list, is
  caught.
- Default output is byte-identical to `9e0cd85`: Verilog, AIGER, the replay
  testbench, both FIFOs, and the FIR experiment's `cs`, `plain` and `arith`
  variants.

Per register (`393b434`):

```python
Register(UInt(18), reset=False)            # clock-only always block, no init, no reset gate
Register(Bool(), init=0, keep=True)        # a (* keep *) always block of its own, reset arm and all
Register(Bool(), reset=False, keep=True)   # both
```

A `reset=False` register loads its next state at every edge, reset held or not,
in the simulator as in the RTL; the simulator and the AIGER export start it at
0, the RTL at X. A design using neither option emits exactly what it did before:
fir's flow variant and the FIR experiment's variants are byte-identical at
`a55e665` and `393b434`. Spire's suite: 969 passed (21 new: emission per
reset style, the refusals, simulator semantics, an AIGER round trip, yosys
keeping four kept copies and merging four plain ones into one, the RTL replayed
under Verilator per style, and a mutant the replay catches); the same three
`test_s3_sim_harness.py` failures as at `9e0cd85`.

The branch `verilax/reset-style` is pushed to the fork `renzoandri/spire-hdl`
and offered upstream as [huawei-csl/spire-hdl#14][spire-pr14] (opened
2026-12-08; upstream's CI passed); `verilax/register-reset-keep`, stacked on it,
as [huawei-csl/spire-hdl#15][spire-pr15] (opened 2026-12-14). Upstream serves
each commit through its pull request's ref, so `.gitmodules` keeps the upstream
URL and a fresh clone fetches `393b434` from there (checked 2026-12-14). If the requests are merged, the pin can move to
the merge commit on upstream `main`. If it is closed unmerged, upstream still
keeps the request's ref, but the fork is then the branch's real home and
`.gitmodules` should name it.

The FIR experiment (#158) still uses its workaround: the reset muxed into each
next state and the port renamed after emission. That keeps its recorded result
reproducible, and its variants emit byte-identical Verilog at both pins. fir's
flow variant, `designs/fir/hw-spire/`, is the first user of the new style: its
manifest says `reset: sync`, and its registers are plain `Register(init=0)`.

[spire]: https://github.com/huawei-csl/spire-hdl
[spire-pr14]: https://github.com/huawei-csl/spire-hdl/pull/14
[spire-pr15]: https://github.com/huawei-csl/spire-hdl/pull/15

## Chisel — for a vendored Chisel design (XiangShan)

Elaborating `designs/xiangshan/hw/xiangshan` needs a JVM toolchain this
directory does not carry as a submodule, because none of it is source: Temurin
JDK 21.0.12.1+1, Mill 0.12.17, firtool 1.149.0, and the Scala 2.13.17 /
Chisel 7.13.0 jars Mill resolves from XiangShan's own `build.mill` (TODO #120,
Q-003 reading 2). One script installs and checks all of it:

```sh
hdl/scripts/chisel-toolchain.sh install                                 # ~400 MB download, sha-pinned
hdl/scripts/chisel-toolchain.sh prefetch designs/xiangshan/hw/xiangshan  # Scala + Chisel into its coursier cache
hdl/scripts/chisel-toolchain.sh check designs/xiangshan/hw/xiangshan     # every pin, read back
```

It installs under `${XDG_DATA_HOME:-~/.local/share}/verilax/chisel`
(`CHISEL_PREFIX` overrides), outside the repository, so every worktree shares
one copy and nothing large can be staged. Each download is checked against a
pinned sha256 (sha1 for Mill, which is all Maven Central publishes), and `check`
refuses a firtool whose `--version` is not exactly 1.149.0 — this host has a
1.75.0 on `PATH` for another core, which is the trap Q-003 names — and a build
that resolves any Scala or Chisel other than the pinned ones, or a Chisel whose
own `BuildInfo` names another firtool. `env` prints the `JAVA_HOME` / `PATH` /
`COURSIER_CACHE` an elaboration runs under, with this prefix first.

## Bluespec — for the `h264` baseline (MIT's decoder)

`designs/h264/hw/upstream/` is MIT CSAIL's H.264 decoder in Bluespec
SystemVerilog, the baseline `h264` is measured beside. It compiles with
B-Lang-org's open-source compiler (BSD-3-Clause), release 2026.07.1, taken as
the prebuilt tarball for the host's distribution and checked against the
SHA-256 GitHub records for it — a source build would need GHC and a Haskell
package set nothing here carries:

```sh
hdl/scripts/bsc-toolchain.sh install      # ~27 MB download, sha-pinned (ubuntu-24.04, ubuntu-22.04, rockylinux-9.8)
hdl/scripts/bsc-toolchain.sh check        # `bsc -v` must report 2026.07.1
hdl/scripts/bsc-toolchain.sh run bsc ...  # with BLUESPECDIR and PATH set
designs/h264/hw/baseline/build.sh all     # the patched sources -> Verilog and Bluesim
```

It installs under `${XDG_DATA_HOME:-~/.local/share}/verilax/bsc` (`BSC_PREFIX`
overrides). The 2007 sources needed four classes of change for today's compiler,
each a patch in [`designs/h264/hw/baseline/patches/`](../designs/h264/hw/baseline/patches/)
with its reason at its head; the vendored files are not edited.

## eqy — the differential gate's prover

The `diff-equiv` stage ([`scripts/diff_equiv.py`](../scripts/diff_equiv.py)) runs
[eqy](https://github.com/YosysHQ/eqy), YosysHQ's equivalence checker, on a pair of
SystemVerilog sources that yosys's slang front end reads. Neither is a submodule:
the yosys is the one ORFS builds (`YOSYS_EXE`, which loads the `slang` plugin), and
eqy is a Python launcher plus three yosys plugins that must be compiled against
that same yosys. Build it at the tag that matches the yosys version, outside the
repository:

```sh
Y=$(dirname "$YOSYS_EXE")                          # yosys 0.63 here, so eqy v0.63
git clone --branch v0.63 https://github.com/YosysHQ/eqy.git ~/.local/share/eqy/src
make -C ~/.local/share/eqy/src YOSYS_CONFIG=$Y/yosys-config
make -C ~/.local/share/eqy/src install PREFIX=$HOME/.local/share/eqy YOSYS_CONFIG=$Y/yosys-config
export EQY=$HOME/.local/share/eqy/bin/eqy          # in hdl/scripts/local.env
```

`make -C ~/.local/share/eqy/src/examples/simple` runs its ten examples; all pass
with ORFS's yosys 0.63. A yosys without the slang plugin, or a different version
from the one eqy was compiled against, makes the stage report ERROR rather than
compare anything. The script puts `YOSYS_EXE`'s directory first on `PATH` for eqy,
whose partition step calls a bare `yosys`.

## The PULP benchmark suite — design sources, fetched by allow-list

Not a toolchain but the same pattern: `hdl/scripts/pulp-suite.sh` fetches the
prepared designs of the PULP benchmark suite (pulp-platform/eda-benchmarks,
release v0.2.2) that this repository projects as NDF trees — `serial-link`,
`cvfpu-fma`, `ibex`, `cv32e40p` — into
`${XDG_DATA_HOME:-~/.local/share}/verilax/pulp-suite` (`PULP_SUITE_ROOT`
overrides), outside the repository, shared by every worktree.

```sh
hdl/scripts/pulp-suite.sh fetch          # download, check the archive's sha256, extract the allowed members
hdl/scripts/pulp-suite.sh check ibex     # the extracted tree against its pinned content digest
hdl/scripts/pulp-suite.sh where ibex     # .../pulp-benchmarks-v0.2.2/ibex
```

The release archive bundles every design of the suite, and one of them may not
be read here (`.agents/clean-room-sources.txt`). So the script hands `tar` the
allowed members by name, never unpacks the archive whole, and deletes it once
they are out; `scripts/tests/test_pulp_suite.py` fails if an allowed name, or
the script itself, matches a clean-room ban. Each extracted directory is pinned
by a digest of its content, so `check` refuses a tree edited by hand. Nothing
is vendored: the testbench data carries GPL-with-exception firmware and CC test
material, and the RTL is about 1 500 files (`THIRD_PARTY_LICENSES` §2).

**The suite's own testbenches** run under the simulators the suite pins, which
the same script installs into `${XDG_DATA_HOME:-~/.local/share}/verilax/verilator`
(`PULP_SIM_ROOT` overrides), beside — never instead of — the Verilator on `PATH`:

```sh
hdl/scripts/pulp-suite.sh simulator cvfpu-fma   # the suite's tools/install-verilator.sh, run from a copy
hdl/scripts/pulp-suite.sh deps                  # Z3 4.13.3 (PyPI) and MPFR, GMP, libelf (conda-forge)
hdl/scripts/pulp-suite.sh testbench cvfpu-fma   # the suite's `make verilator`, in a copy of the package
```

Two pins are source builds with clang-18 (`ea338be9` for Serial Link and Ibex,
`08bbef72` for CVFPU, about ten minutes each); CV32E40P's is the PyPI package
`verilator==5.48.0` in a venv. That package's `verilator-cli` runs whatever
`verilator` comes first on `PATH`; the suite's runner puts its own first, so
call it through `testbench`, not by hand. `testbench` runs in
`<suite root>/runs/<design>`, because the suite's runner writes `build/` and
`logs/` beside the sources and the content digest would then refuse them; it
prints one line per case and fails if any case did. `--reuse` skips the build.

## Future Scope

Expected future additions include:

- packaged compiler/runtime drops
- version and provenance manifests
- reproducible environment definitions
- install/bootstrap wrappers for contributor environments

Do not use this directory as a scratch area. If a helper becomes part of the
documented workflow, give it a stable path here and document it in this file.
