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
set clk_period      181.8
set clk_io_pct      0.2

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [all_inputs -no_clocks]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name [all_outputs]
