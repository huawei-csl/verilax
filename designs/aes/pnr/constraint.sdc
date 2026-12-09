# Timing constraints for the AES-128 encryption accelerator.
#
# A MEASUREMENT PROBE, not yet a requirement. CON-TIME-001 is level=tbd and
# Q-001 holds it: 380 ps is the period the reference benchmark is constrained
# at in ASAP7 (CON-REF-001), the first period this implementation is measured at.
#
# The one combinational path through the block, out_ready -> in_ready
# (IO-IN-001, D-0004), is budgeted by the I/O delays below like every other
# port: the consumer's and the requester's logic take a fifth of the cycle each.
current_design aes128_top

set clk_name        core_clock
set clk_port_name   clk
set clk_period      600
set clk_io_pct      0.2

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [all_inputs -no_clocks]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name [all_outputs]
