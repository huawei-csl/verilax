# ORFS configuration for the minimal RV32I core (TODO #135).
#
# The netlist is the one `gen-rtl.sh` emits into the design's build root; the
# SDC is beside this file. The Vt is ASAP7's default flavour, RVT, named below
# and in design.yaml so both legs say what they measure against. The NDF fixes
# no technology yet (CON-FMAX-001 and CON-AREA-001 are TBD under Q-001 and
# Q-002), so there is no clause to bind a flavour to: RVT is a statement of
# what is measured, not a requirement.
export PLATFORM               = asap7
export DESIGN_NAME            = rv32i_core
export DESIGN_NICKNAME        = rv32i_core
export VERILOG_FILES          = $(WORK_HOME)/../rv32i_core.v
export SDC_FILE               = $(dir $(DESIGN_CONFIG))constraint.sdc
# Setup is mapped, placed and repaired at TT; FF is the hold corner only
# (scripts/tests/test_pnr_corner.py — the platform's default is BC).
export CORNER                 = TC
# TT decides setup and FF hold: those two are what OpenSTA analyses and
# repair_timing repairs against. The slow corner (SS, 0.63 V, 100 C) is
# REPORTED beside them, never optimised against: REPORT_CORNERS (read by
# hdl/scripts/pnr.sh alone, not by ORFS) adds it to the per-corner STA of the
# finished layout, and pnr.txt carries its slack as setup_slack_ns_ss.
export CORNERS                = tc bc
export TC_LIB_FILES           = $(TC_NLDM_LIB_FILES)
export BC_LIB_FILES           = $(BC_NLDM_LIB_FILES)
export WC_LIB_FILES           = $(WC_NLDM_LIB_FILES)
export REPORT_CORNERS         = wc

# ASAP7's threshold flavour, stated rather than left to the platform default
# so that pnr.sh records it as this file's choice and the reports name it. It
# must agree with `vt:` in designs/rv32i/design.yaml, which synth.sh reads
# (scripts/design-consistency.py checks the pair). RVT is the platform
# default, so stating it changes no result.
export ASAP7_USE_VT           = RVT

export CORE_UTILIZATION       = 45
export CORE_ASPECT_RATIO      = 1
export CORE_MARGIN            = 2
export PLACE_DENSITY          ?= 0.60
