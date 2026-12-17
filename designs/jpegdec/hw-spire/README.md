# `designs/jpegdec/hw-spire/` — the same JPEG decoder, in Spire HDL

jpegdec's second front end. [`../hw/`](../hw/README.md) is the decoder written
in pyCircuit 6; this directory is the same decoder written in
[Spire HDL](../../../toolchains/README.md#spire--spire-hdl-a-second-front-end),
so the two front ends can be compared on the largest datapath here written from
a tree: a byte-serial parser with its tables in storage, an entropy decoder, a
multiplier, and a two-pass inverse DCT with twelve constant multipliers. It
follows fir's arithmetic, rv32i's control and aes's table look-ups. It is a
*variant of jpegdec*, not a second design: it has jpegdec's NDF, top module,
ports, tests, constraints, clock and `flow:` table, and only the source and how
it is emitted differ.

```sh
scripts/flow.sh --design jpegdec --hdl spire            # the whole flow, into designs/jpegdec/build/spire/
scripts/flow.sh --design jpegdec --hdl spire --to rtl   # just the Verilog: designs/jpegdec/build/spire/jpegdec_top.v
```

`--hdl spire` selects the `rtl-spire:` block of [`../design.yaml`](../design.yaml)
(`root`, `entry`, `module`, `reset: sync`). `impl-gate`, `backends` and
`check-pycc` are `n/a` for it (they exist only for a pyCircuit source); every
other stage runs on Spire's Verilog. It needs Spire at its pin
(`toolchains/spire`).

| File | Module | What it is | Clauses |
| --- | --- | --- | --- |
| [`jpegdec_top.py`](jpegdec_top.py) | `jpegdec_top` | `JpegdecTop`: the two parts and IO-SIG-001's ports, wiring only | ARCH-TOP-001, IO-SIG-001 |
| [`frontend.py`](frontend.py) | `jpegdec_frontend`, `jpegdec_dequant` | `Frontend`: marker segments one byte per cycle, the tables in four Spire memories, Huffman decoding one bit per cycle against stored code limits, DC prediction, one dequantising multiplier (`Dequant`, a module of its own) with the range check, refusal and resynchronisation | ARCH-FE-001, DEC-SCOPE-001, DEC-HUFF/COEF/DC-001, DEC-RANGE-001, DEC-ERR-001, IO-IN-001, IO-STAT-001 |
| [`transform.py`](transform.py) | `jpegdec_transform`, `jpegdec_pass_first`, `jpegdec_pass_second` | `Transform`: the coefficient buffer, the two-stage pass unit (`PassFirst`, `PassSecond`, one instance each, shared by both passes), the shifting transposition array, the output register | ARCH-XF-001, DEC-IDCT-001, DEC-ZZ-001, DEC-OUT-001, IO-OUT-001 |
| [`common.py`](common.py) | — | pyCircuit's arithmetic spelt in Spire: sums, differences and products at a declared width, shifts by a signal as wires of their own, concatenation high part first | — |

## The same decoder, part for part

It is `../hw/` written in Spire's words: the same states, registers and
widths; the same refusals; the same five modules, so `lec` proves each by
itself as it does pyCircuit's. Every register `../hw/` resets returns to zero
here at a synchronous `rst`, and the stores that are written before they are
read stay out of the reset (ARCH-RESET-001). Four things needed saying
differently:

- **The front end's tables are Spire memories.** `qtab` (256 x 8), `hend`
  (64 x 17), `hoff` (64 x 9) and `hval` (348 x 8) are `MemoryPrimitive`s: one
  write port, one asynchronous read port, no reset. pyCircuit's `ac.table`s
  are flip-flops in its Verilog; these are Verilog memories. The flow binds no
  memory macro for jpegdec (D-0010), so `synth` and ORFS's synthesis map them
  to flip-flops in turn.
- **The coefficient buffer is 64 registers, not a memory.** Pass 1 reads
  eight of its entries in every cycle, each through its mask bit, so it has no
  single read port. Each entry is a `Register(..., reset=False)`, written when
  `cw_k` names it.
- **The Rules are `if_`/`elif_` chains.** Inside a pyCircuit Rule, a read
  after an assignment sees the assigned value; a Spire source reads every
  register's present value. `../hw/` already reads snapshots taken at the top
  of its Rule wherever it also advances a register (`c`, `blk_pending`), and
  no other read follows a write of the same register in one cycle, so the two
  readings agree. The Rule's locals (`fail`, `code`, the table write strobes)
  are wires with a default of 0.
- **Arithmetic keeps pyCircuit's widths.** pyCircuit's `+`, `-` and `*` keep
  their widest operand's width and wrap. Spire's grow. So every sum,
  difference and product goes through `common.py`'s `add`, `sub` and `mul`,
  which keep the width the pyCircuit source declares. DEC-ZZ-001's column
  selection is a table (`ZZ_COLUMNS`) and a loop, where `../hw/` writes it out
  position by position.

## What holds the two together

- **jpegdec's tests**, run on the Spire Verilog: `conform-rtl` compares every
  output port in every cycle against the cycle reference over the golden model:
  227 streams, 763 973 comparisons, all matched. The streams include those the
  model refuses, so every refusal class is compared too.
- **Module by module, equal to pyCircuit's from reset.** Each Spire module was
  proven equal to pyCircuit's module of the same part, with
  [`hdl/scripts/frontend_eq.sh`](../../../hdl/scripts/frontend_eq.sh)'s recipe:
  `miter -equiv` of the two, `rst` forced in cycle 0 and outputs compared from
  cycle 1, every latch from zero, ABC `dprove`. pyCircuit's side is wrapped so
  its packed struct ports read as the Spire module's ports. `jpegdec_dequant`,
  `jpegdec_pass_first` and `jpegdec_pass_second` are proven equal as
  combinational blocks, and `jpegdec_transform` from reset in 88 s. Two
  controls fail as they must. One of the twelve IDCT constants changed in
  `jpegdec_pass_first` (4433 to 4434) is caught at frame 1. Pass 1's last column
  moved from 7 to 6 in `jpegdec_transform` is caught at frame 10.
  `jpegdec_frontend` (13 904 latches in the miter, its tables among them) was
  not decided by `dprove` in 20 minutes. Both sides' table selections leave
  undefined values that the miter turns into 23 224 free inputs. The top joins
  the same modules in the same way, so module equality from reset carries to
  the whole decoder. The proof of the whole design at once was likewise not
  decided in 20 minutes.
