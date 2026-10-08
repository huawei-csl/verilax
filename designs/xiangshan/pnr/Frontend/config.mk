# XiangShan Frontend (BPU, ICache, IFU, IBuffer) -- the first block XSTop is
# hardened from, under D-0011 (TODO #120n).
#
# ORFS's own hierarchical flow: when ../config.mk lists `Frontend` in BLOCKS,
# ORFS runs THIS file through synth -> GDS and `generate_abstract`, and binds
# the block's .lef/_typ.lib into the top as a macro. Until then it is hardened
# alone, to calibrate route memory per cell on this design before any larger
# block is tried:
#
#   designs/xiangshan/hw/pnr/harden.sh Frontend
#
# DESIGN_NICKNAME is what ORFS's BLOCKS rule expects (<top nickname>_<block>),
# so a block hardened alone and one hardened under the top share one results
# directory and neither redoes the other.

export PLATFORM        = asap7
export CORNER          = TC

export DESIGN_NAME     = Frontend
export DESIGN_NICKNAME = xiangshan_Frontend

# --- inputs ------------------------------------------------------------------
# The top's own source set (hw/syn/gen-sources.sh): one elaboration, one set of
# macro views. slang elaborates from DESIGN_NAME, so the rest of XSTop is read
# and dropped, and only the fakeram views this block instantiates are used.
BLOCK_DIR := $(dir $(lastword $(MAKEFILE_LIST)))
XS_WORK := $(abspath $(BLOCK_DIR)/../../build/syn)
export VERILOG_FILES        = $(shell cat $(XS_WORK)/xstop.files.f 2>/dev/null)
export VERILOG_DEFINES      = $(shell cat $(XS_WORK)/xstop.defines.f 2>/dev/null)
export VERILOG_INCLUDE_DIRS = $(shell cat $(XS_WORK)/xstop.incdirs.f 2>/dev/null)
export SDC_FILE        = $(abspath $(BLOCK_DIR)/constraint.sdc)

export SYNTH_HDL_FRONTEND = slang
export SYNTH_SLANG_ARGS   = --error-limit=0

export ADDITIONAL_LEFS = $(sort $(wildcard $(XS_WORK)/views/lef/*.lef))
export ADDITIONAL_LIBS = $(sort $(wildcard $(XS_WORK)/views/lib/*.lib))

# --- synthesis -----------------------------------------------------------------
# As the top: hierarchical, so abc sees one module at a time. The memory guard
# is the top's; this block holds none of the queues that set it.
export SYNTH_HIERARCHICAL      = 1
export SYNTH_MINIMUM_KEEP_SIZE = 20000
export SYNTH_ARGS              = -noshare
export SYNTH_MEMORY_MAX_BITS   = 262144

# --- floorplan + macro placement ------------------------------------------------
# The top's figures. A block's pins go on all four sides: which edge faces
# which neighbour is the top floorplan's question, not yet asked.
export CORE_UTILIZATION       = 40
export CORE_ASPECT_RATIO      = 1
export CORE_MARGIN            = 4
export PLACE_DENSITY_LB_ADDON = 0.20
export MACRO_PLACE_HALO       = 10 10
export MACRO_PLACE_CHANNEL    = 12 12

export CTS_BUF_CELL    = BUFx8_ASAP7_75t_R
export TNS_END_PERCENT = 100
