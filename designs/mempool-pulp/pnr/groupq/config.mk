# mempool-pulp's group assembled from four hardened quads (D-0013):
# pnr/quad/mp_group_q.sv, which is mp_group cycle for cycle, over four
# instances of the quad's abstract. What is left at this level is the glue
# between the quads (wires, the OR of their AXI payload buses) and, on the left
# strip, the AXI node's arbiters, the RO cache with its SRAM, the DMA
# distributor and the outer node.
#
# Everything not stated here is the flat group's (../group/config.mk): its
# ports and so its pin edges (../group/io.tcl), its corners, its power grid,
# its fixed placement density (D-0012) and global route's licence to end with
# overflow (D-0013).
#
# Run by designs/mempool-pulp/pnr/harden.sh groupq, after harden.sh quad.
GROUPQ_DIR := $(dir $(lastword $(MAKEFILE_LIST)))
DESIGN_DIR := $(abspath $(GROUPQ_DIR)/../..)
GROUP_DIR  := $(abspath $(GROUPQ_DIR)/../group)

export PLATFORM        = asap7
export DESIGN_NAME     = mp_group_q
export DESIGN_NICKNAME = mp_group_q

# harden.sh groupq writes the list: mp_tile.files.f, mp_quad.sv and
# mp_group_q.sv, with mp_quad's RTL swapped for a port-only stub cut from the
# hardened quad's netlist (macro-sources.py).
export VERILOG_FILES        = $(shell cat $(DESIGN_DIR)/build/pnr/macro-src-groupq/mp_quad.files.f 2>/dev/null)
export VERILOG_INCLUDE_DIRS = $(DESIGN_DIR)/hw/rtl
export SDC_FILE      = $(abspath $(GROUPQ_DIR)/constraint.sdc)
export SYNTH_HDL_FRONTEND = slang
export SYNTH_HIERARCHICAL = 0

export CORNER       = TC
export ASAP7_USE_VT = RVT
export CORNERS      = tc bc
export TC_LIB_FILES = $(TC_NLDM_LIB_FILES) $(ADDITIONAL_LIBS)
export BC_LIB_FILES = $(BC_NLDM_LIB_FILES) $(MP_QUAD_RES)/mp_quad_bc.lib $(MP_ROC_LIB)

MP_QUAD_RES := $(DESIGN_DIR)/build/pnr/results/asap7/mp_quad/base
MP_ROC_LIB  := $(GROUP_DIR)/lib/fakeram7_128x512m.lib
export ADDITIONAL_LEFS = $(MP_QUAD_RES)/mp_quad.lef $(GROUP_DIR)/lef/fakeram7_128x512m.lef
export ADDITIONAL_LIBS = $(MP_QUAD_RES)/mp_quad_tc.lib $(MP_ROC_LIB)
export ADDITIONAL_GDS  = $(MP_QUAD_RES)/6_final.gds

# --- floorplan ---------------------------------------------------------------
# The quads 2x2 right of the left strip: quad 0 lower left R0, 1 lower right
# MY, 2 upper left MX, 3 upper right R180, so that every quad's right and top
# edges, where its pins are (../quad/io-pins.tcl), face the group's centre:
#
#   MG_LEFT    the left strip: the AXI node's arbiters, the RO cache and its
#              SRAM, the DMA distributor, the outer node, the group's AXI port
#   MG_COL     the channel between the left and the right quads
#   MG_CENTER  the central channel between the lower and the upper quads
#   MG_EDGE    the bottom margin
#   MG_IO      the right and top margins, where the group's remote ports leave
#              (../group/io.tcl)
#
# All on MQ_GRID (8.64 um, ../quad/config.mk). A quad mirrored about an axis
# sits half an M4/M5 pitch (0.024 um) off that grid along it, so that its far
# edge, where its pins count from, is on the grid's tracks again.
export MG_LEFT   ?= 120.96
export MG_COL    ?= 86.4
export MG_CENTER ?= 198.72
export MG_EDGE   ?= 8.64
export MG_IO     ?= 77.76
MQ_W := $(shell awk '/^ *SIZE/ { print $$2; exit }' $(MP_QUAD_RES)/mp_quad.lef 2>/dev/null)
MQ_H := $(shell awk '/^ *SIZE/ { print $$4; exit }' $(MP_QUAD_RES)/mp_quad.lef 2>/dev/null)
MG_DIE_W := $(shell awk 'BEGIN { if ("$(MQ_W)" != "") print $(MG_LEFT) + 2 * $(MQ_W) + $(MG_COL) + $(MG_IO) + 0.048 }')
MG_DIE_H := $(shell awk 'BEGIN { if ("$(MQ_H)" != "") print $(MG_EDGE) + 2 * $(MQ_H) + $(MG_CENTER) + $(MG_IO) + 0.048 }')
export DIE_AREA  = 0 0 $(MG_DIE_W) $(MG_DIE_H)
export CORE_AREA = 2 2 $(shell awk 'BEGIN { print $(or $(MG_DIE_W),4) - 2, $(or $(MG_DIE_H),4) - 2 }')
export MACRO_PLACEMENT_TCL = $(abspath $(GROUPQ_DIR)/macro-placement.tcl)
export MACRO_PLACE_HALO    = 4 4
# mp_group_q's ports are mp_group's, so they leave by the flat group's edges
export IO_CONSTRAINTS      = $(GROUP_DIR)/io.tcl

export MIN_ROUTING_LAYER = M2
export MAX_ROUTING_LAYER = M9
export PDN_TCL = $(GROUP_DIR)/pdn.tcl

export GLOBAL_ROUTE_ARGS    = -congestion_iterations 30 -congestion_report_iter_step 5 -verbose -allow_congestion
export PRE_GLOBAL_ROUTE_TCL = $(GROUP_DIR)/grt-allow-congestion.tcl

export PLACE_DENSITY = 0.35
export GPL_ROUTABILITY_DRIVEN = 0
export TNS_END_PERCENT        = 100
export SLEW_MARGIN = 20
export CAP_MARGIN  = 20
