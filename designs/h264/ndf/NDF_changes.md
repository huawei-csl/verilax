# NDF change log — `designs/h264/ndf/`

**One entry per landed change to [this tree](.), newest first.** The protocol is
the one [`../../NDF.md`](../../NDF.md) sets out under **The change log**.

---

### 2026-12-21 — the verif clauses say how strongly they are checked: `gate=`

- **Author:** agent · **Commit:** this entry's
- **Scope:** `50-verification/acceptance.md` · prefixes `VER` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** the format's `gate=` key (`docs/ndf-harness` FMT-META-001), valued
  from the strength ladder HAR-FREE-002. Each value is the rung of the
  strongest stage that runs the clause's tests today, read off
  `designs/h264/tests` (its `conftest.py` markers and `README.md`), the surface
  map `tests/data/ndf_rtl_surface.yaml`, `hdl/scripts/conform.sh` and
  `harness.yaml`'s `unit`, `params` and `conform-*` stages. The `conform-*`
  legs run on the Spire implementation (`scripts/flow.sh --design h264 --hdl
  spire`, D-0009); the pyCircuit front end has no source to run them on.
- **Clauses added:** none
- **Clauses modified:** `VER-GOLD-001`, `VER-ERR-001`, `VER-FUZZ-001`,
  `VER-RATE-001`, `VER-SIG-001` (`gate=simulation`: `test_rtl_golden.py`,
  `test_rtl_errors.py`, `test_rtl_fuzz.py` drive the artifact through
  `h264_sim.py` and run in the `conform-rtl`, `conform-synth` and
  `conform-pnr` legs; `test_rtl_ports.py` is `needs_rtl`, the `conform-rtl`
  leg); `VER-XDEC-001`, `VER-TAB-001`, `VER-PIN-001`, `VER-STREAM-001`
  (`gate=unit`: `test_xdec.py`, `test_corpus.py`, `test_tables.py`,
  `test_h264_oracle.py` need no artifact and run in the `unit` stage);
  `VER-CODES-001`, `VER-HIER-001` (`gate=unit`: the proofs they name —
  `codes_check.py` and `hdl/scripts/spire_hier_eq.sh` — are called from
  `test_*_spire.py`, which run in the `unit` stage, and no equivalence stage
  runs them); `VER-TIME-001` (`gate=unit`: of the clause, only the SDC's period
  equal to `CON-TIME-001` is checked by a stage on the ladder, the `params`
  stage's surface row `clock`; the routed layout's slack is `pnr`'s, which the
  ladder does not rank). Metadata only; no body, `since=` or baseline change.
- **Invalidates:** nothing measured. `scripts/ndf.py coverage` now splits this
  tree's verif clauses and the L1 contracts they verify by rung.

### 2026-12-21 — D-0020: h264_iplane stays whole, its netlist resting on simulation

- **Author:** agent · **Commit:** this entry's
- **Scope:** `decisions/D-0020.md`, `10-architecture/structure.md` · prefixes `D`, `ARCH` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user's call of 2026-12-17 on `lec`'s undecided `h264_iplane`, recorded.
- **Clauses added:** `D-0020`.
- **Clauses modified:** `ARCH-HIER-001` (names the one module not split; normative block unchanged; `since=` not bumped).
- **Invalidates:** nothing.

### 2026-12-21 — D-0019: registers between the units, for 2.5 ns

