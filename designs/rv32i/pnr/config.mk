# ORFS configuration for the minimal RV32I core (TODO #135).
#
# The netlist is the one `gen-rtl.sh` emits into the design's build root; the
# SDC is beside this file. No VT is named, so ASAP7's default flavour (RVT) is
# what synthesis and P&R both measure against — the NDF fixes no technology
# yet (CON-FMAX-001 and CON-AREA-001 are TBD under Q-001 and Q-002), so there
# is no clause to bind a flavour to.
export PLATFORM               = asap7
export DESIGN_NAME            = rv32i_core
export DESIGN_NICKNAME        = rv32i_core
export VERILOG_FILES          = $(WORK_HOME)/../rv32i_core.v
export SDC_FILE               = $(dir $(DESIGN_CONFIG))constraint.sdc
export CORE_UTILIZATION       = 45
export CORE_ASPECT_RATIO      = 1
export CORE_MARGIN            = 2
export PLACE_DENSITY          ?= 0.60
