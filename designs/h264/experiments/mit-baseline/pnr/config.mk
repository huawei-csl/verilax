# ORFS design config for mkH264Mit — MIT's decoder with its line buffers on
# macros (../bsv/mkH264Mit.bsv) — at designs/h264/pnr/config.mk's settings.
#
# Read only by ../run.sh, which passes on the make command line what is the
# point's own: VERILOG_FILES (build.sh's mkH264Mit.f), SDC_FILE (h264's SDC with
# the period swapped, current_design mkH264Mit and its clock port CLK),
# FLOW_VARIANT and WORK_HOME. Every other line is h264_top's config.mk with its
# paths pointed here; where this file and that one differ, it says why.

export PLATFORM               = asap7
export DESIGN_NAME            = mkH264Mit
# The nickname is h264_top's so that the layouts sit beside the design's under
# <build>/pnr/{logs,results}/asap7/h264_top/<variant>, where power.sh and
# results readers look for a variant's layout.
export DESIGN_NICKNAME        = h264_top

DESIGN_DIR := $(dir $(lastword $(MAKEFILE_LIST)))..

export ASAP7_USE_VT           = RVT
export CORNER                 = TC

# The five line buffers (../pnr/srams.cfg): one FakeRAM macro each, black boxes
# to ORFS's yosys through ADDITIONAL_LIBS, bound to their LEF at floorplan.
export ADDITIONAL_LEFS        = $(sort $(wildcard $(abspath $(DESIGN_DIR)/pnr/lef)/*.lef))
export ADDITIONAL_LIBS        = $(sort $(wildcard $(abspath $(DESIGN_DIR)/pnr/lib)/*.lib))

# Setup at TT, hold at the fast corner; the macros' fast views are derived as
# h264_top's are (designs/cva6-ara/hw/syn/derate-fakeram-ff.py --pnr <this pnr/>).
export CORNERS                = tc bc
export TC_LIB_FILES           = $(TC_NLDM_LIB_FILES) $(ADDITIONAL_LIBS)
export BC_LIB_FILES           = $(BC_NLDM_LIB_FILES) \
                                $(sort $(wildcard $(abspath $(DESIGN_DIR)/pnr/lib_ff)/*.lib))

# h264_top's value. What mkH264 keeps in flip-flops outside the five buffers is
# the compiler's RegFiles and SizedFIFOs (picture lists, the interpolator's
# result file), each under 4 096 bits.
export SYNTH_MEMORY_MAX_BITS  = 8192

# h264_top's floorplan settings.
export CORE_UTILIZATION       = 40
export CORE_ASPECT_RATIO      = 1
export CORE_MARGIN            = 2
export PLACE_DENSITY          ?= 0.55
export MACRO_PLACE_HALO       = 5 5

export SLEW_MARGIN            = 20
export CAP_MARGIN             = 20