- **Author:** agent · **Commit:** this entry's
- **Scope:** `decisions/D-0019.md`, `10-architecture/structure.md` · prefixes `D`, `ARCH` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user's call of 2026-12-21 to keep [[CON-TIME-001]]'s 2 500 ps and pipeline; the 2.5 ns layout of `4e4264dc` timed again at TT.
- **Clauses added:** `D-0019`.
- **Clauses modified:** `ARCH-PARSE-001` (parse's token register; `h264_eos` waits on it), `ARCH-SD-001` and `ARCH-BLK-001` (every read waits for `t_ready` / `c_ready`), `ARCH-CTX-002` (a vector token waits a cycle), `ARCH-RESID-001` (rows through a skid buffer), `ARCH-INTER-001` (a register before `h264_qpel`, a skid buffer after it). Normative blocks otherwise unchanged; `since=` not bumped.
- **Invalidates:** every `synth`, `lec`, `pnr`, `signoff` and `power` figure of the Spire implementation, and `conform-rtl`'s cycle count (28 176 269 → 28 226 862).

### 2026-12-18 — Q-002: the subset the baseline decodes, and its Verilog simulated

- **Author:** agent · **Commit:** this entry's
- **Scope:** `open/Q-002.md` · prefix `Q` · baseline `spec-v0.1`
- **Kind:** question
- **Source:** `hw/baseline/sim.py subset` (the corpus regenerated within the
  subset, under Bluesim and Verilator) and `sim.py --engine verilog` (the
  emitted Verilog of `mkTH` under Verilator) against [[VER-MODEL-002]].
- **Clauses added:** none.
- **Clauses modified:** none. `Q-002` stays open: the subset is stated and
  every corpus stream within it equals the model; the vendored sources are
  simulated as Verilog; `synth` → `pnr` of the baseline remains.
- **Invalidates:** nothing.

### 2026-12-17 — D-0018: h264_qpel's six-tap filter as a module of its own

- **Author:** agent · **Commit:** this entry's
- **Scope:** `decisions/D-0018.md`, `10-architecture/structure.md` · prefixes `D`, `ARCH` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user's call of 2026-12-17, after `lec` left `h264_qpel` undecided under every engine tried.
- **Clauses added:** `D-0018`.
- **Clauses modified:** `ARCH-INTER-001` (names `h264_tap16` and `h264_tap21`; the normative block unchanged; `since=` not bumped).
- **Invalidates:** `synth`'s per-module figures for `h264_qpel` and `h264_inter`, and every `lec` row of `h264_qpel`.

### 2026-12-16 — D-0017: the line buffers as FakeRAM macros

- **Author:** agent · **Commit:** this entry's
- **Scope:** `decisions/D-0017.md`, `open/Q-004.md` · prefixes `D`, `Q` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user's call of 2026-12-16 on [[Q-004]] (reading 1, as a
  route through the flow any design can take); `hdl/scripts/gen-srams.sh`.
- **Clauses added:** `D-0017`.
- **Clauses modified:** none. `Q-004` stays open, with where reading 1 stands:
  macros generated and bound from `rtl` to `lec`, the layout and a gate-level
  run still to come.
- **Invalidates:** the `synth` figures quoted per unit in `hw-spire/README.md`
  with a line buffer "mapped to flip-flops"; the line buffers are macros now.

### 2026-12-16 — Q-002: the baseline's sub-8x8 fault is upstream's; six fixes

- **Author:** agent · **Commit:** this entry's
- **Scope:** `open/Q-002.md` · prefix `Q` · baseline `spec-v0.1`
- **Kind:** question
- **Source:** `hw/baseline/sim.py` against [[VER-MODEL-002]], and reading
  `mkInterpolator.bsv` and `mkPrediction.bsv` where it pointed; H.264
  6.4.11.7 for neighbour C ([[DEC-MVP-001]]).
- **Clauses added:** none.
- **Clauses modified:** none. `Q-002` stays open: the cause of the sub-8x8
  fault is answered (six faults in upstream's source, fixed in
  `hw/baseline/fixes/`; the matrix equal throughout), what remains is the
  narrower subset the baseline decodes and running it through the flow.
- **Invalidates:** the matrix figures recorded for the baseline before
  `fixes/` describe upstream as written, which `H264_BASELINE_FIXES=0` still
  builds.

### 2026-12-16 — Q-002: the baseline compiles, and decodes all but sub-8x8 partitions

- **Author:** agent · **Commit:** this entry's
- **Scope:** `open/Q-002.md` · prefix `Q` · baseline `spec-v0.1`
- **Kind:** question
- **Source:** `hw/baseline/build.sh` (the open-source `bsc` 2026.07.1 and four
  patch classes) and `hw/baseline/sim.py matrix` (MIT's `mkTH` under Bluesim
  held to [[VER-MODEL-002]] on generated streams).
- **Clauses added:** none.
- **Clauses modified:** none. `Q-002` stays open, with where reading 1 stands:
  compiled, equal to the model except where an 8 x 4, 4 x 8 or 4 x 4
  sub-macroblock partition occurs, and the cause (upstream or compiler) not
  known; on the corpus, equal on none (a second PPS, I_PCM, a QP
  overflow, and the 1 x 1 stream).
- **Invalidates:** nothing.

