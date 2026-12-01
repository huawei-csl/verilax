# XiangShan OpenNCB -- LlcBridge in TODO #120r: one of three blocks XSTop's glue is
# hardened as (user, 2026-11-19), after the top over the five D-0011 blocks left
# ~1.25 M cells of glue flat in its channels and its global route never cleared
# (#155). The XSTop instance is `chi_llcBridge_opt`, ~386 k cells (uTransactionPayload
# 260 k): the CHI-to-AXI4 bridge behind OpenLLC. Its pins face OpenLLC in the top.
#
# The directory is named after the module, not after #120r's descriptive name, because
# the top binds a block by its master's name and the tooling (offload-route.sh,
# blocks-status.sh, ../XSTop/config.mk's XS_BLOCKS) reads <Block>.lef and
# <Block>_typ.lib under xiangshan_<Block>: a block's directory, DESIGN_NAME and
# abstract share one name.
#
# The same file as ../L2Top/config.mk with the block's name in it:
#   designs/xiangshan/hw/pnr/harden.sh OpenNCB

export PLATFORM        = asap7
export CORNER          = TC

export DESIGN_NAME     = OpenNCB
export DESIGN_NICKNAME = xiangshan_OpenNCB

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
# As the top: hierarchical, so abc sees one module at a time, and the top's memory guard.
export SYNTH_HIERARCHICAL      = 1
export SYNTH_MINIMUM_KEEP_SIZE = 20000
export SYNTH_ARGS              = -noshare
export SYNTH_MEMORY_MAX_BITS   = 262144

# --- floorplan + macro placement ------------------------------------------------
# The top's figures. No macros: the block is glue and its queues. In the top
# (../XSTop/macro-placement.tcl) it sits right of OpenLLC and above MemBlock:
# its CHI side faces OpenLLC on the left, its AXI side faces MemMisc (NocMisc)
# on the right, so its pins go on those two edges only.
export PLACE_PINS_ARGS = -exclude top:* -exclude bottom:*
export CORE_UTILIZATION       = 40
export CORE_ASPECT_RATIO      = 1
export CORE_MARGIN            = 4
export PLACE_DENSITY_LB_ADDON = 0.20
export MACRO_PLACE_HALO       = 10 10
export MACRO_PLACE_CHANNEL    = 12 12

export CTS_BUF_CELL    = BUFx8_ASAP7_75t_R
export TNS_END_PERCENT = 100
