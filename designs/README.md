# designs/

Per-design specifications. Each subdirectory is one design, and each carries an
`ndf/` tree — a **normative description** of that design in the NDF (Normative
Description Format) convention: numbered clauses with typed metadata, a
refinement ladder from intent to mechanism, explicit provenance, and explicit
holes.

[`NDF.md`](NDF.md) is the authority on the format itself — clause anatomy,
metadata, the refinement ladder, authority, provenance, and the change-log protocol. Each
tree's `ndf/README.md` states its *authority*, its *layout* and its deltas, and
inherits the rest from there.

`.agents/rules/repository.md` makes these trees the repository's ground truth for
microarchitecture and parametrization. When a number in RTL, a cycle model, an
area estimate or a document disagrees with the clause that owns it, the clause
wins — or the disagreement gets recorded as a decision or an open question. It
does not get resolved silently.

Each design may also carry a **`design.yaml`** beside its `ndf/`: the
implementation manifest. Where the NDF says what a design *is*, that file says
where its pyCircuit source, its build tree and its tests live, and which flow
stages apply to it — which is what lets
[`scripts/flow.sh --design <name>`](../scripts/flow.sh) run one design
without touching another's artifacts. See
[`scripts/design.py`](../scripts/design.py) for the schema.

That manifest also declares the design's **class** — `dataflow` or `compute` —
which decides what its verification harness has to contain. A dataflow block's
conformance is an equality against a golden model; a compute design's is a
differential test against an architecture model that hands over code to run and
the stream running it must produce. [`../harness.yaml`](../harness.yaml) states
both, names the roles each class requires, and records which of them a script in
this repository generates rather than a person; read it with
[`scripts/harness.py`](../scripts/harness.py).

## The designs

| Design | What it is | Authority lives in |
| --- | --- | --- |
| [`cva6-ara/`](cva6-ara/ndf/README.md) | CVA6 + Ara vector CPU complex as integrated in the project's private SoC workspace — `cv64a6_imafdcv_sv39` hosting Ara at 2 lanes / VLEN 2048 | External RISC-V specifications for architecture; **the SoC workspace's RTL and configuration packages** for microarchitecture |
| [`rv32i/`](rv32i/ndf/README.md) | A minimal RV32I core — single-cycle, Harvard, no CSRs, no traps, no privilege modes | The RISC-V unprivileged ISA for architecture; **this tree itself** for everything else |
| [`fir/`](fir/ndf/README.md) | A 6-tap fixed-point systolic FIR — one `int8` sample per clock, `int32` exact result, no processor | **This tree itself.** There is no ISA and no external authority |
| [`fir10ghz/`](fir10ghz/ndf/README.md) | `fir`, forked on 2026-10-20 to be driven from 250 ps to 100 ps with latency up to 25 cycles, one measured architectural step at a time ([`ITERATIONS.md`](fir10ghz/ITERATIONS.md), [`D-0016`](fir10ghz/ndf/decisions/D-0016.md)) | **This tree itself**, as for `fir`; `fir`'s D-0001..D-0015 are its history |
| [`aes/`](aes/ndf/README.md) | An AES-128 encryption accelerator — one 128-bit block and key in, the ciphertext eleven cycles later, one round per clock; no decryption, no modes | FIPS 197 for the cipher; **this tree itself** for everything else. Measured beside the AES core the place-and-route toolchain carries as a benchmark ([`D-0001`](aes/ndf/decisions/D-0001.md)) |
| [`jpegdec/`](jpegdec/ndf/README.md) | A baseline JPEG decoder — Motion-JPEG as the intra-only video case. The decoding process is specified down to an integer inverse DCT, the one libjpeg computes ([`D-0004`](jpegdec/ndf/decisions/D-0004.md)) and has a golden model; the hardware — two parts in flip-flops, bytes in, block rows out, 400 MHz in ASAP7 — is stated beside it ([`D-0006`](jpegdec/ndf/decisions/D-0006.md) to [`D-0012`](jpegdec/ndf/decisions/D-0012.md)) | ITU-T T.81 for the stream and the decoding process; **this tree itself** for everything else, the inverse DCT's arithmetic above all |
| [`h264/`](h264/ndf/README.md) | An H.264 Constrained Baseline decoder — the inter-frame video case, 1080p30, frames in an external memory. Specified to the bit, the hardware beside it; a golden model equal to ffmpeg on every sample stream tried, the implementation begun in Spire ([`D-0009`](h264/ndf/decisions/D-0009.md)) | ITU-T H.264 for the stream and the decoding process; **this tree** for the hardware ([`D-0002`](h264/ndf/decisions/D-0002.md)); MIT's Bluespec vendored as the baseline ([`h264/hw/`](h264/hw/README.md)) |
| [`serial-link/`](serial-link/ndf/README.md) | The PULP Serial Link, as the PULP benchmark suite prepares it — AXI4 between two chips over eight DDR lanes and a forwarded clock, credit-based flow control, an APB register file. The first of four suite designs projected to measure how much of an existing design's contract gets an acceptance criterion | AXI4 and APB for the buses; **the suite's package at its pin**, fetched outside the repository by `hdl/scripts/pulp-suite.sh` ([`D-0002`](serial-link/ndf/decisions/D-0002.md)), for everything else |
| [`cvfpu-fma/`](cvfpu-fma/ndf/README.md) | CVFPU's fused multiply-add, as the PULP benchmark suite prepares it in its `fp32_fma` variant — one IEEE 754 binary32 FMA with its add, subtract and multiply cases, the RISC-V NaN and flag rules, no pipeline register. The second of four suite designs projected | IEEE 754-2019 and the RISC-V F extension for the arithmetic; **the suite's package at its pin**, fetched outside the repository by `hdl/scripts/pulp-suite.sh` ([`D-0002`](cvfpu-fma/ndf/decisions/D-0002.md)), for everything else |
| [`ibex/`](ibex/ndf/README.md) | lowRISC's Ibex, as the PULP benchmark suite prepares it in its `minimal` variant — RV32IMC with Zcb and Zcmp in machine and user mode, two pipeline stages, a flip-flop register file, no cache, branch predictor or memory protection. The third of four suite designs projected | the RISC-V specifications for the ISA; **the suite's package at its pin**, fetched outside the repository by `hdl/scripts/pulp-suite.sh` ([`D-0002`](ibex/ndf/decisions/D-0002.md)), for everything else |
| [`cv32e40p/`](cv32e40p/ndf/README.md) | OpenHW's CV32E40P, as the PULP benchmark suite prepares it in its `default` variant — RV32IMC in machine mode, none of its optional PULP, cluster or floating-point features. The fourth of four suite designs projected | the RISC-V specifications for the ISA; **the suite's package at its pin**, fetched outside the repository by `hdl/scripts/pulp-suite.sh` ([`D-0002`](cv32e40p/ndf/decisions/D-0002.md)), for everything else |
| [`xiangshan/`](xiangshan/ndf/README.md) | XiangShan Kunminghu at `MinimalConfig` — an 8-wide out-of-order RV64GCVH core, 48-entry reorder buffer, L1I 16 KB / L1D 32 KB / L2 128 KB behind a 4 MB LLC | External RISC-V specifications for architecture; **the OpenXiangShan Chisel configuration at pin `a355c552`** for microarchitecture. Not vendored here — [`D-0003`](xiangshan/ndf/decisions/D-0003.md) |
| [`mempool/`](mempool/ndf/README.md) | MemPool — 256 RV32IMA + Xpulpimg cores sharing one 1 MiB software-managed L1 of 1024 banks, every bank within five cycles of every core | The RISC-V unprivileged ISA for architecture; **the TC 2023 paper alone** for everything else — a clean room ([`D-0001`](mempool/ndf/decisions/D-0001.md)), so what the paper leaves out is a `Q-*`, not a recollection |
| [`mempool-pulp/`](mempool-pulp/ndf/README.md) | `mempool`, re-read with the sources its paper cites admitted — the Snitch paper, the DMA engine paper, the CV32E40P extension manual — so the price of the clean room can be measured. Deltas only; its implementation is `mempool`'s, forked and changed where a clause here replaces one there (TODO #148) | The RISC-V ISA; the TC 2023 paper first, then the three admitted sources (papers and documentation, no repository — [`D-0001`](mempool-pulp/ndf/decisions/D-0001.md)); `mempool`'s tree for every clause not replaced. Nothing flows back into `mempool` |
| [`ringnoc/`](ringnoc/ndf/README.md) | A bufferless multi-ring network-on-chip — rings of cross stations with no buffer on the ring path, ring bridges inside a die and between dies, I-/E-tags against starvation and livelock, SWAP against cross-ring deadlock between dies and a limit on outstanding requests inside one. Its one-die reference instance is implemented in pyCircuit 6 ([`hw/`](ringnoc/hw/README.md)) and held cycle for cycle to a cycle-level model ([`model/`](ringnoc/model/README.md)) written from the clauses before it, which also holds the evidence for the open questions | **The HPCA 2022 paper** (Wang et al., doi:10.1109/HPCA53966.2022.00091), cited and not copied ([`D-0001`](ringnoc/ndf/decisions/D-0001.md)); **this tree** for every width, depth, threshold and tie rule the paper does not give, each marked where it stands |

