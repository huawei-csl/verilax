# `designs/cva6-ara/fw/` — the programs this design is judged by

One directory per program, each with its own Makefile, all hand-crafted. The
`fw` stage ([`scripts/fw.sh`](../../../scripts/README.md)) builds every one of
them into `designs/cva6-ara/build/fw/<program>/` — nothing built is committed,
here or anywhere.

| Program | What it does |
| --- | --- |
| [`hello_world/`](hello_world/README.md) | Boots the SoC, prints over the UART, and runs one RVV kernel on Ara with a scalar reference check beside it — adopted from the SoC workspace, board `cva6ara` |

## Why a `compute` design needs this directory at all

`harness.yaml` calls cva6-ara a **compute** design: an instruction stream drives
it and architectural state is what correctness means. A design like that cannot
be verified by an equality against a golden model the way `fir` is — it has to
*run code*. These programs are that code, and `../ndf/50-verification/` is what
says which behaviours they have to exercise.

Compiling a program proves it compiles. What the hardware does when it executes
one is the **`conform-rtl`** stage (its `self` oracle level; this was the `fwsim`
stage until 2026-10-19), and it runs: `rtlsim` verilates the SoC into
`build/sim/`, `conform-rtl` executes every ELF on it and passes only when the program's
own end-of-test marker is in the log. Measured 2026-09-11, `hello_world` on the
model: 11 236 cycles, `vector-vector add: PASS`, `fp div/sqrt: PASS`, `Core Test
*** SUCCESS *** (exit code = 0)`, in 4.6 s.

That is narrower than "verified", and the manifest keeps the difference. These
programs check **themselves** — `hello_world` computes a kernel on Ara and
compares it against a scalar reference it computed on the same machine — so a
defect both paths share passes `conform-rtl`. A comparison of the
architectural event stream against an *independent* model is still owed, and
`scripts/harness.py show cva6-ara` still prints `stream-comparator` as the gap it
is.

## The board, and what it depends on

`hello_world` is built for **`BOARD=cva6ara`** — the native `cva6ara_soc` with
this design's own UART and memory map — and that board is the only one adopted.
The SoC workspace carries two more (`ara_soc`, `boom`) for SoCs no clause in this tree
describes.

That board's `io.c` includes `uart.h` and `variants/baseline_cva6/memory_map.h`,
and **both are generated** from `../hw/spec/` by
[`../hw/tools/gen-soc.sh`](../hw/README.md). So the build order is not optional:

```sh
designs/cva6-ara/hw/tools/gen-soc.sh    # register offsets + memory map, into build/
scripts/fw.sh --design cva6-ara         # or `scripts/flow.sh --design cva6-ara --to fw`
```

The Makefile checks for those headers and names that command rather than letting
the compiler report a missing include. A RISC-V GCC with the V extension
(`rv64gcv`, `riscv-none-elf-` by default, `CROSS=` to override) is a host
prerequisite like verilator and `pycc`; it is not in this repository.

**Verified 2026-09-11:** built from this source against these generated headers,
`hello_world.elf` is **byte-identical** to the ELF the SoC workspace commits. Same
program, same memory map, same toolchain — which is the cheapest evidence that
the spec flow and the firmware came over intact rather than approximately.
Since 2026-12-02 the greeting it prints says `CVA6-Ara`, a tag of the same
length as the one it replaced, so the two ELFs now differ in that string and
in nothing else.
