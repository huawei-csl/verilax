# NDF change log — MemPool-PULP

Newest entry first. Conventions: [`../../NDF.md`](../../NDF.md) § The change log.

---

### 2026-12-19 — the group stays flat; the quads set aside (D-0014)

- **Author:** agent · **Commit:** this entry's
- **Scope:** `decisions/` (D-0014 new, D-0013 superseded), `pnr/group/config.mk`
  (the route settings, IR drop skipped), `pnr/cluster/config.mk` (IR drop
  skipped, a second commit), `pnr/harden.sh` (usage comments) ·
  prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** cluster job 6626360's global- and detailed-route logs (the quad);
  the flat group's route, final report and abstract on the big-memory host;
  the user's choice of 2026-12-19.
- **Clauses added:** [[D-0014]] (the group built flat over sixteen tiles; its
  route settings in its `config.mk`; IR drop skipped while the tiles' grids are
  untied).
- **Clauses modified:** [[D-0013]] `status=superseded-by=D-0014`, confirmed by
  the user's choice (2026-12-19). Its item 6 is carried into D-0014.
- **Invalidates:** nothing published. The quad's job left no abstract; the
  group's abstract is the first.

### 2026-12-15 — the group assembled from four quads of 2×2 tiles (D-0013)

- **Author:** agent · **Commit:** this entry's
- **Scope:** `decisions/`, `pnr/group/grt-allow-congestion.tcl` (new), `pnr/quad/` (new:
  `mp_quad.sv`, `gen-group-q.py`, the generated `mp_group_q.sv`), `tests/test_quad_equiv.py`
  and `tests/tb/mp_quad_equiv_tb.sv` (new) · prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the flat group's `5_1_grt` log and congestion reports on the
  big-memory host (seven unconverged passes, read 2026-12-15); OpenROAD's
  soft-NDR loop in `FastRoute.cpp`; the user's choices of 2026-12-15.
- **Clauses added:** [[D-0013]] (a quad level; the crossbars and the AXI node
  split with the function unchanged; tile 4q+k in quad q; the quad's DMA
  backend inside it; global route allowed to end with overflow).
- **Clauses modified:** none.
- **Invalidates:** nothing published. The group had no abstract yet.

### 2026-12-08 — the group's glue placed at density 0.35 (D-0012)

- **Author:** agent · **Commit:** e2d9d5b7
- **Scope:** `decisions/`, `pnr/group/config.mk` (`PLACE_DENSITY`),
  `pnr/group/congestion-regions.py` (new) · prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** cluster job 6544366's congestion reports and placement (read
  2026-12-07); six density probes on the big-memory host, 2026-12-08; the
  user's choices of 2026-12-07.
- **Clauses added:** [[D-0012]] (`PLACE_DENSITY` 0.35 in place of the 0.10
  addon; probed at 0.19/0.28/0.35/0.42/0.50/0.65).
- **Clauses modified:** none.
- **Invalidates:** job 6544366's group results (cancelled). The die is
  unchanged.

### 2026-12-01 — the group's floorplan follows the mempool tree's D-0044 (D-0011)

