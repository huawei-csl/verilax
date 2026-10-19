# `designs/xiangshan/fw/`

The programs this design is judged by. One directory per program, each with its
own Makefile; `scripts/fw.sh` — the flow's `fw` stage — builds every one of them
into `designs/xiangshan/build/fw/<program>/`.

| Program | What it is |
| --- | --- |
| [`coremark/`](coremark/README.md) | EEMBC CoreMark, for XiangShan's own DiffTest simulator. The program [`CON-IPC-001`](../ndf/40-constraints/constraints.md) measures |

There is one, and that is not an omission. This design's single measured number
came from this benchmark, and
[`CON-SAME-001`](../ndf/40-constraints/constraints.md) is why no second program
would help: a per-clock comparison needs the compared cores to run *the same
instructions*, and CoreMark is the only workload in this project's family that a
foreign core can join instruction-for-instruction.

**Building is not running.** `fw` compiles; nothing here executes. The simulator
these images are for is built by elaborating the vendored Chisel, which this
repository cannot do ([`Q-003`](../ndf/open/Q-003.md)) — so `rtlsim` and
`conform-rtl` are `unserved` in [`../design.yaml`](../design.yaml).

Upstream's own bare-metal images — including the `coremark-2-iteration.bin` the
first boot used — are vendored too, as binaries, under
`../hw/xiangshan/ready-to-run/`. They are not built from source by anybody.
