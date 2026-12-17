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
  `jpegdec_frontend` (13 904 latches in the miter, its tables among them) is
  proven equal from reset in 806 s, given a 4-hour budget. A 20-minute
  budget did not decide it. Both sides' table selections leave undefined
  values, which the miter turns into 23 224 free inputs. With all five
  modules proven, and the top joining them the same way on both sides,
  module equality from reset carries to the whole decoder. A proof of the
  whole design at once was not decided in 20 minutes and was not retried.

## Result at 2.5 ns (2026-12-17)

Both layouts come from one commit (`729d9461`, Spire `393b434`, pyCircuit 6
`3cb1e43`), each from its own Verilog (md5 `5039e44e…` pyCircuit,
`4f0ddd0b…` Spire). Command: `scripts/flow.sh --design jpegdec [--hdl spire]
synth lec conform-synth pnr drift conform-pnr signoff power ir-em antenna -k
--cores 16`, runs `status_jpegdec_729d946` and
`status_jpegdec_spire_729d946`. Each figure comes from **a single run**.
pyCircuit's layout repeats `7039d4e0`'s figures to the digit: area, slack and
power, as in `../RESULTS.tsv`. The floors are jpegdec's own
(`../noise.yaml`), measured on pyCircuit's source with permuted names: 8 seeds
for `synth`, 4 for `pnr`.

| 2.5 ns, ASAP7 RVT | pyCircuit 6 | Spire | floor |
| --- | --- | --- | --- |
| `synth`, hierarchical: area µm² / cells | 9 744.57 / 107 450 | 6 391.55 / 54 006 | ±42.79 / ±486 |
| `synth`, flat-mapped: area µm² / cells | 6 994.06 / 63 694 | 6 069.22 / 50 122 | not measured |
| flip-flops (`synth`, hierarchical / flat) | 9 628 / 9 626 | 9 618 / 9 566 | — |
| ORFS's synthesis, area µm² | 9 076.8 | 7 952.2 | — |
| routed area µm² (utilisation) | 9 145 (45 %) | 8 062 (46 %) | ±78 |
| setup slack TT ps (violations) / Fmax MHz | +151 (0) / 425.7 | +327 (0) / 460.2 | ±97 / ±18.6 |
| hold slack TT / FF ps | +43 / +28 | +50 / +30 | — |
| setup slack SS ps (TNS ns), reported only | −1 114 (−99.7) | −846 (−93.8) | ±121 |
| router DRC | 0 | 0 | — |
| KLayout DRC, front-end layers (deep): own cells + library | 0 + 16 | 11 + 16 | — |
| KLayout DRC, metal stack (tiled, per instance, not attributed) | 57 402 | 50 820 | — |
| `conform-rtl`, `conform-synth`, `conform-pnr` | 763 973 of 763 973 each | 763 973 of 763 973 each | — |
| `lec` | 29 of 29 modules | 6 of 6 modules, `jpegdec_frontend` only by hand (below) | — |
| `glsim` | pass | pass | — |
| power TT, simulated activity, mW | 10.3 | 9.36 | not measured |
| static IR drop, worst VDD | 0.13 % | 0.14 % | — |
| antenna | ok | ok | — |
| `drift`, synth to pnr | PARTIAL (Fmax ratio 15.4, report-only) | ok | — |
| `signoff` | PARTIAL (DRC, no LVS deck) | PARTIAL (DRC, no LVS deck) | — |

- **Spire's netlist is 13 % smaller, and the routed layout 12 % smaller.**
  Mapped flat, Spire's netlist is 925 µm² and 13 572 cells smaller, with
  60 fewer flip-flops. ORFS's own yosys puts the two 12.4 % apart, and the
  layouts are 1 083 µm² apart, fourteen times the ±78 µm² floor. This is
  not like aes or rv32i, where the two front ends came within about 1 % of
  each other. The three leaf datapaths map to the same area on both sides
  (hierarchical: `pass_first` 894.7 against 898.7 µm², `pass_second` 330.7
  against 332.0, `dequant` 48.6 against 48.8). So the difference lies in
  the front end and the transform's own logic: the tables, the coefficient
  buffer and the control. Which of these it is has not been measured. One
  candidate is how each side reads a table. pyCircuit's `ac.table`s are
  flip-flops with pyCircuit's own read logic, and its hierarchical map has
  a 4 066-load net inside the Huffman look-up. Spire's tables are Verilog
  memories, which `memory_map` turns into flip-flops and read multiplexers.
  This explanation is untested. The 3 353 µm² hierarchical `synth` gap is
  mostly pyCircuit 6's primitive module per register (P-0017), as for fir,
  rv32i and aes.
- **Both layouts close 2.5 ns, Spire's with more margin.** pyCircuit's
  +151 ps clears its ±97 ps floor. Spire's +327 ps is 176 ps above it,
  outside the floor. Spire's Fmax, 460 MHz, is 34 MHz above this pyCircuit
  run and 21 MHz above the median of pyCircuit's four permuted layouts
  (439 MHz), just outside the ±18.6 MHz floor. This is one Spire layout, and
  Spire's own placement noise has not been measured.
- **Power is 9 % lower for Spire**: 9.36 against 10.3 mW, internal 7.37
  against 7.81 mW, switching 1.98 against 2.50 mW. That is in proportion to
  the smaller netlist. There is no power floor to judge it against.
- **Spire's layout has 11 DRC markers in its own geometry; pyCircuit's has
  none.** All 11 are `GATE.S.1` (exact gate pitch, 54 nm), at a single spot,
  (81.7, 134.6) µm. There a half-site filler (`FILLERxp5`) sits between two
  output buffers (`output142`, `output153`). That points at where the placer
  put those cells, not at either front end's logic, but it is not
  investigated. The 16 library markers are the same on both sides. The metal
  deck's tiled counts, 57 402 and 50 820, cannot be split between design and
  library. pyCircuit's count is close to jpegdec's earlier run (57 378 at
  `c384ec9b`).
- **`lec` proves Spire's netlist, but not within the flow's limit.** In the
  run, five modules are proven and `jpegdec_frontend` times out at jpegdec's
  900 s limit per module (`lec` PARTIAL). pyCircuit's frontend is proven in
  556 s. Rerun by hand on the same netlist, with `hdl/scripts/lec.sh --design
  jpegdec --out-dir <copy of build/spire> --timeout 7200 jpegdec_frontend`,
  it is proven: 6 983 of 6 983 points, in 5 358 s. Every point fails
  `equiv_simple` and is proven by `equiv_induct`; most are the bits of the
  four tables, which `memory_map` turns into flip-flops. That row, with the
  run's other five, proves the whole netlist. The flow's own record still
  says PARTIAL, because its limit was not raised for the variant.
- **`drift` is PARTIAL for pyCircuit only.** Its hierarchical `synth` Fmax
  (27.7 MHz, limited by the 4 066-load net) is 15 times its routed Fmax,
  beyond the report-only limit of 10 (D-0041). Spire's synth to pnr ratio
  is 7.8.
- **Not run for the variant:** `backends`, `check-pycc` and `impl-gate`. They
  exist only for a pyCircuit source.
