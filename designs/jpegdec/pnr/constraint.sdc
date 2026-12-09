# jpegdec_top timing constraints — ASAP7.
#
# 1000 ps = 1 GHz. This period IS an NDF clause: CON-TIME-001 states it as a
# MUST, with 20 % of it as input and output delay, against the technology
# CON-TECH-001 names (ASAP7, TT, RVT); D-0009 is why. designs/jpegdec/design.yaml's
# `clock-ns: 1.0` is kept in step with it.
#
# `set clk_period <ps>` spelling matters: ORFS scrapes it with a regex to derive
# the synthesis delay target, and power.sh reads it for the VCD's time base.

current_design jpegdec_top

set clk_name        core_clock
set clk_port_name   clk
set clk_period      1000
set clk_io_pct      0.2

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [all_inputs -no_clocks]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name [all_outputs]
