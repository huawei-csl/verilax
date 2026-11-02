# MemPool tile — the clock the reduced configuration is measured at.
#
# CON-TIME-001 states the target technology-independently: about 60 gate
# delays at the typical corner, with the 1/3/5-cycle latencies unchanged.
# The first reading of that in ASAP7 was 1000 ps; placement measured the
# tile's critical path at 2360 ps (WNS -1360 ps): a core's fetch from its L0,
# decode, the address adder, the bank decode and the tile crossbar's
# arbitration into a bank's write enable -- about 50 logic cells and 15
# buffers, i.e. the paper's 60 gate delays, which in ASAP7 RVT with this flow
# take about 40 ps each. Re-placed at 2500 ps it measured 2423 ps register to
# register before clock-tree synthesis; at 2700 ps, with the two-class tile
# crossbar on the same path, 2692 ps. 3000 ps leaves that path room for the
# clock tree and routing (D-0006). Shortening it means changing the
# single-stage core or the one-cycle local access, which CON-TIME-001 forbids
# buying with latency.
#
# Every port is constrained at 10 % of the period on its outside. The ports
# that matter are the remote ones: an incoming request goes combinationally
# into a bank, and a port's ready comes from the crossbar's arbitration, so
# both sit on the core's own fetch-to-bank path class (mp_tile header). In
# the group, what is on the other side of each such port is a register in a
# neighbouring tile on the SAME clock tree; constraining the port against an
# ideal external clock charges this tile's whole insertion delay to the port
# alone. Measured on the first 2700 ps run: the ready outputs closed to
# -77 ps after placement and opened to -526 ps after clock-tree synthesis,
# with nothing changed but the clock. 10 % is a budget for the neighbour's
# share, not a measurement of it; only a hardened group measures it (D-0006).
#
# The same argument decides hold. Against an ideal external clock every input
# path has to outlast the capturing register's whole insertion delay: the
# first tile route (mempool, cluster job 5881386; this tree's, job 5925419)
# stopped in CTS after repair_timing added ~4000 hold buffers and detailed
# placement could not legalise ~300 of them (DPL-0036). On that placement all
# 7368 hold violators started at an input port (worst -301 ps; sinks 485-728
# ps). So the ports are timed against a register clock pin of this tile, the
# stand-in for the neighbour on the same tree (OpenSTA -reference_pin, which
# write_sdc carries between stages; ideal before CTS, so placement sees no
# change). Measured on the same placement: 3 hold violators, -5 ps in all.
#
# DELTA from designs/mempool/pnr/constraint.sdc (copied at da4f239): this
# block, written out for mempool's #141f in TODO.md and applied here first
# (TODO #148e); the mempool copy takes it when #141f does.
current_design mp_tile

set clk_name        core_clock
set clk_port_name   clk_i
set clk_period      3000
set clk_io_pct      0.10

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [lsearch -inline -all -not -exact [all_inputs] $clk_port]
set neighbour [lindex [get_pins -of_objects [all_registers -edge_triggered] \
                           -filter "is_clock==1"] 0]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name \
    -reference_pin $neighbour $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name \
    -reference_pin $neighbour [all_outputs]
set_false_path -from [get_ports rst_ni]
