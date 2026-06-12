# CVA6-Ara — testbench entry for the cva6ara_soc top.
#
# This DUT is the full SoC (CVA6 + Ara + memories + UART/CSR), so its harness
# is the Verilator full-system flow in hw/sim (SV top + lowrisc simutil C++
# in this directory), not a per-module cocotb bench. `make` here delegates:
#
#   make            # verilate (slow, ~minutes) + run hello_world -> SUCCESS
#   make verilate   # build the model only
#   make run        # run the firmware on an existing model
#
# Configuration knobs (NR_LANES, VLEN, TRACE=1, CVA6ARA_ELF=...) pass through.

SIM := $(abspath ../../sim)

.PHONY: all verilate run clean
all:
	$(MAKE) -C $(SIM) cva6ara-sim

verilate:
	$(MAKE) -C $(SIM) cva6ara-verilate

run:
	$(MAKE) -C $(SIM) cva6ara-run

clean:
	$(MAKE) -C $(SIM) cva6ara-clean
