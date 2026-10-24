# NDF change log — MemPool

Newest entry first. Conventions: [`../../NDF.md`](../../NDF.md) § The change log.

---

### 2026-10-24 — D-0006 records what the hardened tile measured

- **Author:** agent · **Commit:** uncommitted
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

- **Author:** agent · **Commit:** uncommitted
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

- **Author:** agent · **Commit:** uncommitted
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
