# XiangShan Backend (rename, dispatch, issue, the int / fp / vec execution
# units, the ROB) -- the largest block XSTop is hardened from, under D-0011
# (TODO #120n): ~3.3 M cells by the synthesis report. At the ~70-100 GB per
# million cells Frontend and MemBlock routed at, its detailed route needs
# ~230-330 GB, and its global route alone (MemBlock: 42.6 GiB at 1.70 M)
# would not fit this host. So its whole chain runs on the cluster's 1.5 TB
# node, from synth:
#
#   FROM=synth MEM_GB=400 NODE=<that node> designs/xiangshan/hw/pnr/offload-route.sh Backend submit
#
# and only the finish (fill, final report, abstract, GDS) runs here. D-0011's
# int / fp / vec split is the fallback if that node cannot hold it.
#
# The same file as ../MemBlock/config.mk with the block's name in it.
# DESIGN_NICKNAME is what ORFS's BLOCKS rule expects (<top nickname>_<block>),
# so the results land where the top will look for the abstract.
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

export DESIGN_NAME     = Backend
export DESIGN_NICKNAME = xiangshan_Backend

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
export FLOW_VARIANT   = tied
export IO_CONSTRAINTS = $(abspath $(BLOCK_DIR)/io-pins.tcl)

# --- power pins (TODO #120s, 2026-12-14) ---------------------------------------------
# M7 straps over the block's grid become its VDD/VSS pins, so the top can tie the
# block to its own power (../block-pg-pins.tcl has why and how). Added at the start
# of global route, on 4_cts.odb: the variant `tied` takes facing's results up to CTS
# (hardlink 1_synth .. 4_cts into tied/) and routes again from there.
#
# And global route may end with a few overflowed gcells: `facing`'s ended its 30
# congestion iterations with 27 gcells over by one track each (GRT-0116), which
# detailed route then cleared; its route was finished by hand with these two
# (pre-grt.tcl has why both are needed). The M7 straps take ~3 % of M7.
export PRE_GLOBAL_ROUTE_TCL = $(abspath $(BLOCK_DIR)/pre-grt.tcl)
export GLOBAL_ROUTE_ARGS    = -congestion_iterations 30 -congestion_report_iter_step 5 -verbose -allow_congestion
