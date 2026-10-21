# fir6_top timing constraints — ASAP7.
#
# 181.8 ps = 5.5 GHz. This period IS an NDF clause: CON-TIME-001 states it as a
# MUST against the technology CON-TECH-001 names (ASAP7, TT, SLVT). The user set
# 5.5 GHz on 2026-10-20 in place of the 10 GHz the design was forked for (D-0018),
# and D-0019 records the step that closes it -- each cell's own enable copy and a
# conditional-sum output adder, latency five. 181.8 and not a rounded number:
# 1 / 5.5 GHz is 181.82 ps, and every consumer of this line takes a decimal
# (pnr.sh, synth.sh, ORFS's ABC target, and power.sh, which writes the VCD in
# 100 fs ticks for a period that is not an even number of picoseconds).
# Since 2026-10-21 the 20 % I/O delays are stated against a virtual clock that
# carries the block's own insertion (D-0020, the section below).
# designs/fir10ghz/design.yaml's `clock-ns: 0.1818` is kept in step with it; the clause is
# the source, this file is what the physical flow builds against, and the manifest
# is the fallback for a design that has no SDC.
#
# It was 250 ps from the fork (2026-10-20, D-0016) to 2026-10-20 (D-0019): fir's
# own target, carried while the steps toward the goal were measured at
# exploratory clocks; the history below is fir's.
#
# It was 2000 ps until 2026-09-18 (a synthesis probe with no clause behind it),
# then 500 ps until 2026-09-28. 500 ps was never met at the corner CON-TECH-001
# names: D-0012 found that place-and-route had been running at the FF liberty, and
# at TT the block missed by 63 ps with no target below 600 ps closing at all.
# D-0013 moved the requirement to the fastest period the block is measured to
# reach, 600 ps, and it was that until 2026-10-05, when D-0014 replaced the
# multiplier-then-adder cell with a carry-save one and the target moved to
# 400 ps; and 400 ps until 2026-10-14, when the user set 4 GHz as the goal and
# released FIR-LAT-001's one cycle for it (D-0015). Each move was the clause
# first and this file second, which is the rule this header has stated
# throughout.
#
# `set clk_period <ps>` spelling matters: ORFS scrapes it with a regex to derive
# the synthesis delay target (flow/scripts/variables.mk).

current_design fir6_top

set clk_name        core_clock
set clk_port_name   clk
set clk_period      166.7
set clk_io_pct      0.2

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

# ── THE PORT RULE: I/O DELAYS AGAINST THE CLOCK AS THE REGISTERS SEE IT (D-0020) ──
# CON-TIME-001's external delays are 20 % of the period, stated against a
# VIRTUAL clock of the same period whose latency models this block's own
# clock-tree insertion. The assumption on the environment is that the registers
# outside the block that launch into its inputs and capture its outputs are
# clocked by the same distribution, and so see the edge as late as this block's
# registers do. Until D-0020 the delays were stated against core_clock at its
# port, i.e. against the IDEAL edge, while every register in the block sees the
# edge one insertion later: the inputs got the insertion as credit and the
# outputs paid it as debt (Q-012).
#
# The latency is SOURCE latency (`-source`) and has to be. ORFS sets
# `set_propagated_clock [all_clocks]` from CTS on, which marks the virtual clock
# propagated too, and OpenSTA drops a propagated clock's NETWORK latency
# (set_clock_latency without -source) from every input and output delay
# (Search::inputDelayClkArrival, PathEndOutputDelay::tgtClkDelay) -- the
# latency would vanish after CTS, silently. Source latency is applied whether a
# clock is ideal or propagated.
#
# The numbers model this block's own tree, measured at every one of its 719
# register clock pins on three layouts of the same RTL at 181.8 ps (I3, and
# I4a's two routes under this rule, 2026-10-21): 66.79-76.23 ps on the TT tree
# and 50.88-58.17 ps on the FF tree. One SDC serves both corners, and OpenSTA
# applies -early/-late by the role a clock plays in a check, not by corner (an
# input is launched LATE and an output captured EARLY at setup, the reverse at
# hold), so the range is the span over both corners and all three trees,
# rounded outward to whole ps, and each end is the pessimistic one wherever it
# is used. They are fixed picoseconds and do not scale with clk_period: they
# model a tree, not a share of a cycle. Every routed step reports its own
# measured range beside them (ITERATIONS.md); a tree that leaves the range
# re-states it, with a D-record.
set io_clk_name      core_clock_io
set io_lat_early     50
set io_lat_late      77

create_clock -name $io_clk_name -period $clk_period
set_clock_latency -source -early $io_lat_early [get_clocks $io_clk_name]
set_clock_latency -source -late  $io_lat_late  [get_clocks $io_clk_name]

# Before CTS core_clock is ideal and its registers would see the edge at 0 ps
# against the virtual clock's ~70: placement and its repair would then see the
# inputs ~70 ps short and the outputs ~70 ps long, the mirror of Q-012. An ideal
# NETWORK latency on core_clock, the TT mean of the same tree (70.17 ps), keeps
# the two clocks in step until CTS; from CTS on core_clock is propagated and
# OpenSTA replaces this number with the real tree's arrival at every pin.
set_clock_latency 70 [get_clocks $clk_name]

set non_clock_inputs [all_inputs -no_clocks]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $io_clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $io_clk_name [all_outputs]

# ── A FAN-OUT LIMIT, FOR THE RESET TREE (D-0024, D-0025) ───────────────
# Every flip-flop here clears on the synchronous `rst` (pyCircuit gives each
# one), so `rst` is a port net to ~1050 reset gates, and under D-0020 it has
# 0.8 of the period less the reference latency to get there. Left to the
# library's limits, the router drove it from one BUFx24 at fan-out 66 and the
# last gate took 94 ps on that slew (I6, -24.27 ps at 166 ps). A design-wide
# fan-out limit makes repair_design build the tree. It is a design rule, not a
# timing number: no path's requirement moves. It was 16 (D-0024, I7); 32 since
# D-0025, because the limit applies to the clock tree's leaves too, which CTS
# builds at 18-26 sinks and no repair touches: at 16 the layout carried 35
# fan-out violations that were all clock leaves (I8d).
set_max_fanout 32 [current_design]
