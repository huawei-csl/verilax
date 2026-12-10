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

Not yet run.
