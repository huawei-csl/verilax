# XiangShan MemMisc -- NocMisc in TODO #120r: one of three blocks XSTop's glue is
# hardened as (user, 2026-11-19), after the top over the five D-0011 blocks left
# ~1.25 M cells of glue flat in its channels and its global route never cleared
# (#155). The XSTop instance is `nocMisc`, ~585 k cells (axi4deint 281 k of it): the
# AXI4/TL crossbars, the deinterleaver, the debug module, the peripherals. Its pins face
# L2Top in the top.
#
# The directory is named after the module, not after #120r's descriptive name, because
# the top binds a block by its master's name and the tooling (offload-route.sh,
# blocks-status.sh, ../XSTop/config.mk's XS_BLOCKS) reads <Block>.lef and
# <Block>_typ.lib under xiangshan_<Block>: a block's directory, DESIGN_NAME and
# abstract share one name.
#
# The same file as ../L2Top/config.mk with the block's name in it:
#   designs/xiangshan/hw/pnr/harden.sh MemMisc

export PLATFORM        = asap7
export CORNER          = TC

# ASAP7's threshold flavour, stated so the reports name it: the same as
# ../config.mk and `vt:` in designs/xiangshan/design.yaml, and
# scripts/design-consistency.py checks every config.mk under pnr/. RVT is the
# platform default, so stating it changes no result.
export ASAP7_USE_VT    = RVT

# Hold at FF beside setup at TT (D-0013), as ../config.mk explains: two STA corners,
# bc reading ASAP7's FF cells and the macros' FF views that hw/syn/derate-views-ff.py
# derives into views/lib_ff/, and make refuses a build root that lacks them. With
# CORNERS set, ORFS's generate_abstract writes this block's timing model once per
# corner, <Block>_tc.lib and <Block>_bc.lib, where a single-corner run wrote
# <Block>_typ.lib; ../XSTop/config.mk reads either.
XS_TT_MACRO_LIBS = $(sort $(wildcard $(XS_WORK)/views/lib/*.lib))
XS_FF_MACRO_LIBS = $(sort $(wildcard $(XS_WORK)/views/lib_ff/*.lib))
XS_FF_GUARD      = $(if $(filter-out $(notdir $(XS_FF_MACRO_LIBS)),$(notdir $(XS_TT_MACRO_LIBS))),$(error \
    xiangshan: $(XS_WORK)/views/lib has macro views with no FF twin in lib_ff, so the bc \
    corner cannot time them -- run designs/xiangshan/hw/syn/derate-views-ff.py $(XS_WORK)))
export CORNERS         = tc bc
export TC_LIB_FILES    = $(TC_NLDM_LIB_FILES) $(ADDITIONAL_LIBS)
export BC_LIB_FILES    = $(BC_NLDM_LIB_FILES) $(XS_FF_MACRO_LIBS)$(XS_FF_GUARD)

export DESIGN_NAME     = MemMisc
export DESIGN_NICKNAME = xiangshan_MemMisc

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
# (../XSTop/macro-placement.tcl) it sits in the glue row between the two bridges,
# and also drives the chip's memory, peripheral and debug ports: those pins go on
# its top edge, toward the die's (pins, below).
export CORE_UTILIZATION       = 40
export CORE_ASPECT_RATIO      = 1
export CORE_MARGIN            = 4
export PLACE_DENSITY_LB_ADDON = 0.20
export MACRO_PLACE_HALO       = 10 10
export MACRO_PLACE_CHANNEL    = 12 12

export CTS_BUF_CELL    = BUFx8_ASAP7_75t_R
export TNS_END_PERCENT = 100

# --- cts ---------------------------------------------------------------------------
# CTS's repair_timing made no progress here in 40 min (2026-12-01, #120r): 420
# iterations at WNS -2740 ps and a flat TNS over 90 k endpoints, the worst
# auto_axi4xbar_in_1_ar_ready, a port-to-port path through the crossbar that the
# placeholder 20 % + 20 % boundary budget cannot fit in 500 ps. The block is timed
# again as a macro in the top, so CTS does not chase it (as #155's top did).
export SKIP_CTS_REPAIR_TIMING = 1

# --- pins and power pins (TODO #120s, 2026-12-14) ------------------------------------
# The top floorplan decides this block's pins, as it does the core blocks'
# (hw/pnr/assign-pins.py, io-pins.tcl): every net to another glue block gets one
# coordinate, the same on both blocks, and the rest go on one edge. The first
# hardening (`base`) left them to place_pins, on whichever edges it chose, and in
# the first assembly the 1 097 OpenLLC-to-OpenNCB nets ran a median 2.3 mm between
# pins on every edge of both blocks (#120o: the top's worst setup paths and its 29
# route violations). And M7 straps over the block's grid become its VDD/VSS pins,
# so the top can tie the block to its own power (../block-pg-pins.tcl), added at
# the start of global route. Both are the variant `tied`; `base` stays on disk. Its
# 1_synth is base's (hardlink it into tied/): the netlist is the same.
export FLOW_VARIANT   = tied
export IO_CONSTRAINTS = $(abspath $(BLOCK_DIR)/io-pins.tcl)
export PRE_GLOBAL_ROUTE_TCL = $(abspath $(BLOCK_DIR)/../block-pg-pins.tcl)
