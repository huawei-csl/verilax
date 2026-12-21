# Constraints and Design-Space Parameters

Physical, performance and parametric constraints on the CVA6 + Ara complex.
Every number here is a measurement, and a measurement is only a constraint when
its conditions travel with it: the corner it was taken at, the layout it was
taken on, the switching activity assumed, the top it ran on, and the date. Each
clause carries its own; [[CON-PDK-001]] carries the conditions they share.

Two habits this file exists to prevent. A fast-corner frequency quoted as *the*
frequency, and a speedup ratio quoted as a throughput figure. Both appear in the
source repository's own prose, and both are corrected below against that same
repository's data.

## Measurement platform {#CON-PDK-001}
<!-- ndf: kind=info level=may layer=L1 status=draft since=0.1
     origin=soc-workspace:hw/syn/designs/cva6ara_soc/MULTICORNER-RESULTS.md#L109,soc-workspace:hw/syn/designs/cva6ara_soc/config.mk#L49
     origin-status=paraphrase -->

Every physical number in this file was produced by one flow, on one predictive
technology, and the flow's limits bound all of them equally:

```text ndf:normative
technology     ASAP7 -- a predictive academic 7 nm PDK, not a foundry process
flow           OpenROAD / ORFS, tag 26Q2 (036d1062)
synthesis      yosys 0.63 with the yosys-slang front end
               SYNTH_ARGS = -noshare  (the SAT share pass exceeds the 91 GiB host)
floorplan      CORE_UTILIZATION 30, aspect 1, margin 4, HierRTLMP macro placement
memories       FakeRAM2.0 macros: 34 instances, 7 geometries
               one TT .lib each; the FF view is derived from it, not
               characterised -- delays x0.72, hold unchanged ([[D-0010]])
parasitics     one RCX ruleset, one SPEF reused at every corner
derating       no SI / crosstalk, no OCV, no MMMC
```

Three of these bite specifically. The FakeRAM macros are 42 % of total power and
their power does not scale across corners, so the corner spread in every power
figure is the standard-cell part alone; their FF timing is a derivation
([[D-0010]]). One SPEF for all corners means interconnect delay is
identical across them, which makes cross-corner hold numbers approximate. And a
predictive PDK gives model estimates: the absolute picoseconds, milliwatts and
square micrometres are useful for comparison between two of these runs and for
nothing else. The SoC workspace states this itself, in the same words.

## Clock target and corner-honest frequency {#CON-FREQ-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001
     origin=soc-workspace:hw/syn/designs/cva6ara_soc/constraint.sdc#L35,soc-workspace:hw/syn/designs/cva6ara_soc/MULTICORNER-RESULTS.md#L40
     origin-status=paraphrase -->

The complex MUST close a 10 ns (100 MHz) clock. There is one clock and one
asynchronous reset in the whole design ([[ARCH-CLK-001]]), and the constraint
set is correspondingly small:

```text ndf:normative
clock period      10000 ps   on clk_i                         constraint.sdc:35
input delay       2000 ps    20 % of the period, on every input but the clock port
output delay      2000 ps    20 % of the period, on every output
false path        from rst_ni                                          :44
false path        from and to uart_tx_byte_o, uart_tx_valid_o, uart_tx_ready_i,
                  uart_rx_byte_i, uart_rx_valid_i, exit_o  -- quasi-static  :49-52
```

Every frequency below MUST be quoted with its corner. The artifact of record is
the flat `cva6ara_soc`, 2026-08-19 hold-ECO route (`hw/syn/numbers.json`, key
`designs.cva6ara_soc.pnr`):

```text ndf:normative
setup @ 10 ns    FF   +1.49 ns worst slack, TNS 0                 MET
                 TT   -1.875 ns WNS, TNS -525.3 ns                FAIL
                 SS   -7.890 ns WNS, TNS -2311.7 ns               FAIL
hold             FF   +30.48 ps WNS, 0 endpoints    MET after the two-pass ECO
                 TT   -0.066 ns      SS  -0.185 ns  not repaired

Fmax             FF   117.4 MHz   min period 8514.90 ps
                 TT    84.2 MHz   min period 11.88 ns
                 SS    55.9 MHz   min period 17.89 ns
```