### 2026-12-16 — a slice waiting for `go` is dropped on a refusal

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/structure.md`, `decisions/D-0016.md` · prefixes `ARCH`, `D` · baseline `spec-v0.1`
- **Kind:** refined, decision
- **Source:** `ARCH-SD-001` (the unit is `h264_sd`'s once its header is
  read, and dropped on `restart`), `ARCH-DPB-001` (classes 7 and 6 at the
  header, before `go`), and the emitted Verilog stopping after a class-7
  refusal under the Verilator harness.
- **Clauses added:** none.
- **Clauses modified:** `ARCH-TOP-003` — the `go` row: the kept unit is
  dropped if `parse` is told of a refusal while it waits. `D-0016` — point 7,
  why. No `since=` moved.
- **Invalidates:** nothing measured. `h264_parse` gains one term in the
  front's drop.

### 2026-12-16 — the signal list's count corrected

- **Author:** agent · **Commit:** this entry's
- **Scope:** `30-interfaces/streams.md` · prefix `IO` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** `IO-SIG-002`'s own block, which lists 27 signals, and the
  emitted top module, whose ports are those 27 (`tests/test_rtl_ports.py`,
  VER-SIG-001).
- **Clauses added:** none.
- **Clauses modified:** `IO-SIG-002` — the sentence after the block said
  twenty-six signals; the block has twenty-seven (277 bits was right). No
  signal, width or `since=` changed.
- **Invalidates:** nothing.

### 2026-12-16 — the top stated, and the stream's end

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/structure.md`, `decisions/D-0016.md` · prefixes `ARCH`, `D` · baseline `spec-v0.1`
- **Kind:** added, refined, decision
- **Source:** this tree's `ARCH-TOP-002`, `ARCH-SD-001`, `ARCH-CTX-002`,
  `ARCH-RESID-001`, `ARCH-DPB-001`, `ARCH-DBF-002`, `ARCH-PORT-001`,
  `IO-IN-001`, `IO-ERR-001`, `DEC-ERR-002` and `D-0014`; the golden model's
  `decode`; the top written from them (`hw-spire/h264_top.py`, `tee.py`,
  `eos.py`) and held to the model's frames and refusals.
- **Clauses added:** `ARCH-TOP-003` — `h264_top`: the units joined as
  `ARCH-TOP-002` draws, `h264_sd`'s tokens forked to `ctx` and `resid` by
  `h264_tee`, `ctx`'s split by kind, `go` and `pic_end`, the refusals routed,
  the units after `ctx` told only of `dpb`'s `drop`. `D-0016` — why the tee,
  why only `drop` reaches the units after `ctx`, how the stream's end is
  closed, which class wins in one cycle.
- **Clauses modified:** `ARCH-NAL-001` (after `in_last`, no byte until the
  stream is closed). `ARCH-PARSE-001` (the block `h264_eos`: class 9 for a
  stream ending inside a picture, discarding set either way; depends on
  `IO-IN-001` and `DEC-ERR-002`). No `since=` moved.
- **Invalidates:** nothing measured. `h264_nal` (308 generic cells, was 299),
  `h264_bitreader` (an `idle` output), `h264_sh` (an `eos` input) and
  `h264_parse` (`go`; 14 modules) change with it.

### 2026-12-16 — the memory unit stated

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/structure.md`, `decisions/D-0015.md` · prefixes `ARCH`, `D` · baseline `spec-v0.1`
- **Kind:** added, refined, decision
- **Source:** this tree's `ARCH-TOP-002`, `IO-MEM-001`, `ARCH-INTER-001`,
  `ARCH-DBF-002` and `D-0013`; the module written from them
  (`hw-spire/mem.py`) and held to `IO-MEM-001`.
- **Clauses added:** `ARCH-PORT-001` — `h264_mem`: the chosen source's
  request on the port in the cycle it is offered, kept there until taken;
  when both offer, the one not taken last; a write with every byte, a read
  with wdata and wmask 0; every response to `inter`. `D-0015` — why in turn,
  why no register between the sources and the port.
- **Clauses modified:** `ARCH-TOP-002` (the `mem` row names
  `ARCH-PORT-001`). No `since=` moved.
- **Invalidates:** nothing measured.

### 2026-12-16 — the picture unit stated

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/structure.md`, `decisions/D-0014.md` · prefixes `ARCH`, `D` · baseline `spec-v0.1`
- **Kind:** added, refined, decision
- **Source:** this tree's `ARCH-TOP-002`, `ARCH-SH-001`, `ARCH-FS-001`,
  `ARCH-DBF-002`, `DEC-POC-001`, `DEC-FN-001`, `DEC-REF-001`, `DEC-RPL-001`,
  `DEC-OUT-002`, `DEC-ERR-002`, `IO-PIC-001` and `IO-ERR-001`; the golden
  model's `_begin`, `_reflist`, `_finish`, `_mark` and `_refuse`; the module
  written from them (`hw-spire/dpb.py`) and held to them.
