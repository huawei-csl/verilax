# `designs/mempool-pulp/sw/` — the software the paper's results are measured on

| Directory | What it is |
| --- | --- |
| [`kernels/`](kernels/) | the five kernels of `RT-KERN-001` — matmul, 2dconv (`conv2d.c`), dct, axpy, dotp — and their double-buffered variants (`*_db.c`, `RT-DBUF-001`, [`D-0028`](../ndf/decisions/D-0028.md)), on the bare-metal runtime of `../tests/sw/` ([`runtime.h`](../tests/sw/runtime.h), [`crt0.S`](../tests/sw/crt0.S)), built with Clang `-O3` ([`D-0018`](../ndf/decisions/D-0018.md), [`D-0027`](../ndf/decisions/D-0027.md)) |

| [`omp/`](omp/) | the OpenMP runtime of `RT-OMP-001`, on Clang's `__kmpc_*` ABI ([`D-0029`](../ndf/decisions/D-0029.md)) |
| [`apps/`](apps/) | `RT-APP-001`'s ray tracing, BFS and histogram equalization, and `omptest`, the runtime's own check |
| [`halide/`](halide/) | histogram equalization's Halide pipeline: the generator, its committed C (`gen.sh` regenerates it with Halide 18), and Halide's runtime on the cluster |

`python3 designs/mempool-pulp/tests/mempool_sim.py --cfg g1t4c4 --kernels matmul` builds and
runs one; [`../tests/test_kernels.py`](../tests/test_kernels.py) runs all of
them; `--apps raytrace` likewise. A core's stack is 1 KiB with four cores per
tile: nothing of size may be a local variable in code every core runs.
