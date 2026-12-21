# Constraints and Design-Space Parameters

Two kinds of clause. `CON-*` are constraints the implementation MUST meet;
`PRM-*` are the four points at which this design has a choice worth revisiting,
each with a default, a range, and the other parameters it trades against.

No frequency, area or power figure appears here. There is no implementation and
no measurement, so a number would be invented; where one is needed the clause
carries a `⟨TBD⟩` marker and an open question instead ([[Q-001]], [[Q-002]]).

## Throughput {#CON-CPI-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 -->

Sustained throughput MUST be one instruction per clock cycle, for every
instruction in the set and every input, with no exception and no averaging
window ([[EXEC-CPI-001]]). CPI MUST be exactly 1 and MUST NOT depend on the
program, the data, or the memories attached to the two ports.

No parameter of this design MAY lower it. In particular an implementation MUST
NOT choose the iterative shifter ([[PRM-SHIFT-001]]) or a synchronous-read
register file ([[PRM-RF-001]]) while leaving pipeline depth at 1, because
neither can retire a shift or a register read in the cycle that fetched it. A
configuration that violates this constraint is not a slower variant of this
core, it is a different design, and its execution contract has to be rewritten
([[PRM-PIPE-001]]).

## Critical path and frequency {#CON-FMAX-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 -->

The critical path MUST be taken to be, and MUST be closed against, the single
combinational chain that carries one instruction from fetch to write-back:

```text ndf:normative
1  imem_addr_o -> instruction memory read -> imem_rdata_i    MEM-IPORT-001
2  decode, in parallel with immediate assembly               EXEC-DEC-001
3  register file read                                        CORE-RF-002
4  ALU (barrel shifter is the deepest operation)             CORE-ALU-001
5  dmem_addr_o -> data memory access -> dmem_rdata_i         MEM-DPORT-001
6  load extend / write-back mux -> register file setup       MEM-LS-002
```

Segment 2 carries no immediate-shift and no wide multiplexer over immediate
forms: every immediate is a permutation of instruction bits with the sign always
in bit 31, so immediate assembly is wiring plus a 5-way select
([[ENC-IMM-001]]), and the register addresses are at fixed positions, so
segment 3 MAY begin before segment 2 finishes ([[ENC-FMT-001]]).

`f_max` is `1 / t_path` where `t_path` is that chain, and it MUST be understood
as the price of the single-cycle choice rather than as a separate goal: the
chain contains two full memory accesses in series, which a pipelined core would
place in different cycles ([[D-0001]]). No stage of it MAY be shortened by
retiming, because there is no register to retime across ([[EXEC-CPI-002]]).

⟨TBD: no frequency target is stated. There is no implementation, no technology
and no memory model to measure, so any figure here would be invented.⟩
[[Q-001]] holds this open. What can be stated without measurement is the
ordering: segments 1 and 5 dominate, and segment 4 is the only one this
specification lets an implementation trade ([[PRM-SHIFT-001]]).

## Memory latency budget {#CON-MEMLAT-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-FMAX-001,CON-CPI-001 -->

Both memories MUST answer combinationally within the clock period. Their access
times MUST fit inside `t_path` alongside the four logic segments, and their
share of it MUST be treated as fixed input to the frequency question rather than
as something the core can absorb ([[MEM-TIME-001]]).

A memory that cannot meet this MUST NOT be attached: not a synchronous-read
macro, not anything off-chip, not anything shared with a second requester. There
is no wait-state mechanism to fall back on ([[ARCH-PORT-001]]) and adding one
would break [[CON-CPI-001]]. The practical effect is that both memories are
small on-chip arrays, and how small is bounded by ⟨TBD: the access time that
fits the period, which needs [[Q-001]] answered first⟩. [[Q-006]] tracks the
consequence for anyone who needs a larger memory.

## Area {#CON-AREA-001}
<!-- ndf: kind=constraint level=should layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 -->

The core SHOULD be as small as the constraints above permit, and the two
structures that dominate its area SHOULD be chosen with that in mind: the
register file, whose 31 × 32 bits are the largest state in the design
([[PRM-RF-001]]), and the barrel shifter, whose five multiplexer stages are the
largest single combinational block ([[PRM-SHIFT-001]]).

⟨TBD: no area budget, in any unit. There is no implementation and no technology,
and an area figure quoted without both is not checkable.⟩ [[Q-002]] holds this
open. The clause is kept at `level=should` deliberately: an unmeasurable
constraint stated as a `must` would be unenforceable, and pretending otherwise
is what this tree is written to avoid.

## Reset vector {#PRM-RESET-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 refines=CHR-000 unit=byte-address default=0x80000000 explore=0x00000000,0x00001000,0x80000000 -->

The address at which the core begins execution after reset. The implementation
MUST use `0x80000000` unless a decision record changes it, and the chosen value
MUST be a multiple of 4 ([[CORE-PC-001]]). It was `0x00000000` until
[[D-0008]] took the third explored value, the first use of an option this tree
leaves.

