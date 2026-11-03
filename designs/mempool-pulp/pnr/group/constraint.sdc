# COPIED from designs/mempool/pnr/ at f5523be (TODO #148e), paths renamed and
# nothing else changed; D-* and clause references are the mempool tree's.
#
# MemPool group (TODO #141f, D-0031) at the tile's period. The tile's own SDC
# (../constraint.sdc) budgets 10 % of the period for the far side of every
# remote port; in the group that far side is real, a crossbar and a register
# in another tile on this clock tree, so what the group's timing reports
# across a tile boundary is the measurement D-0006 deferred to it.
#
# Hold is the tile's argument one level up (../constraint.sdc): what sits on
# the far side of a group port is a register in a neighbouring group on the
# same clock tree, so the ports are timed against a register clock pin of this
# group (-reference_pin) rather than an ideal external clock, which charged the
# tile's whole insertion delay to its ports and failed its CTS (job 5881386,
# DPL-0036). The group's own registers are the crossbar pipeline stages
# (mp_pipe_reg) that its remote ports meet, so the reference is the first of
# those, never a pin inside a tile macro, whose boundary arrival leaves out the
# tile's own tree. Only a group without such registers falls back to a tile's
# clk_i.
current_design mp_group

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