117.4 MHz is the **FF (fast) corner** — ORFS' ASAP7 default, labelled "BC" —
and it MUST NOT be quoted as the design's frequency. The same routed database
misses the 10 ns target by 1.88 ns at TT and by 7.89 ns at SS. The
corner-honest signoff frequency of this design is the SS figure, approximately
56 MHz; the TT figure, approximately 84 MHz, is what a typical part would run
at. The requirement at the top of this clause is therefore met at one corner
out of three, and MUST be reported that way.

Two further conditions attach to the TT and SS numbers themselves. They come
from the 2026-07-07 multi-corner STA, which ran on the *earlier* routed database
(FF Fmax 116.7 MHz there); the 2026-08-19 artifact of record has never been
re-timed at TT or SS. So 84.2 and 55.9 MHz are the nearest available corner
bounds for this design and not measurements of this layout. And hold was
repaired at FF only, so the small negative hold slacks at TT and SS are
unrepaired rather than absent.

The binding path is the same at every corner and is [[CON-TIME-001]].

## Area {#CON-AREA-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001
     origin=soc-workspace:hw/syn/designs/cva6ara_soc/PNR-RESULTS.md#L111,soc-workspace:hw/syn/designs/cva6ara_soc/PNR-RESULTS.md#L288
     origin-status=paraphrase -->

The complex plus its on-chip memories MUST fit the die below, and any area
figure quoted from this tree MUST carry the same flow conditions
([[CON-PDK-001]]):

```text ndf:normative
flat cva6ara_soc, ASAP7, 2026-08-19 hold-ECO route

die area          811.31 x 811.31 um  = 658,222 um^2        2_1_floorplan.log
core area                               645,211 um^2
cell (instance) area                    200,356 um^2
instances         922,099   (34 macros; +3,085 hold cells from the ECO)
utilization       31.1 %    (standard cells alone 19.0 %)
DRC / antenna     0 / 0
routed            6_final.gds reached, 0 global-route overflow on M2..M7
```

The 34 macros are the whole of the design's SRAM, and their split is the clearest
statement of where the complex spends memory:

```text ndf:normative
fakeram7_32768x64   x1     main RAM, 2 Mbit
fakeram7_8192x64    x1     ROM, 512 kbit
fakeram7_64x256     x4     CVA6 D$ data
fakeram7_64x128     x4     CVA6 I$ data
fakeram7_64x64      x16    Ara VRF banks = NrLanes(2) x 8 banks
fakeram7_64x47 + fakeram7_64x46   x4 + x4   cache tag arrays
```

Sixteen of the thirty-four macros are the vector register file
([[ARA-VRF-002]]), and their count is `NrLanes * NrVRFBanksPerLane`, so it moves
with [[PRM-LANES-001]]. The die is routing-comfortable at 19 % standard-cell
utilization, which means this area figure is not a density result: a denser
floorplan was never attempted.

The GDS is standard-cell- and route-complete with hollow SRAM footprints. The
area MUST NOT be read as including compiled memory arrays.

## Power {#CON-POWER-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001
     origin=soc-workspace:hw/syn/designs/cva6ara_soc/MULTICORNER-RESULTS.md#L80,soc-workspace:TODO.md#L2798
     origin-status=paraphrase -->

Every power figure for this complex MUST be quoted with its corner **and** its
switching-activity assumption. The headline is 32.3 mW — flat `cva6ara_soc`, 10 ns
clock, FF corner, 2026-08-19 route, internal 22.52 / switching 5.33 / leakage
4.45 mW — and it is computed at **ORFS' default global 0.1 toggle activity**. It
is not derived from any workload trace, and it MUST NOT be presented as a
workload, compute or vector power figure.

The per-corner measurement (2026-07-07, on the earlier routed database) is:

```text ndf:normative
corner  internal  switching  leakage   total @ default 0.1   total @ 0.00109
FF        22.47      5.28      4.45         32.20 mW            33.29 mW
TT        19.31      4.10      4.50         27.91 mW            28.72 mW
SS        17.16      3.18      5.97         26.31 mW            26.26 mW

group breakdown, FF, default activity
  34 FakeRAM SRAM macros                13.53 mW   42.0 %
  clock tree + register clock pins      12.67 mW   39.3 %
  sequential (flop internal + data)      5.31 mW   16.5 %
  combinational                          0.71 mW    2.2 %
```

