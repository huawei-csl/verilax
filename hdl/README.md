# `hdl/` — RTL generation and the hardware flows

A design here is written in Python (the pyCircuit cycle-aware DSL, under
`designs/<name>/hw/`). **There is no `.v` or `.sv` file committed anywhere in
this repository**: Verilog is a build product two tool-hops away.

```text
designs/fir/hw/fir6_top.py  --hierarchical-->  fir6_top.mlir
                        pycc --emit=verilog -->  fir6_top.v  --> yosys / ORFS
```

This directory holds the scripts that walk that path and the checks that ask
whether the result still means what the Python did. What they *write* is not
here: every generated file lands under the design that produced it, in
`designs/<name>/build/` (see [`../scripts/README.md`](../scripts/README.md)).

| Path | What it is |
| --- | --- |
| [`scripts/gen-rtl.sh`](scripts/gen-rtl.sh) | Python DSL → MLIR → synthesisable Verilog, plus the single-driver gate and an optional yosys elaboration check |
| [`scripts/gen-backends.sh`](scripts/gen-backends.sh) | Emits the MLIR **once** and lowers that one file to both C++ and Verilog |
| [`scripts/conform.sh`](scripts/conform.sh) | One acceptance suite pointed at three artifacts: the emitted Verilog, the mapped netlist, the routed netlist |
| [`scripts/synth.sh`](scripts/synth.sh) | yosys → ASAP7 cells, area and a pre-layout timing bound |
| [`scripts/lec.sh`](scripts/lec.sh) | Is the mapped netlist still the RTL? Module by module, under a per-module SAT budget |
| [`scripts/pnr.sh`](scripts/pnr.sh) | ORFS to a routed GDS, one clock per run; `--clock-ns` explores beside the target without touching it |
| [`scripts/signoff.sh`](scripts/signoff.sh) | DRC, LVS and a gate-level simulation of what was routed |
| [`scripts/depth.sh`](scripts/depth.sh) | How many gates deep is each module? Longest register-to-register chain |
| [`scripts/drc-control.sh`](scripts/drc-control.sh) | ORFS's own `gcd` through the same DRC deck, so a platform violation can be told from ours |
| [`scripts/asap7-drc-lef.py`](scripts/asap7-drc-lef.py) | A copy of ASAP7's tech LEF with deck rules the vendored one leaves out (V1 corner spacing, an M1 notch proxy, M4/M5 parallel run length), for a design's `pnr/config.mk` to route against |
| [`verif/`](verif/README.md) | Does the toolchain emit what the DSL meant? A tiny design, both backends, one Python oracle |
| `scripts/local.env` | Optional, git-ignored. Your host's interpreter and tool paths (see below) |

Nothing here is run directly in normal use —
[`../scripts/flow.sh`](../scripts/README.md) drives all of it, in order, and
records what each stage produced. Each script also stands alone with
`--design <name>`, which is what makes a single stage re-runnable.

## No LVS, for any design here, by anything

**Layout-versus-schematic is not checked in this repository, and on ASAP7 it
cannot be.** The connectivity in every GDS below is taken on trust from the same
tool that wrote it. This is the one place that says so; `signoff.sh` warns and
points here rather than re-arguing it every run.

The evidence is ORFS's own, asked of it rather than asserted here — `make -pn`
prints the flow's whole variable database for a design config, and for ASAP7 as
vendored at tag `26Q2` `KLAYOUT_LVS_FILE` has no value. The platform ships no
LVS rule deck and no CDL of the standard cells to compare a netlist against, and
the ORFS Makefile's own else-branch writes *"LVS not supported on this platform"*
into `6_lvs.lvsdb`. The hook exists — sky130 and gf180 both have a deck — so what
is missing is the deck, not the plumbing.

**It is accepted rather than fixed** (TODO #75), which is a decision and not a
measurement: writing a deck means deriving a cell CDL from the SPICE netlists
`asap7sc7p5t_28` publishes and then maintaining it against a PDK nobody here
owns, to re-check a netlist that yosys, OpenROAD and the `lec` stage have already
related to the RTL three other ways. That is worth doing when a mask is the next
step and not before.

What it costs, stated plainly so no run has to imply it:

- **The three legs never all pass on ASAP7.** Until 2026-12-14 that capped
  `signoff` at PARTIAL; since then the bar below is what signs a design off here.
  The `lvs` row stays in every `signoff.txt` because a record that omitted it
  would read as though the check had been made.
- **Nothing checks that the routed GDS's connectivity is the netlist's.** The
  gate-level `glsim` leg simulates `6_final.v`, which is what OpenROAD says it
  routed; if the shapes and that netlist disagree, no check here would notice.

It closes the day a later ORFS tag ships an ASAP7 LVS deck. `signoff.sh` asks
`make` for the deck on every run rather than caching the answer, so the leg
starts running by itself when one appears.

## The signoff bar on ASAP7

**Signed off, here, means DRC-clean in the design's own cells** (the user's
decision of 2026-12-14). `signoff.sh` applies it to the record it writes and
signs a design off — `verdict  SIGNED OFF (own cells; bar 2026-12-14)` in
`signoff.txt`, exit 0, the stage `ok` — only when all four hold:

