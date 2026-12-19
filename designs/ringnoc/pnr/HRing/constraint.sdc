# Timing constraints for ac_rings_HRing, a block of ringnoc's hierarchical layout (D-0009).
#
# 1000 ps, D-0008's period, until a block reports what it closes at. Every input
# and output is a station's node interface, met in the top by a bridge's turn or by
# the surface. Each side keeps the fifth of the cycle every design here budgets,
# so the boundary costs the same as in the flat layout's constraint.sdc.
current_design ac_rings_HRing

set clk_name        core_clock
# pyCircuit names the clock and reset ports by their hex: "pyc_clk", "pyc_rst".
set clk_port_name   pyc_7079635f636c6b
set clk_period      1000
set clk_io_pct      0.2

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [all_inputs -no_clocks]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name [all_outputs]