The only activity-annotated column has a condition of its own that changes what
it means. The 0.00109 transitions/bit/cycle figure was measured from
`fw/hello_world` — a Verilator FST trace, 43,497 cycles, averaged over 648k
traced data bits — on a 917k-instance design that the program leaves almost
entirely idle. It is roughly 90x below the tool's default assumption, and it is
not a vector workload. That the total barely moves (33.29 against 32.20 mW at
FF) is a consequence of ~85 % of the power being clock, macro and leakage, not
evidence that the number measures compute. It MUST NOT be cited as such.

The SoC workspace tracks the residue as its own open item #H103 (`TODO.md:2798`): no
VCD-to-SAIF pass from a vector workload has ever been run on the routed netlist,
while the traces to do it with exist. Until one is, the reportable figure is a
**range, 26-33 mW across corners**, and not a single number. [[Q-005]].

Hierarchical power figures are separate and carry a further caveat of their own
([[CON-HIER-001]]): the composed top's number is additive, not measured.

## Critical path {#CON-TIME-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-FREQ-001
     origin=soc-workspace:hw/syn/designs/cva6ara_soc/PNR-RESULTS.md#L120,soc-workspace:hw/vendor/ara-patches/README.md#L18
     origin-status=paraphrase -->

The worst setup path MUST be expected to end in Ara's floating-point divide and
square-root unit. At every corner of the artifact of record it terminates at the
same endpoint:

```text ndf:normative
...gen_thmulti_c910_divsqrt.i_fpnew_divsqrt_th_64_c910
   ...x_ct_vfdsu_srt_radix16_with_sqrt.srt_divisor[29]
```

with Ara's MASKU `result_queue` close behind it ([[ARA-MASKU-001]]). The path is
identical at FF, TT and SS and merely scales with the corner, which is why
[[CON-FREQ-001]]'s three frequencies are one design point and not three.

The unit on that path is a substitution. `DivSqrtSel` is patched from `PULP` to
`THMULTI` in both fpnew instances ([[ARA-DIVSQRT-001]], [[D-0007]]) because the
PULP MVP unit's unrolled radix-2 network contains structural false combinational
loops — 35 in this SoC — that OpenSTA cannot trace a timing arc through, making
synthesis-level timing meaningless rather than merely pessimistic. Iterative
divide and square root remains the longest core path after the swap, about 3 ns
shorter than before it.

Two conditions follow, and both MUST travel with any use of this clause. Timing
closure of the substituted unit is not evidence of its numeric correctness; that
gap is [[VER-DIVSQRT-001]] and [[Q-003]]. And residual benign false loops remain
elsewhere — in `vmfpu`, `cva6_fifo_v3`, `masku` and `lane_sequencer` — declared
out of scope; OpenSTA breaks one arc per strongly connected component to time an
acyclic graph, and the binding path above is disjoint from every broken arc.

## Vector throughput {#CON-VPERF-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001
     origin=soc-workspace:fw/attention/RESULTS.md#L125,soc-workspace:fw/gemm/RESULTS.md#L73
     origin-status=paraphrase -->

Vector throughput MUST be reported as achieved MAC/cycle against the
configuration's arithmetic peak. Speedup against a scalar baseline MUST NOT be
used as the figure of merit, for the reason given at the end of this clause.

The peak is derived, not measured:

```text ndf:normative
lane datapath width   $bits(elen_t) = 64 b                 lane.sv:34
lane FPU              fpnew, Width 64, EnableVectors 1,
                      vectorial_op_i asserted              vmfpu.sv:847-856
  => one lane retires 2 fp32 FMAs per cycle
peak(e32) = NrLanes * (ELEN / SEW) = 2 * (64 / 32) = 4 MAC/cycle
```

That derivation was itself a correction: `fw/gemm/RESULTS.md` originally claimed
a 2 MAC/cycle ceiling and was corrected on 2026-08-03, with an independent
empirical proof — the prefill `qkv` stage reaches 2.14 MAC/cycle, which a
2 MAC/cycle ceiling forbids. Percentages below are against 4.

