# `designs/mempool/tests/` — the RTL in simulation

MemPool's first implementation ([`D-0006`](../ndf/decisions/D-0006.md)) is
checked here by running self-checking RISC-V programs on reduced clusters in
Verilator. The cluster sits in the evaluation system of
[`D-0013`](../ndf/decisions/D-0013.md) — a 16 MiB L2 at 12 cycles, the
control registers at `0x4000_0000`, the boot ROM every core starts in — as a
simulation model ([`D-0022`](../ndf/decisions/D-0022.md)).
None of it is the golden-model differential check
[`VER-MODEL-001`](../ndf/50-verification/model.md) asks for: each program
checks its own result.

```sh
python3 -m pytest designs/mempool/tests -q                     # ~2 min: four configurations
python3 designs/mempool/tests/mempool_sim.py --cfg g4t2c2 latency  # one program, its output
```

| Configuration | What it is |
| --- | --- |
| `g4t2c2` | 4 groups × 2 tiles × 2 cores: TopH complete — all three remote directions — at 16 cores |
| `g1t4c4` | one group of four of the paper's 4-core tiles |
| `g2t2c4` | two groups, joined east only |
| `tile` | the configuration the flow hardens: one `mp_tile` in the design point's address map, its remote ports answered by a model of the other 63 tiles ([`tb/mp_tile_world.sv`](tb/mp_tile_world.sv)) — the same bench takes the tile's gate netlist |

| File | Clauses | What it establishes |
| --- | --- | --- |
| [`sw/hello.c`](sw/hello.c) | `ISA-SET-001`, `SYNC-BAR-001` | every core runs, reads `mhartid`, AMO-adds into one counter, and meets the rest at a sleeping barrier |
| [`sw/spm.c`](sw/spm.c) | `ICN-REACH-001`, `ADDR-VIEW-001`, `ADDR-HYB-001` | words, halfwords and bytes written by one core over every bank of every tile and read back by another; each core's sequential region |
| [`sw/isa.c`](sw/isa.c) | `ISA-CONF-001`, `BANK-AMO-001`, `BANK-LRSC-001`, `ISA-XPULP-001` | M's corner cases, every word AMO, LR/SC success and both failures, the MAC and post-increment accesses, sub-word sign extension |
| [`sw/latency.c`](sw/latency.c) | `ICN-LAT-001`, `VER-LAT-001` | zero-load round trip to the own tile, another tile of the group, another group: exactly 1, 3 and 5 cycles |
| [`sw/matmul.c`](sw/matmul.c) | `RT-KERN-001` (much smaller) | a parallel 16 × 16 integer matmul with MACs and post-increment loads, checked entry by entry; reports cycles and OP/cycle |
| [`sw/contend.c`](sw/contend.c) | `ICN-ARB-001`, `BANK-AMO-001` | every core hammers one counter with AMOs and one bank with stores and loads: the count is exact and nobody starves |
| [`sw/sys.c`](sw/sys.c) | `SYS-BOOT-001`, `SYS-CTRL-001` | every core arrived through the boot ROM; the ROM holds D-0022's two instructions; the RO-cache region registers reset off and read back |
| [`sw/roc.c`](sw/roc.c) | `ROC-CACHE-001`, `ROC-PIPE-001`, `SYS-CTRL-001` | the group's RO cache: a warm pass faster than the bypass, stale data until a flush, every core missing on the same lines at once; not on `tile`, which has no group |
| [`sw/dma.c`](sw/dma.c) | `DMA-ARCH-001`, `DMA-SPLIT-001`, `DMA-BE-001`, `DMA-SW-001` | L2 → SPM from mid-line to mid-line three lines on, SPM → L2 back, two transfers queued at once; `DONE` and `BUSY`; eight lines each way at once; not on `tile` |
| [`sw/axi_dma.c`](sw/axi_dma.c) | `VER-AXI-001` | not a test (not in `PROGRAMS`): core 0 times 16, 64 and 256 KiB DMA copies each way, for `reports/paper/scripts/axi_study.py` (D-0034); needs the 256-core cluster's SPM for 256 KiB |
| [`sw/lock.c`](sw/lock.c) | `BANK-AMO-001`, `ICN-ARB-001` | every core takes an `amoswap` spin lock fifty times around a plain increment; the count is exact and nobody hangs (it hung before D-0030's fixes, TODO #141i) |
| [`test_rtl_sim.py`](test_rtl_sim.py) | the above | every program on every configuration; the 256-core design point elaborates |
| [`test_gate_netlists.py`](test_gate_netlists.py) | the above, on gates | every program on the tile's synthesised and routed netlists (ASAP7 cell models); marker `needs_sim`, so not in the `unit` stage — run with `-m needs_sim` after `synth`/`pnr`. All six pass on both the synthesised and the routed netlist (`6_final.v`, 194 452 cells) of the 3000 ps configuration (2026-10-24), latency 1/3/5 included |
| [`test_l0_prefetch.py`](test_l0_prefetch.py) | `IC-L0-001` | `mp_l0` alone ([`tb/mp_l0_tb.sv`](tb/mp_l0_tb.sv)): a demand miss, then the backward branch's target line, then the next line; from past the branch, the `jal`'s target; nothing once every line is present |
| [`test_kernels.py`](test_kernels.py) | `RT-KERN-001` | the paper's five kernels and their double-buffered variants ([`../sw/kernels/`](../sw/kernels/), Clang `-O3`), weak-scaled, each checking its own outputs, on `g4t2c2`, `g1t4c4` and `g2t2c4`; correctness only — cycles are `VER-KERN-001`'s |
| [`test_apps.py`](test_apps.py) | `RT-OMP-001`, `RT-APP-001` | the OpenMP runtime's directives (`omptest`), ray tracing, BFS and Halide histogram equalization ([`../sw/apps/`](../sw/apps/)), each in parallel and serially, compared |
| [`test_addressing.py`](test_addressing.py) | `ADDR-BIJ-001`, `VER-ADDR-001` | the hybrid scrambler composed with the interleaved decode is a bijection for every legal `s`; a sequential region never leaves its tile |
| [`test_net.py`](test_net.py) | `VER-TG-001`, `ICN-LAT-001` | the network study's traffic generators ([`tb/mp_tg.sv`](tb/mp_tg.sv), in each core's place under `+define+MP_TRAFFIC_GEN`) on TopH (`g4t2c2`) and on the Top1/Top4 butterflies of [`tb/mp_net_tb.sv`](tb/mp_net_tb.sv) (four tiles): at low load the average latency is the 1/3/5-cycle mix the uniform destinations imply; with `p_local` = 1 every request takes 1 cycle; past saturation throughput stops following the load. The 256-core curves of Figs. 4 and 5 are [`mempool_net.py`](mempool_net.py)'s (`make measure-net` in `../reports/paper/`, D-0032) |
