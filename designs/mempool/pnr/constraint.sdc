# MemPool tile — the clock the reduced configuration is measured at.
#
# CON-TIME-001 states the target technology-independently: about 60 gate
# delays at the typical corner, with the 1/3/5-cycle latencies unchanged.
# 1000 ps is this tree's reading of that in ASAP7 at TT (D-0006); the run's
# measured slack, and the critical path's gate count, are what say whether it
# is the right reading (Q-007).
#
# Every port is constrained at 25 % of the period on its outside. The ports
# that matter are the remote ones: an incoming request goes combinationally
# into a bank and a bank's response combinationally out (mp_tile header), and
# the group's crossbar owns the rest of those cycles.
current_design mp_tile

set clk_name        core_clock
set clk_port_name   clk_i
set clk_period      1000
set clk_io_pct      0.25

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [lsearch -inline -all -not -exact [all_inputs] $clk_port]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name [all_outputs]
set_false_path -from [get_ports rst_ni]