Measured, all at NrLanes=2 / VLEN=2048, cycle counts taken with `rdcycle` around
the kernel only, with the top each ran on:

```text ndf:normative
top          workload                          cycles    MAC/cyc   % of peak
cva6ara_soc   GEMM 32x32x32 fp32                61,837      0.53      13 %
cva6ara_soc   GEMM 32x32x32 int8 -> int32       70,540      0.46      12 %
cva6ara_soc   decoder layer D=32 S=16 d_ff=48   18,078      0.54      14 %
cva6ara_soc   vec_axpy e64, VEC_N=4096          13,469    3.29 cycles/element
               (kernel phase only; setup 9,668, total 23,137)
ara_soc      GEMM 32x32x32 fp32                38,521      0.85      21 %
ara_soc      GEMM 32x32x32 int8 -> int32       28,644      1.14      29 %
ara_soc      decoder layer D=64 S=64 d_ff=192  71,512      0.86      22 %
ara_soc      decoder layer, 4 tokens/step      48,271/tok  1.28      32 %
ara_soc        of which the FFN stage alone                2.10      53 %

scalar reference, no vector code:
cva6ara_soc   CoreMark x1, cached RAM          458,583/iter   2.18 iter/Mcycle
                                              cold cache, single iteration
```

The scalar row is one iteration of the CoreMark workload, not a CoreMark score:
EEMBC's run rules give that name only to a run of at least 10 seconds reported
in their format.

The best point measured anywhere on this configuration is 2.10 MAC/cycle, 53 %
of peak, and it is a batched FFN on the *other* top ([[SOC-VARIANT-001]]). On
the design of record the measured range is 0.46 to 0.54 MAC/cycle, 12-14 % of
peak. The shortfall is attributed in the source documents to per-row `vsetvl` and
`vfmv` setup, a 1:1 load-to-FMA ratio in an unblocked kernel, a short K=32
accumulation chain, and — on `cva6ara_soc` specifically — memory time
([[VLSU-001]], [[MEM-COH-001]]).

The measured GEMM speedup on `cva6ara_soc` is 29.70x for fp32 and 30.21x for
int8, and it MUST NOT be quoted. The source document says why in its own words:
the ratio is large mostly because the *scalar baseline is slower* on this top —
scalar loads reach `tc_sram` across the crossbar at 1.8-2.1 M cycles where the
vendored top's CVA6 runs the same code at 0.24-0.28 M — not because the vector
unit is faster. The vector side is memory-latency tolerant and moves far less
(62-71 k against 29-39 k). Where a ratio is genuinely wanted, the representative
core-versus-vector figure is the vendored top's 6.35x / 9.66x, and it is a
statement about two cores rather than about vector throughput.

## Hierarchical closure {#CON-HIER-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-FREQ-001
     origin=soc-workspace:hw/syn/numbers.json#L595,soc-workspace:hw/syn/numbers.json#L302
     origin-status=paraphrase -->

**The Ara macro does not close timing standalone.** Hardened as a block against
a 5 ns constraint it misses setup by 2.34 ns over 300 failing endpoints, with
TNS -683 ns. This MUST be stated whenever the hierarchical results are used, and
it MUST NOT be obscured by [[CON-FREQ-001]]'s flat closure, which is a different
experiment at twice the budget.

```text ndf:normative
hierarchical_cva6 -- CVA6 and Ara hardened as macros, then composed.
Block constraint 5 ns. Setup and power at the FF corner, default toggle activity.

block          die        instances  util    setup @ 5 ns              power
cva6 macro   0.215 mm^2    293,045   19.0 %  +2.21 ns, TNS 0    MET   29.31 mW
ara  macro   0.371 mm^2    598,162   19.0 %  -2.34 ns, 300 endpoints,
                                             TNS -683 ns       FAIL   30.70 mW
composed top 1.981 mm^2    138,487   30.3 %  -3.932 ns stock,
                                             -2.351 ns FF+FF   FAIL   2.965 mW

measured closure bracket -- the largest period that meets setup
  composed top, 2026-08-20   FF 7.4 ns / 135.14 MHz
                             TT 9.5 ns / 105.26 MHz
                             SS 13.1 ns /  76.34 MHz
  ara macro alone, 2026-08-03  FF 7.4 ns / 135.1 MHz
                               TT 10.2 ns / 98.0 MHz
                               SS 15.4 ns / 64.9 MHz

dates:  cva6 macro 2026-08-19 (post hold-ECO)   ara macro 2026-07-07
```

