# hello_world

The smallest program that exercises **both** halves of the SoC:

- **CVA6** (scalar core) — boots, drives the UART, runs the control flow and the
  scalar reference check.
- **Ara** (RVV vector unit) — performs a strip-mined `int32` **vector-vector add**
  (`c[i] = a[i] + b[i]`) via RVV 1.0 intrinsics.

It prints a greeting over the SoC UART, runs the add on Ara, verifies the result
on CVA6, and reports `PASS`/`FAIL`. `main()` returns the error count as the exit code.

## Files

| File | Role |
|------|------|
| `main.c`   | UART output + the Ara `vadd_i32` kernel + scalar check |
| `start.S`  | crt0: stack, **enables FP/Vector in `mstatus`**, `.data`/`.bss` init, calls `main` |
| `link.ld`  | places code in ROM and data/stack in RAM, mirroring the SoC memory map |
| `Makefile` | builds the bare-metal ELF (`rv64gcv`) |

It pulls the UART register offsets from `sw/include/uart.h` and the base addresses
from `sw/include/variants/baseline/memory_map.h` — i.e. the generated **HW/SW
contract**, not hard-coded magic numbers. Regenerate those with `make spec`.

## Build

Requires a RISC-V GCC with the **V** extension (`rv64gcv`). Install it (and the
rest of the toolchain) with `tools/install-user-deps.sh` — it fetches the xPack
`riscv-none-elf-gcc`, which is the default `CROSS` prefix below.

```sh
make                              # -> hello_world.elf
make CROSS=riscv64-unknown-elf-   # override the toolchain prefix
make dump                         # -> hello_world.dis (disassembly) + .bin
```

## Running it — not wired up yet

There is **no `make run`** because the integrated SoC top and its simulator do
not exist in the repo yet:

- `hw/rtl/soc/` currently has only the generated register blocks (CSR, UART) and
  the variant package — **no top that instantiates CVA6 + Ara**.
- `hw/sim/` is empty — there is no simulation entry point.

Once an integrated top + sim flow lands, the run target should:

1. load `hello_world.elf` (or `.bin`) at the reset vector (`0x0001_0000`), and
2. capture UART TX (offset `0x0C`) to stdout.

Tracking item: see the repo `TODO.md` (Hardware / Tooling sections).
