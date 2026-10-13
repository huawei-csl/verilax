# MemBlock block constraints, ASAP7 (TODO #120n, D-0011).
#
# The top's period (../constraint.sdc, D-0009's unconfirmed 1000 ps) on the
# block's own clock port. Boundary delays are the top's 20 % each way: a
# placeholder budget until the top floorplan says how far each neighbour is.
current_design MemBlock

set clk_name      core_clock
set clk_port_name clock
set clk_period    1000
set clk_io_pct    0.2

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [all_inputs -no_clocks]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name [all_outputs]

set_false_path -from [get_ports reset]