- **zero KLayout DRC violations in the design's own cells**, over the full deck in
  one deep run, the only record that attributes a violation to a cell. The ones
  inside vendored ASAP7 cells are listed beside the verdict (`verdict_said`, the
  console, `drc.tsv`), never dropped;
- **LVS stated n/a** with its reason: the accepted gap above;
- **the routed netlist passes** gate-level simulation;
- **`pnr` closes outside its noise floor**: its record's `closure` reads `closes`
  (`scripts/noise.py closure`). A slack inside the floor, or one with no floor
  measured, is not a closure to sign off.

Anything short of that is `NOT SIGNED OFF`, PARTIAL, with each unmet condition
named in `verdict_said`. It is not the three-leg signoff, and every run says so:
nothing checks the GDS's connectivity against the netlist.

## DRC: rule families the gcd control does not show

`signoff.txt` sorts a design's DRC rule families against ORFS's own `gcd`
under the same deck (`drc-control.sh`). The ones gcd also violates are listed as
`drc_families_platform`, and every other family as `drc_families_unmatched`.
An unmatched family needs its own look, because gcd is small enough to miss a
rule by luck. These have had one (TODO #142, rv32i at `453bc2e`). **Each one is
a rule the deck checks and the vendored tech LEF
(`asap7_tech_1x_201209.lef`) does not state, so TritonRoute cannot avoid it.
None comes from a design's config.** rv32i's `pnr/config.mk` was fir's,
line for line, when they were classified; fir's has since added the derived
LEF below.

| family | what the shapes are | why the router let it through |
| --- | --- | --- |
| M4.S.3, M4.S.4 (rv32i 4 + 2 at 3 sites; fir10ghz 8) | A routed wire's VIA34 landing ends 15 to 29 nm short of the M4 pad of a power-grid via stack (`VIA_VIA34_1_2_58_52` under `VIA_VIA45_1_2_58_58`). The pad sits on the M2 rail at the row boundary, on the next track up or down. Every site has a 0.12 µm M5 stripe above it. | The deck grows each M4 shape by 48 nm across the track before it checks for 40 nm tip-to-tip spacing. The LEF's end-of-line rule only reaches 40 nm across (`ENDOFLINE 0.025 WITHIN 0.04`), and the pad and the wire are 42 nm apart. |
| M5.S.5 (rv32i 4, at 2 sites) | Two signal via landings on adjacent M5 tracks, a VIA45 on one and a VIA56 on the other, overlap by 14 nm and by 1 nm. The rule asks for 44 nm. No power shapes are involved. | M5's `SPACINGTABLE` has only `PARALLELRUNLENGTH 0.0`, so the LEF has no minimum parallel run length. This is the same rule as M4.S.5, on the next layer up. gcd has only 33 VIA45s and no VIA56, so it never puts two of them side by side. |
| M4.S.5 (rv32i 274; fir10ghz 10; gcd 2; fir 0) | Already `platform`. 273 of rv32i's 274 are two signal via landings on adjacent M4 tracks, overlapping by less than 44 nm. That is the same geometry as gcd's two. The last one has a power-stack pad as one of the two shapes. | Same as M5.S.5: M4's `SPACINGTABLE` has no parallel-run-length minimum either. |

**M4.S.5 is platform-only, but rv32i's count is not luck.** Per thousand VIA34s
the rate is 26 on rv32i, 10 on fir10ghz, 5 on gcd and 0 on fir. The mechanism is
the same everywhere, and it grows with how many via landings the router packs
onto neighbouring M4 tracks, which is a congested CPU core's routing, not its
floorplan. No placement or floorplan setting removes it. That takes a LEF the
router can read the rule from, which a design can now supply (below).

**A design can route against those rules without editing the platform.**
[`scripts/asap7-drc-lef.py`](scripts/asap7-drc-lef.py) derives a copy of the
tech LEF, under the design's build root, with four rules TritonRoute's checker
reads: a V1 cut-spacing table for V1.S.4 (27 nm between cuts that do not overlap
in projection), an M1 `LEF58_MINSTEP` that rejects a via dropped at a pin's edge
(M1.S.2's notch, which the router cannot check directly), and an M4/M5
parallel-run-length column for M4.S.5 and M5.S.5. A `pnr/config.mk` opts in with
`override export TECH_LEF` (fir's shows how). `fir` has since 2026-12-14: its 10
violations in its own cells (6 M1.S.2, 4 V1.S.4) went to 0, at the same clock.
The 48 nm tip-to-tip rule (M4.S.3, M4.S.4) is not in it yet, and rv32i and
fir10ghz do not opt in, so the counts in the table above stand for them; they
stay in every `signoff.txt` and that drc leg stays a `violations` record.

**What is left in fir's count is not fir's to fix.** Its 11 remaining violations
are all outside the routing. Six are in the flip-flop masters' own layout
(`DFFHQNx1`, its variant and `DFFHQNx3`: one LIG.S.4-5 and one V1.S.4 each, the
deck reporting each master once). Five are in the via arrays the platform's
power-grid script generates for the M2 to M6 stack (V2.M3.AUX.2, V4.M5.AUX.2,
V5.M6.AUX.2): the deck wants a via exactly as wide as its metal across that
metal, and a via on a wide power stripe cannot be. Removing them means editing
the vendored cell library or the platform's grid strategy, and `signoff.sh`
counts both as vendored geometry.

## `scripts/local.env`

Git-ignored, per-clone, sourced first by `flow.sh` and by the scripts above;
real environment variables still win. It is where a host's paths go:

```sh
# a venv with click, pyyaml and pytest — the frontend and the unit stage need them
PYTHON="${PYTHON:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/.venv/bin/python}"

# ORFS carries the flow scripts and the ASAP7 PDK, but no binaries
export OPENROAD_EXE=/path/to/openroad
export YOSYS_EXE=/path/to/yosys
export KLAYOUT_CMD=/path/to/klayout
```

`KLAYOUT_CMD` names the binary, and nothing launches it directly: every KLayout
run — `signoff.sh`'s DRC, `pnr.sh`'s GDS merge, `drc-control.sh` — goes through
[`scripts/klayout-capped.sh`](scripts/klayout-capped.sh), a transient systemd
scope of its own with `MemoryMax=${KLAYOUT_MEM_MAX:-80G}` and no swap. The cap is
read back from inside the scope before KLayout starts, and a cap that is not in
force is a refusal, never an uncapped run. On 2026-10-13 an uncapped full-deck
DRC paged more than 260 GB through this host over a day (TODO #123); a run that
outgrows the cap now dies alone, at a number `signoff.txt` records
(`drc_mem_cap`, `drc_mem_peak`). `KLAYOUT_MEM_MAX`, set here or in the
environment, changes the cap.

`pycc` is the one tool this repository builds rather than finds. It comes from
the pinned pyCircuit checkout and needs an LLVM/MLIR 19.1.7 prefix to build
against — see [`../toolchains/README.md`](../toolchains/README.md).

## `scripts/rtlsim.py` — any design's RTL model, and `port_coverage.py`

Every design with Verilog gets its RTL simulator from one builder (TODO #131c).
A design's simulator module — the one its `design.yaml` binds as `sim-harness`
or `program-runner` (`fir6_sim.py`, `rv32i_sim.py`, `mempool_sim.py`) —
declares `model()`: which sources, which driver (a C++ `main` or an SV
testbench), which flags. `rtlsim.py` owns the rest: the content-hashed rebuild
stamp, the host check, `--trace` on every model, and the port list read from
verilator's own elaboration. The design's conform suite and the `rtlsim` stage
call the same builder; `rtlsim.sh --build` hands it any design without `hw/soc`.

`port_coverage.py` is the `coverage` stage (TODO #131d): it runs the design's
`coverage_dumps()` — its own stimulus, with the VCD on — and reports which ports
of the module header ever took a second value, outputs as the figure and inputs
beside them, into `<build>/coverage/coverage.tsv`.

## `scripts/rtlsim.sh` — the SoC model, and the programs on it

The `rtlsim` stage (named `cppsim` until 2026-10-19, its script `cppsim.sh` until
2026-10-26) verilates a design's SoC from
its own file lists plus the Bender flist for its vendored dependencies — a bare RTL
simulation, not the C++ model pycc generates. `conform-rtl` then runs every ELF the
`fw` stage built on that model (`--run`, the former `fwsim` stage), passing only on
the program's own end-of-test marker.
`designs/cva6-ara` is the worked example — its `hw/README.md` has the setup, and
the build is lease-class (~9 GiB, minutes), capped at half the host's cores by
default and overridable with `RTLSIM_JOBS`.
