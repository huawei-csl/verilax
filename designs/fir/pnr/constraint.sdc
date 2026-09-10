# fir6_top timing constraints — ASAP7.
#
# 2000 ps = 500 MHz, from designs/fir/design.yaml `clock-ns: 2.0`. This period
# has no NDF clause behind it: CON-TIME-001 states the critical path and leaves
# the frequency a ⟨TBD⟩ that Q-005 owns. Treat the manifest as the source until
# that clause says otherwise.
#
# `set clk_period <ps>` spelling matters: ORFS scrapes it with a regex to derive
# the synthesis delay target (flow/scripts/variables.mk).

current_design fir6_top

set clk_name        core_clock
set clk_port_name   clk
set clk_period      2000
set clk_io_pct      0.2

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [all_inputs -no_clocks]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name [all_outputs]
