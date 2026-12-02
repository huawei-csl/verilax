# CoreMark for XiangShan's DiffTest simulator

EEMBC **CoreMark**, built bare-metal for `emu` — the Verilator model DiffTest
builds from an elaboration of this design ([`SOC-SIM-001`](../../ndf/30-interfaces/soc.md)).
This is the program the one number this tree carries was measured on:
239,295 cycles over 333,603 instructions, 1.389 per cycle
([`CON-IPC-001`](../../ndf/40-constraints/constraints.md)).

```sh
scripts/flow.sh --design xiangshan --to fw     # the flow's way
make -C designs/xiangshan/fw/coremark          # directly, for the compiler's output
make -C designs/xiangshan/fw/coremark bin      # the raw image `emu -i` loads
```

Everything lands in `designs/xiangshan/build/fw/coremark/`.

## Layout

| Path | What it is | Whose |
| --- | --- | --- |
| `coremark/` | Unmodified EEMBC CoreMark — the five timed translation units, plus its own README, licence and checksum | upstream |
| `port/` | The bare-metal port: `core_portme.{c,h}` (a `rdcycle` timer and a UART byte sink), EEMBC's own `ee_printf.c` and `cvt.c` | ours, first written for the `cva6-ara` SoC |
| `boards/xiangshan/` | `start.S` and `link.ld` — flat RAM at `0x8000_0000` and XiangShan's own trap instruction in place of an exit CSR | ours |
| `Makefile` | ours, narrowed — see below | |

`coremark/` is upstream [`eembc/coremark`](https://github.com/eembc/coremark) at
`4ee6ecaa9a` (2023-10-06), which is still its `main` as of 2026-12-02, byte for byte.
`md5sum -c coremark.md5` reports `coremark.h: FAILED` there too: that commit
fixed a typo in one comment (`ultithread` → `multithread`, line 155) and upstream
did not refresh the checksum, last updated 2022-06-15. The file before the fix
matches it. The other five files pass.

What this program measures is a per-clock figure over one iteration in a
simulator, **not a CoreMark score**: EEMBC's run rules (`coremark/README.md`,
*Run Rules*) reserve that name for a run of at least 10 seconds reported in
their format. The port prints CoreMark's own *Iterations/Sec* line, which here
reads as iterations per million cycles.

## What was changed carrying it here, and why

The tree this came from builds three boards from one Makefile, and only one of
them is a board this design has. Carrying it unchanged would have left two
`BOARD=` values pointing at directories that are not here, failing at link time
rather than saying so. So the Makefile is **narrowed to the one board** and
builds out-of-tree into the design's build root, which is what
`scripts/fw.sh` expects.

Nothing under `coremark/` was touched, and under `port/` and `boards/` only
names: on 2026-12-02 the port's macros took the `CVA6ARA_` prefix and its print
tag became `CVA6-Ara`, a string of the same length. `-DCVA6ARA_BOARD_XIANGSHAN=1`
carries the name of the SoC the port was first written for; it is the port's
own guard, and no instruction in the five timed translation units depends on it.

## Three flags are load-bearing, not defaults

`-march=rv64gc`, `-O2` and `-fno-tree-vectorize` are the measurement's, and
changing any of them breaks [`CON-SAME-001`](../../ndf/40-constraints/constraints.md)'s
precondition rather than merely perturbing a number. This design **has** a vector
unit ([`ISA-VLEN-001`](../../ndf/30-interfaces/isa.md)); letting the compiler
reach for it would change the instruction stream, and the stream being identical
across the compared cores is the whole basis of a per-clock comparison.

`../../tests/test_fw_stream.py` is what holds that: it counts the instruction
encodings in the five translation units and compares the total against the figure
`CON-SAME-001` states. **2,819**, reproduced here from source rather than cited
from the campaign that first measured it.

`make EXTRA_CFLAGS='-DCVA6ARA_COUNT_INSTRET=1'` adds the two `rdcycle`/`rdinstret`
pairs inside the timed region that make the measurement window the program's own
([`CON-WINDOW-001`](../../ndf/40-constraints/constraints.md)). They cost 952
cycles, and `CON-IPC-001` states the figure measured *with* them.
