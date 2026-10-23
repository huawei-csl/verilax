# Timing constraints for the minimal RV32I core (TODO #135).
#
# NOT a requirement. CON-FMAX-001 states no frequency target and Q-001 holds it
# open: there is no memory model to measure, and the single-cycle chain
# contains both memory accesses in series. The period below is a measurement
# probe, the period this implementation is checked at, and the measured slack
# beside it is the number Q-001 can be answered with.
#
# Measured first at 1000 ps (TODO #135, 2026-10-23): routed at TT with
# -87 ps setup slack, 29 endpoints, the worst path from imem_rdata_i into the
# register file. At 1200 ps it routed at -5 ps (5 endpoints): the I/O budget
# grows with the period, so the logic's share grows by only 80 % of it. 1300 ps
# is the probe this design is signed off at.
#
# The two memories are outside the core (MEM-TIME-001), so their access time is
# modelled as I/O delay: each memory's share of the cycle is the input delay on
# its read data and the output delay on its address. Port names are the ones
# the pinned pyCircuit emits (`clk`, ndf/open/Q-009.md).
current_design rv32i_core

set clk_name        core_clock
set clk_port_name   clk
set clk_period      1300
set clk_io_pct      0.2

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [all_inputs -no_clocks]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name [all_outputs]
