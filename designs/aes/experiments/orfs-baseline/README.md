# ORFS's asap7 `aes` through this design's flow, against `aes128_top`

**The question.** OpenROAD-flow-scripts ships an asap7 `aes`:
`aes_cipher_top`, the OpenCores AES-128 encryption core, one round per clock,
under `toolchains/openroad/flow/designs/src/aes` with its own `config.mk` and a
380 ps SDC in `designs/asap7/aes/`. It computes the function this design's tree
specifies, on the same PDK. Routed with **this** design's settings and at the
same clock, how does it compare with [`aes128_top`](../../hw/README.md) in area,
cells, slack and power? ORFS's `rules-base.json` holds limits for its CI, not
results, so it is not the comparison.

It is an experiment and not a change: `designs/aes/hw/` and `pnr/` are
untouched, and nothing the flow reads moves.

## The RTLs

| RTL | What it is | Interface |
| --- | --- | --- |
| `ref` | the pyCircuit `aes128_top`, as `gen-rtl.sh` emitted it into the build root | `in_valid`/`in_ready`, `out_valid`/`out_ready` (D-0003, D-0004); one block per **11** cycles (CON-RATE-001) |
| `orfs` | ORFS's `aes_cipher_top`, read in place from the submodule (every `*.v` under `designs/src/aes`, sorted, as ORFS's own `config.mk` lists them). Nothing of it is copied into this tree. | `ld` for one cycle loads `key` and `text_in`; `done` marks the one cycle `text_out` holds the result; `ld` in the cycle `done` would rise suppresses it, so a stream that reads `done` issues one block per **12** cycles. Reset is active low and clears only the round counter. |

`native` is the `orfs` RTL under ORFS's **own** `config.mk` and SDC (70 %
utilisation, `ABC_AREA`, density 0.65, the platform's default corners), so the
run also reproduces the setup ORFS's numbers come from, and the difference
between the two setups is visible apart from the difference between the two
designs.

## Method

```sh
scripts/experiment.py run aes/orfs-baseline                                # ref, orfs at 660 and 380 ps; native at 380 ps
scripts/experiment.py run aes/orfs-baseline -- --points orfs@500,orfs@520  # other points
scripts/experiment.py run aes/orfs-baseline -- --reuse                     # keep finished layouts
```

**Nothing is measured before it is AES-128.** [`orfs_driver.py`](orfs_driver.py)
drives the `orfs` RTL through every one of VER-GOLD-001's 10 546 requests
(FIPS 197, AESAVS, corners, one-hot, 10 000 random), one block per 12 cycles,
and compares each `done` ciphertext with `designs/aes/tests`' oracle; one
disagreement fails the run before anything is placed. Power re-runs the oracle
on every routed netlist: `orfs_driver.py` is `hdl/scripts/power.sh`'s
`--driver` for the `orfs` and `native` layouts (400 random requests back to
back, VCD-annotated), and the design's own `power_driver.py` does the same for
`ref`.

**Points** are `<rtl>@<ps>`. `ref` and `orfs` use `designs/aes/pnr/config.mk`
unchanged (TT setup, FF hold, RVT, 45 % utilisation, density 0.60, repair
100 ps past zero) and its SDC with the period swapped, I/O delays at 20 % of
it; `orfs` changes `DESIGN_NAME`, `VERILOG_FILES`, `VERILOG_INCLUDE_DIRS` and
the SDC's `current_design`, nothing else. The make invocation is
`hdl/scripts/pnr.sh`'s. Each layout is the ORFS variant `ob_<rtl>_clk<ps>ps`
under `designs/aes/build/pnr`, beside `base`. Power is measured at the target
period when the layout closes it, at the achieved one (target − setup slack)
when it does not; energy per block is power × period × cycles per block.

Periods: 660 ps, this design's (D-0005), and 380 ps, ORFS's own SDC's.

Evidence lands in `designs/aes/build/experiments/orfs-baseline/`: `gate.log`
(the RTL against the oracle), one ORFS log per point, `power-<variant>.log`,
and `points.tsv` (one row per layout).

## RESULT

**2026-12-10, at `b9b9ad40`** (`scripts/experiment.py run aes/orfs-baseline --
--reuse --jobs 5 --cores 6 --points ref@660,orfs@660,ref@380,orfs@380,native@380,orfs@560,orfs@580,orfs@600,orfs@620,orfs@640`;
the five default points were routed at `e8907a37` with the same scripts,
reused here; ORFS and pyCircuit 6 as pinned at that commit).

**Answer.** At this design's clock and settings the two are the same size
within 4 %, and ORFS's core has more slack. At 660 ps it is 3.7 % smaller
(1688 against 1753 µm²) with +69 ps of setup slack against +17. It uses 3 %
more power per cycle (12.3 against 11.9 mW). Per block it takes 13 % more
energy (97.4 against 86.4 pJ), because it takes 12 cycles per block to
`aes128_top`'s 11. Under this design's settings ORFS's core closes at
**580 ps** in the 20 ps ladder, against 660 ps for `aes128_top` (D-0005). At
those periods it finishes a block in 6.96 ns, against 7.26 ns: 4 % more
throughput, at 1769 against 1753 µm². ORFS's own 380 ps is a **fast-corner**
period. Its config times setup at FF, where the same RTL reaches 407 ps. At
TT, where this design signs off, neither core gets near 380 ps: `orfs` reaches
563 ps and `ref` 601 ps.

