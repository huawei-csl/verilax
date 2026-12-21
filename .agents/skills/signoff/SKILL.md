---
name: signoff
description: Sign off a routed layout — the `signoff` stage's three legs (KLayout DRC, LVS, gate-level sim), DRC deck splits and engines (deep, tiled, metal/front/near/far/lup subsets), KLayout's memory cap, reading DRC counts, and where a large deck can run. Use when running or debugging `hdl/scripts/signoff.sh`, a KLayout DRC or GDS merge, a `KILLED at the cap` row, or deciding how to split a deck for a large design.
---

# Signoff: DRC, LVS and gate-level sim on a routed layout

`hdl/scripts/signoff.sh --design <d>` runs three legs over `6_final.gds`; its
header is the full reference (every flag, every deck). In short:

| leg | what it is | what it is worth |
|---|---|---|
| `drc` | KLayout over the GDS with ASAP7's own rule deck, through ORFS's `make drc` | reads the shapes that would go to a mask; independent of `pnr.txt`'s `drc_violations` (the router grading itself off the LEF). They disagree. |
| `lvs` | KLayout LVS, `make lvs` | ASAP7 as vendored ships **no** LVS deck: the leg reports UNSUPPORTED with ORFS's own answer, never a pass. An accepted gap (#75, `hdl/README.md`). |
| `glsim` | `6_final.v` plus ASAP7's behavioural cells against the design's own functional gate | the one check that compares the layout to the golden model |

```sh
hdl/scripts/signoff.sh --design fir --only drc        # one leg (repeatable); --skip <leg>
hdl/scripts/signoff.sh --variant clk8000ps            # an exploration, not base
hdl/scripts/signoff.sh --drc-deck metal --drc-engine tiled   # the router-violable rules, every core
hdl/scripts/signoff.sh --dry-run                      # what each leg would run
```

**When it runs at all.** `signoff` declares `needs-stage: pnr`: a `pnr` that
routed but did not close in this run leaves signoff `not-run`, because hours of
DRC on a layout whose timing nothing vouches for answer nothing. A relaxed-clock
winner is PARTIAL and is not signed off either: only a layout that closes at the
target is (D-0022). `--cores` caps OpenROAD's threads here as in `pnr`.

**What signs a design off on ASAP7** is the user's bar of 2026-12-14
(`hdl/README.md`, "The signoff bar"), applied by the gate itself: zero KLayout DRC
violations in the design's own cells over the full deck in one deep run, the
vendored ones listed; LVS `unsupported` (n/a); `glsim` pass; and `pnr`'s `closure`
row `closes` (outside its noise floor; `inside-noise` and `floor-unmeasured` do
not count). It writes `verdict  SIGNED OFF (own cells; bar 2026-12-14)` and exits
0; anything short is `NOT SIGNED OFF`, exit 2, with `verdict_said` naming what is
missing. A split deck's `pass` meets it; a split deck with violations cannot, as
its tiled parts attribute nothing to a cell.

## KLayout's cap, and splitting a deck

**KLayout is capped by itself, and the floor cannot see swap.** Every KLayout
launch (`signoff`'s DRC, `pnr`'s GDS merge) goes through
`hdl/scripts/klayout-capped.sh`: a systemd scope of its own, `KLAYOUT_MEM_MAX`
(default 80G) of RAM and no swap, the cap read back from inside the scope
before KLayout starts, and the scope's peak written to the stage log and to
`signoff.txt` (`drc_mem_cap`, `drc_mem_peak`). A run that outgrows it is
`KILLED at the 80G cap` in the log and an `error` row that says so. That means
the deck does not fit, and the levers are the deck's, not a bigger cap.
A design whose GDS the full deck cannot finish declares a split in its own
`design.yaml`. cva6-ara's is `signoff-drc: metal/tiled near/tiled far/deep lup/deep`
(`near` + `far` is `front`, its two 1 mm rules apart so the rest can tile: D-0013).
Each deck runs as `signoff.sh --only drc --drc-deck <d> --drc-engine <e>` with its
own `signoff-<deck>[-tiled].txt`, and the drc row of `signoff.txt` is their
roll-up (#122). `design.py check` refuses a split that is not the whole deck.
`lup` is the latch-up rule alone, its 30 um sizing grown stepwise
(`drc_subset.py --grow-stepwise`). That is the same union as the deck's rule,
and the deck's own expression never finished. `SIGNOFF_DRC_REUSE=1` keeps a
deck's record when the generated deck is byte-identical and the report is newer
than the GDS. The cap itself exists for the reason the floor is
not enough: crossing the user slice's `memory.high` throttles and pages rather
than kills, so `MemAvailable` never falls below the floor — a full-deck DRC
reached 260 GB that way over 24 h on 2026-10-13 (#123), when swap was
unlimited. The slice's current limits are in `how-to-work-here`'s heavy-jobs.md. OpenROAD has no such cap yet; `--cores` and
the floor are still all it has.

For a stage that ran out at the cap, the levers are the deck's — a split, a tiled
engine, a metal subset (#77, #122) — never a bigger cap.

## Where a large deck runs

KLayout is absent on the cluster. A deck or merge whose peak is over 48 GiB, or
unknown at SoC size, goes to the big-memory host (its own skill) or is made
smaller — never run here over 48 GiB (`how-to-work-here`'s heavy-jobs.md). One
large KLayout run at a time there.

## Reading the counts on ASAP7

- **V0.S.1 hits are library, not routing.** The rule (27 nm, non-aligned) fires
  inside the stock `TIELOx1`, `TIEHIx1` and `DFFASRHQNx1` cells: its count equals
  their instance count (measured on a XiangShan block: 2 767 = 150 + 1 309 +
  1 308). In a generated subset deck, `v0spaceortho` is an exempting intermediate,
  not violations.
- **Flat V0 does not fit a full chip** (a tiled full-chip run died at 398 GB in the
  V0 section after 31 h). Run V0 and M1 per block on the deep engine and M2 and
  up on the full chip tiled, or waive V0.S.1 for those three cells.
  `V0.M1.AUX.3` is slow even deep (> 40 min on a 327 MB block).
- **Real design hits in M1** are M1.S.2/M1.S.6 between the router's VIA12 M1 pad
  and a cell's own pin (NAND2x2, AOI21x1, AND3x1, OR3x1). The vendored deck labels
  M1.S.2's category as two spaces.
