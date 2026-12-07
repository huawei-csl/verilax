# XiangShan MemBlock (LSU, D-cache, TLBs) -- the second block XSTop is hardened
# from, under D-0011 (TODO #120n): ~1.7 M cells by the synthesis report, next
# in size after Frontend, whose route on the cluster measured ~100 GB per
# million cells, so this block's detailed route needs ~170 GB there.
#
# The same file as ../Frontend/config.mk with the block's name in it: ORFS's
# own hierarchical flow runs THIS file through synth -> GDS and
# `generate_abstract` once ../config.mk lists `MemBlock` in BLOCKS; until then
# hw/pnr/harden.sh MemBlock takes it to global route here, and
# hw/pnr/offload-route.sh MemBlock routes it on the cluster.
#
# DESIGN_NICKNAME is what ORFS's BLOCKS rule expects (<top nickname>_<block>),
# so the results land where the top will look for the abstract.
export PLATFORM        = asap7
export CORNER          = TC

export DESIGN_NAME     = MemBlock
export DESIGN_NICKNAME = xiangshan_MemBlock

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

# --- pins (TODO #120o, 2026-12-07) ---------------------------------------------------
# The top floorplan decides this block's pins. hw/pnr/assign-pins.py gives every net
# to a facing core block one coordinate, the same on both blocks, and spreads the
# rest over the edge toward the glue; io-pins.tcl places each one, so place_pins has
# nothing left to do. The first hardening (`base`) put its pins on all four sides
# wherever place_pins chose: the top's global route then overflowed ~3 M on these
# edges, however wide the channels. This hardening is the variant `facing`; `base`
# stays on disk beside it. Its 1_synth is base's (hardlink it into facing/): the
# netlist is the same, only the floorplan changes.
export FLOW_VARIANT   = facing
export IO_CONSTRAINTS = $(abspath $(BLOCK_DIR)/io-pins.tcl)