### Gates

| What | Requests | Result |
| --- | ---: | --- |
| `orfs` RTL against the oracle (`gate.log`) | 10 546 (VER-GOLD-001: FIPS 197, AESAVS, corners, one-hot, 10 000 random) | all matched, one block per 12 cycles |
| each routed `orfs`/`native` netlist, gate level, inside power.sh | 400 random, back to back | all matched at every point |
| each routed `ref` netlist (the design's `power_driver.py`) | 400 random, back to back | all matched |

### Points

Setup is timed at TT and hold at FF (`native`: ORFS's own corners, setup at FF).
*Achieved* is the target minus the setup worst slack. Power is VCD-annotated at
TT/RVT with the routed SPEF: at the target period when the layout closes, at
the achieved period when it does not. Energy is per block: power × period ×
cycles per block. Every point has 0 router DRC, positive hold slack and 100 %
activity coverage.

| Point | WNS ps | Achieved ps | Area µm² | Cells | Flops | Power mW (at ps) | Cycles/block | Energy pJ/block |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **ref@660** | +16.5 | 643 | **1753.2** | 16 261 | 261 | **11.90** (660) | 11 | **86.4** |
| **orfs@660** | +69.1 | 591 | **1687.8** | 15 507 | 562 | **12.30** (660) | 12 | **97.4** |
| orfs@640 | +61.5 | 579 | 1741.3 | 15 912 | 562 | 13.10 (640) | 12 | 100.6 |
| orfs@620 | +13.7 | 606 | 1760.8 | 16 026 | 562 | 13.70 (620) | 12 | 101.9 |
| orfs@600 | +18.8 | 581 | 1764.5 | 16 140 | 562 | 14.20 (600) | 12 | 102.2 |
| **orfs@580** | +0.3 | 580 | 1769.4 | 16 290 | 562 | 14.60 (580) | 12 | 101.6 |
| orfs@560 | −13.7 | 574 | 1808.6 | 16 695 | 562 | 15.20 (574) | 12 | 104.7 |
| ref@380 | −220.7 | 601 | 2025.1 | 19 027 | 261 | 15.20 (601) | 11 | 100.5 |
| orfs@380 | −182.7 | 563 | 2022.6 | 18 972 | 562 | 16.90 (563) | 12 | 114.2 |
| native@380 | −27.4 | 407 (FF) | 1833.3 | 17 065 | 562 | 21.00 (407) | 12 | 102.6 |

`native@380` reproduces ORFS's own run and stays inside its `rules-base.json`
limits: finish WNS −27.4 ps against a −39.9 ps limit, area 1833 against
2108 µm², and 0 DRC.

### What it says

1. **At one clock, the two are the same size.** Within 4 % in area and 5 % in
   cells. ORFS's core keeps more than twice the flops: 562 against 261. It
   adds a 128-bit input register (`text_in_r`), a 128-bit output register
   (`text_out`) and the rcon counter. `aes128_top` keeps the state, the round
   key and its control (D-0002, D-0004). ORFS's core makes up for those flops
   with less logic.
2. **ORFS's round is 60–80 ps shorter, and the register is part of why.** Both
   worst paths run state → S-box → MixColumns → AddRoundKey → state. In
   `aes128_top` (`ref@660`, 6_finish.rpt) the path ends in an AO221 and an
   OAI22 in front of the state flop, about 51 ps. That flop is an `SDFFE`, a
   synchronous reset plus an enable (ARCH-RESET-001, and the `in_valid`/`out_ready`
   hold), with the load and last-round select muxed into its D. ORFS's state
   flops are plain `DFF`s: no reset, no enable, one `ld_r` mux. Our path also
   starts with one state bit driving 82 S-box loads through a buffer, 71 ps of
   wire. These two are where to look first if the period is pushed below
   660 ps. This experiment does not try either.
3. **Energy per block follows the cycle count.** Per cycle, ORFS's core spends
   3 % more (8.12 against 7.85 pJ at 660 ps), close to equal. The 12th cycle
   is what costs it 13 % per block. That cycle is the price of reading results
   off `done` (orfs_driver.py's docstring).
4. **ORFS's 380 ps is not a TT number.** CON-REF-001 and the 380 ps probe
   before D-0005 took the reference's period as a target. That period was
   met at FF. Taken to 380 ps at TT, both cores give up 15 % area to repair
   and still miss by 180–220 ps. This is evidence for Q-001, which owns
   CON-TIME-001's value. It is not a clause.

Evidence (gitignored, wiped by the next run):
`designs/aes/build/experiments/orfs-baseline/{gate.log,points.tsv,run.log,power-*.log}`.
The layouts are `designs/aes/build/pnr/*/asap7/aes128_top/ob_*`, and the power
runs are in `designs/aes/build/power/ob_*`.
