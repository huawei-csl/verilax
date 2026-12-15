# cvfpu_fp32_fma_synth — the PULP suite's cvfpu-fma on ASAP7 through ORFS (TODO #177a).
#
# The RTL is the suite's, fetched outside the repository by
# hdl/scripts/pulp-suite.sh and never copied: hw/syn/gen-sources.sh resolves the
# variant's synthesis file list into three token files under build/syn, and this
# file reads them, as designs/cva6-ara does. SYNTH_HDL_FRONTEND=slang with the
# arguments the suite's own Yosys flow gives slang (common/yosys.tcl).
export PLATFORM        = asap7

# The corners every design here states (designs/fir/pnr/config.mk explains them):
# setup at TT, hold at FF.
export CORNER          = TC
export ASAP7_USE_VT    = RVT
# TT decides setup and FF hold: those two are what OpenSTA analyses and
# repair_timing repairs against. The slow corner (SS, 0.63 V, 100 C) is
# REPORTED beside them, never optimised against: REPORT_CORNERS (read by
# hdl/scripts/pnr.sh alone, not by ORFS) adds it to the per-corner STA of the
# finished layout, and pnr.txt carries its slack as setup_slack_ns_ss.
export CORNERS         = tc bc
export TC_LIB_FILES    = $(TC_NLDM_LIB_FILES)
export BC_LIB_FILES    = $(BC_NLDM_LIB_FILES)
export WC_LIB_FILES    = $(WC_NLDM_LIB_FILES)
export REPORT_CORNERS  = wc

export DESIGN_NAME     = cvfpu_fp32_fma_synth
export DESIGN_NICKNAME = cvfpu_fp32_fma_synth

PULP_DESIGN_DIR := $(abspath $(dir $(lastword $(MAKEFILE_LIST)))..)
PULP_WORK       := $(PULP_DESIGN_DIR)/build/syn
export VERILOG_FILES        = $(shell cat $(PULP_WORK)/cvfpu_fp32_fma_synth.files.f 2>/dev/null)
export VERILOG_DEFINES      = $(shell cat $(PULP_WORK)/cvfpu_fp32_fma_synth.defines.f 2>/dev/null)
export VERILOG_INCLUDE_DIRS = $(shell cat $(PULP_WORK)/cvfpu_fp32_fma_synth.incdirs.f 2>/dev/null)

export SDC_FILE        = $(PULP_DESIGN_DIR)/pnr/constraint.sdc
export PULP_SUITE_SDC := $(shell bash $(PULP_DESIGN_DIR)/../../hdl/scripts/pulp-suite.sh sdc cvfpu-fma)

export SYNTH_HDL_FRONTEND = slang
export SYNTH_SLANG_ARGS   = --compat-mode --compat=vcs --allow-use-before-declare \
                            --best-effort-hierarchy --error-limit=10000

export CORE_UTILIZATION       = 40
export CORE_ASPECT_RATIO      = 1
export CORE_MARGIN            = 2
export PLACE_DENSITY_LB_ADDON = 0.20
export TNS_END_PERCENT        = 100
