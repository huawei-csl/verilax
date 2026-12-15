# Timing constraints for ringnoc_top.
#
# 1000 ps is the period the flow builds against (D-0008). It is not a
# requirement: CON-TIME-001 is level=tbd and Q-007 holds it; the paper's own
# target, 3 GHz on an unnamed technology, is reference.
#
# Every node-interface input reaches a hop register in the same cycle (D-0007's
# reading 6: a take frees an entry for that cycle's ejection, a push into an
# empty inject queue may inject at once), so the I/O delays below budget the
# agents' logic at a fifth of the cycle each way, as every design here does.
current_design ringnoc_top

set clk_name        core_clock
set clk_port_name   clk
set clk_period      1000
set clk_io_pct      0.2

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [all_inputs -no_clocks]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name [all_outputs]
