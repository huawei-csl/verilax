# hello_world

The smallest program that exercises the SoC end-to-end: it prints a greeting over
the SoC UART, runs an `int32` **vector-vector add** (`c[i] = a[i] + b[i]`), verifies
the result on the scalar core, and reports `PASS`/`FAIL`. `main()` returns the error
count as the exit code (the board maps it to the EOC exit status).

It builds for three **boards** (`BOARD=`), sharing `main.c`:

| Board | Target | Core | `-march` | Kernel |
|-------|--------|------|----------|--------|
| `ara_soc` (default) | vendored Ara SoC (`make sim`) | CVA6 + Ara | `rv64gcv` | RVV 1.0 intrinsics (Ara) |
| `cva6ara` | our `cva6ara_soc` (`make sim-cva6ara`) | CVA6 + Ara | `rv64gcv` | RVV 1.0 intrinsics (Ara) |
| `boom`   | our `cva6ara_soc_boom` (`make sim-cva6ara-boom`) | BOOM (OoO) | `rv64gc` | scalar loop (no vector unit) |

`main.c`'s kernel is guarded by `#if defined(__riscv_vector)`: it emits Ara vector
code when the target has a vector unit, and a plain scalar loop on BOOM — same result,
same downstream check.

## Files

| File | Role |
|------|------|
| `main.c`   | UART output + the `vadd_i32` kernel (vector or scalar) + reference check |
| `boards/<board>/start.S` | crt0: stack, enables `mstatus` FP (+Vector on the Ara boards), `.data`/`.bss` init, calls `main`, writes the EXIT CSR |
| `boards/<board>/link.ld` | board memory map — split ROM/RAM (CVA6) or RAM-only @0x8000_0000 (BOOM) |
| `boards/<board>/io.c` | UART driver against the board's `variants/<v>/memory_map.h` |
| `Makefile` | builds the bare-metal ELF per board |

The `cva6ara`/`boom` boards pull the UART register offsets from `sw/include/uart.h` and
the base addresses from `sw/include/variants/<variant>/memory_map.h` — i.e. the
generated **HW/SW contract**, not hard-coded magic numbers. Regenerate with `make spec`.

## Build

Requires the xPack `riscv-none-elf-gcc` from `tools/install-user-deps.sh` (the default
`CROSS` prefix below); the Ara boards need the **V** extension (`rv64gcv`).

```sh
make                              # ara_soc (default) -> hello_world.elf
make BOARD=cva6ara                 # our CVA6+Ara SoC
make BOARD=boom                   # our BOOM SoC (rv64gc, no vector)
make CROSS=riscv64-unknown-elf-   # override the toolchain prefix
make dump                         # -> hello_world.dis (disassembly) + .bin
```

## Running it

From the repo root (each target builds the matching board's firmware automatically):

```sh
make sim                          # ara_soc  (vendored Ara SoC model)
make sim-cva6ara                   # cva6ara   (our cva6ara_soc top)
make sim-cva6ara-boom              # boom     (our cva6ara_soc_boom top)
```

A successful run prints the UART output and `Core Test *** SUCCESS *** (exit code = 0)`.
