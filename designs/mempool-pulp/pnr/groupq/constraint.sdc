# mempool-pulp's group of quads (D-0013): the flat group's SDC
# (../group/constraint.sdc) with the quad, not the tile, as the macro whose
# clock pins are not a reference for the group's ports.
current_design mp_group_q

set clk_name        core_clock
set clk_port_name   clk_i
set clk_period      3000
set clk_io_pct      0.10

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [lsearch -inline -all -not -exact [all_inputs] $clk_port]
set neighbour ""
foreach pin [get_pins -of_objects [all_registers -edge_triggered] -filter "is_clock==1"] {
    if {[get_property [get_cells -of_objects $pin] ref_name] ne "mp_quad"} {
        set neighbour $pin
        break
    }
}
if {$neighbour eq ""} {
    set tile [lindex [get_cells -hierarchical -filter "ref_name == mp_quad"] 0]
    set neighbour [get_pins "[get_full_name $tile]/$clk_port_name"]
}
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name \
    -reference_pin $neighbour $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name \
    -reference_pin $neighbour [all_outputs]
set_false_path -from [get_ports rst_ni]
