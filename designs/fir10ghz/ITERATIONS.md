# fir10ghz — the iteration log

The record every architectural step on this design is written into, as the work
goes (TODO #130). The goal is a **100 ps** period at ASAP7, SLVT, TT setup with
hold at FF, with output latency **up to 25 cycles** — a ceiling, not a target
([D-0016](ndf/decisions/D-0016.md)). One row per iteration in the table, one
section per iteration below it. A step that did not help stays here as
`reverted`, with its numbers.

`F1`…`Fn` are `fir`'s own history before the fork, oldest first; `I0` is the
fork reproducing `fir`'s result; `I1`… are this design's steps.

| id | date | commit | change | target ps | achieved ps (WNS) | area µm² | flops | L | power mW / pJ per sample | route DRC | hold | verdict | record |
| --- | --- | --- | --- | ---: | --- | ---: | ---: | ---: | --- | ---: | --- | --- | --- |
<!-- F-rows: fir's history, F1…Fn, oldest first, go here (TODO #130b) -->
| I0 | 2026-10-20 | `dea19bd` | the fork: `designs/fir/` at `1ecc3c5`, unchanged — `s2o`, one cut in every cell's tree + output register | 250 | 240.34 (+9.66 ps; Fmax 4160.69 MHz) | 454 | 510 | 3 | 7.03 / 1.76 | 0 (signoff 27: 13 in `fir6_top`, 14 in cells) | met at FF, +7.31 ps | kept | [D-0016](ndf/decisions/D-0016.md), run `status_fir10ghz_dea19bd` |

<!-- F-sections: one section per F-row, oldest first, go here (TODO #130b) -->

## I0 — the fork reproduces `fir`

**Hypothesis.** A copy of `fir`'s sources with only paths and the design name
changed is the same design, so its flow run reproduces `fir`'s #124e / #126b
result: +10 ps at 250 ps, 4160.69 MHz, 454 µm², latency 3, 7.03 mW. Anything
else is a copying mistake to fix before any architectural step, which is why
this step moves nothing ([D-0016](ndf/decisions/D-0016.md)).

**What changed.** `designs/fir10ghz/` created from `designs/fir/` at `1ecc3c5`
(TODO #130a): `design.yaml`, `ndf/` (D-0001…D-0015 and the change log kept, D-0016
added), `hw/`, `pnr/`, `tests/`, the experiment scripts. Module names stay
`fir6_top` / `mac_cell`. No clause moved: `CON-TIME-001` 250 ps,
`FIR-LAT-001` L = 3.

**Measurement.** `scripts/flow.sh --design fir10ghz --cores 8` at `dea19bd`,
run `status_fir10ghz_dea19bd`, 2026-10-20. Every stage `ok` but `signoff`,
which is PARTIAL as on every ASAP7 run (no LVS deck; KLayout DRC 27). `lec`
proved both modules; `conform-rtl`, `conform-synth` and `conform-pnr` each
compared 6 499 015 results, 100 % matched. `designs/fir10ghz/tests` 258 passed on
that build.

```text
setup (TT)   +9.66 ps at 250 ps     period_min 240.34 ps, Fmax 4160.69 MHz
hold (FF)    +7.31 ps               c_in[0] -> cell5.pyc_reg_11 (a port path)
area         454 um^2, 48 % util    synth: 8389 cells, 717 sequential, 763 um^2 pre-route
flops        510 routed (509 DFFHQNx1, 1 DFFHQNx3)
power        7.03 mW = 5.29 internal + 1.71 switching + 0.035 leakage
             1.76 pJ per cycle (one sample per cycle), 100 % of 11 309 pins seeded
DRC          0 router; signoff 27 (13 in fir6_top, 14 inside ASAP7 cells)
```

`fir`'s figures from #126b are reproduced exactly: +10 ps, 4160.69 MHz, 454 µm²,
7.03 mW, DRC 27 split 13 / 14.

**Critical path at 250 ps (the one I1 starts from).** From `cell0`'s
carry-save sum register into the output register, through the output adder:

```text
clock insertion at launch            74.40 ps  (clk -> BUFx8 -> BUFx8 fo13 -> BUFx16f fo21)
cell0.pyc_reg_12 (s[13]) clk->QN     37.73
INV                                   6.98
HAxp5 (fan-out 7, slew 99 ps)        69.93    one weak half-adder, ~36 % of the logic
OR3 -> OA33 -> OA211                 81.27    the output adder's carry chain
XOR2                                 22.76    the sum bit
AND2                                 12.48    the synchronous reset (pyc_reg's _SDFF_)
arrival at pyc_reg_32.q[14]/D       306.66
required (250 + 68.06 capture insertion + 5.42 CRPR - 7.16 setup)  316.32
```

Of the 250 ps, the flip-flop costs ~45 ps (37.7 clk-to-q + 7.2 setup), the logic
~194 ps, and the clock tree ~1 ps net: launch insertion 74.4 ps against
capture 68.1 ps is 6.3 ps of skew, of which reconvergence pessimism returns 5.4. At 100 ps the flop overhead alone is
nearly half the period, and the output adder's carry chain by itself is ~80 ps.

**Next.** I1 (TODO #130c): the same structure asked for 100 ps, its report read
for clk-to-q, setup, insertion and skew, and the I/O-budget question put to the
user before any port path is touched.