- **Clauses added:** `ARCH-DPB-001` — `h264_dpb`: the tokens kept as they
  come (a first slice's marking operations, each P slice's modifications);
  a header taken once, a picture's first slice only after the picture before
  it is announced; frame_num, the store and POC in a cycle; the initial list
  in a cycle and a modification a cycle; `go`; the marking at `pic_end`, an
  operation a cycle; one announcement register; a refusal drops only the
  picture being decoded. `D-0014` — why the marking is at the picture's end,
  why one announcement register, why the tokens are kept and the slice's data
  waits for `go`, and what the top must do.
- **Clauses modified:** `ARCH-TOP-002` (the `dpb` row names `ARCH-DPB-001`;
  `parse <-> dpb` carries the tokens, the picture's end and `go`; `dpb -> ctx`,
  RefPicList0 by store, added; `dpb <-> dbf` carries the picture dropped). No
  `since=` moved.
- **Invalidates:** nothing measured.

### 2026-12-16 — the deblocking unit stated

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/structure.md`, `decisions/D-0013.md` · prefixes `ARCH`, `D` · baseline `spec-v0.1`
- **Kind:** added, refined, decision
- **Source:** this tree's `ARCH-TOP-002`, `ARCH-DBF-001`, `ARCH-CTX-002`,
  `ARCH-RECON-001`, `ARCH-MEM-002`, `ARCH-FS-001`, `IO-MEM-001`,
  `DEC-DBF-001`, `DEC-BS-001`, `DEC-DBT-001`, `DEC-DBFL-001` and
  `DEC-ERR-002`; the golden model's `deblock`, `_bs` and `_filter`; the
  module written from them (`hw-spire/dbf.py`) and held to the model's
  deblocked frames.
- **Clauses added:** `ARCH-DBF-002` — `h264_dbf` with `h264_dbfl` and
  `h264_dbfc`: a macroblock taken whole into flip-flops, each edge filtered a
  line a cycle by rotating the macroblock past the filters, the left
  macroblock kept whole, `lb_dbf` read once a macroblock and written once,
  the writes as `ARCH-DBF-001` orders them, `done` to dpb; at most 282 cycles
  a macroblock besides its rows. `D-0013` — why the rotation, why `ctx` tells
  `dbf` the slice's filter fields, and that the next picture waits for `done`.
- **Clauses modified:** `ARCH-TOP-002` (the `dbf` row names `ARCH-DBF-002`;
  `parse <-> ctx` carries the slice's header fields; `ctx -> dbf` carries the
  macroblock's place, qP and the slice's filter fields; `dpb <-> dbf`, the
  picture's store and the picture written, added). `ARCH-CTX-002` (what goes
  to `dbf` after a macroblock: its place, qP for it and its neighbours,
  whether it and its edges 0 are filtered, the slice's offsets and
  `chroma_qp_index_offset`). No `since=` moved.
- **Invalidates:** nothing measured. `h264_ctx` changes with it (its MB token,
  three header fields more as inputs).

### 2026-12-16 — the inter-prediction unit stated

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/structure.md`, `decisions/D-0012.md` · prefixes `ARCH`, `D` · baseline `spec-v0.1`
- **Kind:** added, refined, decision
- **Source:** this tree's `ARCH-TOP-002`, `ARCH-CTX-002`, `ARCH-INTRA-001`,
  `ARCH-FS-001`, `IO-MEM-001`, `DEC-MC-001`, `CON-RATE-001` and
  `DEC-ERR-002`; the golden model's `_inter_pred`, `luma_sample` and
  `chroma_sample`; the module written from them (`hw-spire/inter.py`) and
  held to the prediction the model forms for every P and P_Skip macroblock.
- **Clauses added:** `ARCH-INTER-001` — `h264_inter` with `h264_qpel` and
  `h264_epel`: 32 jobs a macroblock (each 4x4 luma block with its own vector,
  then the Cb and Cr 2x2 piece it covers), each reading only the window its
  fractions need, clipped to the frame, a row of the store a request or two;
  two windows in flip-flops, reads issued only into a free one; a luma row a
  cycle, a chroma piece a cycle, Cb out a block at a time and Cr after it;
  96 beats a macroblock in intra's order; a restart drops the macroblock,
  discards the reads still to come and keeps an offered request on the port
  until it is taken. `D-0012` — why block by block, why two windows, and why
  the PART token carries the macroblock's place.
