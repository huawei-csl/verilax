# fir6_top timing constraints — ASAP7.
#
# 500 ps = 2 GHz. This period IS an NDF clause: CON-TIME-001 states it as a MUST
# against the technology CON-TECH-001 names (ASAP7, TT, SLVT), and D-0009 records
# why that pair and not a pipelined multiplier. designs/fir/design.yaml's
# `clock-ns: 0.5` is kept in step with it; the clause is the source, this file is
# what the physical flow builds against, and the manifest is the fallback for a
# design that has no SDC.
#
# It was 2000 ps until 2026-09-18, as a synthesis probe with no clause behind it.
# Moving it meant moving the clause first and this file second, which is the rule
# the old header stated and this change followed.
#
# `set clk_period <ps>` spelling matters: ORFS scrapes it with a regex to derive
# the synthesis delay target (flow/scripts/variables.mk).

current_design fir6_top

set clk_name        core_clock
set clk_port_name   clk
set clk_period      500
set clk_io_pct      0.2

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [all_inputs -no_clocks]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name [all_outputs]
