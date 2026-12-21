# NDF change log — MemPool

Newest entry first. Conventions: [`../../NDF.md`](../../NDF.md) § The change log.

---

### 2026-12-21 — the verif clauses say how strongly they are checked: gate=

- **Author:** agent · **Commit:** this entry's
- **Scope:** `50-verification/acceptance.md` · prefix `VER` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** the format's `gate=` key (docs/ndf-harness FMT-META-001, valued from the strength
  ladder of HAR-FREE-002: the strongest stage that runs a check of the clause today);
  `design.yaml`'s `flow:` table (`isa` and `lec` unserved; `params`, `impl-gate`,
  `check-backends`, `sweep` and `model` n/a) and `harness.yaml`'s class defaults (`unit`
  runs the tests with `-m "not needs_sim and not needs_rtl"`); `hdl/scripts/conform.sh` (the
  `conform-rtl` leg selects `needs_sim or needs_rtl`, the gate legs `needs_sim`: here only
  `tests/test_gate_netlists.py`, which runs `hello`, `spm`, `isa`, `latency`, `matmul`,
  `contend`, `sys` and `lock` on the `tile` configuration); `tests/` and `tests/sw/`;
  `reports/reproduction/make_report.py`; the decisions that cite each clause; the board's
  `reports/status/logs/stages.tsv`.
- **Clauses modified:**
  - `gate=simulation` — [[VER-ISA-001]], [[VER-MM-001]], [[VER-LAT-001]], [[VER-ADDR-001]]:
    the self-checking programs the conform legs run on the tile's RTL and gate netlists check
    part of each — `isa.c` the instructions' results (not the differential against a golden
    model, whose `isa` stage is unserved), `contend.c`, `lock.c` and `isa.c` the AMOs and
    LR/SC (no litmus shapes), `latency.c` the 1/3/5 cycles, `spm.c` one core's writes read
    back by another and each core's sequential region.
  - `gate=unit` — [[VER-NET-001]], [[VER-HYB-001]], [[VER-TOL-001]], [[VER-STRUCT-001]],
    [[VER-SELF-001]]: checked in part by unit-stage tests only — `test_net.py`'s generators on
    small TopH/Top1/Top4 models (zero-load mix, saturation, `p_local` = 1 at 1 cycle; the
    256-core curves are a report script's, not a stage's); `test_reproduction_report.py`'s
    ledger lint (VER-TOL-001's kinds, four verdicts, a cause for `deviates`, every criterion
    judged); the design point's elaboration and the core and bank counts the all-pairs sweep
    reaches (no parameter audit, no ICN-ERR-001 or deviation check); `counters.c` (the six
    classes sum to `mcycle`, RTL only) and the generators' latency mix (no golden model, no
    idealized core).
  - `gate=review` — [[VER-DMA-001]]: [[D-0033]] records Fig. 10 measured on the 256-core
    design point and its verdict per curve; no stage measures port utilization
    (`test_rtl_sim.py`'s backend-count test checks only the moved data).
  - `gate=none` — [[VER-IC-001]], [[VER-AXI-001]], [[VER-KERN-001]], [[VER-SCALE-001]],
    [[VER-BRK-001]], [[VER-DBUF-001]], [[VER-APP-001]], [[VER-EPI-001]], [[VER-AREA-001]],
    [[VER-POW-001]], [[VER-TIME-001]]: no stage checks what they state. The kernels and
    applications run in `unit` for correctness only; their numbers come from report scripts
    and the reproduction ledger re-renders them without failing on a verdict; area, timing and
    power are `pnr`'s and `power`'s, which the ladder does not rank; the tests of the power
    breakdown and the SRAM energy views check the measuring tools, not the figures; the
    decisions citing these clauses fix how to measure, not a verdict.
- Metadata only; no body, `since=` or baseline change.
- **Invalidates:** nothing measured. `ndf.py coverage`'s "no gate=" line moves from 21 to 0.

### 2026-12-21 — the constraints the flow builds against, stated as a clause of their own

- **Author:** agent · **Commit:** this entry's
- **Scope:** `40-constraints/constraints.md`, `decisions/D-0049.md` · prefixes `CON`, `D` ·
  baseline `spec-v0.1`
- **Kind:** added, decision
- **Source:** the user's decision of 2026-12-21 (a tree whose requirement is stated otherwise
  states its build constraints apart from it); `pnr/constraint.sdc` (its period, I/O share,
  reference pin and false path); `scripts/ndf2constraints.py`'s row forms.
- **Clauses added:** [[CON-BUILD-001]] (`since=0.1`, tentative, as a new clause), [[D-0049]]
- **Clauses modified:** none; [[CON-TIME-001]] and the hand SDC are unchanged.
- **Invalidates:** nothing measured. `ndf2constraints.py --gate --design mempool` moves from
  `unstated` to `agrees`.

### 2026-12-16 — the group's residual global-route overflow goes on to detailed routing

- **Author:** agent · **Commit:** this entry's
- **Scope:** `decisions/D-0048.md`; new `pnr/group/grt-overflow-to-drt.tcl`, `pnr/group/config.mk`
  (`PRE_GLOBAL_ROUTE_TCL`) · prefix `D` · baseline `spec-v0.1`
