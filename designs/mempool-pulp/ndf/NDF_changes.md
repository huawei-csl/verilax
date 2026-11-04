# NDF change log — MemPool-PULP

Newest entry first. Conventions: [`../../NDF.md`](../../NDF.md) § The change log.

---

### 2026-11-04 — the group's RO cache in an SRAM macro (D-0007)

- **Author:** agent · **Commit:** uncommitted
- **Scope:** `decisions/` · prefixes `D` · baseline `spec-v0.1`
- **Kind:** decision
- **Source:** the user's choice, 2026-11-04; cluster job 5970961's synthesis log.
- **Clauses added:** [[D-0007]] (`fakeram7_128x512m` for the read-only cache's
  128 × 512 data array, its views in `pnr/group/`, its placement and grid).
- **Clauses modified:** none.
- **Invalidates:** nothing published; simulation keeps the behavioural array.

### 2026-10-29 — Xpulpimg built to D-0003 (D-0006)

- **Author:** agent · **Commit:** uncommitted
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

- **Author:** agent · **Commit:** uncommitted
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

- **Author:** agent · **Commit:** uncommitted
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
