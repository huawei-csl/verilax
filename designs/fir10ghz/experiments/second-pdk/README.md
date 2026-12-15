# Does D-0025's gain hold on a second PDK?

**The question.** Every figure this tree states is against ASAP7
([`CON-TECH-001`](../../ndf/40-constraints/constraints.md)), and so is every gain
[`ITERATIONS.md`](../../ITERATIONS.md) records. A gain that only one library
shows may be the library's, not the design's. This experiment re-runs one past
gain on a second platform and asks whether its **sign and rough size hold
beyond that platform's own noise floor** (TODO #181).

**The gain.** I8g, kept as [D-0025](../../ndf/decisions/D-0025.md): with
`ADDER_MAP_FILE` empty, ORFS's synthesis does not map the 3:2 layers onto the
platform's full-adder cell, and on ASAP7 the accumulator pair went from −1.81
to +16.52 ps at 166.7 ps for ~45 µm². The reason D-0025 gives is one ASAP7
cell, `FAx1`, a weak one (35–44 ps a layer), so this is the gain most likely
*not* to transfer. It is also the cheapest pair to run: one RTL, two settings.

**The platform.** `nangate45`, the user's choice (2026-12-11): ORFS's most
mature platform, and one with its own adder map (`FA_X1`, `HA_X1`), so the
`fa` arm means the same thing on both platforms. Firn, our own PDK, is the
third (below). Not chosen: `sky130hd` and `gf180` (real processes, slower runs),
`ihp-sg13g2` (no adder map, so no `fa` arm). The result is cited from the I8g
and I8 rows of `ITERATIONS.md`; the logs get no "second PDK" column (the
user's choice: it would be `—` on almost every row).

**The third platform, Firn** (TODO #184): `firn7p5t`, our own predictive 7 nm
PDK. It is an ASAP7 twin, with ASAP7's geometry and metal stack but its own
device cards, cells and Liberty. So it asks something nangate45 cannot: does
the gain survive a different library on the *same* kind of process? Firn
has its own adder map too (`FAx1_firn`, `HAx1_firn`, inverted outputs like
ASAP7's). **Firn is not public yet**, so it is not in this repository, not
even as a submodule: [`run.sh`](run.sh) reads the platform from a host-local
clone, `$FIRN_ROOT/stage5/platform/firn7p5t`, through ORFS's `PLATFORM_HOME`.
`FIRN_ROOT` goes in `hdl/scripts/local.env`. A run records the clone's commit
in `<out>/firn7p5t/firn-commit` and in the tables' header. Without a clone, a
default run leaves Firn out and says so. Firn becomes a submodule once it is
public.

## Method

```sh
scripts/experiment.py run fir10ghz/second-pdk                            # 3 platforms (Firn if cloned) × 2 arms × 4 seeds
scripts/experiment.py run fir10ghz/second-pdk -- --seeds 1,2,3,4,5,6     # what the result below ran
scripts/experiment.py run fir10ghz/second-pdk -- --platforms nangate45 --ng45-ps 300 --seeds 1   # a probe
scripts/experiment.py run fir10ghz/second-pdk -- --platforms firn7p5t --seeds 1,2,3,4,5,6,7,8,9,10,11,12   # Firn's result below
```

[`run.sh`](run.sh) routes today's emitted RTL (`scripts/flow.sh --design
fir10ghz --to rtl`) in two arms on three platforms:

| | `fa` (before) | `nofa` (after, D-0025) |
| --- | --- | --- |
| `asap7` | the design's `config.mk` and SDC, `ADDER_MAP_FILE` = `cells_adders_SL.v` | the design's `config.mk` and SDC as they are |
| `nangate45` | [`nangate45.mk`](nangate45.mk), `ADDER_MAP_FILE` = `cells_adders.v` | `nangate45.mk`, `ADDER_MAP_FILE` empty |
| `firn7p5t` | [`firn7p5t.mk`](firn7p5t.mk), `ADDER_MAP_FILE` = Firn's `cells_adders_SL.v` | `firn7p5t.mk`, `ADDER_MAP_FILE` empty |

- **The ASAP7 row is re-measured, not quoted.** I8g ran on I7's RTL at
  166.7 ps; the RTL and the period (113 ps) have moved since, so the claim's
  sign today is taken from this run, beside the second platform's.
- **`nangate45.mk` is the design's `config.mk` minus what is ASAP7-only** (the
  threshold flavour, the TC/BC corners; nangate45 has one typical library) and
  nothing else: same utilisation, density, kept modules. **`firn7p5t.mk`**
  is the same, with ASAP7's threshold flavour mapped to Firn's (`SLVT`), the
  NLDM timing model (Firn refuses to run without a stated one; the ASAP7 arm
  reads NLDM too) and Firn's single typical corner (TT 0.70 V, 25 °C).
- **The SDC is the design's, converted to ns with every time scaled by one
  factor**, `--ng45-ps / 113` (Firn's Liberty is in ns too: `--firn-ps / 113`): the period, the I/O clock's source latencies,
  the ideal clock latency, and D-0025's 10 ps repair margin
  (`SETUP_SLACK_MARGIN`). The 20 % I/O share is a ratio and stays.
- **nangate45's period, 275 ps,** is its own `nofa` wall, found by probes, as
  113 ps is ASAP7's. At 1000 ps the reg → reg paths had ~700 ps to spare and
  only the ports bound (840 ps, both arms within 0.4 ps), so the repair had
  nothing to work for; at 300 ps reg → reg bound in both arms (`nofa` +26 ps,
  `fa` +4 ps) and the port paths did not, so the scaled I/O latencies do not
  decide the result.
- **The noise floor is measured in the same run.** Each (platform, arm) is
  routed once per seed on the same logic with every non-port name permuted,
  `pnr.sh --scramble-seed`'s own yosys line (HAR-NOISE, TODO #170). The floor
  is the larger arm's spread. [`collect.py`](collect.py) calls a difference a
  gain or loss only when it is larger than the floor **and** the two arms'
  ranges do not overlap; anything else is *within noise*.
- **Metrics,** all lower-is-better: the achieved period (target − worst setup
  slack, the clock sweep's arithmetic), ORFS's register-to-register fmax as a
  period, and standard-cell area. The arm's mechanism is checked on the routed
  netlist: the number of full-/half-adder cells it kept (`fa` > 0, `nofa` 0).

**What it is not.** Not a stage and never a headline figure: CON-TECH-001 pins
ASAP7, and nothing in the flow reads this directory. No `lec` or `conform-pnr`
on nangate45 or Firn (no Verilator models of their cells here): both arms are
ORFS's own synthesis of one RTL, and the `nofa` arm on ASAP7 is the design's
own flow, which `lec` checks. Firn runs on this repository's ORFS (26Q2), not
the 26Q4 Firn pins: one ORFS for all three platforms is what makes them
comparable here, and Firn's figures from this run are not Firn's own pinned
data. One design, one gain, two more platforms: a gain that holds here is
evidence for the mechanism, not a law.

## RESULT — 2026-12-11, at `f1946bd5`

`run.sh --seeds 1,2,3,4,5,6` (24 layouts, 842 s), then `--platforms nangate45
--seeds 7,8,9,10,11,12` (12 more): ASAP7 6 seeds an arm, nangate45 12. Every
layout routed with 0 router DRC and hold met. The arm took effect in every one:
393 full-/half-adder cells in each `fa` netlist on both platforms, none in any
`nofa` one.

| platform | metric | `fa` median (range) | `nofa` median (range) | Δ `nofa` − `fa` | floor | arms apart | verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| asap7 @ 113 ps | achieved period, ps | 126.61 (123.79–128.66) | 114.91 (113.33–118.46) | −11.70 (−9.2 %) | 5.13 | yes | **gain** |
| asap7 | reg → reg period, ps | 126.61 (123.79–128.66) | 114.53 (113.09–118.46) | −12.08 (−9.5 %) | 5.37 | yes | **gain** |
| asap7 | cell area, µm² | 842.6 (840.1–845.8) | 864.3 (860.7–865.1) | +21.7 (+2.6 %) | 5.7 | yes | loss |
| nangate45 @ 275 ps | achieved period, ps | 328.39 (297.94–354.46) | 273.87 (267.38–289.59) | −54.52 (−16.6 %) | 56.52 | yes | within noise |
| nangate45 | reg → reg period, ps | 328.39 (297.94–354.46) | 273.87 (267.38–289.59) | −54.52 (−16.6 %) | 56.52 | yes | within noise |
| nangate45 | cell area, µm² | 11 712 (11 610–11 813) | 11 366 (11 061–11 974) | −346 (−3.0 %) | 914 | no | within noise |

**On ASAP7 the gain stands on today's RTL:** without full-adder cells the
block is ~12 ps (9 %) faster, more than twice its floor, every seed of `nofa`
faster than every seed of `fa`, for +2.6 % cell area. That is D-0025's claim
(+18 ps on the pair at 166.7 ps, ~11 %, for ~45 µm²) at another period and
RTL, with the same sign and a similar size.

**On nangate45 the sign holds and the size is larger, but by this
experiment's own rule it is within noise.** All 12 `nofa` layouts (worst
289.59 ps) beat all 12 `fa` layouts (best 297.94 ps): the arms never overlap
in 24 routes, which by chance alone has a probability of 2 in
C(24,12) ≈ 7·10⁻⁷. The median gain is 54.5 ps, 16.6 %. But the `fa` arm is
itself unstable on nangate45: it routes at ~300 ps or at ~345–355 ps depending
on the name permutation alone, a spread of 56.5 ps, and the rule set before
the run calls a difference a gain only when it is larger than the larger arm's
spread. 54.5 < 56.5 misses by 2 ps. At 6 seeds it missed by 1.3 ps (51.7 vs
53.0). More seeds cannot rescue it, because a spread only grows with N. The
honest reading: **held in sign, not confirmed above the floor.** The `nofa`
arm alone is as stable as ASAP7's (most seeds within 272–275 ps). So on both
platforms, removing the full-adder cells also removes most of the
route-to-route spread.

**What it says about D-0025's reason.** D-0025 credits the gain to one weak
ASAP7 cell (`FAx1`). nangate45's `FA_X1` is a different cell in a different
library, and removing it helps at least as much there. So the mechanism is
more likely what `extract_fa` does in general than that one cell: it fixes
the 3:2 layers' structure before ABC sees them, so ABC cannot map them
against the period. That is a hypothesis this experiment suggests and does
not test. The area cost does not transfer: on nangate45 `nofa` is, if
anything, smaller.

**Not settled here:** whether "within noise" is the right verdict for two
arms that never overlap. The HAR-NOISE floor is a spread, and it was written
for single-figure deltas; a rank-based rule (`noise.py ab`'s separation)
would call this a gain. The rule is left as it was stated before the run.
Changing it after seeing a result is the move #169 and #170 exist to stop.

## RESULT — Firn, 2026-12-14, at `c2fb43bd`

`run.sh --platforms firn7p5t --seeds 1,…,12` at 135 ps (24 layouts, 1534 s on a
shared, loaded host), Firn at its own repository's `1e40b86`, on this repository's ORFS (26Q2). Every
layout routed with 0 router DRC. The arm took effect in every one: 393
full-/half-adder cells (`FAx1_firn`, `HAx1_firn`) in each `fa` netlist, none in
any `nofa` one. Hold met in 23 of 24; `fa` seed 12 misses by 2.89 ps at Firn's
single typical corner (the ASAP7 arm checks hold at its BC corner).

**The period.** 135 ps is Firn's `nofa` wall, found as nangate45's was, from seed-1
probes. At 113 ps neither arm met it (`fa` 143.1, `nofa` 141.4 ps). At 130 ps
`nofa` reached 134.0. At 150 ps it met with 6 ps to spare. At 135 ps the
reg → reg paths bind in both arms, and in most seeds the port paths bind too,
about 6 ps above reg → reg (median, both arms): the scaled I/O latencies are
tighter on Firn than on nangate45. So the reg → reg row is the one that
isolates the arm.

| platform | metric | `fa` median (range) | `nofa` median (range) | Δ `nofa` − `fa` | floor | arms apart | verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| firn7p5t @ 135 ps | achieved period, ps | 135.94 (132.25–144.39) | 138.13 (127.16–146.93) | +2.19 (+1.6 %) | 19.77 | no | within noise |
| firn7p5t | reg → reg period, ps | 131.05 (126.10–144.39) | 127.21 (121.48–143.99) | −3.84 (−2.9 %) | 22.51 | no | within noise |
| firn7p5t | cell area, µm² | 777.9 (773.2–781.0) | 751.3 (748.9–753.2) | −26.6 (−3.4 %) | 7.8 | yes | **gain** |

**On Firn the speed gain does not show.** The reg → reg medians differ by
3.8 ps (2.9 %), against a floor of 22.5 ps, and the arms overlap almost
entirely. Over all 144 seed pairs, `nofa` is faster in 69 % on reg → reg and in
51 % on the achieved period, where 50 % is no effect. Firn's floor is as wide
as nangate45's relative to the period, 15–17 % of the `fa` median (nangate45
17 %, ASAP7 4 %). So the medians put any speed gain on Firn at a few percent,
well under ASAP7's 9 %, but by the rule stated before the run even a gain as
large as ASAP7's would have read as within noise here.
**The area moves the other way from ASAP7:** without full-adder cells Firn's
block is 3.4 % *smaller*, every `nofa` seed below every `fa` seed, as it was
(within noise) on nangate45.

**What the three platforms say together.** Firn is an ASAP7 twin, with the same
geometry, cell set and metal stack, re-characterised with its own device
cards. On that twin, ASAP7's speed gain (−9 %, above its floor) shrinks into
noise, and its area cost becomes an area gain. nangate45 shows the gain's sign,
larger but noisy. One reading fits all three: the gain depends on how strong
the full-adder cell is against the gates ABC maps the same logic onto. That is
a library property. That fits D-0025's own reason (ASAP7's `FAx1` is weak)
better than the general `extract_fa` mechanism this README suggested above
from nangate45 alone. The experiment does not test either reading: it would need the adder
cell's delay against its decomposition's on each library. What it does
settle: **D-0025's gain is not a property of the design.** It held clearly on
one library of three, and the design keeps it because ASAP7 is the library
CON-TECH-001 pins.
