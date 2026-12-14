# XiangShan OpenLLC -- a block XSTop is hardened
# from, under D-0011 (TODO #120n): part of D-0011's L2+LLC block (~2.1 M cells with its sibling), sized after
# Frontend, whose route on the cluster measured ~100 GB per
# million cells, so this block's detailed route needs ~100 GB per million of its own cells there.
#
# The same file as ../Frontend/config.mk with the block's name in it: ORFS's
# own hierarchical flow runs THIS file through synth -> GDS and
# `generate_abstract` once ../config.mk lists `OpenLLC` in BLOCKS; until then
# hw/pnr/harden.sh OpenLLC takes it to global route here, and
# hw/pnr/offload-route.sh OpenLLC routes it on the cluster.
#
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

export DESIGN_NAME     = OpenLLC
export DESIGN_NICKNAME = xiangshan_OpenLLC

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
# The top's figures. The pins are the top floorplan's (pins, below).
export CORE_UTILIZATION       = 40
export CORE_ASPECT_RATIO      = 1
export CORE_MARGIN            = 4
export PLACE_DENSITY_LB_ADDON = 0.20
export MACRO_PLACE_HALO       = 10 10
export MACRO_PLACE_CHANNEL    = 12 12
# The 24 macros at rtl_macro_placer's 2026-10-16 positions, but slices_0's
# dataStorage bank mirrored so its pin edge faces the core, not the die's left
# edge 10 um away: job 5705525's global route overflowed only in front of that
# edge (P-0001). macro-placement.tcl has the measurement.
export MACRO_PLACEMENT_TCL    = $(abspath $(BLOCK_DIR)/macro-placement.tcl)

export CTS_BUF_CELL    = BUFx8_ASAP7_75t_R

# --- pins ----------------------------------------------------------------------
# Until #120s (2026-12-14): 1 um between pins, not ORFS's default 2 tracks (~0.1 um),
# for `base`, which left the pins to place_pins. Measured 2026-10-23
# (job 5645647, the chain resumed from CTS under the 11 % adjustment below):
# detailed route never converged. It oscillated between ~900 and ~13 000
# violations for 58 iterations over 2 days, and every violation at iterations
# 40 and 55 (1072 and 2360) lay in one 50 x 50 um bin, x = 1000-1050 um,
# y = 1850-1900 um, under the top edge where place_pins had put 1111 of the
# block's 2393 pins into 236 um. Pin placement packs pins toward the logic
# they drive; a 1 um floor spreads that cluster over ~1.1 mm of the ~1.9 mm
# edge, at a few hundred um of extra I/O wire. It reruns place and CTS.
# `tied` (below) places every pin itself, so place_pins has none left: its 1 097
# pins to OpenNCB lie at 3.4/um in 324 um of the top edge, in from the top-left
# corner, where the edge is open (no bank above y 1191), and the rest at 1.9/um on
# the left edge above slices_0's bank.

# A ceiling on detailed route, so a block that still does not converge ends
# with a routed database and its violation count rather than walling for days:
# the 2026-10-21 trajectory was at ~1100 by iteration 22 and never below 881.
export DETAILED_ROUTE_END_ITERATION = 30

# --- global route ------------------------------------------------------------------
# 11 % of each layer reserved instead of the platform's 25 %: the 2026-10-19
# global route overflowed only at the pin cluster on the top edge, by at most
# 4 tracks a gcell (grt-layer-adjust.tcl has the measurement).
export PRE_GLOBAL_ROUTE_TCL = $(abspath $(BLOCK_DIR)/grt-layer-adjust.tcl)
export TNS_END_PERCENT = 100

# --- pins and power pins (TODO #120s, 2026-12-14) ------------------------------------
# The top floorplan decides this block's pins, as it does the core blocks'
# (hw/pnr/assign-pins.py, io-pins.tcl): every net to another glue block gets one
# coordinate, the same on both blocks, and the rest go on one edge. The first
# hardening (`base`) left them to place_pins, on whichever edges it chose, and in
# the first assembly the 1 097 OpenLLC-to-OpenNCB nets ran a median 2.3 mm between
# pins on every edge of both blocks (#120o: the top's worst setup paths and its 29
# route violations). And M7 straps over the block's grid become its VDD/VSS pins,
# so the top can tie the block to its own power (../block-pg-pins.tcl), added at
# the start of global route (grt-layer-adjust.tcl sources it first). Both are the variant `tied`; `base` stays on disk. Its
# 1_synth is base's (hardlink it into tied/): the netlist is the same.
export FLOW_VARIANT   = tied
export IO_CONSTRAINTS = $(abspath $(BLOCK_DIR)/io-pins.tcl)