### Scale

What `scripts/ndf.py --design <name> check` counts in each tree, and the `D-*`
and `Q-*` files beside it, for every tree `ndf.py designs` lists. How many of
each tree's contracts have a check is the coverage table further down.

<!-- scale: held to scripts/ndf.py by scripts/tests/test_coverage_table.py -->
| Design | Clauses | Refs | Refs per clause | `D-*` | `Q-*` | `ndf check` |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `aes` | 60 | 208 | 3.5 | 6 | 7 | clean, 2 warnings |
| `cv32e40p` | 27 | 43 | 1.6 | 2 | 2 | clean, 2 warnings |
| `cva6-ara` | 151 | 592 | 3.9 | 10 | 12 | clean, 3 warnings |
| `cvfpu-fma` | 31 | 68 | 2.2 | 2 | 2 | clean, 3 warnings |
| `fir` | 86 | 916 | 10.7 | 16 | 11 | clean |
| `fir10ghz` | 110 | 1556 | 14.1 | 36 | 14 | clean |
| `h264` | 129 | 387 | 3.0 | 20 | 6 | clean |
| `ibex` | 33 | 56 | 1.7 | 3 | 2 | clean, 2 warnings |
| `jpegdec` | 51 | 181 | 3.5 | 12 | 1 | clean |
| `mempool` | 209 | 1231 | 5.9 | 49 | 15 | clean, 1 warning |
| `mempool-pulp` | 23 | 117 | 5.1 | 14 | 1 | clean |
| `ringnoc` | 96 | 411 | 4.3 | 10 | 10 | clean |
| `rv32i` | 97 | 599 | 6.2 | 10 | 9 | clean |
| `serial-link` | 37 | 62 | 1.7 | 2 | 4 | clean, 3 warnings |
| `xiangshan` | 119 | 707 | 5.9 | 15 | 7 | clean, 1 warning |
<!-- /scale -->

**Refs per clause** follows how long a tree has been worked on more than how big
it is. `fir` and `fir10ghz`, revised through every logged iteration, are the most
connected; the four PULP suite projections, each written in one pass against a
fetched package, the least.

Every tree checks with no error. The warnings are of three kinds: terms of art
with no glossary entry (`CoreMark`, and `RISC` from the hyphen in "RISC-V"),
`verifies=` edges that point at an L2 clause, and a tree that caps area and
states a power figure with no `kind=objective` clause relating the two.

## Two modes of authority, and why the spread matters

The trees are not instances of one activity, and the difference is the most
useful thing about having them side by side:

- **`cva6-ara` projects RTL another repository owns.** There is no prose to
  project — or rather there is, and it is wrong in at least one load-bearing place
  ([`D-0001`](cva6-ara/ndf/decisions/D-0001.md): the coupling is not CVXIF,
  whatever the SoC workspace's own report says). So the clauses are read out of
  configuration packages and module instantiations, most of them are honestly
  labelled `origin-status=interpretation`, and the hard question is where to stop
  ([`D-0004`](cva6-ara/ndf/decisions/D-0004.md)).
- **`xiangshan` projects a *configuration* rather than RTL**, and it is the case
  that shows where the first mode's comfort came from. `cva6-ara` vendors
  SystemVerilog it could in principle simulate. This one vendors Chisel, which
  needed a toolchain three years newer than the one this project's family
  already carried; vendoring the sources did not change that
  ([`D-0006`](xiangshan/ndf/decisions/D-0006.md)), and the tree was written
  projecting the *elaborated parameter surface* at a named configuration with
  nothing here able to elaborate it. The toolchain came here later
  ([`D-0007`](xiangshan/ndf/decisions/D-0007.md), closing
  [`Q-003`](xiangshan/ndf/open/Q-003.md)), and the physical stages now run on
  that elaboration; its simulator stages still wait for the co-simulation top.
  What it does throughout is **gate**: `designs/xiangshan/hw/xs_params.py` parses
  the vendored Chisel at import and the `params` stage holds all 41 parameter
  facts against the clauses that state them, so a pin move turns rows red
  rather than going unnoticed. Neither side of that comparison is written down
  twice, which is what stops it agreeing forever.
  The awkwardness is the finding: the same sources elaborate two very different
  machines, and [`CFG-DIVERGE-001`](xiangshan/ndf/10-architecture/configuration.md)
  is the clause that exists only because of it.
- **`fir`, `fir10ghz`, `rv32i`, `aes`, `jpegdec` and `h264` project nothing.**
  The clauses *are* the design, and the implementation is written from them:
  `fir`'s, `rv32i`'s and `aes`'s from their clauses alone against
  [`ndf2rtl.py`](../scripts/ndf2rtl.py)'s gates (`aes` regenerated that way at
  `05090775`), `fir10ghz`'s forked from `fir`'s one logged step at a time,
  `jpegdec`'s in pyCircuit from its clauses, `h264`'s in Spire one unit at a
  time. A disagreement between a clause and the RTL is a defect in the RTL.

A third mode — projecting a prose design document this repository owns, where
the tie-breaker is the source document until the clause is corrected — is what
[`NDF.md`](NDF.md)'s `derived-from=` and `origin-status=` exist for. No tree
here currently runs in it. A format that only ever ran in one mode would not
have been tested; running it in more than one is what turns "the NDF
conventions" into something with evidence behind it.

### How much of a contract gets a check

The question the PULP suite's four trees were added to answer: of a tree's
contracts — its `layer=L1 level=must` clauses — how many have at least one
acceptance criterion that `verifies=` them? `python3 scripts/ndf.py --design
<name> coverage` counts it; the table is that count, held to it by
`scripts/tests/test_coverage_table.py`. A criterion counts whether it runs on
every test run, runs gated (the suite's own testbenches run with
`PULP_SUITE_TESTBENCH=1`), or is owed, so the figure is an upper bound on what
is checked.

<!-- coverage -->
| Tree | Written from | L1 contracts | With a criterion | Share |
| --- | --- | ---: | ---: | ---: |
| `fir` | its clauses | 29 | 23 | 79 % |
| `fir10ghz` | its clauses | 30 | 24 | 80 % |
| `rv32i` | its clauses | 41 | 28 | 68 % |
| `aes` | FIPS-197 | 25 | 18 | 72 % |
| `jpegdec` | ITU-T T.81 | 22 | 17 | 77 % |
| `h264` | ITU-T H.264 | 61 | 51 | 84 % |
| `mempool` | a paper | 65 | 40 | 62 % |
| `ringnoc` | a paper | 25 | 10 | 40 % |
| `cva6-ara` | existing RTL | 71 | 13 | 18 % |
| `xiangshan` | existing RTL | 51 | 4 | 8 % |
| `serial-link` | existing RTL | 11 | 6 | 55 % |
| `cvfpu-fma` | existing RTL | 13 | 13 | 100 % |
| `ibex` | existing RTL | 11 | 11 | 100 % |
| `cv32e40p` | existing RTL | 9 | 9 | 100 % |
<!-- /coverage -->

