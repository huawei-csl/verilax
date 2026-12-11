# XSTop timing constraints, ASAP7 (TODO #120f).
#
# TARGET: 500 ps (2 GHz) on io_clock, the user's choice of 2026-10-16 (D-0012,
# which supersedes D-0009's unconfirmed 1000 ps). It is the period synthesis
# and place-and-route aim at, not a claim: the first routed block, Frontend,
# measured 1930 ps internally at the 1000 ps constraint (D-0011).
current_design XSTop

set clk_name      core_clock
set clk_port_name io_clock
set clk_period    500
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

# A design-wide slew limit, the ASAP7 cells' own 320 ps (TODO #120s). The
# hardened blocks' abstract libraries carry no max_transition or
# max_capacitance on their pins, so without it repair_design sees no violation
# on a net that runs straight from one block's pin to another's and leaves it
# unbuffered. The first assembly (#120o) routed 917 OpenLLC-to-LlcBridge nets
# that way, at 600-940 fF over ~2.3 mm: setup WNS -35.6 ns. On its placement,
# this limit makes repair_design buffer them (34 790 buffers in 6 688 nets
# against 14 842 in 4 282) and WNS goes from -27.7 ns to -6.0 ns.
set_max_transition 320 [current_design]
