# ringnoc's vertical ring, `ac_rings_VRing`: one of the two blocks the reference
# instance is laid out from (D-0009). Hardened once, placed four times by the top.
#
# Run by designs/ringnoc/hw/pnr/harden.sh VRing, which writes under the design's
# build root: build/pnr/{results,logs,reports}/asap7/ringnoc_VRing/base/. The
# abstract the top reads (ac_rings_VRing.lef, ac_rings_VRing_{tc,bc}.lib,
# 6_final.gds) lands there too. ../config.mk is the flat layout, which flow.sh's
# `pnr` stage still reads.
#
# DESIGN_NICKNAME follows ORFS's BLOCKS rule (<top nickname>_<block>), so the
# results land where a top built through BLOCKS would also look.
export PLATFORM        = asap7
export DESIGN_NAME     = ac_rings_VRing
export DESIGN_NICKNAME = ringnoc_VRing

BLOCK_DIR := $(dir $(lastword $(MAKEFILE_LIST)))

# The netlist gen-rtl.sh emits for the whole instance. yosys elaborates from
# DESIGN_NAME, so the rest of the instance is read and dropped.
export VERILOG_FILES   = $(abspath $(BLOCK_DIR)/../../build/ringnoc_top.v)
export SDC_FILE        = $(abspath $(BLOCK_DIR)/constraint.sdc)

# The flat run's corners: setup at TT, hold at FF, the slow corner reported.
# With CORNERS set, generate_abstract writes one timing model per corner.
export CORNER          = TC
export CORNERS         = tc bc
export TC_LIB_FILES    = $(TC_NLDM_LIB_FILES)
export BC_LIB_FILES    = $(BC_NLDM_LIB_FILES)
export WC_LIB_FILES    = $(WC_NLDM_LIB_FILES)

# ASAP7's threshold flavour, as ../config.mk and `vt:` in design.yaml state it.
export ASAP7_USE_VT    = RVT

# --- floorplan ------------------------------------------------------------------
# 31 806 flip-flops, a sixth of the flat netlist's per ring. The ring stands
# vertically in the mesh (D-0009), so the block is twice as tall as it is wide.
# That gives its four requester stations' 4 208 pins a long east and west edge,
# and its two bridge stations' 2 104 pins a north and a south edge.
export CORE_UTILIZATION  = 40
export CORE_ASPECT_RATIO = 2
export CORE_MARGIN       = 2
export PLACE_DENSITY     ?= 0.55

# Each station's node interface on the edge facing its neighbour (D-0009).
export IO_CONSTRAINTS    = $(abspath $(BLOCK_DIR)/io-pins.tcl)
# Spread each station's 1 052 pins over its stretch of edge. Packed at the
# placer's default (about 0.1 um apart, a hundred microns of edge per station),
# VRing's global route overflowed in the gcells behind its north and south pins
# (4 134 overflow, job 6653879). 0.2 um asked for more positions than the
# perimeter has (PPL-0024: 6 320 pins, 5 948 places, job 6659581); 0.144 um,
# three M4/M5 tracks, fills about 150 um per station.
export PLACE_PINS_ARGS   = -min_distance 0.144

# The node interfaces are timed against the tree they meet (constraint.sdc).
export PRE_CTS_TCL       = $(abspath $(BLOCK_DIR)/../io-latency.tcl)

export SETUP_SLACK_MARGIN = 50
export TNS_END_PERCENT    = 100
