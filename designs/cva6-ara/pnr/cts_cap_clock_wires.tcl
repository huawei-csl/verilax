# cts_cap_clock_wires.tcl — buffer every long clock wire before hold is repaired (TODO #113e).
#
# Wired in as config.mk's PRE_CTS_TCL. cts.tcl sources it before it calls
# clock_tree_synthesis, and the hook that runs after (POST_CTS) runs after hold repair,
# too late for this. So the hook wraps clock_tree_synthesis itself: the tree is built as
# ORFS asks, then repair_clock_nets splits every clock wire longer than
# CTS_CLOCK_WIRE_CAP um, and cts.tcl goes on to its own hold repair on that tree.
#
# Why: the sixth try's CTS (2026-10-05, at FF for the first time) left one hold endpoint
# group that 54,883 hold buffers could not touch: worst -103 ps, lane 1's
# i_ldu_stream_register. Its capture clock arrived 238 ps after its launch clock. One hop
# carried almost all of it: clkbuf_9_262__f, at (185, 99), drives 18 leaf buffers spread
# over x = 104..136, a 128 um star, and its far leaf took 253 ps where its siblings took
# 28-76 ps. No macro sits in between. CTS built a wide star, and the -repair_clock_nets
# flag's own length limit did not split it (it split 6 nets). 48 clock nets exceed
# 100 um HPWL.
#
# Measured on that run's 3_place.odb at FF, after CTS and before any hold repair:
#   cap      clock buffers   worst hold   TNS        hold violators
#   none     -                -147.9 ps   -27.3 ns   595
#   100 um   32               -113.9 ps    -6.9 ns   324
#   60 um    112               -80.4 ps    -2.1 ns   131
#   40 um    424               -90.1 ps    -3.1 ns   163    setup -12.2 ps
#   30 um    972               -79.8 ps    -5.3 ns   362
# Below 60 um the added buffers cost more skew than the split wires save. Setup did not
# move at 100 or 60 um (+0.07 ns at placement parasitics).

set ::cts_clock_wire_cap \
  [expr { [info exists ::env(CTS_CLOCK_WIRE_CAP)] ? $::env(CTS_CLOCK_WIRE_CAP) : 60 }]

if { [info commands orfs_clock_tree_synthesis] == "" } {
  rename clock_tree_synthesis orfs_clock_tree_synthesis
  proc clock_tree_synthesis { args } {
    orfs_clock_tree_synthesis {*}$args
    puts "\[#H113e\] splitting clock wires longer than $::cts_clock_wire_cap um"
    log_cmd repair_clock_nets -max_wire_length $::cts_clock_wire_cap
  }
}