The composed top does not close 5 ns at any corner. Its measured closure period
is 7.4 ns at FF and 13.1 ns at SS, so the outward number for this partitioning
is 76.34 MHz.

Three conditions MUST accompany these figures.

The stock composed-top setup slack, -3.932 ns, mixes FF standard cells with TT
macro abstracts — nobody's corner. At a consistent FF-to-FF binding the same
route measures -2.351 ns.

The composed power figure of approximately 62.96 mW is **additive**: the two
block figures plus the glue. It is not a measurement, and MUST NOT be reported
as one. Both macro abstracts carry zero power data, so the composed run's own
2.965 mW is glue only.

The two blocks were hardened six weeks apart, at different revisions, and the
synthesis block wrappers read the parameter copy in `cva6ara_hier_pkg.sv` rather
than the SoC package ([[SOC-VARIANT-001]]). These are block-boundary results,
not a second measurement of the design in [[CON-AREA-001]].

## Composed-top slew {#CON-SLEW-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-HIER-001
     origin=soc-workspace:TODO.md#L2774
     origin-status=paraphrase -->

The composed top carries **155 residual max-slew violations** and MUST be
reported with them. After the 2026-08-20 slew repair:

```text ndf:normative
max-slew violations   155   (was 393 before the repair)
worst slack           -1931.36 ps against a 320 ps limit  (~2251 ps measured)
max-cap violations    0     (was 13; worst slack now positive)
of the 155            154 end at a hard-macro pin
edge histogram        i_ara LEFT 136 / i_ariane RIGHT 61
```

The cause is the floorplan, not the repair. Both blocks place their AXI and
accelerator pins on their far edges, so an inter-core net has to span a macro
footprint — 609 um for Ara, 464 um for CVA6 — across which there are no
standard-cell rows and therefore no legal site for a repeater. 614 um of M8
carries a slew floor near 2000 ps whatever drives it, against a 320 ps limit.

Two consequences MUST be carried with any composed-top timing number. The
residual is a stated limit of composing with all-edge block pins, closable only
by mirroring the macros or constraining their pin edges and re-composing
(#H113); and the NLDM extrapolation caveat applies to exactly these 155
macro-crossing endpoints, which are also where the worst setup paths run.
[[Q-004]].

## Lane count {#PRM-LANES-001}
<!-- ndf: kind=option level=may layer=L1 status=draft since=0.1 refines=CHR-000
     unit=lanes default=2 explore=1,2,4,8,16
     couples-with=PRM-VLEN-001,PRM-AXIDW-001
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L26,soc-workspace:hw/vendor/ara/hardware/src/ara.sv#L664
     origin-status=verbatim -->

`NrLanes` is Ara's lane count. The design of record sets it to 2 ([[D-0006]],
[[ARA-CFG-001]]). Ara's elaboration guards accept a power of two no greater than
`MaxNrLanes = 16`; any other value fails elaboration.

It is the most connected parameter in the design. What moves with it:

```text ndf:normative
NrPEs                  = NrLanes + 4                      ara.sv:45
AXI wide data width    = 32 * NrLanes                     cva6ara_soc.sv:38-41
MaxVLenPerLane         = VLEN / NrLanes                   ara.sv:73
VRFSizePerLane         = 32 * VLEN / NrLanes              ara.sv:73-78
VRF SRAM macro count   = NrLanes * NrVRFBanksPerLane(8)
VmLogicalParallelism   = NrLanes * 64                     masku.sv:177
VmsxfParallelism = ViotaParallelism = 2 while NrLanes < 4 masku.sv:203-204
e32 FMA peak           = 2 * NrLanes MAC/cycle
```

so [[ARA-PE-001]], [[ARA-VRF-002]], [[ARA-MASKU-001]], [[ARCH-AXI-001]] and
[[CON-VPERF-001]] all move together with any exploration step.

