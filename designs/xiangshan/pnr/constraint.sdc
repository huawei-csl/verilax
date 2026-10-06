# XSTop timing constraints, ASAP7 (TODO #120f).
#
# FIRST-CUT TARGET, AWAITING THE USER'S CONFIRMATION: 1000 ps (1 GHz) on
# io_clock. The grounds are D-0007 in designs/xiangshan/ndf/decisions/; in
# short, it is the period ORFS's own asap7/cva6 reference is constrained to --
# the one CPU with SRAM macros this PDK ships a recipe for -- and nothing in
# this project has measured this design at any period yet. It is a target to
# be measured against, not a claim; the relax-clock search is what finds the
# period it closes at.
current_design XSTop

set clk_name      core_clock
set clk_port_name io_clock
set clk_period    1000
set clk_io_pct    0.2

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

# Two other clocks enter the top, each into its own synchroniser domain: the
# JTAG TCK (debug module) and the RTC tick (CLINT's time base). Neither is
# related to io_clock, so they are their own asynchronous groups. Their periods
# only have to be plausible; no path between them and core_clock is timed.
create_clock -name jtag_tck  -period 10000  [get_ports io_systemjtag_jtag_TCK]
create_clock -name rtc_clock -period 100000 [get_ports io_rtc_clock]
set_clock_groups -asynchronous -group $clk_name -group jtag_tck -group rtc_clock

set non_clock_inputs [all_inputs -no_clocks]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name [all_outputs]

# Asynchronous resets: synchronised inside (resetSync), not timed paths.
set_false_path -from [get_ports {io_reset io_systemjtag_reset}]
