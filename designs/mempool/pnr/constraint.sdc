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
# register before clock-tree synthesis; 2700 ps leaves that path room for the
# clock tree and routing (D-0006). Shortening it means changing the
# single-stage core or the one-cycle local access, which CON-TIME-001 forbids
# buying with latency.
#
# Every port is constrained at 25 % of the period on its outside. The ports
# that matter are the remote ones: an incoming request goes combinationally
# into a bank and a bank's response combinationally out (mp_tile header), and
# the group's crossbar owns the rest of those cycles.
current_design mp_tile

set clk_name        core_clock
set clk_port_name   clk_i
set clk_period      2700
set clk_io_pct      0.25

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [lsearch -inline -all -not -exact [all_inputs] $clk_port]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name [all_outputs]
set_false_path -from [get_ports rst_ni]