Raising `NrLanes` alone takes `VLEN / NrLanes` off 1024, the ratio Ara's own
`vaddr()` comment records as the extensively tested configuration. An
exploration point SHOULD therefore move `NrLanes` and [[PRM-VLEN-001]] together
and keep that ratio.

No point other than the default has been built here. `hw/sim` overrides
`-GNrLanes` and `-GVLEN` on the Verilator command line, so other points can be
simulated, but every published area, timing, power and performance figure in
this tree is at `NrLanes = 2`.

## Vector register length {#PRM-VLEN-001}
<!-- ndf: kind=option level=may layer=L1 status=draft since=0.1 refines=CHR-000
     unit=bit default=2048 explore=512,1024,2048,4096,8192
     couples-with=PRM-LANES-001
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L27,soc-workspace:hw/vendor/ara/hardware/include/ara_pkg.sv#L931
     origin-status=verbatim -->

`VLEN` is the architectural vector register length in bits. The design of record
sets it to 2048, giving 32 registers of 2048 bits and an 8 KiB register file
([[ARA-VRF-001]], [[DEF-VLEN-001]]). Ara's elaboration guards accept a power of
two no smaller than `ELEN` (64); the ceiling in the `explore` range above is a
practical one rather than an elaboration limit.

It couples to [[PRM-LANES-001]] through one ratio and not through a general
relation:

```text ndf:normative
MaxVLenPerLane   = VLEN / NrLanes  = 2048 / 2 = 1024 b
NrVRFBanksPerLane = 8
VRFSizePerLane   = 1024 * 32       = 32768 b = 4 KiB per lane
total VRF        = 2 * 32768 b     = 65536 b = 8 KiB
```

Ara's `vaddr()` comment states that the extensively tested configuration keeps
`VLEN / NrLanes = 1024` with 8 banks per lane. The configuration of record
matches that exactly, and it is the reason the two parameters are declared as a
coupled pair rather than as two independent knobs: an exploration point SHOULD
scale both, so `NrLanes = 4` pairs with `VLEN = 4096` and not with `VLEN = 2048`.

`VLEN` also sets the element interleave across lanes — Ara uses the RVV-0.9-style
`SLEN < VLEN` shuffle ([[ARA-SHUFFLE-001]]) — so a change here changes the
in-register data layout, not only a size.

## AXI wide data width {#PRM-AXIDW-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 refines=CHR-000
     unit=bit default=64 explore=32,64,128,256,512
     couples-with=PRM-LANES-001
     origin=soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L38
     origin-status=verbatim -->

The Ara-side "wide" AXI data width is a **dependent variable, not a free
parameter**:

```text ndf:normative
AxiDataWidth        = 32 * NrLanes        = 64 b at NrLanes = 2
AxiNarrowDataWidth  = 64                  fixed, the CVA6 side
```

It MUST NOT be set independently of [[PRM-LANES-001]]. The `explore` range above
is the image of that parameter's range under the expression, not a range that
can be swept on its own, and it is declared here only so that a design-space
query reports the width that each lane count implies.

The width is what the two AXI ports of the complex meet at: the `axi_dw_converter`
in [[ARCH-AXI-001]] joins CVA6's fixed 64-bit narrow port to it, and Ara's single
master port ([[VLSU-PORT-001]]) is this width. At the configuration of record the
two coincide at 64 bits, which is the only point that has been elaborated in this
repository; at any other lane count they differ and the converter does real work
in one direction or the other.

## Power-grid IR drop {#CON-IR-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-POWER-001 -->

The routed layout's power grid MUST keep the worst-case voltage drop on every
supply net within these fractions of the nominal supply (VDD) of the corner it
is analysed at. The ground net's rise above 0 V is held to the same fraction of
VDD.

```text ndf:normative
static IR drop      5 %    of VDD, worst case per net, vectorless
dynamic IR drop    10 %    of VDD, worst case per net, from switching activity
```

The static row is checked on every routed layout against the power-grid
analysis that the place-and-route flow's final report runs (the `ir-em`
stage; `design.yaml`'s `ir-limit:` points it at this clause). The dynamic
row is stated and not yet measured: no analysis here is driven by switching activity, and the stage
reports PARTIAL for that reason. Both figures are the usual physical-design
budget, set for every design in this repository on 2026-12-09 (the harness
tree's D-0038).
