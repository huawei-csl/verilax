# COPIED from designs/mempool/pnr/ at 3adf0e1 (TODO #148e), paths renamed and
# nothing else changed; D-* and clause references are the mempool tree's.
#
# MemPool cluster (TODO #141f, D-0031) at the tile's period. The group's SDC
# (../group/constraint.sdc) budgets 10 % of the period for the far side of
# each remote port; in the cluster that far side is real, a boundary register
# in one group and the tiles' crossbars in another, across a channel, so what
# the cluster reports between the groups is the measurement the group's
# budget stood in for.
#
# The ports are timed against a register clock pin of this cluster
# (-reference_pin), for the tile's and the group's reason: an ideal external
# clock charges the whole insertion delay to the ports and fails hold at CTS
# (job 5881386, DPL-0036). The cluster's own registers are the DMA's
# (frontend and distributor), so the reference is the first of those, never
# a pin inside a group macro; only a cluster without them falls back to a
# group's clk_i.
current_design mempool_cluster

set clk_name        core_clock
set clk_port_name   clk_i
set clk_period      3000
set clk_io_pct      0.10

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [lsearch -inline -all -not -exact [all_inputs] $clk_port]
set neighbour ""
foreach pin [get_pins -of_objects [all_registers -edge_triggered] -filter "is_clock==1"] {
    if {[get_property [get_cells -of_objects $pin] ref_name] ne "mp_group"} {
        set neighbour $pin
        break
    }
}
if {$neighbour eq ""} {
    set group [lindex [get_cells -hierarchical -filter "ref_name == mp_group"] 0]
    set neighbour [get_pins "[get_full_name $group]/$clk_port_name"]
}
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name \
    -reference_pin $neighbour $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name \
    -reference_pin $neighbour [all_outputs]
set_false_path -from [get_ports rst_ni]