- **Clauses modified:** `ARCH-TOP-002` (the `inter` row names
  `ARCH-INTER-001`; `ctx -> inter` carries the macroblock's column and row;
  `parse -> inter`, the frame's size, added). `ARCH-CTX-002` (each vector goes
  out with the macroblock's column and row). No `since=` moved.
- **Invalidates:** nothing measured. `h264_ctx` changes with it (its PART
  token's `a` field, 22 bits).

### 2026-12-16 — the intra-prediction and reconstruction units stated

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/structure.md`, `decisions/D-0011.md` · prefixes `ARCH`, `D` · baseline `spec-v0.1`
- **Kind:** added, refined, decision
- **Source:** this tree's `ARCH-TOP-002`, `ARCH-MEM-002`, `ARCH-CTX-002`,
  `ARCH-RESID-001`, `DEC-RECON-001`, `DEC-IAVAIL-001`, `DEC-I4-001`,
  `DEC-I16-001`, `DEC-ICH-001` and `DEC-ERR-002`; the golden model's
  prediction functions; the modules written from them (`hw-spire/intra.py`,
  `hw-spire/recon.py`) and held to the macroblocks the model reconstructs.
- **Clauses added:** `ARCH-INTRA-001` — `h264_intra` with `h264_i4pred` and
  `h264_iplane`: 96 beats a macroblock in block order (I_PCM's in read
  order), `lb_intra` read at columns x and x + 1 and written at x, the corner
  kept, the left column in flip-flops, Intra_4x4 from the rows returned by
  `recon`, the plane constants in a cycle; refuses nothing.
  `ARCH-RECON-001` — `h264_recon`: no state, one beat a cycle, Clip1 of
  prediction plus residual, the row to `dbf` and back to `intra`.
  `D-0011` — class 5 is `ctx`'s, `ctx` tells `intra` each macroblock,
  I_PCM's samples come through `resid`.
- **Clauses modified:** `ARCH-TOP-002` (the `intra` and `recon` rows name
  their clauses; `intra` holds `lb_intra` and the left column; `ctx -> intra`
  carries each macroblock's kind, modes and availability; `parse -> resid`
  and `resid -> recon` carry I_PCM's samples; `intra -> recon` stated).
  `ARCH-CTX-002` (the per-macroblock token for `intra`; class 5 refused at
  the macroblock's last token). `ARCH-RESID-001` (I_PCM's samples out in read
  order). No `since=` moved.
- **Invalidates:** nothing measured. `h264_ctx` and `h264_resid` as written
  owe the `ARCH-CTX-002` and `ARCH-RESID-001` changes.

### 2026-12-16 — the residual unit stated

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/structure.md` · prefixes `ARCH` · baseline `spec-v0.1`
- **Kind:** added, refined
- **Source:** this tree's `ARCH-SD-001`, `DEC-CAVLC-001`, `DEC-QP-001`,
  `DEC-DQ-001`, `DEC-IT-001`, `DEC-RECON-001` and `DEC-ERR-002`; the module
  written from it (`hw-spire/resid.py`) and held to the residual the golden
  model computes for each macroblock.
- **Clauses added:** `ARCH-RESID-001` — `h264_resid` and its pass module
  `h264_it4`: takes `h264_sd`'s token stream; walks each macroblock's blocks
  from its QP token, P_Skip and I_PCM excepted; levels dequantised as they
  are taken; the DC transforms after their blocks; a 4x4 block's row pass in
  one cycle and its rows out one a cycle; 24 blocks out per macroblock, a row
  a beat; 16-bit values throughout, as DEC-IT-001 bounds them, and a rounding
  that does not wrap; at most 122 cycles a macroblock besides its tokens.
- **Clauses modified:** `ARCH-TOP-002` (the `resid` row names
  `ARCH-RESID-001`; `parse -> resid` carries `chroma_qp_index_offset` in
  place of QPC, which `resid` derives). No `since=` moved.
- **Invalidates:** nothing measured.

### 2026-12-15 — the neighbour-context unit stated

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/structure.md` · prefixes `ARCH` · baseline `spec-v0.1`
- **Kind:** added, refined
- **Source:** this tree's `ARCH-CTX-001`, `ARCH-SD-001`, `DEC-NC-001`,
  `DEC-I4MODE-001`, `DEC-PART-001`, `DEC-MVP-001`, `DEC-SKIP-001`,
  `DEC-BS-001`, `ARCH-FS-001` and `IO-ERR-001`; the module written from it
  (`hw-spire/ctx.py`) and held to what the golden model derives of each
  macroblock.
- **Clauses added:** `ARCH-CTX-002` — `h264_ctx`: takes `h264_sd`'s token
  stream; when `lb_info` is read and written; nC answered in the cycle asked;
  the Intra_4x4 modes and each partition's vector and store out with the
  token that completes them; RefPicList0 by store an input held by `dpb`; the
  context the filter needs, per 4x4 block, for the macroblock and its
  neighbours above and to the left; classes 6 and 8 refused in the cycle the
  macroblock's last token is taken, after any refusal of `parse`'s in its
  residual, as the model orders them.
- **Clauses modified:** `ARCH-CTX-001` (an I_PCM bit per macroblock in the
  `lb_info` entry, 185 bits in 192: the filter takes `qPp = 0` across an
  I_PCM macroblock's edge, which QPY does not say). No `since=` moved.
- **Invalidates:** nothing measured.

### 2026-12-15 — the slice-data sequencer stated

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/structure.md` · prefixes `ARCH` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** this tree's `DEC-SD-001`, `DEC-MBL-001`, `DEC-MBT-001`,
  `DEC-CBP-001`, `DEC-CAVLC-001`, `DEC-ERR-002`, `IO-ERR-001` and
  `ARCH-SH-001`; the module written from it (`hw-spire/sd.py`) and held to
  what the golden model reads of each slice's data as it decodes.
- **Clauses added:** `ARCH-SD-001` — `h264_sd`: the slice data, each
  macroblock's layer and its residual's walk on `h264_blk`, one read a cycle;
  what goes out as tokens on one valid/ready stream; nC asked for before each
  coded block; the refusals parse makes in slice data with their class; the
  picture in progress it holds for `h264_sh`; and the refusals made by the
  units that hold what parse does not, which reach it as `restart`.
- **Clauses modified:** `ARCH-PARSE-001` (its last sentence names
  `ARCH-SD-001`; no syntax sequencer of `parse` is left to `Q-005`);
  `ARCH-BLK-001` (an `abort` that makes the reader idle when its parent drops
  the unit). No `since=` moved.
- **Invalidates:** nothing measured.

### 2026-12-15 — the residual block reader stated

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/structure.md` · prefixes `ARCH` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** this tree's `DEC-BLK-001`, `DEC-CT-001`, `DEC-LVL-001`,
  `DEC-TZ-001`, `DEC-RB-001` and `IO-ERR-001`; the module written from it
  (`hw-spire/blk.py`) and held to the golden model's `read_block`.
- **Clauses added:** `ARCH-BLK-001` — `h264_blk`: one block of coefficients
  read one syntax element a cycle on the four CAVLC decoders, the trailing
  ones' signs as one read, the coefficients sent as (position, level) tokens
  on a valid/ready stream while the runs are read, TotalCoeff at the end, the
  refusals with their class, and a bit string that is no code counted as 16
  bits long, as the model reads it.
- **Clauses modified:** `ARCH-PARSE-001` (its last sentence names
  `ARCH-BLK-001` for one block; the slice data, macroblock layer and a
  macroblock's residual stay with `Q-005`). No `since=` moved.
- **Invalidates:** nothing measured.

### 2026-12-15 — the slice-header sequencer stated

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/structure.md` · prefixes `ARCH` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** this tree's `DEC-SH-001`, `DEC-ERR-002`, `DEC-NALT-001` and
  `ARCH-PS-002`; the module written from it (`hw-spire/sh.py`) and held to the
  golden model's `read_slice_header`.
- **Clauses added:** `ARCH-SH-001` — `h264_sh`: one read a cycle, the PPS and
  its SPS looked up a cycle each, what refuses with which class, what is
  discarded, the discarding state and the active SPS it holds, the loops'
  entries as tokens on a valid/ready stream, and the header held at its end.
- **Clauses modified:** `ARCH-PARSE-001` (its last sentence names
  `ARCH-SH-001` for the slice header; the slice data, macroblock layer and
  residual sequencers stay with `Q-005`). No `since=` moved. No clause of
  `20-behavior/` changed: the golden model's two header loops were found one
  off `DEC-SH-001`'s bounds (one modification too many allowed, one marking
  operation too few) and the model was corrected to the clause.
- **Invalidates:** nothing measured.

### 2026-12-15 — the parameter-set sequencer stated

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/structure.md` · prefixes `ARCH` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** this tree's `DEC-SPS-001`, `DEC-PPS-001` and `ARCH-PS-001`; the
  module written from it (`hw-spire/ps.py`) and held to the golden model.
- **Clauses added:** `ARCH-PS-002` — `h264_ps`, one read a cycle on the window
  and parse's one `h264_expg`, which reads are taken together, when it waits,
  when it ends the unit (skipped before the id, unusable after it), the extra
  cycle of an SPS, and the memories' one same-cycle read port each.
- **Clauses modified:** `ARCH-PARSE-001` (its last sentence names
  `ARCH-PS-002` for the parameter sets; the slice header, macroblock layer
  and residual sequencers stay with `Q-005`). No `since=` moved.
- **Invalidates:** nothing measured.

### 2026-12-15 — a generated corpus reaches every row; Q-003 closed, Q-006 opened

- **Author:** agent · **Commit:** this entry's
- **Scope:** `open/Q-003.md`, `open/Q-006.md`, `README.md` · baseline `spec-v0.1`
- **Kind:** question
- **Source:** `tests/h264_gen.py` and `tests/h264_corpus.py`, written from this
  tree; `ffmpeg` 6.1.1 on the desktop, run on every corpus stream.
- **Clauses added:** `Q-006` — whether an operation 3 or 4 after operation 6
  can unmark the picture being decoded; the model and `ffmpeg` read it
  differently, and the generator puts operation 6 last until it is answered.
- **Clauses modified:** `Q-003` closed: twelve generated streams, 290 pictures,
  reach every item of every row of `VER-STREAM-001`, and every frame equals
  `ffmpeg`'s (`VER-XDEC-001`); what it did not close is listed at its foot.
  No `since=` moved; no behaviour or verification clause changed.
- **Invalidates:** nothing measured.

### 2026-12-14 — every block a module, each proven; the parser's first blocks

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/structure.md`, `50-verification/acceptance.md`, `decisions/D-0010.md` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user's instruction of 2026-12-14 that the emitted RTL be split
  into smaller sub-blocks which can be proven.
- **Clauses added:** `ARCH-HIER-001`, `ARCH-PARSE-001`, `VER-CODES-001`,
  `VER-HIER-001`, `D-0010`.
- **Clauses modified:** none. No `since=` moved.
- **Invalidates:** nothing measured.

### 2026-12-14 — the model held to ffmpeg; the implementation begun in Spire

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/structure.md`, `decisions/D-0009.md`, `open/Q-003.md`, `README.md` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user's instruction of 2026-12-14 to try Spire HDL; ffmpeg 6.1.1
  installed by the user the same day.
- **Clauses added:** `D-0009`.
- **Clauses modified:** `ARCH-NAL-001` — passes types 2 to 4 (so that `parse`
  refuses them, as `DEC-NALT-001` requires; it said they were dropped), and
  states the token interface to `parse`; `ARCH-TOP-002`'s `nal -> parse` line
  names the tokens. `Q-003` records where it stands: every frame of the
  archive's twelve streams equals ffmpeg's; the corpus is still open. No
  `since=` moved.
- **Invalidates:** nothing measured.

### 2026-12-14 — the tree rewritten to generate the decoder; the projection superseded

- **Author:** agent · **Commit:** this entry's
- **Scope:** the whole tree · prefixes `CHR` `DEF` `ARCH` `DEC` `IO` `CON` `VER` `D` `Q` (`DEF` registered) · baseline `spec-v0.1`
- **Kind:** superseded
- **Source:** the user's instruction of 2026-12-14 that the tree could not
  generate the accelerator, with the user's choices of profile (Constrained
  Baseline), rate (1080p30) and memory plan (frames outside, line buffers
  inside); ITU-T H.264 for every behaviour clause (`origin=h264#…`); the
  vendored `CAVLC.bsv` for the coeff_token and total_zeros codes, evaluated from
  its source ([`D-0008`](decisions/D-0008.md)).
- **Clauses added:** `CHR-INTENT-002`, `CHR-SCOPE-003`, `CHR-SCOPE-004`;
  `DEF-NAL-001`, `DEF-DESC-001`, `DEF-MB-001`, `DEF-NB-001`, `DEF-PIC-001`,
  `DEF-ABBR-001`; `ARCH-TOP-002`, `ARCH-MEM-002`, `ARCH-FS-001`,
  `ARCH-DBF-001`, `ARCH-NAL-001`, `ARCH-PS-001`, `ARCH-CTX-001`,
  `ARCH-RESET-001`; `DEC-SCOPE-002`, `DEC-PROC-002`, `DEC-NALT-001`,
  `DEC-SPS-001`, `DEC-PPS-001`, `DEC-SH-001`, `DEC-SD-001`, `DEC-MBL-001`,
  `DEC-MBT-001`, `DEC-CBP-001`, `DEC-CAVLC-001`, `DEC-BLK-001`, `DEC-NC-001`,
  `DEC-CT-001`, `DEC-LVL-001`, `DEC-TZ-001`, `DEC-RB-001`, `DEC-RECON-001`,
  `DEC-QP-001`, `DEC-DQ-001`, `DEC-IT-001`, `DEC-I4MODE-001`,
  `DEC-IAVAIL-001`, `DEC-I4-001`, `DEC-I16-001`, `DEC-ICH-001`,
  `DEC-PART-001`, `DEC-MVP-001`, `DEC-SKIP-001`, `DEC-MC-001`, `DEC-DBF-001`,
  `DEC-BS-001`, `DEC-DBT-001`, `DEC-DBFL-001`, `DEC-POC-001`, `DEC-FN-001`,
  `DEC-REF-001`, `DEC-RPL-001`, `DEC-OUT-002`, `DEC-ERR-002`; `IO-SIG-002`,
  `IO-IN-001`, `IO-MEM-001`, `IO-PIC-001`, `IO-ERR-001`; `CON-TECH-001`,
  `CON-RATE-001`, `CON-SIZE-001`, `CON-IR-001`; `VER-MODEL-002`,
  `VER-XDEC-001`, `VER-TAB-001`, `VER-STREAM-001`, `VER-ERR-001`,
  `VER-FUZZ-001`, `VER-RATE-001`, `VER-SIG-001`, `VER-TIME-001`;
  `D-0002` … `D-0008`; `Q-002` … `Q-005`.
- **Clauses modified:** superseded on the user's instruction, kept in place:
  `CHR-INTENT-001` → `CHR-INTENT-002`, `CHR-SCOPE-001` → `CHR-SCOPE-003`,
  `CHR-SCOPE-002` → `CHR-SCOPE-004`, `ARCH-TOP-001` → `ARCH-TOP-002`,
  `ARCH-MEM-001` → `ARCH-MEM-002`, `DEC-PROC-001` → `DEC-PROC-002`,
  `IO-SIG-001` → `IO-SIG-002`, `VER-MODEL-001` → `VER-MODEL-002` (its `model=`
  binding removed, so the harness role has one address), `D-0001` → `D-0002`.
  The two placeholders closed in place: `CON-TIME-001` from `level=tbd` to
  2500 ps, `VER-GOLD-001` from `level=tbd` to the criterion it now states.
  `VER-PIN-001` now verifies `CHR-SCOPE-004`, the baseline. `Q-001` closed by
  `D-0002`. `ndf.yaml`: `project` renamed `h264`, the sources rewritten.
  No `since=` moved; every clause is `since=0.1`.
- **Invalidates:** `design.yaml`'s flow table (generator and consumer stages
  move from `n/a`/`unserved` to `run`, and report MISSING until the
  implementation exists); the README rows that counted 3 stages run.

