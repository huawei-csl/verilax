# fir6_top timing constraints — ASAP7.
#
# 400 ps = 2.5 GHz. This period IS an NDF clause: CON-TIME-001 states it as a
# MUST against the technology CON-TECH-001 names (ASAP7, TT, SLVT), and D-0014
# records the carry-save accumulators that make it reachable.
# designs/fir/design.yaml's `clock-ns: 0.4` is kept in step with it; the clause is
# the source, this file is what the physical flow builds against, and the manifest
# is the fallback for a design that has no SDC.
#
# It was 2000 ps until 2026-09-18 (a synthesis probe with no clause behind it),
# then 500 ps until 2026-09-28. 500 ps was never met at the corner CON-TECH-001
# names: D-0012 found that place-and-route had been running at the FF liberty, and
# at TT the block missed by 63 ps with no target below 600 ps closing at all.
# D-0013 moved the requirement to the fastest period the block is measured to
# reach, 600 ps, and it was that until 2026-10-05, when D-0014 replaced the
# multiplier-then-adder cell with a carry-save one and the target moved to
# 400 ps. Each move was the clause first and this file second, which is the rule
# this header has stated throughout.
#
# `set clk_period <ps>` spelling matters: ORFS scrapes it with a regex to derive
# the synthesis delay target (flow/scripts/variables.mk).

current_design fir6_top

set clk_name        core_clock
set clk_port_name   clk
set clk_period      400
set clk_io_pct      0.2

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [all_inputs -no_clocks]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name [all_outputs]