The four suite trees close most of the distance to the trees written from
scratch, and the reason is not the format: the suite ships each design with
testbenches, reference data and a pinned simulator, and a projection that can
run its upstream's checks can cite them. Where a check was written here instead,
it is because the design's contract is small enough to state completely —
`cvfpu-fma`'s is IEEE 754 arithmetic, and an exact reference in fractions found
the one place the unit departs from RISC-V. The three projections that came
before had no runnable check to cite. Where no upstream bench drove an interface, a check of
this repository's now does: fetch enable and every interrupt on `ibex`, and
Ibex's compliance programs on `cv32e40p`. The suite's ASAP7 timing constraint
now has a criterion in each tree, run through the flow — and that criterion
fails in all four: the suite calls its periods approximate targets, and none
closes here at RVT and TT (each tree's open question records by how much). A
criterion that runs and fails counts in this table; what it says is in the
trees.

## Results

Every design's headline figures, at its own clock (the `base` variant), from
its results ledger `designs/<d>/RESULTS.tsv`. Each ledger row names the commit
it was measured at, the exact `scripts/flow.sh` line, the run and the record the
value was read from, so checking out that commit and running that line
reproduces it. A figure measured at a commit `main` does not have — a worktree
run whose inputs changed when it landed, or a run with uncommitted edits — reads
*withheld* until it is measured again. The ledgers are written by
`scripts/results_ledger.py record`, and this table by `scripts/results_ledger.py
tables`; `scripts/tests/test_results_ledger.py` fails a commit where they
disagree.

<!-- results -->
| Design | Clock period | Setup slack | Area | Power | DRC own / library | Signoff | Measured at |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| [`aes`](aes/RESULTS.tsv) | 660 ps | +38 ps (TT, inside noise) | 1766 µm² | 12 mW | 0 / 20 | PARTIAL (drc violations, lvs unsupported, glsim pass) | `09542dca`, `539bbf42`, `9cdf08a4` |
| [`cv32e40p`](cv32e40p/RESULTS.tsv) | 1000 ps | -302 ps (TT) | 3462 µm² | — | — | — | `55be0aca` |
| [`cva6-ara`](cva6-ara/RESULTS.tsv) | 10000 ps | +255 ps (TT, floor unmeasured) | 208918 µm² | — | — | withheld | `fd025358` |
| [`cvfpu-fma`](cvfpu-fma/RESULTS.tsv) | 1500 ps | -1875 ps (TT) | 975 µm² | — | — | — | `dfa19795` |
| [`fir`](fir/RESULTS.tsv) | 250 ps | +39 ps (TT, outside noise) | 456 µm² | 7.16 mW | 0 / 11 | SIGNED OFF (own cells; bar 2026-12-14) (drc 0 own + 11 vendored, lvs n/a, glsim pass, pnr closes outside its noise floor) | `015e0ef5`, `32329371`, `65a4482e`, `e9e78813` |
| [`fir10ghz`](fir10ghz/RESULTS.tsv) | 113 ps | 0 ps (TT, inside noise) | 861 µm² | 34.4 mW | 48 / 23 | PARTIAL (drc violations, lvs unsupported, glsim pass) | `1b8ad364`, `c7749ba3`, `d591eaef` |
| [`ibex`](ibex/RESULTS.tsv) | 1000 ps | -486 ps (TT) | 2748 µm² | — | — | — | `55be0aca` |
| [`jpegdec`](jpegdec/RESULTS.tsv) | 2500 ps | +151 ps (TT, outside noise) | 9145 µm² | 10.3 mW | — | PARTIAL (drc violations, lvs unsupported, glsim pass) | `7039d4e0`, `729d9461`, `c384ec9b` |
| [`rv32i`](rv32i/RESULTS.tsv) | 1300 ps | +10 ps (TT, floor unmeasured) | 1054 µm² | — | 794 / 22 | PARTIAL (drc violations, lvs unsupported, glsim pass) | `55be0aca`, `983ee22f` |
| [`serial-link`](serial-link/RESULTS.tsv) | 500 ps | -205 ps (TT) | 1907 µm² | — | — | — | `5f25c213` |
<!-- /results -->

## Reading order

`fir/` first if you are learning the format — it is the smallest tree and its
whole refinement ladder fits on a couple of screens. Then `rv32i/`, which adds an
external ISA to conform to and a real scope restriction to declare honestly. Then
`cva6-ara/` for what projection looks like when the source is somebody else's
RTL. Then `xiangshan/`, for what it looks like when you cannot even hold the
source: a tree whose hardest question is not *what does this design do* but
*which of the machines called by this name is the number about*.

## Specification, implementation, and the line between them

`ndf/` is a specification. Two of these three designs have nothing else, and
that was deliberate: TODO #46–#48 said "no RTL is claimed by any of these
items". `design.yaml` is where that stops being implicit — the manifest states
what exists and what does not, so the flow can report the gap instead of
discovering it as a file-not-found.

<!-- designs: the counts are checked against scripts/design.py by scripts/tests/test_readme_flow.py -->

| Design | Manifest | pyCircuit source | Stages run / applicable | Where the implementation is |
| --- | --- | --- | ---: | --- |
| `fir` | [`design.yaml`](fir/design.yaml) | `designs/fir/hw/` → `fir6_top` | 24 / 29 | in this repository, written **from** its NDF ([`scripts/ndf2rtl.py`](../scripts/ndf2rtl.py)) |
| `fir10ghz` | [`design.yaml`](fir10ghz/design.yaml) | `designs/fir10ghz/hw/` → `fir6_top` | 23 / 28 | in this repository, copied from `fir`'s at `605c58a` and changed from there one logged step at a time (TODO #130) |
| `rv32i` | [`design.yaml`](rv32i/design.yaml) | `designs/rv32i/hw/` → `rv32i_core` | 22 / 30 | pyCircuit 6, written from the clauses alone against `ndf2rtl.py`'s gates; its suite ([`tests/`](rv32i/tests/)) runs the 606-program corpus on the RTL and on the mapped and routed netlists and compares every port every cycle with a cycle reference over the golden model, and `lec` proves the mapped netlist. Routed to GDS at 1300 ps (figures in [`RESULTS.tsv`](rv32i/RESULTS.tsv)); signoff is PARTIAL — KLayout DRC finds violations, ASAP7 has no LVS deck, the gate-level simulation passes |
| `aes` | [`design.yaml`](aes/design.yaml) | `designs/aes/hw/` → `aes128_top` | 23 / 28 | written from the tree in pyCircuit 6 ([`hw/`](aes/hw/README.md)); its suite ([`tests/`](aes/tests/)) drives the RTL with the known-answer vectors, VER-GOLD-001's set and the stream programs and compares every port every cycle with a cycle reference over the golden model, on the RTL and on the mapped and routed netlists; a surface map holds `aes_params.py` to the clauses. Routed to GDS at 660 ps in RVT ([`D-0005`](aes/ndf/decisions/D-0005.md); figures in [`RESULTS.tsv`](aes/RESULTS.tsv)); signoff is PARTIAL — KLayout DRC finds violations, ASAP7 has no LVS deck, the gate-level simulation passes |
| `jpegdec` | [`design.yaml`](jpegdec/design.yaml) | `designs/jpegdec/hw/` → `jpegdec_top` | 23 / 28 | pyCircuit 6, written from the clauses: a front end and a transform; its Verilog matches the golden model sample for sample on 227 streams at `conform-rtl` and `conform-synth`, and `lec` proves the mapped netlist; a surface map holds `jpegdec_params.py` to the clauses and the hardware source to it |
| `h264` | [`design.yaml`](h264/design.yaml) | — | 23 / 28 | written in Spire HDL ([`h264/hw-spire/`](h264/hw-spire/README.md), `--hdl spire`), one unit at a time against the golden model, and joined in the top `h264_top`, held whole to the model's decoded frames and refusals; a surface map holds the Spire source's widths and memories to the clauses; through `conform-synth`, its mapped netlist matching the model on every result, with `lec` proving every module but `h264_iplane` (P-0029). MIT CSAIL's Bluespec decoder is vendored at [`h264/hw/upstream/`](h264/hw/README.md) as the baseline, compiled with the open-source `bsc` and six upstream faults fixed, its decodable subset stated and held to the model as Bluesim and as Verilog ([`h264/hw/baseline/`](h264/hw/baseline/README.md)); its line buffers are FakeRAM macros from `rtl` to `lec` (D-0017) |
| `ringnoc` | [`design.yaml`](ringnoc/design.yaml) | `designs/ringnoc/hw/` → `ringnoc_top` | 23 / 28 | pyCircuit 6, written from the clauses ([`hw/`](ringnoc/hw/README.md), [`D-0007`](ringnoc/ndf/decisions/D-0007.md)): ARCH-REF-001's one-die instance, 6 rings, 8 bridges, 24 node interfaces. Its suite ([`tests/`](ringnoc/tests/README.md)) replays traces of the cycle-level model and requires every node interface to accept and deliver what the model did, cycle for cycle and bit for bit, and runs VER-OUT-001's closed-loop traffic under a multiset scoreboard; a surface map holds `ringnoc_params.py` to the clauses. The two-die network is not implemented |
| `serial-link` | [`design.yaml`](serial-link/design.yaml) | — | 9 / 21 | upstream's SystemVerilog with the suite's patches, fetched at a pin outside the repository and elaborated by its tests; `deps`, `spec` and `unit` run, and `synth` and `pnr` read the suite's file list through ORFS's slang front end; the upstream testbench runs gated by `PULP_SUITE_TESTBENCH=1`, outside the flow's `rtlsim`; the generator stages are `n/a` and the gate-level stages and `signoff` are `unserved` |
| `cvfpu-fma` | [`design.yaml`](cvfpu-fma/design.yaml) | — | 9 / 20 | upstream's SystemVerilog with the suite's patches, fetched at a pin outside the repository; `deps`, `spec` and `unit` run — `unit` compiles the wrapper and checks it against an exact reference — and `synth` and `pnr` read the suite's file list through ORFS's slang front end; the suite's UVM regression runs by hand ([`VER-TB-001`](cvfpu-fma/ndf/50-verification/acceptance.md)); the gate-level stages and `signoff` are `unserved` |
| `ibex` | [`design.yaml`](ibex/design.yaml) | — | 9 / 23 | upstream's SystemVerilog with the suite's patches, fetched at a pin outside the repository; `deps`, `spec` and `unit` run — `unit` elaborates the wrapper and both testbench tops and drives fetch enable and every interrupt, and with `PULP_SUITE_TESTBENCH=1` runs the suite's 86 cases — and `synth` and `pnr` read the suite's file list through ORFS's slang front end; the gate-level stages and `signoff` are `unserved` |
| `cv32e40p` | [`design.yaml`](cv32e40p/design.yaml) | — | 9 / 22 | upstream's SystemVerilog, fetched at a pin outside the repository; `deps`, `spec` and `unit` run — `unit` elaborates the core and the bench and runs Ibex's 84 compliance programs on it, and with `PULP_SUITE_TESTBENCH=1` the suite's two programs — and `synth` and `pnr` read the suite's file list through ORFS's slang front end; the gate-level stages and `signoff` are `unserved` |
| `cva6-ara` | [`design.yaml`](cva6-ara/design.yaml) | — | 15 / 20 | SystemVerilog this repository does not generate ([`D-0004`](cva6-ara/ndf/decisions/D-0004.md)). Vendored here: [`cva6-ara/hw/`](cva6-ara/hw/README.md) pins upstream Ara at `ab4158ae` (the SoC workspace's own pin) and carries the patch set that turns it into the simulation RTL the clauses describe; CVA6 comes from Ara's Bender lock rather than a submodule. The synthesis-compat rewrites the SoC workspace applies are the measured delta, and the SoC workspace owns the SoC top that sets the configuration |
| `xiangshan` | [`design.yaml`](xiangshan/design.yaml) | — | 10 / 25 | Chisel vendored and, since [`D-0007`](xiangshan/ndf/decisions/D-0007.md), elaborated here ([`D-0006`](xiangshan/ndf/decisions/D-0006.md)): [`xiangshan/hw/xiangshan`](xiangshan/hw/README.md) pins OpenXiangShan at `a355c552` with the nested trees the clauses cite, the DiffTest harness and the prebuilt NEMU golden model. The SoC arrives with it — `XSTop` and `SimTop` are upstream's. What vendoring buys is the `params` row: [`xs_params.py`](xiangshan/hw/xs_params.py) parses the Chisel and 41 parameter clauses are checked against it on every run |
| `mempool` | [`design.yaml`](mempool/design.yaml) | — | 16 / 24 | hand-written, parameterised SystemVerilog under [`mempool/hw/rtl/`](mempool/hw/rtl/), written from the NDF in a clean room ([`D-0006`](mempool/ndf/decisions/D-0006.md)): one source elaborates the 256-core design point and every reduced cluster. Simulated by self-checking programs on 16-core clusters ([`tests/`](mempool/tests/README.md)); `synth`, `pnr` and `signoff` measure **one tile**, not the cluster. No golden model yet ([`VER-MODEL-001`](mempool/ndf/50-verification/model.md)) |
| `mempool-pulp` | [`design.yaml`](mempool-pulp/design.yaml) | — | 15 / 24 | `mempool`'s SystemVerilog, programs and tests, copied at `fd9265f` (TODO #148a) and kept in step; each difference is traceable to a clause of [`mempool-pulp/ndf/`](mempool-pulp/ndf/README.md) that `tracks=` its `mempool` twin. The same stages, the same one-tile hardening |

<!-- /designs -->

*Stages run / applicable* leaves out the stages a design marks `n/a` — it has
no need of them — and keeps those it marks `unserved`, which it is owed and
nothing here serves yet; `scripts/design.py stages <name>` lists all 39. Every
design that is owed a layout also counts the five industrial stages nothing here
implements (`dft`, `sta-si`, `eco`, `dfm-fill`, `tapeout`), and one with a second
clock or reset counts `cdc` as well
([`docs/industrial-tasks.md`](../docs/industrial-tasks.md)). `ir-em` and `antenna`
read ORFS's own measurements; they `run` for every design that routes through
`pnr.sh` and names an IR-limit clause in its tree (`ir-limit:` in its
`design.yaml`), and stay `unserved` for the rest until it does.

Three things follow from the last column that are worth stating plainly. `fir`,
`rv32i`, `aes` and `jpegdec` have RTL written from a normative description rather
than the other way round (and `fir10ghz` by forking `fir`'s), which is the only
configuration in which "the clause wins" is testable rather than aspirational.
`cva6-ara`'s missing stages are not work owed: generating pyCircuit for it would fork upstream Ara, so its manifest
marks them `n/a` with that reason and the flow prints it.

And `xiangshan`'s **9 of 24** is among the lowest counts here, which is exactly
why its manifest is worth reading rather than skipping. Its rows split along a
line the other designs never had to draw: a *generator* stage is `n/a` because
emitting pyCircuit for it would fork the Chisel the design already is, while a
*consumer* stage runs when an elaboration is all it needs — `synth`, `pnr`,
`signoff` and `power`, since the toolchain came here
([`D-0007`](xiangshan/ndf/decisions/D-0007.md)) — and is `unserved` when it needs
a simulator or the DiffTest/NEMU oracle, which this repository does not build
yet ([`Q-006`](xiangshan/ndf/open/Q-006.md)). And `fw` is `run`, because
building the program a number was measured on needs no elaboration at all.

A skipped stage is one of two claims, and the manifest states which (TODO #87).
`n/a` means the design has no need of what the stage does —
cva6-ara's case, by D-0004. `unserved` means the design is owed it and this
repository has no stage that can provide it — rv32i's case for
`check-backends`, `sweep` and `isa`, none of which exists here in a form that can
run a program against this design. (`rtlsim` and `coverage` were on that list
until TODO #131c/#131d made both reach any design with Verilog.) The flow skips both the same way;
[`scripts/harness.py`](../scripts/harness.py) reads them apart, so an
unserved stage never lets a missing harness role report `n/a`.

**One build root per design.** `designs/<name>/build/` and nothing else — the
names under a build root are named for their stage (`synth/`, `lec/`,
`backends/`, `ndf-lint.txt`), so two designs sharing one would overwrite each
other's evidence silently. `scripts/design.py check` refuses two manifests that
declare the same root.

It sits *inside* the design deliberately. Everything a run generates for a
design — the emitted Verilog, the netlists, the layout, the run's own report
under `designs/<name>/reports/status/` — lands beside the `ndf/`, `rtl/` and
`tests/` it was generated from, so a design is one directory and not a name
that has to be looked up in three trees. Both are gitignored.

## Checking a tree

[`scripts/ndf.py`](../scripts/ndf.py) lints and queries any of them:

```sh
scripts/ndf.py designs                    # the trees that carry a manifest
scripts/ndf.py --design fir check         # every lint rule; exit 1 on an error
scripts/ndf.py --design rv32i coverage    # must-level L1 contracts vs verified
scripts/ndf.py --design cva6-ara status   # open questions, grouped by blocks=
```

The linter reads **git-tracked files only**, so a newly written clause file is
invisible to it until `git add`.

## Experiments

`designs/<name>/experiments/<slug>/` is where a run the design is **not for**
keeps its question, its script and its answer — a period sweep beside the
target, a threshold flavour compared against the one the manifest names, a
rewrite measured against what it replaced.

The flow does not have such runs and should not: it measures a design at the
numbers it is FOR, and [`scripts/flow_report.py`](../scripts/flow_report.py)
reads `pnr.txt` and only `pnr.txt` precisely so that an exploration can never
become the headline. What was missing was anywhere for the exploration to live.
`scripts/flow.sh --build /tmp/try7` already names the case — "an experiment, a
branch measured beside main, a run somebody wants to keep" — and left the three
parts of it wherever whoever ran it happened to put them (TODO #105).

```sh
scripts/experiment.py list                     # every experiment, and when it last ran
scripts/experiment.py show fir/clock-sweep     # its question, and its last run
scripts/experiment.py run fir/clock-sweep      # run it, logged under the build root
```

An experiment is a directory carrying two files the runner requires — a
`README.md` stating the question, the method and the **recorded result**, and an
executable `run.sh` — beside whatever helpers it needs of its own. The runner
resolves the design the way every stage script does (`scripts/design.py env`),
puts the child at the repository root, passes arguments after `--` through,
streams and tees the log, and writes a `run.tsv` with the exit code and the
commit. It refuses to start while a `flow.sh` run holds the design's build-root
lock, for the reason that lock exists.

**The tree keeps the question and the answer; the build root keeps the
evidence.** Everything a run generates goes to
`designs/<name>/build/experiments/<slug>/`, already gitignored — so a rerun
overwrites its own evidence and never the tree, and what survives is the number
written back into the experiment's README with its date and commit. An
experiment whose README says only what it *would* do has not been run.

**It is not a stage**, and the difference is the one this file draws everywhere
else. A stage is a question every design must answer for, with a row in
[`harness.yaml`](../harness.yaml) that answers it for each class by default; an
experiment is a question one person had once. So a design with no experiments
owes no reason for that — `scripts/design-consistency.py` reports `n/a` and not
`pending`, the only member of the canonical shape that works that way. What it
does gate is the shape of the ones that exist, because a directory
`experiment.py` cannot run is a directory nobody re-runs.

| Design | Experiments |
| --- | --- |
| [`fir/`](fir/experiments/README.md) | [`clock-sweep/`](fir/experiments/clock-sweep/README.md) — area, power and energy per sample across nine target periods |
| [`fir10ghz/`](fir10ghz/experiments/README.md) | `fir`'s three experiment scripts, carried without their runs; none run on this design yet |
| [`rv32i/`](rv32i/experiments/README.md) | none yet — the experiments it wants first are listed there |
| [`cva6-ara/`](cva6-ara/experiments/README.md) | none — what it would measure is upstream's design, against upstream's pin |
| `xiangshan/` | none, and none is possible here yet — an experiment runs something, and nothing in this repository can run this design ([`Q-003`](xiangshan/ndf/open/Q-003.md)) |

## Adding a design

Create `designs/<name>/ndf/` with `ndf.yaml` (ID prefixes, layers, edges, lint
config), `README.md` (authority, layout, conventions, status) and
`NDF_changes.md` (the change log). [`NDF.md`](NDF.md) is what the new tree
inherits and what its `ndf.yaml` names under `sources: reference:`;
`scripts/ndf.py designs` will pick it up as soon as the manifest exists. The clause-authoring workflow itself is not written down here yet: the
`ndf-spec` skill this line used to point at belongs to the repository this tree
was scrubbed from and was not carried over. [`NDF.md`](NDF.md) is the authority
in the meantime.

To make it runnable by the flow as well, add `designs/<name>/design.yaml`:

```yaml
design: <name>
title: <one line>
ndf: designs/<name>/ndf
class: dataflow                     # or compute: it chooses the stage defaults
rtl:
  root: designs/<name>/hw           # omit the whole block for a specification
  top: <top_module>
  entry: designs/<name>/hw/<top_module>.py
build: designs/<name>/build         # this design's, exclusively
tests: designs/<name>/tests
surface:                            # a clause-to-code map, when there is one
vt: RVT                             # ASAP7 threshold flavour: RVT, LVT or SLVT
macro-views: designs/<name>/pnr     # only with memory macros: their lef/, lib/, verilog/
flow:                               # only where it differs from its class's defaults
  <stage>: run
  <stage>:
    verdict: n/a                    # this design has no need of what the stage does
    why: >-
      <why, folded over as many lines as it takes>
  <stage>:
    verdict: unserved               # it is owed what the stage does, and nothing here serves it
    why: >-
      <why>
```

A design written in a second HDL as well adds a `rtl-<hdl>:` block beside `rtl:`
(only `spire` so far) naming that source's `root`, `entry`, root class
(`module`) and `reset` style; `scripts/flow.sh --design <name> --hdl spire` then
builds that variant through the same flow into `<build>/spire/`. fir,
fir10ghz, rv32i, aes and jpegdec have one, [`fir/hw-spire/`](fir/hw-spire/README.md),
[`fir10ghz/hw-spire/`](fir10ghz/hw-spire/README.md),
[`rv32i/hw-spire/`](rv32i/hw-spire/README.md),
[`aes/hw-spire/`](aes/hw-spire/README.md) and
[`jpegdec/hw-spire/`](jpegdec/hw-spire/README.md);
[`hdl/scripts/frontend_eq.sh`](../hdl/scripts/frontend_eq.sh) proves a
variant's Verilog equal to the pyCircuit Verilog from reset. A design's `rtl.in-reset`
applies to every variant: a Spire source cannot read its reset, so
`hdl/scripts/spire_export.py` holds those ports in a generated wrapper.

A design whose RTL instantiates **memory macros** (a Spire source through
`spire_hier.macro`, e.g. [`hdl/scripts/spire_fakeram.py`](../hdl/scripts/spire_fakeram.py))
commits their views beside the generator's config — `hdl/scripts/gen-srams.sh
<srams.cfg> <views> <work>` writes `lef/`, `lib/` and `verilog/` — and names the
directory as `macro-views:`. From `rtl` on each stage takes them from there:
`gen-rtl.sh` lists the macros in `<top>.macros` and their models in
`<top>.macros.f` (simulation and lint read those), `synth.sh` keeps each
instance as a black box from its liberty view and counts its area and arcs, and
`lec.sh` cuts each instance into ports on both sides, so the logic around a
macro is proven. `h264` is the first ([`h264/ndf/decisions/D-0017.md`](h264/ndf/decisions/D-0017.md)).

The `flow:` table is the only thing a design says about the flow, and it says
only where the design differs from its class. Every stage in `harness.yaml`
carries a `default:` per class (`scripts/manifest.py defaults <class>` prints
them); a stage the table does not list takes it, and its reason is printed
marked `[inherited]`, so every design still visibly answers for every stage and
a stage added to the flow edits `harness.yaml` alone. A row is `<stage>: run` or
a `verdict:`/`why:` map, and `check` refuses one that only repeats the default.
Two rows are cross-checked rather than trusted — `params` against `surface:` and
`unit` against `tests:`, since the fact that decides them is already in the
manifest. Both manifests are YAML, read by `scripts/manifest.py` alone.

Which stages exist, what each one runs and what each one writes are
[`harness.yaml`](../harness.yaml)'s `stages:` and `artifacts:` blocks, one copy
for every design — so a new tree gets a flow, and a report drawn from the stages
it actually ran, without an edit to [`scripts/flow.sh`](../scripts/README.md).
`scripts/harness.py stages` prints the map, and `scripts/design.py stages <name>`
prints one design's answer to it. A design that needs a stage nobody has written
yet is the one case that adds to that block.

A design that places and routes adds `designs/<name>/pnr/config.mk`, and that
file **must** say `export CORNER = TC`. The vendored asap7 platform defaults to
`CORNER ?= BC`, the FF liberty, so a config that says nothing synthesises,
places and repairs setup against the fast corner and reports optimistic timing.
FF is the right corner for hold and nothing else. TT decides setup and SS is
reported beside it. Declare FF next to TT (`export CORNERS = tc bc`) and SS as
a reported corner (`export REPORT_CORNERS = wc`), plus `TC_LIB_FILES`,
`BC_LIB_FILES` and `WC_LIB_FILES` aliases, as
[`fir/pnr/config.mk`](fir/pnr/config.mk) does. OpenSTA and `repair_timing` then
read setup at TT and hold at FF, and `pnr.sh` times the finished layout once
more at all three and records SS's slack beside TT's. SS decides nothing. A
design whose hard macros have no SS view leaves `REPORT_CORNERS` out until they
do, and `scripts/tests/test_pnr_corner.py` lists it. `hdl/scripts/pnr.sh` refuses a
run that maps at anything but TC or that bounds setup at FF, and the test
checks every config before a run. A run closes only when the deciding corner's
slack clears the design's measured noise floor at that corner
(`scripts/noise.py closure`).

The threshold flavour is stated the same way, never left to a default. ASAP7
and `hdl/scripts/synth.sh` both fall back to RVT, so a design that says nothing
is measured at RVT and its record can only call that the platform's choice. A
design whose `synth` or `pnr` row is not `n/a` names its flavour as `vt:` in
`design.yaml`, which `synth.sh` and `power.sh` read, and every `config.mk`
under its `pnr/`, block configs included, says the same as `export
ASAP7_USE_VT = <vt>`, which ORFS reads. RVT unless the NDF names another, as
fir's CON-TECH-001 names SLVT. `scripts/design-consistency.py` checks both
(`vt` and `vt-pnr`), because two legs measured against different libraries is
the failure [`fir/pnr/config.mk`](fir/pnr/config.mk) explains. A design in a
clone of its own (below) states both there and is checked the same way: its
files are committed in its own repository, but this one's scripts read them.

Then:

```sh
scripts/design-consistency.py scaffold <name>   # the whole file set, in checkable order
scripts/ndf-check.sh --design <name> --update   # seed its own lint budget, deliberately
scripts/design.py check <name>                  # the manifest against the tree
scripts/design-consistency.py check <name>      # the shape against every other design
scripts/flow.sh --design <name> --dry-run       # what would run, and what does not apply
scripts/ndf2harness.py --design <name>          # write the verification harness (dataflow)
scripts/ndf2rtl.py --design <name>              # write the implementation, gated by it
```

## A design this repository does not carry

A design may sit at `designs/<name>/` as a **clone of its own repository** — not
a submodule, and not a tree here. Its history belongs to that repository and is
pushed there; nothing about it is ever committed to this one. The arrangement
exists for a design whose *name* cannot be published, which is the same problem
`.githooks/forbidden-terms.local.txt` solves and is solved the same way: the
path is named in `.git/info/exclude`, per clone, and never in `.gitignore` —
that file is published, so naming the path there would leak exactly the name the
pre-commit hook exists to keep out. The hook is the backstop either way: the
scan reads staged paths as well as staged content, so a stray `git add` of such
a tree is refused rather than merely discouraged.

**To the flow it is a design like any other, and that is the requirement.**
`--design <name>` reads `designs/<name>/design.yaml` by path, so `scripts/flow.sh
--design <name>` runs one with no edit to `flow.sh`, to [`../harness.yaml`](../harness.yaml),
or to this file — and an edit naming it would be the one thing that cannot
happen. What it never is, is *enumerated*: every list of designs (`design.py
list` and every `check` loop, `ndf.py designs`, the tests that walk
`designs/*/…`) comes from `tracked_paths` in [`../scripts/design.py`](../scripts/design.py),
which reads the index rather than the disk, and a bare `pytest` does not
recurse into it ([`conftest.py`](conftest.py); naming its path still runs its
suite). The user's checkout holds such a clone and no worktree does, so a list
read off the disk once made one commit green in every worktree and red in that
checkout. Two more places had to learn
the difference, and neither of them names anything:

- [`../scripts/ndf.py`](../scripts/ndf.py) asks which repository *owns* a tree
  before it calls a clause untracked (`_owner_repo`). `git ls-files` run here
  cannot see one file of a clone, so the whole tree used to read as untracked —
  every clause stranded and every reference dangling, on a tree fully committed
  where it lives. `git log -S`, which tells `retired` from `unknown`, goes
  through the same door for the same reason.
- `designs-index` in [`../scripts/design-consistency.py`](../scripts/design-consistency.py)
  asks for a row in the table above **only for the designs this repository
  carries**. Such a design's row, its README and its `TODO.md` live in its own
  tree, so the navigation layer still closes — it closes there. The check
  reports the rest as a count rather than a name, because that finding is what
  reaches `report`'s Markdown and from there `TODO.md`, which is scanned.

Everything else already held: one build root per design, the canonical shape as
a function of the name, every stage answered for by `flow:` or its class's default. A clone gets no
exemption from any of it — `design.py check <name>` and
`design-consistency.py check <name>` run over it unchanged, and its
`ndf/` lints under the same rules (`ndf.py --design <name> check`); it is only
left out of the loops that run when no design is named.

## One shape, and no exceptions

Every path a design needs is a function of its name and nothing else:
`designs/<name>/{ndf,hw,fw,tests,experiments,build}` — `hw/` for hand-crafted or
vendored hardware source, whoever wrote it, `fw/` for the programs a `compute`
design is judged by (one directory per program), `experiments/` for the runs the
design is *not* for (below), and `build/` for everything a stage generates —
`designs/<name>/ndf-lint-budget.tsv`,
`designs/<name>/tests/data/ndf_rtl_surface.yaml`,
`designs/<name>/tests/test_ndf_surface.py`, and, once its noise floor has been
measured, `designs/<name>/noise.yaml`, which `scripts/noise.py record` writes
(never a hand). A `design.yaml` states those paths to
make them **checkable**, not to choose them, and
[`scripts/design-consistency.py`](../scripts/design-consistency.py) is
what says so — 18 checks over every design, where `n/a` requires the manifest's
reason and a divergence fails.

The rule is worth stating this strongly because the exception is expensive. A
design whose source or tests sit outside its own directory costs a special case
in every script that walks `designs/`, and those special cases are invisible
until one of them silently excludes a *sibling* — a `testpaths` pointing at one
design's tests means a bare `pytest` runs that suite and none of the others.
The divergence baseline is therefore empty and asserted by set equality: a new
divergence fails, and so does a baseline row that has quietly started passing.
The `design-consistency` skill — in the repository this tree was scrubbed from,
not carried here —
carries the procedure for adding a design and for relocating one.
