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
#
# The width is the mesh's (four vertical rings side by side, ~1 000 um); the
# height is what the horizontal layers need. At 40 % and an aspect of 0.15 the
# strip was 1 004 x 154 um and its global route ended with 26 202 overflow, all
# on M2/M4/M6, the horizontal layers (82/75/63 % used; job 6659889, fc7e6920):
# every station's links and the ring's wraparound from station 7 back to 0 cross
# each vertical cut, and a 154 um cut has too few horizontal tracks for them.
# VRing, whose ring crosses a 240 um cut, routed with no overflow at 44 % used.
# 25 % and 0.24 keep the width (~1 000 um) and give a ~240 um cut; the placer's
# target density drops with it so the cells spread over the added height.
export CORE_UTILIZATION  = 25
export CORE_ASPECT_RATIO = 0.24
export CORE_MARGIN       = 2
export PLACE_DENSITY     ?= 0.35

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
