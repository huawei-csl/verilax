# NDF change log — MemPool-PULP

Newest entry first. Conventions: [`../../NDF.md`](../../NDF.md) § The change log.

---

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