- **Author:** agent · **Commit:** 5b2222f0
- **Scope:** `decisions/`, `pnr/group/config.mk` (`MP_CHAN`, new `MP_IO`),
  `pnr/group/macro-placement.tcl` (the RO cache SRAM's height) · prefixes `D` ·
  baseline `spec-v0.1`
- **Kind:** decision
- **Source:** cluster job 6132887's global route (nine passes, flat overflow);
  the mempool tree's `D-0044`; the user's choice, 2026-12-01.
- **Clauses added:** [[D-0011]] (supersedes [[D-0009]]'s dimensions).
- **Clauses modified:** none.
- **Invalidates:** job 6132887's group results (cancelled); the group's die
  (1587.5 × 1617.5 µm → 1747.5 × 1747.5 µm), and so the cluster's.

### 2026-11-10 — the group's global placement without routability mode (D-0010)

- **Author:** agent · **Commit:** e0ff0fb5
- **Scope:** `decisions/` · prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** cluster job 6088391's global-placement log (P-0010); the user's
  choice, 2026-11-10.
- **Clauses added:** [[D-0010]] (`GPL_ROUTABILITY_DRIVEN = 0` for the group).
- **Clauses modified:** none.
- **Invalidates:** nothing published. The group had no abstract yet.

### 2026-11-09 — the group's channels doubled (D-0009)

- **Author:** agent · **Commit:** cadc96ca
- **Scope:** `decisions/` · prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** cluster job 5986674's global-route log and congestion reports;
  the user's choice, 2026-11-09.
- **Clauses added:** [[D-0009]] (`MP_CHAN` 30 → 60 µm, `MP_CENTER` 100 → 200 µm;
  the group's die +18 %).
- **Clauses modified:** none.
- **Invalidates:** nothing published. The group had no abstract yet.

### 2026-11-08 — four outstanding line requests per DMA backend (D-0008)

- **Author:** agent · **Commit:** 9a4c37ea
- **Scope:** `20-behavior/dma.md`, `decisions/` · prefixes `DMA` `D` · baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** the Fig. 10 sweep on this tree (`reports/paper/data/dma_ns2.json`)
  and a four-slot trial; the user's choice, 2026-11-08.
- **Clauses added:** [[D-0008]] (four line requests per backend, closing
  [[D-0004]]'s interim).
- **Clauses modified:** [[DMA-BE-001]] (normative block: two → four
  outstanding line requests, no longer interim; `since=` unchanged).
  [[D-0004]] (its interim note points at [[D-0008]]), [[D-0005]] (item 4 and
  "What was spent").
- **Invalidates:** this tree's two-slot DMA records: Fig. 10, §V-E's DMA
  rows and the double-buffered kernels are re-run.

### 2026-11-04 — the group's RO cache in an SRAM macro (D-0007)

- **Author:** agent · **Commit:** ed6ec3e2
- **Scope:** `decisions/` · prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user's choice, 2026-11-04; cluster job 5970961's synthesis log.
- **Clauses added:** [[D-0007]] (`fakeram7_128x512m` for the read-only cache's
  128 × 512 data array, its views in `pnr/group/`, its placement and grid).
- **Clauses modified:** none.
- **Invalidates:** nothing published; simulation keeps the behavioural array.

### 2026-10-29 — Xpulpimg built to D-0003 (D-0006)

- **Author:** agent · **Commit:** 5bf577b2
- **Scope:** `30-interfaces/isa.md`, `decisions/`, `open/` · prefixes `ISA` `D` `Q` · baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** `cv32e40p`, the custom-extension chapter's Tables 18–25, 34–36,
  41–47 (read 2026-10-29); `hw/rtl/mp_core.sv` and `tests/sw/isa.c` as built.
- **Clauses added:** [[D-0006]] (the 16 × 16 sums exact, reserved encodings
  illegal, where each group runs, the assemblers as the toolchain).
- **Clauses modified:** [[ISA-XPULP-001]] (prose: the 16 × 16 overflow and the
  reserved encodings, by reference to [[D-0006]]). The normative table is
  unchanged. `since=` unchanged. [[Q-001]] (what the kernels' instruction mix
  measures so far; still open).
- **Invalidates:** nothing published. The mempool tree's `p.mac` encoding,
  which this tree inherited at the fork (#148a), is gone.

### 2026-10-29 — the DMA built to D-0004, byte-granular (D-0005)

- **Author:** agent · **Commit:** 0ba1878a
- **Scope:** `20-behavior/dma.md`, `decisions/` · prefixes `DMA` `D` · baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** `idma` §II-C, §IV-C; `mempool:D-0025`; the user's choice of full
  realignment, 2026-10-29; `hw/rtl/mp_dma.sv` as built.
- **Clauses added:** [[D-0005]] (byte-granular transfers in place of
  `mempool:D-0025` item 1, the legalizer's beats and page split, the
  realignment, two line requests per backend, a register per midend).
- **Clauses modified:** [[DMA-SW-001]] (transfers are byte-granular),
  [[DMA-BE-001]] (the normative block: up to five beats per share, two bursts
  across a 4 KiB page, byte enables and strobes, what "two outstanding" counts).
  `since=` unchanged.
- **Invalidates:** nothing published; this tree had no implementation until
  TODO #148a.

### 2026-10-27 — tree created: the cited sources admitted, deltas over mempool

- **Author:** agent · **Commit:** 9c82549b
- **Scope:** the whole tree · prefixes `CORE` `ISA` `DMA` `D` `Q` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** the user's instruction of 2026-10-27 (two MemPool trees, for
  comparison); `snitch` (arXiv:2002.10143v2 §II-A, §II-C2, §IV-B1), `idma`
  (arXiv:2305.05240v2 §II–IV), `cv32e40p` (the custom-extension chapter, read
  at docs.openhwgroup.org, latest). Read through the papers' HTML renderings
  and the manual's pages; no repository was opened.
- **Clauses added:** [[D-0001]] (the tree, its sources, the one-way rule),
  [[D-0002]] (the core: an early-exit divider, priorities confirmed, four
  Snitch facts overruled by the MemPool paper), [[D-0003]] (Xpulpimg as a
  CORE-V subset with the manual's encodings, interim), [[D-0004]] (the DMA
  engine paper's register frontend, midends and backend), [[Q-001]] (which
  subset), and the replacing clauses [[CORE-OPEN-001]], [[ISA-XPULP-001]],
  [[DMA-SW-001]], [[DMA-BE-001]], each `tracks=` its mempool twin; and the
  `kind=info` stubs [[CORE-PE-001]], [[ISA-SET-001]], [[DMA-ARCH-001]],
  [[DMA-CHAIN-001]], inherited parents the replacing clauses refine.
- **Clauses modified:** none — there was no prior state.
- **Invalidates:** nothing.

The same change makes `.agents/hooks/clean-room.py` mark any session that
touches this tree and refuse its writes to `designs/mempool/`.
