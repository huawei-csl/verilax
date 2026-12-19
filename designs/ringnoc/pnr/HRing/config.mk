# ringnoc's horizontal ring, `ac_rings_HRing`: one of the two blocks the reference
# instance is laid out from (D-0009). Hardened once, placed twice by the top, the second mirrored.
#
# Run by designs/ringnoc/hw/pnr/harden.sh HRing, which writes under the design's
# build root: build/pnr/{results,logs,reports}/asap7/ringnoc_HRing/base/. The
# abstract the top reads (ac_rings_HRing.lef, ac_rings_HRing_{tc,bc}.lib,
# 6_final.gds) lands there too. ../config.mk is the flat layout, which flow.sh's
# `pnr` stage still reads.
#
# DESIGN_NICKNAME follows ORFS's BLOCKS rule (<top nickname>_<block>), so the
# results land where a top built through BLOCKS would also look.
export PLATFORM        = asap7
export DESIGN_NAME     = ac_rings_HRing
export DESIGN_NICKNAME = ringnoc_HRing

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
# 42 408 flip-flops. The ring lies horizontally across the four vertical rings
# (D-0009), so the block is a wide strip: its four bridge stations' 4 208 pins
# take the edge facing the vertical rings, one above each column, and its four
# responder stations' 4 208 pins take the outer edge.
export CORE_UTILIZATION  = 40
export CORE_ASPECT_RATIO = 0.15
export CORE_MARGIN       = 2
export PLACE_DENSITY     ?= 0.55

# Each station's node interface on the edge facing its neighbour (D-0009).
export IO_CONSTRAINTS    = $(abspath $(BLOCK_DIR)/io-pins.tcl)
# Spread each station's 1 052 pins over its stretch of edge. Packed at the
# placer's default (about 0.1 um apart, a hundred microns of edge per station),
# VRing's global route overflowed in the gcells behind its north and south pins
# (4 134 overflow, job 6653879). The distance snaps to whole M5 tracks (48 nm):
# 0.2 um became five, 1 044 slots per quarter for 1 052 pins (PPL-0111, job
# 6659583). 0.192 um, four tracks, fills about 200 um of each 251 um quarter.
export PLACE_PINS_ARGS   = -min_distance 0.192

# The node interfaces are timed against the tree they meet (constraint.sdc).
export PRE_CTS_TCL       = $(abspath $(BLOCK_DIR)/../io-latency.tcl)

export SETUP_SLACK_MARGIN = 50
export TNS_END_PERCENT    = 100
