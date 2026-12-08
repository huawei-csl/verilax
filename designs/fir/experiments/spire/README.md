# The FIR in Spire HDL, against the pyCircuit FIR

**The question** (TODO #158). [Spire](../../../../toolchains/README.md#spire--spire-hdl-a-second-front-end)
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

Spire runs in its own venv (`SPIRE_PYTHON` with `SPIRE_ROOT/src` on its path, as
`hdl/scripts/spire-toolchain.sh` resolves and checks them; install in
[`toolchains/README.md`](../../../../toolchains/README.md#spire--spire-hdl-a-second-front-end)),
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

**2026-11-12, at `06685a8`** (`scripts/experiment.py run fir/spire -- --jobs 5
--cores 4`, 78 min; Spire 0.4.0 at `9e0cd85`, pyCircuit `ref` from the same
commit's `gen-rtl.sh`).

**Answer: no.** Spire does not beat pyCircuit on this FIR. Written as the same
carry-save circuit (`cs`) it lays out as the same circuit, within about 1 % in
area, period and power at every target. Spire's own optimisation passes only
help the textbook cell (`plain`), and that cell cannot get anywhere near
250 ps: its best is 379 ps, set by the 8×8 multiply in one cycle.
`@abc_optimized` makes that cell slower, not faster. No Spire variant closes
250 ps except `cs`.

### Gates

| RTL | Generation | Emitted Verilog lines | sim | lec |
| --- | ---: | ---: | --- | --- |
| `ref` | 2.09 s (`gen-rtl.sh`, `pycc`) | 1298 | the reference | the reference |
| `plain` | 0.06 s | 161 | 99 passed | PROVEN, invariant induction, 132 s |
| `arith` | 0.21 s | 13 397 | 99 passed | PROVEN, invariant induction, 133 s |
| `abc` | 110.5 s | 14 765 | 99 passed | PROVEN, invariant induction, 170 s |
| `cs` | 0.08 s | 3157 | 99 passed | PROVEN, `dprove`, 1 s |

Generator source, code lines only (`table.py --sloc`): `gen.py` 144 for all
four variants; `designs/fir/hw/` 135 for the one carry-save design
(`fir6_top.py` 37, `mac_cell.py` 63, `fir_params.py` 35). Spire's generation is
fast. The exception is `abc`: ABC runs inside the generator, at 110 s for a
6-tap FIR.

### Points

Setup is at TT and hold at FF. *Achieved* is the target period minus the setup
worst slack. Power is VCD-annotated at the achieved period, and energy is per
sample (power × achieved period). Every routed point has 0 DRC, positive hold
slack and 100 % activity coverage.

| Point | Achieved ps | WNS ps | TNS ps | Area µm² | Cells | Flops | Power mW | Energy pJ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ref@400 | 249 | +150.7 | 0 | 449.8 | 3945 | 510 | 7.18 | 1.79 |
| ref@300 | 250 | +50.1 | 0 | 450.3 | 3957 | 510 | 7.01 | 1.75 |
| **ref@250** | **235** | +14.9 | 0 | **452.9** | 3982 | 510 | **7.56** | **1.78** |
| ref@225 | 212 | +13.2 | 0 | 455.4 | 4003 | 510 | 8.28 | 1.75 |
| ref@200 | 203 | −3.0 | −3.9 | 468.0 | 4140 | 510 | 8.92 | 1.81 |
| cs@400 | 261 | +138.7 | 0 | 449.6 | 3964 | 510 | 6.73 | 1.76 |
| cs@300 | 256 | +43.8 | 0 | 453.2 | 3972 | 510 | 7.18 | 1.84 |
| **cs@250** | **231** | +18.9 | 0 | **453.9** | 4007 | 510 | **7.56** | **1.75** |
| cs@225 | 213 | +12.3 | 0 | 457.1 | 4029 | 510 | 8.36 | 1.78 |
| cs@200 | 207 | −6.7 | −40.1 | 471.0 | 4170 | 510 | 8.89 | 1.84 |
| plain@400 | 408 | −8.0 | −25.3 | 431.9 | 3833 | 270 | 3.33 | 1.36 |
| plain@300 | 409 | −109.1 | −4654 | 430.1 | 3833 | 270 | 3.22 | 1.32 |
| plain@250 | 414 | −163.8 | −8140 | 436.3 | 3893 | 270 | 3.19 | 1.32 |
| plain@225 | 404 | −178.7 | −9966 | 446.1 | 3990 | 270 | 3.32 | 1.34 |
| plain@200 | 403 | −203.1 | −12 696 | 450.3 | 4051 | 270 | 3.40 | 1.37 |
| **arith@400** | **384** | +16.4 | 0 | **377.6** | 3382 | 271 | **3.25** | **1.25** |
| arith@300 | 382 | −82.3 | −2922 | 404.6 | 3624 | 271 | 3.39 | 1.30 |
| arith@250 | 383 | −133.3 | −6351 | 410.2 | 3673 | 271 | 3.42 | 1.31 |
| arith@225 | 383 | −158.2 | −8226 | 415.4 | 3723 | 271 | 3.46 | 1.33 |
| arith@200 | 379 | −178.5 | −10 083 | 428.6 | 3852 | 271 | 3.60 | 1.36 |
| abc@400 | — | — | — | — | — | — | — | — |
| abc@300 | 460 | −160.5 | −4540 | 390.0 | 3545 | 271 | 2.73 | 1.26 |
| abc@250 | 457 | −206.5 | −7088 | 396.4 | 3614 | 271 | 2.85 | 1.30 |
| abc@225 | 458 | −232.8 | −8653 | 401.3 | 3660 | 271 | 2.88 | 1.32 |
| abc@200 | 458 | −257.7 | −11 182 | 410.9 | 3775 | 271 | 2.89 | 1.32 |

**`abc@400` failed in global route**: `[ERROR GRT-0116] Global routing finished
with congestion`, at the design's 45 % utilisation. It is the only one of the
25 points that did not route; the same netlist routed at the four tighter
targets. It was not retried.

Synthesis trims flops on both sides. The 717 pyCircuit registers become 510,
because the Baugh-Wooley rows' constant bits go. The 273 plain registers
become 270 or 271.

### What it says

1. **Same circuit, same result.** Across the five targets, `cs` and `ref`
   differ by no more than 1 % in area (453.9 against 452.9 µm² at 250 ps). At
   the three targets that press on timing, they differ by no more than 4 ps
   in achieved period (231 against 235 ps at 250 ps; 207 against 203 ps at
   200 ps). They use the same energy per sample (1.75 against 1.78 pJ at
   250 ps). Nothing that Spire does at generation time survives
   ORFS's own Yosys and ABC: once the structure is fixed, the front end does
   not matter.
2. **Spire's passes help only a design that cannot meet the spec.**
   `@arithmetic_optimized(objective="delay")` takes the textbook cell from
   about 405 ps to about 382 ps (−6 %), and from 431.9 to 377.6 µm² at 400 ps
   (−13 %). That is a real gain over a plain `*`, but the cell is still 1.6×
   too slow for 250 ps at every target. The carry-save rows and their stage
   registers are what reach 250 ps, and that is an architectural choice
   (D-0014) that either HDL can express.
3. **`@abc_optimized` hurts.** On top of `arith` it gives about 458 ps
   (+20 %) and 5 % less area, costs 110 s of generation against 0.2 s, and is
   the only RTL whose layout failed to route.
4. **The cheaper point is an architecture trade, not a win for the front end.**
   `arith@400` uses 17 % less area than `ref@250` (377.6 against 452.9 µm²)
   and 30 % less energy per sample (1.25 against 1.78 pJ). It does this by
   keeping 271 flops instead of 510 and running at 384 ps instead of 235 ps,
   which is 0.61× the throughput. pyCircuit could write the same cell.
5. **Two things Spire cannot express** cost the design an edit after
   emission: it has no synchronous reset, and the name `rst` is reserved
   (problem P-0011).

Evidence (gitignored, wiped by the next run):
`designs/fir/build/experiments/spire/{gen.tsv,points.tsv,run.log}`. The
layouts are `designs/fir/build/pnr/*/asap7/fir6_top/spire_*`.
