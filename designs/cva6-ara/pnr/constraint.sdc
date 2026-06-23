# cva6ara_soc timing constraints (ASAP7).
#
# Clock target = 5 ns (200 MHz) — THMULTI div/sqrt experiment (TODO #17,
# session 57a2e0d5, 2026-06-23). The FP div/sqrt was swapped from fpnew's loopy
# PULP/Lei "MVP" unit to the loop-free T-Head C910 "THMULTI" unit (build-time
# fixup, hw/vendor/ara-patches/apply-divsqrt-thmulti.sh), removing the iterative
# divsqrt false-loop path that dominated the old critical path. This SDC pushes
# the clock from the 12 ns baseline down to 5 ns to measure the new achievable
# period; see TIMING-RESULTS.md (5 ns experiment section) for the result and
# whether it closed.
#
# History: TODO #14 set an aspirational 1 GHz (1000 ps) first clock, with a note
# to relax it after the first P&R timing report. That report (#H17,
# 2026-06-18) measured a post-place worst slack of -10.1 ns and ~47k setup-
# violating endpoints at 1 ns — i.e. the CVA6+Ara critical path (with the loopy
# PULP divsqrt) was ~11 ns, so 1 GHz was ~11x infeasible and made the post-CTS
# resizer spin for 18 h trying to repair the unrepairable. 12 ns then sat above
# that ~11 ns path and closed (WNS~0). Mirrors the cva6ara_csr smoke SDC (#15),
# extended with the SoC's quasi-static IO.
current_design cva6ara_soc

set clk_name      core_clock
set clk_port_name clk_i
set clk_period    5000
set clk_io_pct    0.2

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

# Default IO timing on the real synchronous interfaces. clk_i is excluded (it is
# the clock); rst_ni and the UART/exit pins are handled as exceptions below.
set non_clock_inputs [lsearch -inline -all -not -exact [all_inputs] $clk_port]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name [all_outputs]

# Asynchronous active-low reset: not a timed path.
set_false_path -from [get_ports rst_ni]

# UART byte-stream and the simulation exit CSR are quasi-static, multi-cycle
# handshake / status signals — not on the core's critical timing path. Cut them
# so they don't distort closure on the compute datapath.
set uart_exit_ports [get_ports {uart_tx_byte_o uart_tx_valid_o uart_tx_ready_i \
                                 uart_rx_byte_i uart_rx_valid_i exit_o}]
set_false_path -from $uart_exit_ports
set_false_path -to   $uart_exit_ports
