# Toolchains

`toolchains/` pins the external tools the hardware flow depends on, as git
submodules. It will grow into a more formal toolchain packaging and integration
area over time.

## Current Contents

| Path | Purpose |
| --- | --- |
| `pycircuit6/` | Git submodule for pyCircuit 6 (PTO-ISA): the hardware language and its compiler, which every ported design uses — see below |
| `pycircuit/` | Git submodule for pyCircuit 4: the hardware DSL frontend and the `pycc` backend, kept for designs not yet ported — see below |
| `openroad/` | Git submodule for OpenROAD-flow-scripts (RTL→GDS) and the ASAP7 PDK — see below |
| `spire/` | Git submodule for Spire HDL: a Python RTL DSL with ABC/mockturtle logic optimisation built in, the second front end beside pyCircuit (TODO #168; the toolchain so far, no design yet) — see below |
| *(none)* — Chisel | Not a submodule: JDK, Mill and firtool at pinned versions, installed host-locally by [`hdl/scripts/chisel-toolchain.sh`](../hdl/scripts/chisel-toolchain.sh) — see below |

The submodules are not populated by a plain `git clone`. Fetch them with:

```sh
git submodule update --init toolchains/pycircuit6 toolchains/pycircuit toolchains/openroad
```

**In a git worktree** (`scripts/wt.sh new`) the submodules stay uninitialised,
and that is fine: `hdl/scripts/toolchains.sh`, which `scripts/flow.sh` and every
`hdl/scripts/*.sh` source, resolves `PYCIRCUIT6_ROOT`, `PYCIRCUIT_ROOT`, `OPENROAD_ROOT`,
`ORFS_DIR` and `SPIRE_ROOT` to the checkout's own `toolchains/<name>` when it is populated and to
the main checkout's otherwise. The tools are only read, so one built compiler per pyCircuit and
one ORFS serve every worktree. A run's provenance records the path and revision
it used next to the gitlink, so a main checkout whose submodule has moved off
the pin shows up in the report. An explicit `PYCIRCUIT_ROOT` / `ORFS_DIR` still
wins.

`--init` without a path is also fine, but do **not** add `--recursive`: ORFS
keeps its compilers as nested submodules and this repository deliberately leaves
them uninitialized (see [`openroad/`](#openroad--the-physical-flow) below).

**Neither is needed to read, lint or test a specification.** The NDF trees, the
linter and the golden models run on a Python venv alone; only generating RTL and
taking it to a netlist needs anything under this directory. What that costs is
an LLVM/MLIR prefix — 22.1.8 for pyCircuit 6, 19.1.7 for 4 — below.

## Two pyCircuits, one per design

pyCircuit 6 (PTO-ISA) rewrote the language and the compiler: the JIT frontend,
`CycleAwareDomain` and `pycc` are gone, so a design moves by being ported, not
by moving a pin. Until every design has moved (TODO #152), both are pinned and
built side by side, and each design says which one it is written in:

```yaml
rtl:
  module: Fir6Top        # the root @ac.module; required for 6
  pycircuit: 6           # toolchains/pycircuit6; unset means 4
```

`hdl/scripts/gen-rtl.sh`, `gen-backends.sh` and `hdl/verif/verify_rtl.py`
(check-pycc) are the pyCircuit 6 route. Each hands a pyCircuit 4 design to the
old route, kept whole beside it: `gen-rtl-pyc4.sh`, `gen-backends-pyc4.sh`,
`hdl/verif/pyc4/`. `deps` probes the toolchain of the design it runs, and a
run's record names it (`pycircuit_version`, `pycircuit_root`, `pycircuit_pin`).
Both routes leave `<top>.ir`, a link to the IR both backends lower —
`<top>.ac` under 6, `<top>.mlir` under 4 — which is harness.yaml's `ir`.

pyCircuit 6 source cannot read its reset, so a clause about a port *while*
reset is asserted — before the edge that resets the state — cannot be met in
the design. `rtl.in-reset: <port>=<value> ...` names such ports and the
generated wrapper (`hdl/scripts/pyc_export.py --in-reset`) holds each at its
value while `rst` is high, one 2:1 mux a port; `rv32i` is the user (TODO #159a).
Without it the wrapper is wiring only.

Once no design is on 4, the `*-pyc4` files, `hdl/verif/pyc4/` and
`toolchains/pycircuit` go, and `PYCIRCUIT6_ROOT` can take the plain name.

## `pycircuit6/` — pyCircuit 6, the hardware language and its compiler

`pycircuit6/` pins [`PTO-ISA/pyCircuit`][pyc] — pyCircuit 6 — on the
`huawei-csl` fork: upstream `main` at `24fa898` plus this repository's own
commits on top (listed below). `pycircuit/` beside it is the older pyCircuit
(a Python JIT frontend and the `pycc` backend). Upstream replaced both: a
design is now *captured* — parsed, never run — compiled one source file per
published unit, linked into one verified design, and emitted to C++ or Verilog
from that one artifact. `fir` and `rv32i` are written in it (`designs/fir/hw/`
is the worked example); the designs not yet ported stay on `pycircuit/` — see
"Two pyCircuits, one per design" above.

The pin is also the default the bootstrap resolves. `PYCIRCUIT6_ROOT` overrides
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

## `pycircuit/` — pyCircuit 4, the frontend and `pycc` (designs not yet ported)

`pycircuit/` pins [`huawei-csl/pyCircuit`][pyc] at commit **`6986756`** (branch
`pnr`). It is where the whole hardware path starts: the Python DSL that a
design's `rtl/` is written in — [`../designs/fir/hw/`](../designs/fir/hw/README.md)
is the worked example here — and `pycc`, which lowers the MLIR that DSL emits to
either C++ or Verilog.

It is also the default the bootstrap resolves. `PYCIRCUIT_ROOT` overrides it, on
purpose: pointing the flows at another checkout is how a candidate pyCircuit
change gets tested against a design.

### What the pin is

`6986756` is the fork's `main` (`51e404b`, today identical to the original
[`hengliao1972/pyCircuit`][pyc-upstream] `main`) plus the two commits that make a
register written through several guarded writes come out with **one** driver
instead of N:

| Commit | Layer | Rebuild? |
| --- | --- | --- |
| `6d93c97` `fix(frontend): chain guarded register writes into one driver` | `compiler/frontend/pycircuit/hw.py`, 70 lines of Python | no |
| `6986756` `fix(verilog): refuse to emit multi-driver nets instead of name-sorting them` | `compiler/mlir/{lib/Emit,include,tools}` | **yes** |

Without the first one, a register written under several mutually exclusive
guards emits one driver per guard rather than one driver in total. Every guard
but the last is then dead, in the **C++ backend as well as in Verilog**, so the
netlist and the simulator both stop implementing the design — and they stop
agreeing with each other in the same way, which is what makes the failure hard
to see from either side alone. The pattern shows up wherever a free list or a
multi-cycle unit updates a register from several arms; on a large design that is
hundreds of multiply-driven nets carrying thousands of redundant drivers.

An earlier pin carried the same two fixes on the older `84b4028` base, but lived
on a branch that existed in only one clone and nobody else could fetch. `pnr` is
pushed, so the External Dependency Contract is satisfiable now.

The base change was not free. `51e404b` added a guard in `pycircuit/dsl.py`
refusing a `trunc` whose width is not narrower than its input, which makes a
no-op truncation an error rather than a silent identity. Since `pyc.add`,
`pyc.sub` and `pyc.mul` all return an operand's width and never widen, code that
defensively truncated to the operand width has to stop doing so, or route the
call through a helper that truncates only when there is something to remove.
[`../designs/fir/hw/widths.py`](../designs/fir/hw/widths.py) is where that rule
is written down on this side, along with the matching case for `sext`.

The halves still cannot be mixed. `51e404b` widened `pyc.mux`'s assembly format,
so a `pycc` built from this base rejects MLIR from a pre-`51e404b` frontend with
`error: expected ','`, and the reverse pairing fails the same way. Build `pycc`
from the pinned checkout, as below.

### It carries no binaries

Like `openroad/`, this submodule is source only — `pycc` is not committed
anywhere and is not built by `git submodule update`. Build it from **this**
checkout, because the frontend stamps the MLIR with `pyc.*` metadata that only a
matching `pycc` consumes, and a mismatched pair is a configuration nothing
detects:

```sh
export LLVM_DIR=$MLIR_PREFIX/lib/cmake/llvm MLIR_DIR=$MLIR_PREFIX/lib/cmake/mlir
bash toolchains/pycircuit/flows/scripts/pyc build
# -> toolchains/pycircuit/.pycircuit_out/toolchain/install/bin/pycc
```

`MLIR_PREFIX` is an LLVM/MLIR **19.1.7** prefix —
[`mlir19/`](#mlir19--only-if-you-are-building-pycc) below is how to get one, and
why you probably do not need to. `hdl/scripts/gen-rtl.sh` checks all of this up
front and points at `PYCC` / `MLIR_PREFIX` / the git-ignored
`hdl/scripts/local.env` for hosts that reuse an existing binary.

The build ends with a warning it does not treat as an error, and a `pycc` that
cannot start:

```text
pyc unresolved runtime dependencies: libLLVM.so.19.1
```

`file(GET_RUNTIME_DEPENDENCIES)` searches only the binary's own RUNPATH
(`$ORIGIN/../lib`), so it warns instead of staging the nine libraries the
loader wants. Finish the install by hardlinking them in, resolving each soname
to its real file:

```sh
LIB=toolchains/pycircuit/.pycircuit_out/toolchain/install/lib
for so in libLLVM.so.19.1 libstdc++.so.6 libgcc_s.so.1 libxml2.so.16 \
          libz.so.1 libzstd.so.1 libicuuc.so.78 libicudata.so.78 libiconv.so.2; do
    ln -f "$(readlink -f "$MLIR_PREFIX/lib/$so")" "$LIB/$so"
done
env -u LD_LIBRARY_PATH ldd "$LIB/../bin/pycc" | grep 'not found'   # expect nothing
```

Hardlinks, so this costs no disk, and `pycc` then needs neither `MLIR_PREFIX`
nor `LD_LIBRARY_PATH` at run time — which is what makes the built toolchain
self-contained enough for `flow.sh` to shell out to without a wrapper.

One useful consequence of how the two fixes split: `6d93c97 → 6986756` touches
only `compiler/mlir/`, so a `pycc` built at `6d93c97` pairs correctly with the
pin's frontend. It simply lacks the emitter's own refusal to write a
multi-driver netlist — which `hdl/scripts/gen-rtl.sh` gates on independently.

### Verifying the pyCircuit pin

```sh
git submodule update --init toolchains/pycircuit
hdl/scripts/gen-rtl.sh --check      # Python -> MLIR -> Verilog -> yosys elaboration
```

Elaboration is the cheap check: it proves the frontend and `pycc` are a matched
pair and that the emitted Verilog is well-formed, including the per-module
driver check that must report **0** multiply-driven nets. It does not prove the
hardware is right — comparing both backends against a Python reference model is
what does that, and it is a design's own conformance run rather than a property
of this pin.

[pyc]: https://github.com/huawei-csl/pyCircuit
[pyc-upstream]: https://github.com/hengliao1972/pyCircuit
### `mlir19/` — only if you are building `pycc`

**Most work in this repository does not need this.** `pycc`, once built, carries
the nine libraries it loads in its own `install/lib` (above) and starts with
`MLIR_PREFIX` unset. An LLVM/MLIR prefix is a **build-time** dependency of
`pycc` and nothing else — no flow stage reads one at run time.

You need one when:

- `pycc` has never been built in this checkout (it is build output: neither this
  repository nor the pyCircuit submodule tracks it, so a fresh clone has none), or
- the pyCircuit pin moves and `pycc` has to be rebuilt against the new frontend.

You do not need one to lint or query an NDF tree, to run a design's golden model
or its `rv32i`/`cva6-ara` tests, or to read anything here.

### Installing one

It must be **19.1.7** — `pycc` links `libLLVM.so.19.1`, and the frontend and
`pycc` are a matched pair in both directions. conda-forge packages exactly that,
which is where the prefix this was developed against came from:

```sh
conda create -p toolchains/mlir19 -c conda-forge mlir=19.1.7 cmake ninja zlib zstd
```

`toolchains/mlir19/` is the location `hdl/scripts/local.env` looks in, and it is
gitignored — 1.7 GB of third-party binaries is not this repository's to track.
Any other location works too; export `MLIR_PREFIX` at it yourself. What a `pycc`
build consumes is `lib/cmake/{llvm,mlir}` and the static MLIR libraries, so the
check that the prefix is usable is:

```sh
toolchains/mlir19/bin/llvm-config --version     # 19.1.7
ls toolchains/mlir19/lib/cmake/mlir             # MLIRConfig.cmake, …
```

Two caveats. The command above is **linux-64**; whether conda-forge ships
`mlir=19.1.7` for another platform is worth checking rather than assuming. And
it makes conda a prerequisite of building `pycc` — `micromamba` is a single
static binary if a full install is unwelcome, in CI especially.

For a byte-exact prefix rather than a re-solve, `conda list -p <prefix>
--explicit` writes a ~3 KB lock of 36 pinned URLs that `conda create --file`
consumes. Worth tracking if more than one machine ever builds `pycc`; not worth
it while that stays a single-host concern.

Delete the prefix once `pycc` is built and its libraries are hardlinked in. It
is inert from that point, and leaving 1.7 GB parked in the tree invites the
belief that the flow depends on it.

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

`spire/` pins [`huawei-csl/spire-hdl`][spire] at **`a55e665`**: upstream
`main` at `9e0cd85` (2026-09-09, "Bump version to 0.4.0"; upstream has no tags,
and `main` had not moved by 2026-12-08) plus this repository's one commit on
top, on branch `verilax/reset-style` (below). Spire is an embedded Python RTL DSL: a design subclasses
`Component`, assigns with `<<=`, and lowers to a flat netlist and an AIG, which
ABC and mockturtle can optimise inside the generator before it emits Verilog.
It has a cycle-accurate Python simulator and AIG equivalence checking, but no
C++ model and no preserved hierarchy.

It is on its way to being a front end a design can be written in instead of
pyCircuit (TODO #168). **This step is the toolchain only:** `toolchains.sh`
resolves it, and one script installs and checks it. No design is written in it
yet, and no flow stage reads it. The route a Spire design would take through
the flow (`rtl.hdl: spire`, the `rtl` stage's generator, what each stage
answers for a design with no C++ model) is #168b. Its one user today is the FIR
comparison, [`designs/fir/experiments/spire/`](../designs/fir/experiments/spire/README.md)
(TODO #158). That comparison found Spire no better than pyCircuit on the same
circuit.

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
fails here: `9e0cd85` cannot import `Reset`. Each refusal was shown to fire on 2026-12-08: the shared
`.venv` as the interpreter, `aigverse` 0.0.23, the checkout one commit off the
pin.
A fresh `install` takes about 4 s on this host.

### This repository's commit on the pin

| Commit | What | Why it is here |
| --- | --- | --- |
| `a55e665` `feat(reset): configurable reset style — sync or async, either polarity, any port name` | `src/spire/reset.py` (new), the emitter, component IO, simulator, AIGER export, both FIFO primitives, both testbench generators, design_db; `testing/test_reset_style.py`; docs | Spire 0.4.0 emitted only an asynchronous, active-high `rst` and reserved the name `rst` for it (problem P-0011). The NDF trees here specify their resets: fir and fir10ghz synchronous and active high, rv32i asynchronous assertion and active-low `rst_ni` (its Q-009). pyCircuit can only produce the first. A configurable reset lets one Spire design be emitted with pyCircuit's reset, for a like-for-like comparison, and with what rv32i's spec asks for (TODO #168d). |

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

The commit is not pushed. The branch exists in this host's module store only,
so a fresh clone cannot check the pin out until `verilax/reset-style` is
pushed to `huawei-csl/spire-hdl` (or to a fork the URL then names). Pushing
it, and offering it upstream as a pull request, are not decided yet.

The FIR experiment (#158) still uses its workaround: the reset muxed into each
next state and the port renamed after emission. That keeps its recorded result
reproducible, and its variants emit byte-identical Verilog at both pins.

[spire]: https://github.com/huawei-csl/spire-hdl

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

## Future Scope

Expected future additions include:

- packaged compiler/runtime drops
- version and provenance manifests
- reproducible environment definitions
- install/bootstrap wrappers for contributor environments

Do not use this directory as a scratch area. If a helper becomes part of the
documented workflow, give it a stable path here and document it in this file.
