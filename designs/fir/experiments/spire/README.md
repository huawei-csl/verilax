# The FIR in Spire HDL, against the pyCircuit FIR

**The question** (TODO #158). [Spire](../../../../toolchains/README.md#spire--a-second-python-hdl-for-comparison)
is a Python RTL DSL that runs ABC and mockturtle inside the generator and
claims smaller, faster logic than a plain Yosys flow. On our 6-tap FIR, at the
same specification and through the same ASAP7 flow, does it beat
[`designs/fir/hw/`](../../hw/README.md) — pyCircuit, carry-save since
[`D-0014`](../../ndf/decisions/D-0014.md), 250 ps — and by how much in area,
slack and power?

It is an experiment and not a change: `designs/fir/hw/` is untouched, and
nothing the flow reads moves.

## The RTLs

[`gen.py`](gen.py) is `fir6_top` in Spire, every parameter quoted from its
clause as `fir_params.py` quotes it: the eight ports of `IO-SIG-001`, `taps=6`,
`sample_w = coef_w = 8`, `W = 18`, a 32-bit sign-extended result, latency 3
(`FIR-LAT-001`), synchronous reset of every register (`ARCH-RESET-001`). Four
variants, one file:

| RTL | What it is | Flops |
| --- | --- | ---: |
| `ref` | the pyCircuit `fir6_top`, emitted afresh by `gen-rtl.sh --out-dir` | 717 |
| `plain` | the textbook cell: `p[k] <- c[k]*x`, `a[k] <- a[k+1] + p[k]` under `v1`, `y_q <- a[0]`; plain `*` and `+` | 273 |
| `arith` | `plain`, with Spire's `@arithmetic_optimized(objective="delay")` on the multiply and the accumulate | 273 |
| `abc` | `arith`, with `@abc_optimized` (the `balanced` recipe) stacked on the multiply — a register-bounded block replicated six times, the scope Spire's guide says pays | 273 |
| `cs` | `mac_cell.py`'s carry-save cell bit for bit: Baugh-Wooley rows, two 3:2 layers, four 18-bit stage registers, three layers with the upstream pair, a (sum, carry) pair, one output adder | 717 |

The plain cells keep a 16-bit product where pyCircuit keeps four 18-bit rows,
and one accumulator where it keeps a pair: 273 flops against 717. Their output
register holds `a[0]` with no adder in front of it, kept because the latency is
fixed at three.

**Two things Spire cannot say, and what `gen.py` does about them.** Spire emits
every register with an *asynchronous* reset (`always @(posedge clk or posedge
rst)`), which `IO-SIG-001` and `ARCH-RESET-001` forbid, and has no synchronous
one; and it reserves the port names `clk` and `rst` and refuses an input called
either. So the design is emitted with `with_reset=False`, its reset is an
ordinary input `sync_rst` muxed into each register's next state (which is
what pyCircuit's `pyc_reg` is), and `gen.py` renames that one port to `rst`
in the emitted text — the only edit made outside Spire.

## Method

```sh
scripts/experiment.py run fir/spire                          # 5 RTLs x 5 periods, power at each
scripts/experiment.py run fir/spire -- --periods 250         # one period
scripts/experiment.py run fir/spire -- --variants ref,cs     # some RTLs
scripts/experiment.py run fir/spire -- --reuse               # keep finished layouts
```

Spire runs in its own venv (`SPIRE_PYTHON`, default
`~/.local/share/verilax/spire-venv/bin/python`; install in
[`toolchains/README.md`](../../../../toolchains/README.md#spire--a-second-python-hdl-for-comparison)),
never the shared `.venv`.

**Nothing is measured before it is the same FIR.** A variant that fails either
gate is not placed:

1. **sim** — the design's own suite, `designs/fir/tests -m needs_sim`, every
   `VER-*` clause that drives an artifact (99 tests, the 10⁶-stream golden run
   among them), pointed at the variant through `FIR6_VERILOG` as `conform.sh`
   points it at a netlist. The `needs_rtl` tests read pyCircuit's structure
   (`pyc_reg` counts, module names) and are not run.
2. **lec** — [`lec.py`](lec.py), sequential equivalence with `ref` from reset,
   in ABC. `cs` keeps pyCircuit's registers one for one, and a plain miter
   with `dprove` proves it. The plain cells keep different state, and `dprove`
   gives up on them (UNDECIDED, 60 s per frame), so `lec.py` states the
   invariant that makes them equal — per cell, the four rows sum to the
   sign-extended product and `s + k = a`, modulo 2¹⁸, and the coefficients,
   valid bits and output register are equal — and proves invariant and output
   equality together by induction (`bmc3 -F 2` base, `ind -F 2` step).

Both gates were checked against mutants: one flipped product bit in `plain`
fails 87 of the 99 tests and fails `lec.py`'s base case, and one inverted
valid bit in `cs` fails `dprove`.

**Points** are `<rtl>@<ps>`: `designs/fir/pnr/config.mk`, its SDC with the
period swapped (I/O delays at 20 %, as `pnr.sh --clock-ns`), TT setup, FF hold,
SLVT; only `VERILOG_FILES` differs. Each is the ORFS variant
`spire_<rtl>_clk<ps>ps` in the design's own `build/pnr`, beside `base` and the
clock sweep's, so that `hdl/scripts/power.sh` can measure it: the routed
netlist through the design's own stimulus, VCD-annotated, at the period the
layout achieved — which also re-runs the oracle on every layout, gate level.
Periods: 250 ps (`design.yaml`) and 400, 300, 225, 200 ps from
[`clock-sweep/`](../clock-sweep/README.md)'s ladder.

Evidence lands in `designs/fir/build/experiments/spire/`: `gen.tsv` (generation
time, emitted lines, the sim and lec verdicts) and `points.tsv` (one row per
layout).

## RESULT

*Not run yet.*
