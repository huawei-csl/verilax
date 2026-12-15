# mempool-pulp's quad (D-0013) at the tile's period: the flat group's SDC
# (../group/constraint.sdc), with the quad in its place. A quad's ports meet
# a neighbouring quad or the group's glue on the same clock tree, so they are
# timed against a register clock pin of this quad, as the group's are against
# one of the group's. 10 % of the period on each side of a port is a budget,
# not a measurement: the assembled group's timing is what measures it.
current_design mp_quad

set clk_name        core_clock
set clk_port_name   clk_i
set clk_period      3000
set clk_io_pct      0.10

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [lsearch -inline -all -not -exact [all_inputs] $clk_port]
set neighbour ""
foreach pin [get_pins -of_objects [all_registers -edge_triggered] -filter "is_clock==1"] {
    if {[get_property [get_cells -of_objects $pin] ref_name] ne "mp_tile"} {
        set neighbour $pin
        break
    }
}
if {$neighbour eq ""} {
    set tile [lindex [get_cells -hierarchical -filter "ref_name == mp_tile"] 0]
    set neighbour [get_pins "[get_full_name $tile]/$clk_port_name"]
}
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name \
    -reference_pin $neighbour $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name \
    -reference_pin $neighbour [all_outputs]
set_false_path -from [get_ports rst_ni]
