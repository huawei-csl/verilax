# OpenNCB_1 block constraints, ASAP7 (TODO #120r, D-0011).
#
# As ../L2Top/constraint.sdc: the top's period (D-0012's 500 ps) on the block's
# own clock port, and the top's placeholder 20 % boundary budget each way.
current_design OpenNCB_1

set clk_name      core_clock
set clk_port_name clock
set clk_period    500
set clk_io_pct    0.2

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [all_inputs -no_clocks]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name [all_outputs]

set_false_path -from [get_ports reset]
