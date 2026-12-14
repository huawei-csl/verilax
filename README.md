# verilax

**A hardware design written as a normative description, and the flow that takes
one of those to GDS.**

A design here starts as an **NDF tree** — numbered clauses with typed metadata, a
refinement ladder from intent to mechanism, explicit provenance for every
borrowed fact, and explicit holes where nothing has been decided yet. It is not
documentation of a design; it *is* the design, in a form that can be cited,
refined, contradicted and checked. [`scripts/flow.sh`](scripts/flow.sh) is
what carries such a tree down to a routed layout: an implementation, a
verification harness, Verilog, a gate netlist, a GDS, and a report saying what
each stage actually measured — and what it did not.

That is the claim. The repository measures it rather than asserting it:

<!-- harness-report: written by scripts/harness.py report on every run; checked by scripts/tests/test_readme_headline.py -->
```console
$ scripts/harness.py report
  6 of 7 named generators exist; they own 12 of 21 roles.
  9 of 20 roles survive a new NDF; the other 11 arrive with a human; 1 is vendored.
```
<!-- /harness-report -->

The roles that arrive with a human are the distance left to go, and each one is
a named row in [`harness.yaml`](harness.yaml) rather than an omission. The
vendored role, the architecture model, belongs to another repository and is not
a gap. The habit that count comes from runs through everything below: **a gap
is reported, never skipped.** `n/a` ("this design has no need of what the stage
does") and `unserved` ("it is owed this and nothing here can provide it") are
different claims, and no verdict in this repository collapses them.

### What one run produces

[`designs/fir`](designs/fir), a 6-tap fixed-point systolic FIR written in
pyCircuit, carried from its NDF tree to a routed ASAP7 layout by one
`scripts/flow.sh --design fir` run of 2026-12-14, layout included.
Typical-typical corner, SLVT cells:

| Measure | Result | Measured by |
| --- | --- | --- |
| Clock | 250 ps (4 GHz), setup slack +13 ps, no hold violations | OpenROAD, post-route |
| Area | 453 µm², 48 % utilization | OpenROAD, post-route |
| Power | 7.1 mW, from simulated switching activity | OpenROAD `report_power` on a VCD |
| Routed netlist | 99 tests pass against the NDF's golden model (VER-GOLD-001) | gate-level simulation |
| DRC | 0 in the router; in KLayout on the GDS, 0 in the design and 11 inside library cells and the power grid's generated vias, routed against the deck's rules ([`hdl/README.md`](hdl/README.md)) | TritonRoute, KLayout |
| LVS | not run: ASAP7 in ORFS ships no LVS deck | — |
| Verdict | `signoff PARTIAL`: the library DRC and the LVS gap are reported, not hidden | `scripts/flow.sh` |

These are measurements on a predictive PDK, not signoff results (see the next
section).

## Research code, and what running it does

This is a research prototype, provided as is, without warranty of any kind (see
[License](#license)). Its numbers — timing, area, power, coverage, a stage's
`ok` — are measurements of an experimental flow on the open ASAP7 predictive
PDK, not signoff-quality results, and nothing here guarantees that a design it
produces is correct or manufacturable.

It also runs code, and not only its own. Before you run it, know that:

- **`scripts/flow.sh` `eval`s the stage commands** that `harness.yaml` and a
  design's `design.yaml` declare, and the stages run each design's own
  generators, tests and build scripts. A design tree is code you execute.
- **The `ndf2*.py` generators start a coding agent** (`AGENT_CMD`) with edit
  rights in the working tree and a curated shell allowlist, and loop it until a
  gate passes.
- **Some stages download tools** — `hdl/scripts/chisel-toolchain.sh`, for one,
  fetches a JDK, Mill and firtool (each checked against a pinned digest), and
  `hdl/scripts/spire-toolchain.sh install` fetches Spire's dependencies from
  PyPI pinned by version, not by digest (binary wheels only, into a venv
  outside the tree).
- **`scripts/slurm/sync.sh` force-pushes** to the cluster checkout it is
  configured for and resets that checkout's working tree to match.
- **An agent CLI that reads `.agents/settings.json` runs its hooks** (listed
  under [What an agent session here runs](#what-an-agent-session-here-runs)).

Run it on a machine, VM or container you are content to let it change.

To report a problem or send a change, see [CONTRIBUTING.md](CONTRIBUTING.md).

## Quick start

Everything that reads a specification is stdlib-only Python — deliberately, so
the shell stages can call it before anything has been installed. Linting and
querying a design needs no install at all. The one exception is the `params`
stage: `scripts/ndf_surface.py` reads a design's surface map with `pyyaml`, the
project's single runtime dependency.

```sh
scripts/ndf.py designs                  # the trees that carry a manifest
scripts/ndf.py --design fir check       # every lint rule; exit 1 on an error
scripts/ndf.py --design fir coverage    # must-level L1 contracts vs verified
scripts/ndf.py --design cva6-ara status # open questions, grouped by blocks=
scripts/harness.py stages               # the flow's stage map
scripts/harness.py report               # the status page: coverage, TODO.md's burn-down, the worktrees
scripts/flow.sh --designs               # what --design accepts, and what each runs
scripts/flow.sh --design fir --dry-run  # every stage's command, running none of them
```

The gates want `pytest` as well. The experiment and report plots (a design's
`experiments/*/plot.py`, `report/build.py`) want `matplotlib`, the `plots`
extra; nothing else imports it:

```sh
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"   # pyyaml + pytest; ".[dev,plots]" adds matplotlib
.venv/bin/python -m pytest scripts/tests    # this repository's own tooling
.venv/bin/python -m pytest                  # that, plus every design's suite
```

A design's suite needs that design's generated `build/`; without one its
artifact-driven tests fail or error rather than skip, by design (a skipped
conformance test would read as a pass).

Running the flow for real wants external tools — pyCircuit's `pycc`, yosys,
OpenROAD, KLayout, Verilator — none of which this repository vendors as
binaries. [`toolchains/README.md`](toolchains/README.md) is how to get them, and
the git-ignored `hdl/scripts/local.env` is where a host's paths go. The `deps`
stage names whichever one is absent, up front, instead of letting a later stage
die on it.

```sh
scripts/flow.sh --design fir              # every stage in order, gaps reported
scripts/flow.sh --design fir --to rtl     # stop after a stage
scripts/flow.sh --design fir --freshness  # what each stage last wrote, and whether it still holds
scripts/flow.sh --design fir --reuse      # run only what is not already current
```

## Layout

| Path | What lives there |
| --- | --- |
| [`designs/`](designs/README.md) | one directory per design — its NDF tree, its manifest, its hardware source, its tests, its build root |
| [`designs/NDF.md`](designs/NDF.md) | the authority on the format itself: clause anatomy, metadata, the refinement ladder, authority, provenance, the change-log protocol |
| [`harness.yaml`](harness.yaml) | the flow's shape and the harness skeleton, in one file — stages, artifacts, roles, design classes |
| [`scripts/`](scripts/README.md) | the flow driver and every tool that reads the trees. Stdlib-only Python and plain bash, but for `pyyaml` in the `params` stage |
| [`hdl/`](hdl/README.md) | the RTL-generation and physical flows the stages call, and the checks that ask whether the result still means what the Python did |
| [`toolchains/`](toolchains/README.md) | the external tools, pinned as submodules: pyCircuit and `pycc`, OpenROAD-flow-scripts and the ASAP7 PDK, Spire HDL |
| [`docs/`](docs/) | the published documents |
| [`.githooks/`](.githooks/README.md) | the scan that keeps unpublishable content out of a public repository |
| [`.agents/skills/`](.agents/skills/) | the operating manuals, one per kind of work: [`how-to-work-here`](.agents/skills/how-to-work-here/SKILL.md) for worktrees, landing and the TODO list, [`flow`](.agents/skills/flow/SKILL.md) for running the flow, [`flow-stage`](.agents/skills/flow-stage/SKILL.md) for changing it, [`signoff`](.agents/skills/signoff/SKILL.md) for DRC and KLayout, `ndf` for authoring a tree |
| `TODO.md`, `PROBLEMS.md` | the running list (the stable `#N` ids the tree cites) and the problem log (`P-NNNN`); both are kept in the private half and are not in this repository |

Directory READMEs are this repository's navigation layer, and
`scripts/design-consistency.py` requires one at the head of every tree a design
owns.

## The designs

Ten, in three modes, and the spread between them is the most useful thing
about having more than one: `fir`, its fork `fir10ghz`, `rv32i`, `aes`, `jpegdec` and `h264` are
trees whose clauses *are* the design; `cva6-ara` and `xiangshan` project designs other
people own; and `mempool`, with its delta tree `mempool-pulp`, re-derives a
published design from its paper alone. A format that only ever ran in one mode
would not have been tested — and the two projections are not the same exercise
either. Both vendor what they project; the difference is what that buys.
`cva6-ara` vendors SystemVerilog, which it simulates and hardens. `xiangshan`
vendors Chisel, so it projects a *configuration* and gates every clause against
the source it was read from — 41 parameters re-parsed on every run — and
elaborates that Chisel here with a pinned toolchain (its D-0007), which is what
its physical stages run on. Its simulator stages still wait for the
co-simulation top, so nothing here has yet *run* that elaboration.

<!-- designs: checked against scripts/design.py by scripts/tests/test_readme_flow.py -->

| Design | What it is | Class | Stages run / applicable |
| --- | --- | --- | ---: |
| [`fir`](designs/fir/ndf/README.md) | a 6-tap fixed-point systolic FIR — one `int8` sample per clock, `int32` exact result, no processor. The smallest tree, and the only design here whose RTL was written *from* its normative description | `dataflow` | 22 / 27 |
| [`fir10ghz`](designs/fir10ghz/ndf/README.md) | `fir`, forked to be driven from 250 ps to a 100 ps period with latency up to 25 cycles, one measured architectural step at a time — each logged in [`ITERATIONS.md`](designs/fir10ghz/ITERATIONS.md), `fir`'s own history included | `dataflow` | 22 / 27 |
| [`rv32i`](designs/rv32i/ndf/README.md) | a minimal RV32I core — single-cycle, Harvard, no CSRs, no traps, no privilege modes. A specification with a golden model and a program corpus, and no implementation yet | `compute` | 21 / 29 |
| [`aes`](designs/aes/ndf/README.md) | an AES-128 encryption accelerator — FIPS-197's cipher for a 128-bit key, one round per clock, the ciphertext eleven cycles after the request. Written in pyCircuit 6 from its clauses and equal to a golden model on the standard's examples, NIST's known-answer vectors and 10 000 random requests, through the routed netlist; placed and routed to GDS in ASAP7 RVT at 660 ps, the nearest period it closes at (the reference benchmark's 380 ps does not close), with KLayout DRC violations still open; to be measured beside the AES core the place-and-route toolchain carries as a benchmark | `dataflow` | 22 / 27 |
| [`jpegdec`](designs/jpegdec/ndf/README.md) | a baseline JPEG decoder (ITU-T T.81, sequential DCT, Huffman) — Motion-JPEG as the intra-only video case. The standard fixes no bit-exact inverse DCT, so the tree fixes one in integers — the one libjpeg computes — and its golden model agrees sample for sample with a libjpeg-based decoder. The decoding and the hardware — ports, structure, timing — are specified, and a pyCircuit 6 implementation written from them matches the model sample for sample | `dataflow` | 22 / 27 |
| [`h264`](designs/h264/ndf/README.md) | an H.264 Constrained Baseline decoder — the inter-frame video case: I and P pictures, CAVLC, up to four reference frames, 1080p30 at 400 MHz, its frames in an external memory and its line buffers in macros. The decoding process is specified to the bit and the hardware beside it; the golden model written from it equals ffmpeg frame for frame on every sample stream tried, QCIF to 1080p. The implementation is being written in Spire HDL, its NAL stage first. MIT CSAIL's Bluespec decoder is vendored as the baseline | `dataflow` | 21 / 26 |
| [`serial-link`](designs/serial-link/ndf/README.md) | the PULP Serial Link from the PULP benchmark suite — AXI4 between two chips over eight DDR lanes and a forwarded clock, credit-based flow control. Fetched at a pinned digest outside the repository and projected; its configuration, ports, layers and registers are checked against the elaborated sources, its behaviour waits on the upstream testbench and a pinned Verilator | `dataflow` | 8 / 20 |
| [`cvfpu-fma`](designs/cvfpu-fma/ndf/README.md) | CVFPU's fused multiply-add from the PULP benchmark suite — one IEEE 754 binary32 FMA, no pipeline register. Fetched at a pinned digest outside the repository and projected; about 92 000 operations are checked bit for bit against an exact reference on every test run, which found the unit's one departure from RISC-V's underflow rule | `dataflow` | 8 / 19 |
| [`ibex`](designs/ibex/ndf/README.md) | lowRISC's Ibex from the PULP benchmark suite, `minimal` configuration — RV32IMC with Zcb and Zcmp, two stages, no cache. Fetched at a pinned digest outside the repository and projected; its configuration, ports and modules are checked against the elaborated sources, and the suite's 84 compliance programs and CoreMark against Spike run with its pinned Verilator | `compute` | 8 / 22 |
| [`cv32e40p`](designs/cv32e40p/ndf/README.md) | OpenHW's CV32E40P from the PULP benchmark suite, default configuration — RV32IMC in machine mode, no PULP extensions, no FPU. Fetched at a pinned digest outside the repository and projected; its configuration, ports and modules are checked against the elaborated sources, and the suite's hello-world and interrupt programs run with its pinned Verilator; no ISA conformance suite runs on it | `compute` | 8 / 21 |
| [`cva6-ara`](designs/cva6-ara/ndf/README.md) | a CVA6 + Ara vector CPU complex, `cv64a6_imafdcv_sv39` hosting Ara at 2 lanes / VLEN 2048. Clauses read out of somebody else's configuration packages, honestly labelled as interpretation | `compute` | 14 / 19 |
| [`xiangshan`](designs/xiangshan/ndf/README.md) | XiangShan Kunminghu at `MinimalConfig` — an 8-wide out-of-order RV64GCVH core with a 48-entry reorder buffer, measured once at 1.389 instructions per cycle. The Chisel is vendored and elaborated here (D-0007); every parameter clause is gated against it, and the physical stages run on its elaboration | `compute` | 9 / 24 |
| [`mempool`](designs/mempool/ndf/README.md) | MemPool — 256 RISC-V cores sharing a 1 MiB L1 that each reaches in at most five cycles, re-derived from its TC 2023 paper — the article and its arXiv source, plot data included — without reading the reference implementation (a clean room, D-0001; how it was kept, and the one relay it found: [`docs/clean-room-audit.md`](docs/clean-room-audit.md)). A first implementation in parameterised SystemVerilog, simulated on reduced clusters; the flow hardens one tile (D-0006) | `compute` | 15 / 23 |
| [`mempool-pulp`](designs/mempool-pulp/ndf/README.md) | `mempool` again, with the sources its paper cites for the core, the DMA engine and the ISA extension admitted (D-0001), so the two can be compared figure by figure. A delta tree; its RTL, programs and tests are forked from `mempool`'s and change only where a clause here replaces one there | `compute` | 14 / 23 |

<!-- /designs -->

The last column counts against the stages that apply to the design, not
against all 37. A stage the design is owed and nothing here can serve yet
(`unserved`) counts against it; a stage the design has no need of (`n/a` —
`fir` has no programs to compile and no performance model, for instance) does
not. `scripts/design.py stages <name>` lists every stage and why.

A design's **class** decides what its verification harness must contain, and the
two are genuinely different questions. A `dataflow` block's conformance is an
equality against a golden model; a `compute` design's is a differential test
against an architecture model that hands over the code to run *and* the ordered
event stream that running it must produce.

`fir` first if you are learning the format — its whole refinement ladder fits on
a couple of screens. Then `rv32i`, which adds an external ISA to conform to and
a real scope restriction to declare honestly. Then `cva6-ara` for what projection
looks like when the source is somebody else's RTL. Then `xiangshan`, which is the
awkward case the others do not cover: the thing being projected is a *generator*,
the same sources elaborate two very different machines, and only one of them has
ever been run — so most of what that tree states is a statement about which
machine a number belongs to, and its `params` stage is what re-checks that
against the generator on every run.

[`designs/README.md`](designs/README.md) has the rest: the per-tree scale
figures, how to add a design, the one canonical shape every design's paths are a
function of, and the arrangement for a design whose own repository — and whose
name — cannot be published here.

## The flow

`scripts/flow.sh --design <name>` runs **37 stages** in order — 14 of them carry
the design forward, and the other 23 are `tier: verification`: they check what
the stage above them just produced, and `flow.sh --list` indents them under it.
Seven of the 37 have no implementation here: `cdc`, `upf`, `dft`, `sta-si`,
`eco`, `dfm-fill` and `tapeout` are tasks of the industrial front-end and
back-end flow that nothing in this repository does yet. Each one is a row so that
every design has to answer for it, `unserved` or `n/a` with a reason, and the gap
shows on every board instead of being left out. Two more began that way and now
read what ORFS already measures on every `pnr`: `ir-em` holds the static IR drop
to the limit the design's NDF states, and `antenna` reads the route's antenna
check.
[`docs/industrial-tasks.md`](docs/industrial-tasks.md) maps all 55 tasks of that
flow onto these stages.

<!-- stages: checked against harness.yaml by scripts/tests/test_readme_flow.py -->

| Stage | What it does | Verification that follows it |
| --- | --- | --- |
| `deps` | submodules and `pycc` present, before anything is attempted; prints the run's tool table — the version, path and pin of every tool a stage runs | `spec`, `params`, `unit` |
| `impl` | a pyCircuit implementation of the NDF | `impl-gate` |
| `rtl` | Python DSL → MLIR → Verilog | `cdc`, `upf` |
| `backends` | one MLIR, lowered to Verilog and to a generated cycle-accurate C++ model | `check-pycc` |
| `soc` | the SoC's register blocks and memory map, generated | — |
| `fw` | the design's test programs, compiled | — |
| `rtlsim` | an RTL simulator of the design (Verilator) | `conform-rtl`, `check-backends`, `sweep`, `coverage`, `isa` |
| `synth` | Verilog → ASAP7 gate netlist, area and a pre-layout timing bound | `lec`, `conform-synth` |
| `dft` | scan insertion and test patterns (none here yet) | — |
| `pnr` | ORFS to a placed, routed GDS, one clock per run | `drift`, `conform-pnr`, `signoff`, `power`, `sta-si`, `ir-em`, `antenna` |
| `eco` | a verified change to the routed layout (none here yet) | — |
| `dfm-fill` | metal fill and DFM rules (none here yet) | — |
| `tapeout` | chip finishing and the tapeout package (none here yet) | — |
| `esl` | an ESL performance model (side path) | `model`, `perf` |

<!-- /stages -->

`scripts/harness.py stages` prints the same map with each stage's owner, and
`scripts/design.py stages <name>` prints one design's answer for every row of
it.

### Models and oracle levels

A design is described by several models, and they are kept apart **by
abstraction level**, not by the tool that happens to build them. Two of them are
easy to confuse because both are C++: the model pycc *generates* from the
design's MLIR, and the Verilog compiled by Verilator. The first is a
cycle-accurate model; the second is a bare simulation of the RTL itself.

| Level | What it models | Timing | Built how | In this repository |
| --- | --- | --- | --- | --- |
| **FUNC** — functional / ISA | what is computed: output samples, retired instructions | none | written independently of the RTL | `fir`'s golden model, `rv32i_model.py`, xiangshan's NEMU |
| **ESL** — performance | when things happen, roughly | approximate | written independently, from the microarchitecture | a design's `model/` (the `esl` stage) |
| **CA** — cycle-accurate | every output port, every cycle | exact | written independently, **or generated** | `fir`'s per-cycle reference (independent); pycc's C++ from `backends` (generated) |
| **RTL** | the Verilog as written | exact | Verilator over the RTL, wherever it came from | the `rtlsim` stage (`hdl/scripts/rtlsim.py` for any design, `rtlsim.sh` for an SoC); the simulator inside `conform-rtl` and `check-backends` |
| **GATE** | the mapped or routed netlist | exact | Verilator over the netlist and the ASAP7 cell models | `conform-synth`, `conform-pnr`, `signoff`'s gate-level leg |

**Every comparison names its reference's level**, and a reference is an
*oracle* only when it was written independently of the design. A generated model
can never disagree with the source it was generated from, so comparing it with
the RTL checks the lowering, not the design:

| Oracle level | The reference claims | Compared at | Where it runs |
| --- | --- | --- | --- |
| `func` | what is computed | architectural events, exact | `conform-*` (fir, rv32i); `isa` (against the generated model) |
| `ca` | every port, every cycle — and it must agree with `func` first | per cycle, exact, with declared don't-cares | `conform-*` (fir); rv32i's is written and checked against `func`, and waits for RTL |
| `perf` | roughly when — an ESL model | cycles per trace, within a stated band | `perf` — every drained trace within [0.25, 4] (`HAR-DRIFT-004`); a trace outside is PARTIAL, report-only (D-0041) |
| `self` | the program checks itself | per program | `conform-*` (cva6-ara's firmware) — the weakest, and reported as such |

The verification stages, read through that table:

| Stage | Compares | Is it a check of the design? |
| --- | --- | --- |
| `check-pycc` | pycc on a fixed repro circuit against a Python reference | no — a check of the toolchain |
| `check-backends`, `sweep` | generated CA (pycc's C++) against RTL, per cycle | no — a check that the two lowerings agree |
| `coverage` | which interface ports an RTL run ever moved, from the dump every `rtlsim` model can write | no — a measure of how much the comparisons above exercised |
| `isa` | the generated model's retire stream against an architecture model | yes, at `func`; it reaches the RTL through `check-backends` |
| `perf` | an ESL model's cycle count per trace against the RTL's last retire, over the `sweep` corpus | of the model, at `perf` — the RTL is the reference; a band per trace, report-only |
| `conform-rtl`, `conform-synth`, `conform-pnr` | the design's oracles against RTL, the mapped netlist and the routed netlist | yes — one stage per artifact, each oracle level the design brings inside it |

| Design | `func` | `ca` | `perf` | `self` | generated CA |
| --- | --- | --- | --- | --- | --- |
| `fir` | golden model | per-cycle reference | — | — | ✓ |
| `rv32i` | `rv32i_model.py` | `rv32i_cycle.py` — agrees with `func` over the corpus; nothing to compare it against until there is RTL | — | — | once implemented |
| `cva6-ara` | owed (none here) | — | — | firmware | — |
| `xiangshan` | NEMU, through DiffTest (TODO #120m) | — | — | CoreMark, microbench | — |

Renamed on 2026-10-19, so that each name says what it compares: `verify-rtl` →
`check-pycc`, `verify-sys` → `check-backends`, `cppsim` → `rtlsim`, `activity` →
`coverage`, `cycle` → `esl`; `fwsim` was folded into `conform-rtl`, which already
ran the same programs on the same model. The status boards carry old rows across
to the new names (`scripts/flow_report.py`, `STAGE_RENAMED`).

**A verdict is a claim, and the flow keeps the claims apart.** `ok` and `FAIL`
are the stage standing behind a result or refusing the tree. `PARTIAL` is a
stage that answered part of its question and said which part. `MISSING` means
this repository owes the design the stage and has not written it; `n/a` means
the design has no need of it, in the words of its own manifest; `unserved` means
it is owed and nothing here can serve it. `reused` means `--reuse` did not run
the stage because what it writes was already current, and the row carries the
dates that rests on. `not-run` claims nothing either way. The
[`flow` skill](.agents/skills/flow/SKILL.md) is the full table, and the operating
manual for all of this.

**Every stage with an independent oracle also records how much it drove** — a
`stimulus.tsv` beside its verdict, counting comparisons made and comparisons
agreeing. `ok` is otherwise the same word for a check that compared sixteen
cycles and one that compared six and a half million, and the difference is the
whole question a verification stage is asked.

**One design per run, one build root per design.** Everything a run generates
lands under `designs/<name>/build/`; the design's one status board,
`designs/<name>/reports/status/status.{md,html}`, is rewritten after each stage,
with logs and run records under `reports/status/logs/`. Both are gitignored, because a run's record is
an artifact of the tree rather than a change to it. A pid lock refuses a second
concurrent run of the same design.

### Three manifests, and what each one owns

| File | Question it answers | Read it with |
| --- | --- | --- |
| `designs/<name>/ndf/ndf.yaml` | what the design **is** — normatively | `scripts/ndf.py` |
| `designs/<name>/design.yaml` | where its things **live**, and which stages it **runs** | `scripts/design.py` |
| [`harness.yaml`](harness.yaml) | what a design of each class is **owed**, and what the flow **does** | `scripts/harness.py` |

Never parse any of them a second time: each has exactly one reader.

### Changing the flow

**The flow's shape is data, and there is one copy of it.** `harness.yaml`'s
`stages:` block is the order, each stage's command, the tools it needs and its
fail policy; its `artifacts:` block is every file the flow writes, what it was
made `from` and the stage that wrote it `by` — which is also what the report's
figure and the `--freshness` check are derived from. `flow.sh` reads all of it
through one `harness.py stage-env` eval. Only 4 stages keep a bash body in the
driver, because their logic is not a command; the other 33 have none, and seven
of those have no command either, because nothing here implements them yet.

So a request to add, remove or change a stage is a change to `harness.yaml` and
to **every** `designs/*/design.yaml` — a new stage is a question each design has
to answer, and `scripts/design.py check` refuses a manifest that stays silent.
Editing `flow.sh` is the exception, not the starting point.

**And it is a change to this file.** The stage table above and the per-design
counts in [The designs](#the-designs) are checked against `harness.yaml` and
`scripts/design.py` by
[`scripts/tests/test_readme_flow.py`](scripts/tests/test_readme_flow.py), so a
stage added to the flow fails `pytest scripts/tests` until the front door
describes it. That gate exists because the alternative was tried: the counts in
three READMEs said *23 stages* for as long as it took five more to be added, and
nobody reading them could tell. The [`flow-stage` skill](.agents/skills/flow-stage/SKILL.md)
carries the whole edit, in the order to do it in.

## Gates

```sh
scripts/ndf.py --design <name> check        # the NDF lint rules, against a per-tree budget
scripts/harness.py check                    # the manifest against the flow it drives
scripts/design.py check                     # every design's manifest against the tree
scripts/design-consistency.py check         # the designs against each other, 18 checks
scripts/measure_guard.py                    # a branch that drops counters, tests or corpus files
                                            #   needs a decision naming each path
scripts/freedoms.py check                   # a branch that moves an option value needs a
                                            #   `Uses:` trailer naming the clause
scripts/freedoms.py ledger                  # each freedom used on main, the check that cleared it,
                                            #   and that check's rung (proof … none)
scripts/noise.py show                       # each design's measured noise floor, or unmeasured
scripts/ndf.py --design <name> objective    # the tree's exchange rates, or that it states none
python -m pytest scripts/tests              # the repository's own tooling
python -m pytest                            # that, plus every design's own suite
.githooks/scan-forbidden.sh --all           # every tracked file, before going public
.githooks/scan-forbidden.sh --range main    # every commit of the history that gets published
.githooks/public_checks.py range main       # the same history: leaks, notices, secrets
```

`scripts/design-consistency.py` is the one worth explaining: it holds every
design to **one** canonical shape, with every path a function of the design's
name and nothing else, and it greps the manifest reader itself for a per-design
`if`. Its divergence baseline is empty and asserted by set equality — a new
divergence fails, and so does a baseline row that has quietly started passing.

Two checks guard the numbers rather than the tree. Every status board checks
each figure it quotes against a physical bound — area at least its macros and
its sequential part, total power at least its leakage and the sum of its parts,
`1/fmax` no shorter than its critical path's cells, a share within 0–100 %, a
speedup at most its core count — and a broken bound fails the stage that wrote
the figure ([`scripts/bounds.py`](scripts/bounds.py), the harness tree's
`HAR-BND-*`). And `scripts/measure_guard.py`, a `wt.sh verify` gate, refuses a
branch that improves a number by measuring less: fewer performance-counter
references, fewer test functions, a corpus file gone, unless a decision of the
affected NDF tree names the path (`HAR-MEAS-001`).

A third says how much of a difference is real. The same logic with only its
internal names permuted maps and routes to different numbers, so each design
can carry a measured noise floor, `designs/<name>/noise.yaml`: the spread of
area, delay and slack over N seeded permutations at `synth` and `pnr`
([`scripts/noise.py`](scripts/noise.py), `HAR-NOISE-*`). The board prints it
beside those figures, or `unmeasured`; `noise.py compare` calls a delta inside
it *within noise*, and `noise.py ab` compares a module's two versions over N
seeds each in minutes, before a change goes to an hours-long run.

A fourth says how wrong an early number was. Synthesis states an area and an
fmax before anything is placed, the ESL model a cycle count before the RTL runs,
and an agent a gain before it runs the flow; each is later replaced by a
measurement. The `drift` stage holds synthesis to the routed record as a ratio
with a limit (area within [0.5, 1.5], fmax within [0.5, 10]), `perf` holds the
model to the RTL per trace, and a `predicted` line written into a design's
iteration log before a run is scored against the routed figure by
[`scripts/predictions.py`](scripts/predictions.py)
([`scripts/drift.py`](scripts/drift.py), `HAR-DRIFT-*`). A breach is PARTIAL,
not FAIL, until the noise floor is measured on more designs (D-0041).

A change that takes a freedom the specification leaves, a `kind=option` value
other than the one the tree held or a `level=may` permission, says so in its
commit message: `Uses: <design>:<clause>=<value>`, and optionally `Cleared-by:
<stage>` for the check that clears it. `wt.sh verify` refuses a branch whose
diff moves an option value (a `default=` in the tree, or the constant its
surface map binds) with no such trailer. [`scripts/freedoms.py`](scripts/freedoms.py)
`ledger` builds the record from the trailers, with no ledger file: one row per
use, the stage that cleared it, that stage's rung on a strength ladder (proof,
equivalence, bounded check, simulation against an oracle, unit test, review,
none; no stage provides a proof or a bounded check today, and the ledger shows
those rungs empty), and the board's evidence for those exact design sources
(`HAR-FREE-*`).

A tree can also say what one figure is worth in another. Its caps bound area,
power and period one at a time, and an area cap with no power term forbids
every area-for-power move by construction. A `kind=objective` clause states
exchange rates against area (`rates=area:1,energy:1,period:3`: a percent of
energy is worth a percent of area, a percent of period three) and the run they
are scored from (`reference=`); the caps stay hard bounds. The board prints one
score per run, the rate-weighted sum of each figure's log-ratio to the
reference in percent of area, or says why a run is not scored. `noise.py ab`
scores each seed and `noise.py objective` two routed builds, against the floor
the rates make of the figures' own (`FMT-OBJ-001`, `HAR-OBJ-*`). A tree that
caps area and states a power figure with no objective is warned. `fir10ghz`
states one; `cva6-ara` and `mempool` are warned.

## Making a change: one worktree each

Several agents change this repository at once. When they shared one working tree
they shared one index, so one agent's commit could carry another's half-finished
edit, and any commit renamed whatever flow run was live in that tree. So nobody
edits the main checkout (the clone's own directory, where `main` is checked out).
Every change is made in a worktree of its own, and
[`scripts/wt.sh`](scripts/wt.sh) is the only thing that moves `main`:

```sh
scripts/wt.sh new fir-hold-corner   # .agents/worktrees/fir-hold-corner, on branch wt/fir-hold-corner
cd .agents/worktrees/fir-hold-corner
#   ...edit, and commit as often as you like; the index is this worktree's alone
scripts/wt.sh verify                # the gates above, on the committed tree (under a minute)
scripts/wt.sh land                  # rebase onto main, re-verify if it moved, fast-forward main,
                                    #   then remove the worktree (--keep: leave it)
```

- **`land` does the merging.** It rebases onto whatever `main` is by then. If the
  rebase stops on a conflict, you resolve it keeping both sides' intent, `git
  rebase --continue`, and run `land` again, which re-verifies the merged tree
  before it moves `main`. Two lands at once take turns under a lock; the second
  rebases onto the first. It never pushes: pushing is a separate, deliberate step.
- **The main checkout is left alone.** `main` is moved there with a fast-forward.
  An uncommitted edit that the landing commits also touch is carried across by
  a 3-way merge, and stays uncommitted on top of the new `main`. Only a real
  textual conflict stops the land. A live `flow.sh` run or experiment in the
  main checkout does not hold it up: each reads a frozen copy of the tree taken
  when it started (`scripts/src_copy.sh`, under `.flow-src/`), with its build
  root and board linked back into the checkout, so `main` moves under it and
  its numbers still belong to the tree it started from.
- **A worktree starts light.** It links what the main checkout ignores (`.venv`,
  `hdl/scripts/local.env`, the forbidden-term list) and nothing more.
  Submodules come on request (`scripts/wt.sh sub toolchains/pycircuit6`, offline,
  from the main checkout's own copy), and `designs/*/build` starts empty, so a
  flow run in a worktree starts cold.
- **Work already sitting in the main checkout** moves with `scripts/wt.sh adopt
  <path>...` from inside a worktree. Then commit and land as usual.

`scripts/wt.sh ls` shows every worktree: its branch, how far ahead of or behind
`main` it is, and whether a run is live in it. Exit codes: 2 a gate failed, 3 the
rebase conflicted, 4 a live run would be moved, 5 the main checkout's edit
conflicts with what lands. For the agent sessions, `wt.sh` can also be the
`WorktreeCreate`/`WorktreeRemove` hook (`scripts/wt.sh hook-create` and
`hook-remove`, set in `.agents/settings.json`), so `EnterWorktree`, `agent --worktree` and a subagent's
`isolation: "worktree"` all produce the same kind of worktree. The agents'
version of this section is
[`.agents/skills/how-to-work-here`](.agents/skills/how-to-work-here/SKILL.md).

The agent configuration lives in `.agents/`. A host whose agent CLI expects its
config under another directory name links that name to `.agents` in the main
checkout, excludes it in `.git/info/exclude`, and lists it in
`.git/info/wt-links` so `wt.sh new` links it into every worktree as well.
`AGENT_CMD` names the CLI the `ndf2*` loops run (default `agent`), and
`AGENT_HOME` the directory under which it keeps session logs (default
`~/.agents`).

### What an agent session here runs

`.agents/settings.json` is tracked, so an agent CLI that reads it runs these
hooks in any clone. All of them are local: none sends anything off the machine,
and none writes a tracked file.

| When | Runs | What it does |
| --- | --- | --- |
| session start, subagent start | `.agents/hooks/load-skills.sh` | puts the `how-to-work-here` (and, for a session, `flow`) skill into the agent's context |
| session start, end of every turn | `scripts/chat_sync.py hook` | lists the session in `designs/<name>/chat/chats.json` for each design it touched, so its log can be kept (below) |
| before a tool call | `.agents/hooks/clean-room.py` | refuses a tool call that would read a repository a clean-room design bans, or carry another design's facts into it ([`docs/clean-room-audit.md`](docs/clean-room-audit.md)) |
| worktree create / remove | `scripts/wt.sh hook-create` / `hook-remove` | makes the agent's own worktrees the same way `wt.sh new` does, and never removes one that holds unlanded work |

The settings also leave commit and pull-request attribution empty, so an agent's
commits carry only the author git has configured.

**Session logs.** An agent CLI deletes its session logs after some weeks, and
for a design worked out mostly in conversation they are the only record of why
it is the way it is. So `chat_sync.py` keeps them: the hook only *lists* a
session in the design's `chat/chats.json` (by what the session read, wrote or
ran there), and `scripts/chat_sync.py sync` copies the listed logs from
`$AGENT_HOME/projects/` into `designs/<name>/chat/`, append-only, keeping
any earlier copy a log no longer extends. `chat/` is never committed: it ignores
itself, and the root `.gitignore` ignores every `designs/*/chat/` as well, because
a conversation log holds whatever was said in it. To opt out, remove the two
`chat_sync.py` entries from `.agents/settings.json` in your clone; without
them nothing is listed or copied. `scripts/chat_sync.py list` shows what is kept
and in what state.

**The private half.** The project was run with a private companion repository —
the task list (`TODO.md`), the problem log (`PROBLEMS.md`) and internal reports
(`docs/reports-internal`) — and a private task orchestrator that dispatched
agent sessions against that list. Neither is released, and every tool here
works without them; what a clone without them loses is the list itself.
`wt.sh new` links only what exists, so a worktree simply has no `TODO.md`.
`harness.py report` prints the designs and the worktrees and says the list is
absent; `harness.py todo` stops with that message (exit 1); the two tests that
check the real list skip; and `scripts/problem-issue.sh`, which files an issue
from a `PROBLEMS.md` entry, has nothing to read. The `#N` and `P-NNNN` ids the
tree cites stay as references to entries you cannot open.

The private half also holds **the SoC workspace**: the tree in which the
CVA6 + Ara SoC was first integrated, and where its physical implementation and
its measurements on other cores are still run. What `designs/cva6-ara/` needs
from it is carried here — the SoC's RTL, register specs, Ara patches, testbench
and firmware, with their history — and the CoreMark port under
`designs/xiangshan/fw/` came from it too. The rest is not released: a citation
of the form `soc-workspace:<path>` names a file in that tree, readable here only
where [`designs/cva6-ara/ndf/README.md`](designs/cva6-ara/ndf/README.md) says the
file was carried, and an item id written `#H<n>` is an entry of its task list.

## Publishing

This repository is meant to be public, and two of its mechanisms exist only
because of that.

`.githooks/` scans staged content, staged **paths** and commit messages against
a term list that is deliberately not tracked — publishing the list of words you
are hiding defeats the purpose. It fails closed: with no list present, commits
are refused. Beside it, `.githooks/public_checks.py` checks what is not a secret
word and so can be tracked: host paths (`/home/<user>/`), private addresses,
e-mail addresses, agent session ids, private-half and host-config paths, links
out of the tree, submodule URLs outsiders cannot clone, and a new file under
someone else's copyright that [`THIRD_PARTY_LICENSES`](THIRD_PARTY_LICENSES)
does not list. It also runs [gitleaks](https://github.com/gitleaks/gitleaks) on
every commit, and `pre-push` runs gitleaks and
[trufflehog](https://github.com/trufflesecurity/trufflehog) over the whole
history being pushed, the term scan and the checks over every commit the remote
lacks, and lets only `main` reach this repository. Each check is named in a hit,
and `PUBLIC_CHECKS_SKIP=<name>` passes that one once a person has decided the
hit may be published. Set it up once per clone, with `gitleaks` and `trufflehog`
on `PATH` (release binaries are enough; the hooks fail closed without them):

```sh
git config core.hooksPath .githooks
cp .githooks/forbidden-terms.example.txt .githooks/forbidden-terms.local.txt
$EDITOR .githooks/forbidden-terms.local.txt
git config --add verilax.privateRemote <name>   # only for a remote that is not public
```

It stays closed on purpose: a maintainer's clone that has lost its list must not
start committing unscanned. A contributor with nothing of their own to withhold
copies the template and stops there — its placeholder terms match nothing in the
tree, so the hooks, `.githooks/scan-forbidden.sh --all` and `scripts/wt.sh
verify` (which runs that scan as a gate) all pass. Without a list, `wt.sh
verify` fails on its first gate.

And `.gitignore` carries the private half — a separate clone that sits inside
this working tree and is deliberately *not* a submodule, since a submodule would
write that repository's URL and a commit id of it into this public history,
which is precisely the fact the split exists to keep out.
[`.githooks/README.md`](.githooks/README.md) has both, including how to protect
a vendored submodule whose working tree is patched on purpose.

## License

[The Clear BSD License](LICENSE). Copyright (c) 2024-2026 Huawei Technologies
Switzerland AG. Some material here comes from other projects and keeps its own
license: the CVA6 + Ara SoC under `designs/cva6-ara/` (SHL-0.51 and Apache-2.0,
as Ara), EEMBC CoreMark, the RISC-V manual copy (CC BY 4.0), and generated SRAM
views and code. [`THIRD_PARTY_LICENSES`](THIRD_PARTY_LICENSES) lists each one with
its holders, and [`LICENSES/`](LICENSES/) has the texts. The submodules under
`toolchains/` and under a design's `hw/` are separate projects under their own
licenses.
