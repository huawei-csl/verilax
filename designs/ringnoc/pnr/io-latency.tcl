# ringnoc's blocks: time the node interfaces against the clock tree they will meet.
#
# PRE_CTS_TCL of both blocks (pnr/{VRing,HRing}/config.mk). Each block's SDC times
# its inputs and outputs against `io_clock`, a virtual clock of the core clock's
# period. Until the tree exists, `io_clock` has no latency, so floorplan and
# placement see the convention every design here uses.
#
# A ring's node interfaces meet a bridge or a neighbouring ring in the top, whose
# flops sit at the end of a clock tree like this block's own. Timed against the
# clock at the block's pin instead, every input-to-register path violated hold
# by the tree's insertion delay less the 200 ps input delay: VRing's 10-deep tree
# measured 490-709 ps, its reg-to-reg hold was met (+23 ps), and every hold
# violation started at an input port. HRing's 15-deep tree stopped at the
# resizer's buffer cap after 110 400 hold buffers (jobs 6653879 and 6653901).
#
# So, once the tree is built and before the resizer repairs timing, this hook
# measures the tree's propagated latency and gives `io_clock` the same as a
# source latency: the earliest flop's for -min, the latest's for -max. A source
# latency (not a network one) survives the later stages' `set_propagated_clock
# [all_clocks]`, and write_sdc carries it into 4_cts.sdc and every stage after.
# The top times the real boundary paths over the blocks' timing models.

rename repair_timing_helper ringnoc_orfs_repair_timing_helper

proc ringnoc_core_latency {} {
    # report_clock_latency prints " <min> <max> latency" for the rise edge first.
    sta::with_output_to_variable rpt {
        report_clock_latency -clock [get_clocks core_clock] -digits 2
    }
    foreach line [split $rpt "\n"] {
        if {[regexp {^\s*([-0-9.]+)\s+([-0-9.]+)\s+latency\s*$} $line -> lo hi]} {
            return [list $lo $hi]
        }
    }
    error "ringnoc io-latency: no latency line in report_clock_latency:\n$rpt"
}

proc ringnoc_set_io_latency {} {
    lassign [ringnoc_core_latency] lo hi
    set_clock_latency -source -min $lo [get_clocks io_clock]
    set_clock_latency -source -max $hi [get_clocks io_clock]
    puts "ringnoc io-latency: core_clock tree latency $lo .. $hi ps;\
          io_clock source latency set to the same"
}

proc repair_timing_helper {args} {
    ringnoc_set_io_latency
    ringnoc_orfs_repair_timing_helper {*}$args
}
