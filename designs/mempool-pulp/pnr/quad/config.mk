# mempool-pulp's quad (D-0013): four hardened tiles in a 2x2 arrangement with
# their share of the group's interconnect (mp_quad.sv), hardened as one block.
# Four instances of its abstract make the group (../groupq/), placed R0, MY,
# MX and R180 so that each quad's right and top edges face the quads it talks
# to. Those two edges carry every pin (io-pins.tcl, assign-pins.py); the left
# and bottom edges face the die's edges or the AXI strip and carry none.
#
# Everything not stated here is the flat group's (../group/config.mk): the
# tile from its own run, the corners, the RVT flavour, the routing layers,
# the power grid and the fixed placement density of D-0012.
#
# Run by designs/mempool-pulp/pnr/harden.sh quad.
QUAD_DIR := $(dir $(lastword $(MAKEFILE_LIST)))
DESIGN_DIR := $(abspath $(QUAD_DIR)/../..)
GROUP_DIR := $(abspath $(QUAD_DIR)/../group)

export PLATFORM        = asap7
export DESIGN_NAME     = mp_quad
export DESIGN_NICKNAME = mp_quad

# harden.sh quad writes the list: mp_tile.files.f, then mp_quad.sv, with
# mp_tile's RTL swapped for a port-only stub (macro-sources.py).
export VERILOG_FILES        = $(shell cat $(DESIGN_DIR)/build/pnr/macro-src-quad/mp_tile.files.f 2>/dev/null)
export VERILOG_INCLUDE_DIRS = $(DESIGN_DIR)/hw/rtl
export SDC_FILE      = $(abspath $(QUAD_DIR)/constraint.sdc)
export SYNTH_HDL_FRONTEND = slang
export SYNTH_HIERARCHICAL = 0

export CORNER       = TC
export ASAP7_USE_VT = RVT
export CORNERS      = tc bc
export TC_LIB_FILES = $(TC_NLDM_LIB_FILES) $(ADDITIONAL_LIBS)
export BC_LIB_FILES = $(BC_NLDM_LIB_FILES) $(MP_TILE_RES)/mp_tile_bc.lib

MP_TILE_RES := $(DESIGN_DIR)/build/pnr/results/asap7/mp_tile/base
export ADDITIONAL_LEFS = $(MP_TILE_RES)/mp_tile.lef
export ADDITIONAL_LIBS = $(MP_TILE_RES)/mp_tile_tc.lib
export ADDITIONAL_GDS  = $(MP_TILE_RES)/6_final.gds

# --- floorplan ---------------------------------------------------------------
# Tile k of the quad (the group's tile 4q+k) at column k % 2 and row k / 2,
# all R0, as the flat group's lower half:
#
#   MQ_OUT    the margin on the left and bottom edges, which carry no pins
#   MQ_CHAN   the channel between the two columns and between the two rows,
#             for this quad's crossbar slices and its DMA backend (the flat
#             group's MP_CHAN, D-0011)
#   MQ_IN     the margin on the right and top edges, where the pins are
#
# The quad's side is snapped up to MQ_GRID, a common multiple of the rows
# (0.27), the sites (0.054) and the M4/M5 pitches (0.048): the group places
# the quads on the same grid, so a mirrored quad's pins stay on the tracks
# they were assigned to. assign-pins.py reads these same numbers.
export MQ_OUT  ?= 10
export MQ_CHAN ?= 90
export MQ_IN   ?= 60
MQ_GRID := 8.64
MP_TILE_W := $(shell awk '/^ *SIZE/ { print $$2; exit }' $(MP_TILE_RES)/mp_tile.lef 2>/dev/null)
MP_TILE_H := $(shell awk '/^ *SIZE/ { print $$4; exit }' $(MP_TILE_RES)/mp_tile.lef 2>/dev/null)
MQ_SIDE_W := $(shell awk 'BEGIN { if ("$(MP_TILE_W)" != "") { s = $(MQ_OUT) + 2 * $(MP_TILE_W) + $(MQ_CHAN) + $(MQ_IN); g = $(MQ_GRID); n = int(s / g); if (n * g < s) n++; print n * g } }')
MQ_SIDE_H := $(shell awk 'BEGIN { if ("$(MP_TILE_H)" != "") { s = $(MQ_OUT) + 2 * $(MP_TILE_H) + $(MQ_CHAN) + $(MQ_IN); g = $(MQ_GRID); n = int(s / g); if (n * g < s) n++; print n * g } }')
export MP_TILE_W MP_TILE_H
export DIE_AREA  = 0 0 $(MQ_SIDE_W) $(MQ_SIDE_H)
export CORE_AREA = 2 2 $(shell awk 'BEGIN { print $(or $(MQ_SIDE_W),4) - 2, $(or $(MQ_SIDE_H),4) - 2 }')
export MACRO_PLACEMENT_TCL = $(abspath $(QUAD_DIR)/macro-placement.tcl)
export MACRO_PLACE_HALO    = 4 4
# Every pin is placed by name, top-down from the group's floorplan (D-0013).
export IO_CONSTRAINTS      = $(abspath $(QUAD_DIR)/io-pins.tcl)

export MIN_ROUTING_LAYER = M2
export MAX_ROUTING_LAYER = M9
export PDN_TCL = $(GROUP_DIR)/pdn.tcl

# D-0013 item 6: global route may end with overflow, left to detailed route,
# and the clock nets lose their non-default rule first, so FastRoute's
# relax-one-net-and-restart loop cannot hold the route for days.
export GLOBAL_ROUTE_ARGS   = -congestion_iterations 30 -congestion_report_iter_step 5 -verbose -allow_congestion
export PRE_GLOBAL_ROUTE_TCL = $(GROUP_DIR)/grt-allow-congestion.tcl

export PLACE_DENSITY = 0.35
export GPL_ROUTABILITY_DRIVEN = 0
export TNS_END_PERCENT        = 100
export SLEW_MARGIN = 20
export CAP_MARGIN  = 20