- **Kind:** decision, added
- **Source:** cluster job 6626483 (D-0047's density): `5_1_grt` ended its 30 iterations at a total
  overflow of 93 (86 gcells, one track each) and stopped on GRT-0116; the pinned OpenROAD's
  `global_route` and `repair_antennas` procs, read from the binary.
- **Clauses added:** [[D-0048]].
- **Invalidates:** nothing measured: the group is resumed from job 6626483's `4_cts.odb`.

### 2026-12-15 — the group placed at a fixed density of 0.35

- **Author:** agent · **Commit:** this entry's
- **Scope:** `decisions/D-0047.md`; `pnr/group/config.mk` (`PLACE_DENSITY = 0.35` in place of
  `PLACE_DENSITY_LB_ADDON`) · prefix `D` · baseline `spec-v0.1`
- **Kind:** decision, added
- **Source:** five density probes (`pnr/group/density-probe.sh` at 0.209, 0.35, 0.5, 0.65 and 0.8
  from job 6606049's pin placement): total GRT overflow 2.27 M at the addon's 0.209, 96 k at 0.35,
  0.24–0.62 M above; the user's decision of 2026-12-15 (a fixed density, probed first).
- **Clauses added:** [[D-0047]].
- **Invalidates:** the group results of job 6606049 (cancelled): the group is re-run from
  synthesis.

### 2026-12-09 — the tile stops at M5, so the group routes over it on M6–M9

- **Author:** agent · **Commit:** this entry's
- **Scope:** `decisions/D-0046.md`; `pnr/config.mk` (`MAX_ROUTING_LAYER`, `PDN_TCL`), new
  `pnr/pdn.tcl`; `pnr/group/config.mk`, `pnr/group/pdn.tcl` (a macro grid for `mp_tile`) ·
  prefix `D` · baseline `spec-v0.1`
- **Kind:** decision, added
- **Source:** cluster job 6500934's global route (overflow 70–99k over the second repair round,
  twice D-0040's floorplan); the tile abstract's M1–M7 obstruction; the user's decision of
  2026-12-09.
- **Clauses added:** [[D-0046]].
- **Invalidates:** the group results of job 6500934 (cancelled); the routed tile and its abstract
  (re-routed on M2–M5), and so every tile number measured on it: area, timing, and the power of
  [[D-0041]], [[D-0042]] and [[D-0043]]'s runs, and the IR drop [[CON-IR-001]] judges.

### 2026-12-09 — the power grid's IR-drop limit

- **Author:** agent · **Commit:** this entry's
- **Scope:** `40-constraints/constraints.md`, `decisions/D-0045.md`, `../design.yaml`
  (`ir-limit:`, the `ir-em` and `antenna` rows) · prefixes `CON`, `D` · baseline `spec-v0.1`
- **Kind:** added, decision
- **Source:** the owner's limits of 2026-12-09 (harness D-0038); the paper states none.
- **Clauses added:** [[CON-IR-001]], [[D-0045]]
- **Clauses modified:** none
- **Invalidates:** nothing; the `ir-em` and `antenna` rows of the tile's board turn from
  `unserved` to run.

### 2026-12-02 — what "the paper" covers: the article and its arXiv source

- **Author:** andri · **Commit:** this entry's
- **Scope:** `decisions/D-0001.md`, `../design.yaml`, `ndf.yaml`, `README.md`,
  `../reports/DIFFERENCES.md` · prefix `D` · baseline `spec-v0.1`
- **Kind:** decision (appended text, no clause changed)
- **Source:** the owner's decision for the open-source release, 2026-12-02; [[D-0032]] item 4 and
  its Source line, which read the plot data of Figs. 4 and 5 from the paper's arXiv source.
- **Clauses added:** none
- **Clauses modified:** [[D-0001]] gains the "Scoped on 2026-12-02" paragraph (`since=` untouched)
- **Invalidates:** nothing.

### 2026-11-26 — the group's channels widened again

- **Author:** andri · **Commit:** 53a72af3
- **Scope:** `decisions/D-0044.md`, `pnr/group/config.mk` (`MP_CHAN`, `MP_CENTER`, new `MP_IO`) ·
  prefix `D` · baseline `spec-v0.1`
- **Kind:** decision, added
- **Source:** cluster job 6294333's global route (overflow ~35k over four repair rounds, a third of
  it at the right edge); the user's decision of 2026-11-26.
- **Clauses added:** [[D-0044]] (supersedes [[D-0040]]'s dimensions).
- **Invalidates:** the group results of job 6294333 (cancelled); the group's die size
  (1573 × 1553 µm → 1733 × 1733 µm), and so the cluster's.

### 2026-11-24 — the SRAM macros' energy from CACTI

- **Author:** andri · **Commit:** c2dcd39a
- **Scope:** `decisions/D-0043.md`; `pnr/sram_energy.py`, `pnr/sram-energy.json`, `pnr/lib-power/*.lib`,
  `reports/paper/scripts/sram_access_check.py`, `reports/paper/scripts/collect_power.py`,
  `reports/paper/data/power_tile.json`, `power_tile_breakdown.json`, `sram_access.json`,
  `tests/test_sram_energy.py`; `hdl/scripts/power.sh` (`pnr/lib-power/`, the harness's D-0026) ·
  prefix `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user's choice of 2026-11-24 (`c2dcd39a`), among three; CACTI 7 at `1ffd8dfb`;
  [[D-0041]], [[D-0042]], [[CON-POW-001]]
- **Clauses added:** `D-0043`
- **Clauses modified:** none (`since=` untouched)
- **Invalidates:** the tile's power records of 2026-11-22 (`258720d`, `ce3ebb0`) and what #R9's
  edition four drew from them: the macros' 17.4 mW and the banks' 50 % were FakeRAM's placeholder.

### 2026-11-22 — the tile's power by component

- **Author:** andri · **Commit:** ce3ebb00
- **Scope:** `decisions/D-0042.md`; `reports/paper/scripts/power_breakdown.py`,
  `reports/paper/data/power_tile_breakdown.json`, `tests/test_power_breakdown.py`,
  `hdl/scripts/power.sh` (`instances.json` for a design's own driver) · prefix `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the routed tile of cluster job 5961325 and [[D-0041]]'s five kernel runs; [[CON-POW-001]],
  [[VER-POW-001]]
- **Clauses added:** `D-0042`
- **Clauses modified:** none (`since=` untouched)
- **Invalidates:** nothing published. The ledger's VER-POW-001 row gains a breakdown to fold (#141h).

### 2026-11-22 — how the tile's power gets its activity

- **Author:** andri · **Commit:** 5e18bfeb
- **Scope:** `decisions/D-0041.md`; `hw/rtl/mp_group.sv`, `hw/rtl/mempool_cluster.sv` (simulation-only
  `GateTile` / `MP_GATE_TILE`), `tests/tb/mempool_tb.sv` (`HalfPeriod`, the `+act` window),
  `tests/mempool_sim.py`, `tests/power_driver.py`, `hdl/scripts/power.sh` · prefix `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user's choice of 2026-11-22 (`5e18bfeb`), among four methods; [[CON-POW-001]],
  [[CON-METH-001]], [[VER-POW-001]]
- **Clauses added:** `D-0041`
- **Clauses modified:** none (`since=` untouched)
- **Invalidates:** nothing published: no power figure existed for this design. The `power` row in
  `design.yaml` moves from `unserved` to `run`.

### 2026-11-15 — the group's channels widened

- **Author:** andri · **Commit:** 38652f9f
- **Scope:** `decisions/D-0040.md`, `pnr/group/config.mk` · prefix `D` · baseline `spec-v0.1`
- **Kind:** decision, added
- **Source:** cluster job 6189755's global route (overflow 60 158 → 41 083
  over 15 of 30 iterations); the user's decision of 2026-11-15.
- **Clauses added:** [[D-0040]].
- **Invalidates:** the group results of jobs 6189755 and 6233535 (both
  cancelled); the group's die size (1483 × 1443 µm → 1573 × 1553 µm), and so
  the cluster's.

---

### 2026-11-13 — the group's placement setting: `rtoff`

- **Author:** andri · **Commit:** c44a3a47
- **Scope:** `decisions/D-0038.md`, `pnr/group/config.mk` · prefix `D` · baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** cluster jobs 6189755 (`rtoff`, through CTS, in global routing)
  and 6189769 (`rtoff-tdoff`, DPL-0036 in detailed placement).
- **Clauses modified:** [[D-0038]] (its outcome appended: `rtoff` is the
  setting, `GPL_ROUTABILITY_DRIVEN = 0` in the group's config).
- **Invalidates:** nothing: the group is re-run from synthesis with
  [[D-0039]]'s slices.

---

### 2026-11-13 — a register slice on every tile's AXI channels

- **Author:** andri · **Commit:** f5a25dc7
- **Scope:** `decisions/D-0039.md`, `20-behavior/axi.md`, `hw/rtl/mp_group.sv` · prefixes `D`, `AXI` · baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** cluster job 6189755's CTS (setup WNS -7 067 ps on a tile's
  `axi_ar_ready_i`); the user's decision of 2026-11-13.
- **Clauses added:** [[D-0039]].
- **Clauses modified:** [[AXI-TREE-001]] (a paragraph saying where the tree is
  registered; no normative block changed; `since=` not bumped).
- **Invalidates:** the group results of jobs 6189755 and 6189769 as the
  hardened group (they still settle [[D-0038]]); cycle counts that include AXI
  round trips (refills, L2 and RO-cache accesses) in `reports/paper/data/`
  records made before this change, by two cycles per round trip.

---

### 2026-11-12 — the group's global placement, two settings tried at once

- **Author:** andri · **Commit:** 53522fb1
- **Scope:** `decisions/D-0038.md` · prefix `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** cluster job 6026068's `3_3_place_gp` log (diverged, timed out);
  the user's decision of 2026-11-12.
- **Clauses added:** [[D-0038]] (`rtoff` and `rtoff-tdoff` as ORFS flow
  variants of the group; how the winner is picked).
- **Invalidates:** nothing yet: no group result existed.

---

### 2026-11-12 — the clean room widened to every other design; D-0036's provenance

- **Author:** andri · **Commit:** fe2c7347
- **Scope:** `decisions/D-0001.md`, `decisions/D-0036.md` · prefix `D` · baseline `spec-v0.1`
- **Kind:** decision (appended text, no clause changed)
- **Source:** the user's instruction of 2026-11-12 and `docs/clean-room-audit.md`.
- **Clauses modified:** [[D-0001]] gains the widened rule (no other design read,
  by any tool; the audit gate); [[D-0036]] gains a provenance paragraph for
  `cbeeefd`'s three fixes.
- **Invalidates:** nothing: no clause, parameter or number moves.

---

### 2026-11-06 — what VER-APP-001's losses are shares of

- **Author:** andri · **Commit:** 98b57d72
- **Scope:** `decisions/D-0037.md` · prefix `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the paper's §VIII-B-2, which gives the split's percentages and no
  definition; the reproduction report's row that owed them.
- **Clauses added:** [[D-0037]] (shares of `N x T` core-cycles, stamped around
  the OpenMP runtime's entry points).
- **Invalidates:** nothing: a measurement's definition, off by default.

---

### 2026-11-05 — the RO cache's data array as an SRAM macro

- **Author:** andri · **Commit:** cbeeefdb
- **Scope:** `decisions/D-0036.md` · prefix `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the group's synthesis (TODO #141f), which refused `mp_roc`'s
  128 x 512 array as a behavioural memory; the user's choice of cut.
- **Clauses added:** [[D-0036]] (`fakeram7_128x512m`, selected by `mp_sram`
  and placed in the group's left strip).
- **Invalidates:** nothing hardened: the tile never instantiates the cache.

---

### 2026-10-30 — Fig. 14's six cycle classes, counted in the core

- **Author:** andri · **Commit:** 61a1a490
- **Scope:** `decisions/D-0035.md`, `20-behavior/core.md`, `30-interfaces/isa.md` ·
  prefixes `D` `CORE` `ISA` · baseline `spec-v0.1`
- **Kind:** decision, modified
- **Source:** `tc23` §V-B, Fig. 14; `reports/paper/scripts/measure.py`'s runs
  (`reports/paper/data/runs.json`).
- **Clauses added:** [[D-0035]] (six simulation-only counters in `mp_core`
  and an `mcountinhibit`; compute by opcode; a load-use wait is RAW; the
  window of the timed region).
- **Clauses modified:** [[CORE-OPEN-001]] (the CSR line names
  `mhpmcounter3..8`), [[ISA-SET-001]]'s CSR sentence likewise.
- **Invalidates:** no synthesized result (synthesis does not build the
  counters). The 16-core record `reports/paper/data/runs.json` is re-made:
  the instrumentation moved the kernels' loops, and their cycles with them.

---

### 2026-10-30 — §V-E's AXI radix and RO-cache line as parameters, and how they are timed

- **Author:** andri · **Commit:** a505b68f
- **Scope:** `open/Q-015.md`, `decisions/D-0034.md` · prefixes `Q`, `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** `tc23` §V-A, §V-B, §V-E; the runs of
  `reports/paper/scripts/axi_study.py` (`reports/paper/data/axi.json`).
- **Clauses added:** [[Q-015]] (raised and closed), [[D-0034]] (`mp_group`'s
  `AxiRadix`, `RocEnable`, `RocLineBits`; the cacheless baseline; split reads
  on lines narrower than a refill; what a cold run times).
- **Clauses modified:** none. The design point — radix 16, one 8 KiB cache of
  512-bit lines ([[AXI-TREE-001]], [[ROC-CACHE-001]], [[D-0005]]) — is every
  parameter's default and builds unchanged.
- **Invalidates:** nothing measured: the default build is the same RTL.

---

### 2026-10-30 — Fig. 10 measured: the DMA's counts final, the collapse on the write path

- **Author:** andri · **Commit:** 9c1645af
- **Scope:** `open/Q-014.md`, `decisions/D-0033.md`, `20-behavior/dma.md`,
  `README.md` § Status; notes on `D-0015`, `D-0025`, `Q-006` · prefixes `Q` `D` `DMA` · baseline `spec-v0.1`
- **Kind:** question, decision
- **Source:** `tc23` §5.5, Fig. 10; the sweep on the 256-core model,
  `reports/paper/data/dma.json` (`reports/paper/scripts/measure_dma.py`).
- **Clauses added:** [[Q-014]] (opened and closed: direction, window, system of
  Fig. 10), [[D-0033]].
- **Clauses modified:** [[DMA-BE-001]] (four outstanding bursts final; the
  collapse reproduced on writes only), [[DMA-SW-001]] (queue of two final).
  `since=` unchanged.
- **Invalidates:** nothing measured. DIFFERENCES.md's Fig. 10 rows move from
  `not run` to verdicts. RTL: `NumDmaBackends` (default 0 = four) added to
  `mp_group`, `mempool_cluster` and the bench; the default elaborates unchanged.

---

### 2026-10-30 — the network study run: Figs. 4 and 5 at 256 generators

- **Author:** andri · **Commit:** a0e1395e
- **Scope:** `decisions/D-0032.md`, `50-verification/model.md`,
  `20-behavior/l1-interconnect.md` · prefixes `D`, `VER`, `ICN` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** `tc23` §3.1, §3.3, Figs. 4 and 5, with the figures' own plot
  data in the arXiv source; the runs in `reports/paper/data/net.json`.
- **Clauses added:** [[D-0032]] (the generator, Top1 and Top4 as tile
  configurations joined by butterflies, Fig. 4 counted from generation, the
  measurement, and the "+27 %" read as Fig. 5's saturation ratio).
- **Clauses modified:** [[VER-TG-001]] (which latency Fig. 4 plots, now
  known, and that every request is a load); [[ICN-ALT-001]] (how this tree
  models Top1 and Top4). `since=` unchanged.
- **Invalidates:** nothing measured before. DIFFERENCES.md's Fig. 2, 4 and 5
  rows move from `not run` to verdicts.

---

### 2026-10-29 — the idealized core runs the parallel run's binary

- **Author:** andri · **Commit:** 904cf025
- **Scope:** `decisions/D-0021.md` · prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** a `+trace_rsp` trace of axpy's core 0 on `g1t4c4`: the solo
  build's extra `wfi` wait moved the loop from `0x80000220` to `0x8000023c`,
  over four 32-byte lines (the L0's whole capacity) instead of three.
- **Clauses added:** none.
- **Clauses modified:** [[D-0021]] item 5 — the baseline is the parallel
  run's own image with one word set, not a separate build.
- **Invalidates:** the Fig. 13 speedups of `reports/paper/data/runs.json`
  before this entry (axpy 16.6–16.9× on 16 cores); `measure.py` re-run.

---

### 2026-10-29 — the group from hardened tiles, the flat group deferred

- **Author:** andri · **Commit:** 61ef91d3
- **Scope:** `decisions/D-0031.md` · prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user's choice of 2026-10-29; the tile's route measurement
  (`build/pnr/harden-mp_tile.tsv`, job 5718278).
- **Clauses added:** [[D-0031]] (tile, then a group of sixteen tile macros
  and its glue, then the cluster of four group macros; a flat group stays a
  later attempt).
- **Clauses modified:** none. [[CON-FLOW-001]] still states the paper's flow;
  D-0031 records where this implementation departs from it.
- **Invalidates:** nothing measured yet. The group's area, when it is
  measured, is the area of a tile-based group, not of a flat one.

---

### 2026-10-28 — histogram equalization in Halide; the software of TODO #141d complete

- **Author:** andri · **Commit:** aa64decb
- **Scope:** `decisions/D-0029.md` · prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** `sw/halide/` (the generator, its committed C, the runtime),
  `sw/apps/histeq.c`.
- **Clauses added:** none.
- **Clauses modified:** [[D-0029]] item 4 — the pipeline is built (its
  schedule, the heap pool, the committed C), and the three applications'
  first speed-ups.
- **Invalidates:** nothing measured.

---

### 2026-10-28 — three hangs under contention fixed; LR/SC's forward progress asked

- **Author:** andri · **Commit:** 50179de2
- **Scope:** `decisions/`, `open/` · prefixes `D` `Q` · baseline `spec-v0.1`
- **Kind:** decision, question
- **Source:** `hw/rtl/mp_tile_xbar.sv`, `hw/rtl/mp_tile.sv` (`mp_tile_axi`),
  `sw/omp/omp.c`, `sw/apps/bfs.c`; `tests/sw/lock.c`.
- **Clauses added:** [[D-0030]] (the bank's turn flag moves only on an
  accepted grant; the tile's AXI adapter registers a request before driving
  it; the runtime claims with AMOs, not LR/SC), [[Q-013]] (LR/SC livelocks
  under contention with one reservation per bank).
- **Clauses modified:** none; [[ICN-ARB-001]] and [[D-0014]] item 4 now hold
  as written. Every run marked an expected failure for TODO #141i passes.
- **Invalidates:** the hardened tile ([[D-0006]]), already stale; one cycle
  more on every core L2 access.

---

### 2026-10-27 — the OpenMP runtime, two applications, the Halide route; an interconnect hang found

- **Author:** andri · **Commit:** 5f397534
- **Scope:** `decisions/` · prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** [[RT-OMP-001]], [[RT-HAL-001]], [[RT-APP-001]], [[D-0018]];
  `sw/omp/`, `sw/apps/`; `tests/sw/lock.c`.
- **Clauses added:** [[D-0029]] (Clang's OpenMP ABI, fenced wake-ups, the
  applications' inputs resized — BFS 8 192 vertices, superseding [[D-0018]]
  item 6's 16 384 — and Halide 18 through its C backend).
- **Clauses modified:** none.
- **Invalidates:** nothing measured. **Found:** a spin lock taken by all cores
  hangs the L1 interconnect on configurations with four cores per tile — the
  lock's holder cannot issue its next remote access (`tests/sw/lock.c`); the
  OpenMP applications hang the same way. TODO #141i; the runs are marked
  expected failures until it is fixed.

---

### 2026-10-27 — the double-buffered kernels; the DMA backend's pointers carry the ring's lap

- **Author:** andri · **Commit:** 5f397534
- **Scope:** `decisions/` · prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** [[RT-DBUF-001]], [[D-0018]]; `sw/kernels/*_db.c`, `dbuf.h`;
  `hw/rtl/mp_dma.sv`.
- **Clauses added:** [[D-0028]] (the handover at the barrier; each kernel's
  rounds; matmul's resident `B`; untuned first figures).
- **Clauses modified:** none. A defect in [[D-0025]]'s backend, found by the
  first double-buffered runs, is fixed without changing the record: a pointer
  that skipped slots of the other direction could pass a slot still holding
  an older line and wrap onto a newer one; every pointer now carries the
  ring's lap. `tests/sw/dma.c` gains the case that hung before the fix.
- **Invalidates:** nothing measured.

---

### 2026-10-27 — the five kernels, written

- **Author:** andri · **Commit:** 679223e7
- **Scope:** `decisions/` · prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** [[D-0018]]; `sw/kernels/`; `tests/test_kernels.py`.
- **Clauses added:** [[D-0027]] (weak-scaled sizes, the shared words in tile
  0's sequential region, the RO cache over code and constants at start, the
  timed region, the algorithms, Clang with the GNU linker; untuned first
  OP/cycle figures).
- **Clauses modified:** none.
- **Invalidates:** nothing measured before.

---

### 2026-10-27 — flip-flops stand in for the latch arrays; D-0009 fully superseded

- **Author:** andri · **Commit:** 0a21ce04
- **Scope:** `decisions/` · prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision, superseded
- **Source:** ORFS's ASAP7 RVT TT libraries (cell areas); `hw/rtl/mp_icache.sv`.
- **Clauses added:** [[D-0026]] (flip-flops stand in; 6.7 + 3.0 = 9.8 kGE per
  tile, subtracted from the I$ rows before they are judged; power not
  corrected).
- **Clauses modified:** [[D-0009]] `status=draft` → `superseded-by=D-0026`,
  its five items superseded by [[D-0022]]–[[D-0026]], as TODO #141c (the
  user's) asks: "D-0009 superseded item by item". [[IC-L0-001]] and
  [[IC-L1-001]] unchanged — they still say latches, and [[D-0026]] is the
  record that the build differs.
- **Invalidates:** nothing measured.

---

### 2026-10-27 — the DMA, built

- **Author:** andri · **Commit:** 64108bd3
- **Scope:** `decisions/` · prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** [[D-0015]], [[D-0019]], [[D-0013]]; `hw/rtl/mp_dma.sv`,
  `mp_axi_bmux.sv`; `tests/sw/dma.c`.
- **Clauses added:** [[D-0025]] (64-byte transfers, line requests by run,
  the frontend's slave port, the queue counting the transfer in flight, four
  slots per backend shared by both directions, the outer AXI node, fencing
  system-register stores).
- **Clauses modified:** [[D-0009]]'s banner — item 4 superseded by [[D-0025]].
  [[DMA-SPLIT-001]], [[DMA-BE-001]] and [[DMA-SW-001]] unchanged; [[D-0025]]
  item 5 departs from [[D-0015]] item 4's "per direction" and says so.
- **Invalidates:** the group's AXI port (burst length and last, wider IDs);
  the cluster's ports (the frontend's window). Nothing hardened is above the
  tile.

---

### 2026-10-27 — the L0's branch-scanning prefetch, built

- **Author:** andri · **Commit:** 26bb0f55
- **Scope:** `decisions/` · prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** [[D-0017]] item 1; `hw/rtl/mp_icache.sv`; `tests/tb/mp_l0_tb.sv`.
- **Clauses added:** [[D-0024]] (demand, then target, then next line; a
  registered scan and its settle cycle).
- **Clauses modified:** [[D-0009]]'s banner — item 2 superseded by [[D-0024]].
  [[IC-L0-001]] unchanged.
- **Invalidates:** the hardened tile ([[D-0006]]), again; cycle counts of any
  program whose code spans more than its L0 lines.

---

### 2026-10-27 — the read-only cache, built

- **Author:** andri · **Commit:** 5d4a5bec
- **Scope:** `decisions/` · prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** [[D-0017]] item 3, [[D-0019]]; `hw/rtl/mp_roc.sv` and the
  simulation programs `tests/sw/roc.c`, `sys.c`.
- **Clauses added:** [[D-0023]] (where the cache sits, its stages, joining,
  ordering by waiter ID, priorities, the flush, a behavioural data array).
- **Clauses modified:** [[D-0009]]'s banner — item 3 superseded by [[D-0023]].
  [[ROC-CACHE-001]], [[ROC-PIPE-001]] and [[ROC-ORD-001]] unchanged: the build
  meets them as written.
- **Invalidates:** the cluster's AXI ID width grows by one bit at every group
  port; nothing hardened is above the tile.

---

### 2026-10-27 — the evaluation system: boot ROM, RO-cache registers, 16 MiB L2

- **Author:** andri · **Commit:** d0107943
- **Scope:** `decisions/`, `30-interfaces/system.md` · prefixes `D` `SYS` ·
  baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** [[D-0013]]; the RISC-V Unprivileged ISA (`jal`, `jalr`); the
  simulation suite.
- **Clauses added:** [[D-0022]] (the system is a simulation model; the boot
  ROM holds two instructions).
- **Clauses modified:** [[SYS-BOOT-001]] "one instruction" → two, named.
  [[D-0009]] gets a banner: item 5 superseded by [[D-0022]] — the TODO item's
  own instruction ("D-0009 superseded item by item"); `status=` stays `draft`
  while items 1–4 stand.
- **Invalidates:** the hardened tile again ([[D-0006]]): `BootAddr` is
  `0x4001_0000` in every RTL module, a reset value of the cores' PCs. The
  testbench's cycle counts grow by the ROM's two fetches.

---

### 2026-10-27 — the RTL builds `s = 6`

- **Author:** andri · **Commit:** 7b9cf973
- **Scope:** `README.md` (Status); no clause · prefixes — · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** [[D-0012]]
- **Clauses added:** none.
- **Clauses modified:** none. The disagreement [[D-0012]]'s "What was spent"
  recorded is gone: `SeqBits` defaults to 6 in `mp_tile.sv`, `mp_group.sv`,
  `mempool_cluster.sv`, the testbench and `tests/mempool_sim.py`; every program
  passes on every simulated configuration.
- **Invalidates:** the hardened tile of [[D-0006]] (synth, pnr, signoff,
  power at f85337c) — the scrambler's wiring moved; its figures stand for
  `s = 4` until the tile is rebuilt.

---

### 2026-10-27 — Q-007 and Q-008 closed: ASAP7 at TT, the normalizations, the tolerances

- **Author:** andri · **Commit:** a70fb937
- **Scope:** `decisions/`, `open/`, `40-constraints/constraints.md`,
  `50-verification/acceptance.md`, `50-verification/model.md`,
  `00-charter/charter.md`, `00-charter/glossary.md`, `README.md` · prefixes
  `D` `Q` `CON` `VER` `DEF` `CHR` · baseline `spec-v0.1`
- **Kind:** decision, question
- **Source:** `tc23` abstract, §I, §VI-A, §VI-B, §VIII-A, §X, Figs. 12–14, 16,
  17, Table I; [[D-0006]]'s tile; ORFS's ASAP7 platform and NLDM libraries.
  TODO #141a, the user's (2026-10-26): "the agent proposes and records the
  reading … and proceeds" — that instruction is what lets this tree set
  [[Q-008]]'s numbers, which the question had left to the user.
- **Clauses added:** [[D-0020]] (ASAP7 RVT at TT 0.70 V/25 °C, SS at
  0.63 V/100 °C; one normalization per kind of figure; FO4 of `INVx1` as the
  gate delay; `add`'s EPI as the energy reference; final), [[D-0021]]
  (tolerance per kind, four verdicts, the < 2 %/4 % contradiction, IPC counts
  sleep, the idealized single core; final).
- **Clauses modified:** [[Q-007]], [[Q-008]] `status=open` → `closed`, each
  with a "Closed" section. [[VER-TOL-001]] `level=tbd` → `must`, its tolerance
  table and verdicts added, `depends-on=D-0021,D-0020`. [[VER-IDEAL-001]]
  states the baseline instead of the gap. [[CON-TECH-001]] names this tree's
  technology, `depends-on=Q-007` → `D-0020`. [[CON-TIME-001]] defines the gate
  delay. [[DEF-GE-001]] names the NAND2 cell. [[VER-KERN-001]],
  [[VER-BRK-001]], [[VER-TIME-001]], the charter's goal paragraph and the
  README's Status point at the decisions. No `since=` changed.
- **Invalidates:** nothing measured — no reproduced figure exists yet.
  [[D-0006]]'s informal "about 40–45 ps per gate" is a path-depth measure, not
  [[D-0020]]'s unit; its tile kGE (≈ 267 of cells) is in [[DEF-GE-001]]'s unit
  already but excludes the macros, which [[D-0020]] counts.

---

### 2026-10-27 — Q-001 to Q-006 and Q-009 to Q-012 closed, from the paper alone

- **Author:** andri · **Commit:** 6b6efbe2
- **Scope:** `decisions/`, `open/`, and every file a closed question blocked ·
  prefixes `D` `Q` `CORE` `ISA` `SYNC` `BANK` `SYS` `ICN` `IC` `AXI` `ROC` `DMA`
  `RT` `PRM` `ADDR` `DEF` `VER` · baseline `spec-v0.1`
- **Kind:** decision, question
- **Source:** `tc23` only, as before — §II-A, §III, §IV, §V, §VII, §VIII,
  Figs. 1, 4, 8–10, 14, 15; the RISC-V Unprivileged ISA and `A` extension;
  the first implementation's simulation and layout ([[D-0006]]). The user's
  instruction of 2026-10-27, asked in the session: the reproduction is split
  into **two trees** — this one stays the paper alone; a new
  `designs/mempool-pulp/` admits the Snitch paper, the DMA engine paper and
  the PULP ISA manuals, for comparison. That instruction is what closes
  [[Q-001]], [[Q-002]] and [[Q-006]] here on their design-it-here readings.
- **Clauses added:** [[D-0010]] (core internals, final), [[D-0011]] (Xpulpimg,
  final), [[D-0012]] (`s = 6`, final — the paper's five data sets are each
  768 KiB, leaving exactly 64 × 4 KiB), [[D-0013]] (memory map, control
  registers, boot ROM, 16 MiB L2 timed at the group port), [[D-0014]]
  (interconnect registers, arbitration, latency counting, the traffic
  generator), [[D-0015]] (the DMA frontend's six registers and the backends;
  queue depth and outstanding bursts interim), [[D-0016]] (one owned
  reservation per bank), [[D-0017]] (cache geometries, the L0's predictable
  jumps; L1 refills and RO-cache misses in flight interim), [[D-0018]]
  (toolchain, layouts, dotp's reduction, four rounds, fenced tuning;
  applications' inputs interim), [[D-0019]] (AXI sharing).
- **Clauses modified:** [[Q-001]]–[[Q-006]], [[Q-009]]–[[Q-012]]
  `status=open` → `closed`, each with a "Closed" section naming what it did
  not close. [[D-0007]] `status=superseded-by=D-0010` and [[D-0008]]
  `status=superseded-by=D-0014`, item by item as their banners map — TODO
  #141b, written by the user, asks for exactly this ("the interim readings of
  D-0007 and D-0008 included"). Level changes: [[CORE-OPEN-001]] and
  [[ICN-ARB-001]] `tbd` → `must`; [[PRM-SEQ-001]] `tbd` → `must`,
  `default=6`. Mechanism text added to [[CORE-RF-001]], [[CORE-IPU-001]],
  [[ISA-SET-001]], [[ISA-XPULP-001]] (the encoding table),
  [[ISA-DEV-001]] (items 5 and 6: LR/SC forward progress, no traps),
  [[SYNC-MM-001]], [[SYNC-WAKE-001]], [[BANK-LRSC-001]], [[SYS-L2-001]],
  [[SYS-CTRL-001]] (the register table), [[SYS-BOOT-001]] (the map),
  [[ICN-LAT-001]], [[ICN-TILE-001]], [[ICN-PIPE-001]], [[IC-L0-001]],
  [[IC-L1-001]], [[AXI-TILE-001]], [[AXI-TREE-001]], [[ROC-CACHE-001]],
  [[ROC-PIPE-001]], [[DMA-SPLIT-001]], [[DMA-BE-001]], [[DMA-SW-001]],
  [[RT-TOOL-001]], [[RT-KERN-001]], [[RT-DBUF-001]], [[RT-APP-001]],
  [[VER-TG-001]], [[VER-ISA-001]], three glossary entries, the README.
  `since=` unchanged everywhere; no bump asked for.
- **Invalidates:** the implementation now disagrees with [[PRM-SEQ-001]] — it
  builds `s = 4` (`SeqBits`), and the hardened tile's synthesis and layout are
  of that; #141c moves it. The test system lacks [[D-0013]]'s boot ROM,
  RO-cache registers and L2 size. No published number moves: every number
  measured so far (tile area and timing, 1/3/5 cycles) is of choices these
  records keep.

### 2026-10-24 — D-0006 records what the hardened tile measured

- **Author:** andri · **Commit:** cc7b14ec
- **Scope:** `decisions/D-0006.md` · prefix `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the flow's records for `mp_tile` at f85337c — pnr.txt,
  signoff.txt and its three deck records, the cluster route job's peak.
- **Clauses added:** none.
- **Clauses modified:** [[D-0006]] gains a "Measured" block: 3000 ps closed
  post-route (+51 ps), 28 808 um2 (~267 kGE of standard cells beside 17
  macros), 0 router DRC, KLayout front 37 / latch-up 0 / metal per-instance,
  gate-level programs pass on both netlists. `since=` unchanged.
- **Invalidates:** nothing; these are the first such numbers.

### 2026-10-23 — a first implementation: decisions D-0006 – D-0009

- **Author:** andri · **Commit:** cb3ecacf
- **Scope:** `decisions/` · prefix `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** TODO #136 (the user, 2026-10-23: a parameterised first
  implementation, a reduced configuration through the flow); `tc23` only, as
  before — the clean-room rule ([[D-0001]]) held throughout.
- **Clauses added:** [[D-0006]] (hand-written SystemVerilog; one tile is what
  the flow hardens; FakeRAM2.0 macros; 1000 ps), [[D-0007]] (the core's
  internals and the Xpulpimg encodings, interim for [[Q-001]] and [[Q-002]]),
  [[D-0008]] (the memory system's open facts, interim for [[Q-003]],
  [[Q-004]], [[Q-005]], [[Q-009]], [[Q-010]], [[Q-012]]), [[D-0009]] (what is
  not built yet: latches, the branch-scanning prefetch, the RO cache, the DMA,
  the system).
- **Clauses modified:** none. No question is closed: each D-* fixes the
  reading its question proposes, for the implementation only, and the
  questions stay open for the user.
- **Invalidates:** nothing yet published. The first measured numbers (tile
  area and timing, 1/3/5-cycle latency in simulation) are evidence for the
  interim readings, not closures.
- Correction (2026-10-23): [[D-0006]]'s clock is 2500 ps, not 1000 ps.
  Placement at 1000 ps measured the tile's critical path at 2360 ps (the
  single-stage core's fetch-to-bank path, about 60 cells); D-0006 item 6 now
  records both numbers.
- Correction (2026-10-23, later): 2700 ps, not 2500 ps — the path placed at
  2500 ps measured 2423 ps before the clock tree; D-0006 item 6 says so.
- Correction (2026-10-24): 3000 ps, not 2700 ps — with the two-class tile
  crossbar the path placed at 2692 ps against 2700; D-0006 item 6.

### 2026-09-28 — tree created at `spec-v0.1`, from the paper alone

- **Author:** andri · **Commit:** 90c0c72f
- **Scope:** the whole tree · every prefix in `ndf.yaml` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** `tc23` — Riedel, Cavalcante, Andri, Benini, IEEE TC 72(12), 2023
  — every section, Tables I and II, Figs. 1–17 (figure values read at
  300 dpi); the RISC-V Unprivileged ISA for RV32IMA and RVWMO.
- **Clauses added:** all — charter and glossary, architecture, nine behavior
  areas, three interface files, constraints and parameters, 21 acceptance
  criteria and 4 model clauses; decisions [[D-0001]] – [[D-0005]]; questions
  [[Q-001]] – [[Q-012]].
- **Clauses modified:** none — there was no prior state.
- **Invalidates:** nothing.

**The clean-room rule** is the first decision ([[D-0001]]): on the user's
instruction no repository named *mempool* was, or may be, read. Every fact the
paper omits is a Q-* or an `interpretation` clause, never a recollection. The
same change adds the enforcing hook, `.agents/hooks/clean-room.py`, and its
list, `.agents/clean-room-sources.txt`.

**Checked against the paper** by a second, independent pass that had the
paper only. It confirmed the scrambler's bit formula, the DMA line
arithmetic, the group directions against Fig. 1, and every Table I, Fig. 12,
Fig. 16 and Fig. 17 value. It found, and this entry already carries, five
errors (a headline IPC and stall share put under Fig. 14; the IPU credited
with `M`; tile energy stated two ways; one of two power-saving figures
dropped; D-0004 claiming the final cache dominated outright) and a dozen
provenance labels that claimed more than the paper says, now downgraded.
Where the paper contradicts itself — stalls "< 2 %" and "4 %", savings of
6.2/4.5 mW and 5.9/4.4 mW, 123 and 115 kGE for one cache — the clause names
both values ([[IC-COST-001]], [[VER-BRK-001]], [[Q-008]]).

**`since=`.** Every clause carries `since=0.1` and `status=draft`.
`spec-v0.1` is the tree's first baseline, not a bump, so no approval to bump
was needed; promoting any clause to `status=stable` still needs one.
