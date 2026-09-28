# Interfaces — the software the results depend on

Every performance number in the paper is a program run on the cluster. The
paper describes the toolchain, runtimes and kernels, and releases none of them
in a form this tree may read ([[CHR-CLEAN-001]]). They are therefore part of
what has to be rebuilt, and are specified here to the depth the paper gives.

## Toolchain {#RT-TOOL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#VII-A origin-status=paraphrase refines=CHR-SCOPE-001 depends-on=ISA-SET-001 -->

A C compiler MUST emit RV32IMA and the Xpulpimg instructions
([[ISA-XPULP-001]]), and MUST schedule instructions knowing the architecture's
latencies: loads placed as far as possible from their first use, to hide the
L1 latency ([[ICN-LAT-001]]), and offloaded IPU instructions scheduled for the
IPU's pipeline depth. The paper extends both GCC and LLVM; one is sufficient to
reproduce the kernels, and LLVM is the one Halide needs ([[RT-HAL-001]]).

The latencies the scheduler assumes are not stated ([[Q-011]]).

## Bare-metal runtime {#RT-BM-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#VII-C-1 origin-status=paraphrase refines=CHR-SCOPE-001 depends-on=ADDR-USE-001,SYNC-BAR-001 -->

A bare-metal C runtime MUST run the same program on every core; give each core
its unique ID so the program can branch or partition data on it; allocate each
core's stack in its own tile's sequential region before calling the program
([[ADDR-USE-001]]); and provide allocators — including ones that return memory
in a chosen tile's sequential region — and a barrier ([[SYNC-BAR-001]]).

## The five kernels {#RT-KERN-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#VIII-A origin-status=paraphrase refines=RT-BM-001 -->

The benchmark kernels MUST be written on the bare-metal runtime, operate on
32-bit integers, be parallelized across all 256 cores, and end in a final
barrier. Each MUST follow the paper's parallelization, because the results
depend on it:

```text ndf:normative
kernel   problem size   parallelization
matmul   256 × 256      each core computes a 4×4 output tile: 8 loads per 16 MACs
2dconv   96 × 1024      3×3 kernel; cores work on pixels mapped to their own tile,
                        4×3 output blocks for reuse; only tile-edge pixels remote
dct      192 × 1024     2D DCT on 8×8 blocks (JPEG); cores work on local blocks,
                        intermediates on the stack
axpy     98 304         α·x + y; two loads and one store per MAC; local accesses only
dotp     98 304         Σ x·y; local accesses only, then a reduction
```

The data layout that makes 2dconv, dct, axpy and dotp local (which addresses
each core owns) and the reduction scheme for dotp are not stated; nor is
whether *matmul*'s operands are interleaved. [[Q-011]] holds them.

## Double-buffered variants {#RT-DBUF-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#VIII-B-1 origin-status=paraphrase refines=RT-KERN-001 depends-on=DMA-SW-001 -->

Each kernel MUST also exist in a double-buffered form that streams its data
from L2 with the DMA: half the problem size per round, because the SPM holds
two; the cores synchronize between rounds; the first core entering a round
checks that the DMA transfer has finished, and the last core programs the next
transfer. A run MUST consist of an initial transfer-only phase, compute rounds
each overlapped with the next round's transfer in and the previous round's
results out, and a final write-back phase ([[VER-DBUF-001]]).

How many rounds the paper runs is not stated; Fig. 15 draws four compute
rounds ([[Q-011]]).

## OpenMP runtime {#RT-OMP-001}
<!-- ndf: kind=req level=should layer=L1 status=draft since=0.1 origin=tc23#VII-C-2 origin-status=paraphrase refines=CHR-SCOPE-001 depends-on=SYNC-WAKE-001 -->

An OpenMP runtime in C SHOULD provide the shared-memory fork-join model: one
master core runs the program and forks work to the others, which wait asleep
and are woken for it, synchronizing through RISC-V atomics. It SHOULD offer
static and dynamic loop scheduling, parallel sections, the `master`,
`critical`, `atomic` and `barrier` directives, and reductions. It is needed for
the ray-tracing and BFS results ([[VER-APP-001]]).

## Halide {#RT-HAL-001}
<!-- ndf: kind=req level=should layer=L1 status=draft since=0.1 origin=tc23#VII-C-3 origin-status=paraphrase refines=CHR-SCOPE-001 depends-on=RT-TOOL-001 -->

Halide SHOULD target the cluster through its LLVM backend with RISC-V enabled,
with a C runtime that provides fork/join for the `parallel` schedule and
dynamic allocation for temporary buffers. It is needed for the histogram
equalization result ([[VER-APP-001]]).

## The three applications {#RT-APP-001}
<!-- ndf: kind=req level=should layer=L2 status=draft since=0.1 origin=tc23#VIII-B-2 origin-status=paraphrase refines=RT-OMP-001 -->

The applications SHOULD be:

- **histogram equalization** in Halide — reductions and serial steps;
- **ray tracing**, integer-only, in C with OpenMP dynamic scheduling — one
  independent task per pixel, uneven cost;
- **breadth-first search** in C with OpenMP — all cores search the current
  level in parallel, atomically updating the visited set and the next level's
  queue, with a barrier between levels.

Their inputs — image, scene, graph — are not stated ([[Q-011]]).
