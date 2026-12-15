# The accumulator width swept: 18 or 32 bits

**The question.** [`PRM-ACCW-001`](../../ndf/40-constraints/constraints.md)
left the accumulator width open between its default `W = 18` and one explore
point, `W = 32`. Scored on the tree's objective
([`CON-OBJ-001`](../../ndf/40-constraints/constraints.md)), which is better
for the block? (The proposal's N5, revision r2.)

**The answer: 18 bits.** `W = 32` breaks the 113 ps cap
([`CON-TIME-001`](../../ndf/40-constraints/constraints.md)) by 30 ps, and the
objective ranks only layouts that meet the caps. The clause closed on it
([`D-0034`](../../ndf/decisions/D-0034.md)): `level=must status=stable`, with
`default=18` unchanged.

```text
point    area µm²   energy pJ   period ps   setup TT    score (CON-OBJ-001)
W = 18     861        3.887       112.1      +0.001 ns    +0.02
W = 32     898        4.102       142.9      -0.030 ns    not scored: breaks CON-TIME-001
```

Run on 2026-12-15, on the design sources of `c079f935` (the branch it ran
on had added only this directory). `W = 18`
reproduces the objective's reference, the layout of D-0032. With the cap set
aside, which the clause forbids, `W = 32` would score +82.2: +4.2 for area,
+5.4 for energy and +72.6 for period. Its worst path runs from cell 0's pair
into the output adder's first stage (`k_lo` → `oa`), the chunk add that is
5 bits wide at `W = 32` and 3 at `W = 18`.

## Method

- `gen.py` writes `W = 32` from `hw/` by exact substitutions, each of which
  must match once, so a change to `hw/` stops it instead of half-converting.
  It widens the cell's tree, the pair and the output adder. The adder keeps
  six chunks (6/5/5/5/5/6) and the same select cuts, so the latency stays 16.
  `y_data` is `y_q` itself, with no sign copies.
- `run.sh` checks HEAD out detached once per point under
  `<build>/experiments/acc-width/tree-w<W>`, puts gen.py's copy in for
  `W = 32`, and runs `scripts/flow.sh --build <out>/w<W> rtl synth pnr`. It
  then runs `hdl/scripts/power.sh` on the routed layout, because a layout that
  routes but misses 113 ps is `PARTIAL` and the flow's power stage will not
  act on it. Then comes a `conform-rtl conform-pnr` pass, recorded in
  `w<W>.conform`, and finally `scripts/noise.py objective` into
  `objective.txt`.
- The `W = 32` copy's emitted Verilog was held to the oracle by `conform-rtl`
  on the same sources: 6 499 015 results compared, 100.000 % matched. Three tests of
  `tests/test_params.py` fail there by construction, because they count
  register bits against `W = 18`.

```sh
scripts/experiment.py run fir10ghz/acc-width                 # both points, ~10 min
scripts/experiment.py run fir10ghz/acc-width -- --score-only # rescore what is there
```

## What it did not measure

Any point other than `N = 6, Wc = Wx = 8`
([`PRM-TAPS-001`](../../ndf/40-constraints/constraints.md) and
[`PRM-WIDTH-001`](../../ndf/40-constraints/constraints.md) are still open).
Any other adder arrangement at `W = 32`: D-0034 argues why none could make
it win, and says that this is an argument. Energy has no noise floor yet.
The routed `W = 32` netlist was not run through `conform-pnr`, because the cap
had already excluded it.