It is a synthesis-time constant, not a run-time input: there is no register to
write it to and no instruction that could name one ([[ARCH-STATE-001]]). The
three explored values correspond to the three ways a small system is usually
laid out — instruction memory at zero, a small vector table below the code, and
code in an upper region with low addresses left for data.

This is the one parameter with no coupling to any other: changing it changes one
constant in [[CORE-PC-002]] and nothing else in this tree.

## Pipeline depth {#PRM-PIPE-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 refines=CHR-000 unit=stages default=1 explore=1,2,3 couples-with=PRM-SHIFT-001,PRM-RF-001 -->

The number of pipeline stages. The implementation MUST use 1 — the single-cycle
datapath of [[EXEC-CPI-002]] — unless a decision record changes it. This is the
decision in this tree most likely to be revisited ([[D-0001]]).

```text ndf:normative
1   single cycle      CPI = 1, no hazards        this specification, as written
2   fetch | execute   CPI = 1 with forwarding, or > 1 with an interlock
3   fetch | execute | write-back                 branch penalty appears
```

Depth is the parameter every other one couples to, because it is the only one
that changes what a cycle means. At depth 1 a structure either finishes inside
the cycle or is unusable, which is what forbids the iterative shifter
([[PRM-SHIFT-001]]) and the synchronous-read register file
([[PRM-RF-001]]). At depth 2 or more both become available, and the cost lands
somewhere else: instructions are in flight together, so data and control hazards
appear, [[EXEC-CPI-002]]'s list of things that need not exist stops holding, and
[[MEM-MODEL-001]] has to be re-derived rather than inherited. The tree is
written so that this move rewrites `CON-*` and `PRM-*` clauses and the L2
mechanism clauses, and leaves the L1 execution contract ([[EXEC-CPI-001]]) and
the whole of [[ISA-CONF-001]] standing. [[Q-005]] tracks exactly which clauses
change.

## Shifter implementation {#PRM-SHIFT-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 unit=implementation default=barrel explore=barrel,iterative couples-with=PRM-PIPE-001 -->

How `SLL`, `SRL`, `SRA` and their immediate forms are built. The implementation
MUST use a barrel shifter — five multiplexer stages, one per bit of the shift
amount ([[CORE-SHIFT-001]]) — unless a decision record changes it.

```text ndf:normative
barrel      5 mux stages, 32 bits wide    1 cycle    default
iterative   1 mux stage + a counter       1..32 cycles, needs a stall
```

The iterative shifter is by far the smaller of the two and it **cannot** hold
`CPI = 1` ([[CON-CPI-001]]): a 31-bit shift takes 31 cycles, so the instruction
cannot retire in the cycle that fetched it. Choosing it therefore requires a
stall mechanism, a stall mechanism requires a stage boundary to stall at, and
that is [[PRM-PIPE-001]] moving off 1. The coupling is not a preference, it is
an implication, and it is the clearest example in this tree of a cheap local
substitution that is not local at all.

## Register file implementation {#PRM-RF-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 unit=implementation default=flip-flop explore=flip-flop,macro-2r1w couples-with=PRM-PIPE-001 -->

How `x1`–`x31` are stored. The implementation MUST use flip-flops with
combinational read multiplexers ([[CORE-RF-002]]) unless a decision record
changes it.

```text ndf:normative
flip-flop    31 x 32 FFs + two 31:1 read muxes   async read   default
macro-2r1w   a 2-read 1-write memory macro       sync read    needs depth >= 2
```

A memory macro is markedly denser than 992 flip-flops and two wide multiplexers,
and that density is the reason to want it. Its read is clocked, though: the
address is captured at one edge and the data appears after the next, which
[[CORE-RF-001]] forbids. Recovering it means presenting the address a cycle
early, which means a stage boundary between fetch and decode, which is again
[[PRM-PIPE-001]] moving off 1.

Note that the coupling runs the same way as [[PRM-SHIFT-001]]'s but for a
different reason — one is about how long an operation takes, the other about
when a result is available — and that at depth 1 either choice on its own is
enough to break [[CON-CPI-001]].

## Power-grid IR drop {#CON-IR-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-FMAX-001 -->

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

## Build constraints {#CON-BUILD-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-FMAX-001 -->

Until [[Q-001]] is answered, every implementation of this tree MUST be synthesised, placed and routed against this period and these I/O delays, and MUST report its timing against them ([[D-0009]]):

```text ndf:normative
clock period      1300 ps   on clk   the probe the flow builds against, not a requirement
input delay       260 ps    20 % of the period, on every non-clock input
output delay      260 ps    20 % of the period, on every output
```

1300 ps is a measurement probe: 1000 ps routed at -87 ps and 1200 ps at -5 ps, both at TT, and 1300 ps is the period this implementation is signed off at. The two memories are outside the core ([[MEM-TIME-001]]), so their access time is the I/O delay on their read data and address ports. It is a target for the flow and not a requirement on the block: [[CON-FMAX-001]] keeps its ⟨TBD⟩, and a closure at this period answers nothing [[Q-001]] asks. `scripts/ndf2constraints.py` writes an SDC from these rows, and
its `--gate` holds `pnr/constraint.sdc` to them constraint for constraint.
