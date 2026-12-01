# MemMisc block constraints, ASAP7 (TODO #120r, D-0011).
#
# XSTop drives four of this block's clock ports from io_clock (clock, bus_clock,
# debug_module_io_clock, debug_module_io_debugIO_clock), so they are one clock
# here, at the top's period (D-0012's 500 ps). The JTAG and RTC clocks are the
# top's own (../constraint.sdc), asynchronous to it. Boundary delays are the top's
# placeholder 20 % each way, on the core clock.
current_design MemMisc

set clk_name      core_clock
set clk_period    500
set clk_io_pct    0.2

create_clock -name $clk_name -period $clk_period \
    [get_ports {clock bus_clock debug_module_io_clock debug_module_io_debugIO_clock}]
create_clock -name jtag_tck  -period 10000  [get_ports debug_module_io_debugIO_systemjtag_jtag_TCK]
create_clock -name rtc_clock -period 100000 [get_ports rtc_clock]
set_clock_groups -asynchronous -group $clk_name -group jtag_tck -group rtc_clock

set non_clock_inputs [all_inputs -no_clocks]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name [all_outputs]

set_false_path -from [get_ports {reset bus_reset rtc_reset debug_module_io_reset
                                 debug_module_io_debugIO_reset
                                 debug_module_io_debugIO_systemjtag_reset}]
