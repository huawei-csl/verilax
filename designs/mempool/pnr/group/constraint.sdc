# MemPool group (TODO #141f, D-0031) at the tile's period. The tile's own SDC
# (../constraint.sdc) budgets 10 % of the period for the far side of every
# remote port; in the group that far side is real, a crossbar and a register
# in another tile on this clock tree, so what the group's timing reports
# across a tile boundary is the measurement D-0006 deferred to it.
current_design mp_group

set clk_name        core_clock
set clk_port_name   clk_i
set clk_period      3000
set clk_io_pct      0.10

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [lsearch -inline -all -not -exact [all_inputs] $clk_port]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name [all_outputs]
set_false_path -from [get_ports rst_ni]