### 2026-12-08 — the user's review: the projection and the oracle confirmed

- **Author:** agent · **Commit:** this entry's
- **Scope:** `decisions/D-0001.md`, `README.md` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user's review of 2026-12-08.
- **Clauses added:** none.
- **Clauses modified:** `D-0001` — a confirmation note; no substance changed.
  `VER-MODEL-001` is confirmed as written: any conforming decoder, bound to the
  `ffmpeg` driver. The reference decoder the authors tested against stays
  outside the repository.
- **Invalidates:** nothing. [`Q-001`](open/Q-001.md) is untouched and open: no
  Bluespec compiler, no oracle run, no redistributable stream, no memory plan.

### 2026-12-07 — tree opened at `spec-v0.1`, projecting the sources vendored with it

- **Author:** agent · **Commit:** this entry's
- **Scope:** the whole tree · prefixes `CHR` `ARCH` `DEC` `IO` `CON` `VER` `D` `Q` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** `hw/upstream/release/mkH264.bsv`, `mkTH.bsv`, `IH264.bsv`,
  `H264Types.bsv` and `hw/upstream/readme.txt` at the pin `hw/README.md` names
  (`origin=` on each projected clause); this tree for the rule that it projects
  ([`D-0001`](decisions/D-0001.md)).
- **Clauses added:** `CHR-INTENT-001`, `CHR-SCOPE-001`, `CHR-SCOPE-002`;
  `ARCH-TOP-001`, `ARCH-MEM-001`; `DEC-PROC-001`; `IO-SIG-001`; `VER-MODEL-001`,
  `VER-PIN-001`; two `level=tbd` placeholders, `CON-TIME-001` and
  `VER-GOLD-001`; `D-0001`; `Q-001`.
- **Clauses modified:** none. Every clause carries `since=0.1` and `status=draft`.
- **Invalidates:** nothing — there was no prior state.
