# MemPool's group, assembled over sixteen hardened tiles (TODO #141f, D-0031).
#
# The paper implemented the group flat (CON-FLOW-001); D-0031 records why this
# one is built from tile macros instead, and what that costs. ../config.mk
# hardens one tile (D-0006); this file is the group around sixteen of its
# abstracts: the four group crossbars (local, east, north, north-east), the AXI
# tree with the RO cache and the DMA's group half. Synth blackboxes mp_tile
# from the tile's liberty view (ORFS's slang path passes --blackboxed-module
# for every ADDITIONAL_LIBS cell), so the group's netlist is that glue alone.
# One abstract serves all sixteen tiles: tile_id_i and group_id_i are ports.
#
# The abstract is listed by hand, where the tile's run wrote it, rather than
# through ORFS's BLOCKS. BLOCKS would look for it under the group's own
# nickname and rebuild a missing tile on the host (the same reason as
# designs/xiangshan/pnr/XSTop/config.mk).
#
# Run by designs/mempool/pnr/harden.sh group, which generates the tile's
# abstract first if it is missing.
GROUP_DIR := $(dir $(lastword $(MAKEFILE_LIST)))
DESIGN_DIR := $(abspath $(GROUP_DIR)/../..)
MP_SYN := $(DESIGN_DIR)/build/syn

export PLATFORM        = asap7
export DESIGN_NAME     = mp_group
export DESIGN_NICKNAME = mp_group

# The RTL with the macro below as its abstract's fixed ports, written by
# harden.sh (pnr/hard-macro-sources.py).
export VERILOG_FILES        = $(shell cat $(DESIGN_DIR)/build/pnr/mp_group.files.f 2>/dev/null)
export VERILOG_INCLUDE_DIRS = $(DESIGN_DIR)/hw/rtl
export SDC_FILE      = $(abspath $(GROUP_DIR)/constraint.sdc)
export SYNTH_HDL_FRONTEND = slang
export SYNTH_HIERARCHICAL = 0

# ASAP7's threshold-voltage flavour, stated so the reports name it rather than
# inherit the platform's default. It must agree with `vt:` in design.yaml:
# synthesis reads that one and P&R this one, and two flavours would mean two
# different libraries. RVT is the platform default, so no result changes.
export ASAP7_USE_VT = RVT
export CORNER       = TC
export CORNERS      = tc bc
export TC_LIB_FILES = $(TC_NLDM_LIB_FILES) $(ADDITIONAL_LIBS)
export BC_LIB_FILES = $(BC_NLDM_LIB_FILES) $(MP_TILE_RES)/mp_tile_bc.lib $(MP_ROC_LIB)

# The tile, from its own run (../config.mk, WORK_HOME build/pnr). The group's
# WORK_HOME is the same build root, so its results sit beside the tile's
# under results/asap7/mp_group/base.
MP_TILE_RES := $(DESIGN_DIR)/build/pnr/results/asap7/mp_tile/base
# The RO cache's data array, the group's own SRAM macro (D-0036): one
# FakeRAM view, the same at both corners, as the tile's SRAMs are.
MP_ROC_LIB := $(DESIGN_DIR)/pnr/lib/fakeram7_128x512m.lib
export ADDITIONAL_LEFS = $(MP_TILE_RES)/mp_tile.lef $(DESIGN_DIR)/pnr/lef/fakeram7_128x512m.lef
# With CORNERS = tc bc, generate_abstract.tcl writes one liberty view per
# corner, mp_tile_tc.lib and mp_tile_bc.lib (never a _typ). ADDITIONAL_LIBS is the
# TC one: synth blackboxes from it, and TC_LIB_FILES appends it; the BC corner
# takes the BC view.
export ADDITIONAL_LIBS = $(MP_TILE_RES)/mp_tile_tc.lib $(MP_ROC_LIB)
export ADDITIONAL_GDS  = $(MP_TILE_RES)/6_final.gds

# --- floorplan ---------------------------------------------------------------
# CON-FLOOR-001: the tiles in a 4x4 grid, the upper half flipped, a central
# area between the halves for the interconnects, and the AXI tree and RO cache
# on the left edge. The die is sized from the tile's abstract, so a re-hardened
# tile of a different size moves everything with it (macro-placement.tcl reads
# the same numbers from the database):
#
#   MP_LEFT     the strip on the left edge for the AXI tree, RO cache and DMA
#   MP_CHAN     the channel between neighbouring tiles, for the remote ports
#   MP_CENTER   the central channel between the lower and the upper half
#   MP_EDGE     the margin on the bottom edge, where no port leaves
#   MP_IO       the margin on the right and top edges, where the remote ports
#               leave towards the other groups (io.tcl)
#
# The glue is small next to the tiles (CON-AREA-002: 776 of 11 958 kGE, 6 %),
# but every tile's 2200 pins end in it, so the channels are sized for wires,
# not for cells. D-0040: the first guess (MP_CHAN 30, MP_CENTER 100) placed at
# 82 % and did not route (job 6189755); the channels are widened to 60 and 150.
# D-0044: those did not route either (job 6294333, ~35k overflow over three
# repair rounds, a third of it in the 10 um strip on the right edge where the
# remote ports leave); the channels go to 90 and 200, and the right and top
# edges get their own 80 um margin.
export MP_LEFT   ?= 120
export MP_CHAN   ?= 90
export MP_CENTER ?= 200
export MP_EDGE   ?= 10
export MP_IO     ?= 80
MP_TILE_W := $(shell awk '/^ *SIZE/ { print $$2; exit }' $(MP_TILE_RES)/mp_tile.lef 2>/dev/null)
MP_TILE_H := $(shell awk '/^ *SIZE/ { print $$4; exit }' $(MP_TILE_RES)/mp_tile.lef 2>/dev/null)
MP_DIE_W  := $(shell awk 'BEGIN { if ("$(MP_TILE_W)" != "") print $(MP_LEFT) + 4 * $(MP_TILE_W) + 3 * $(MP_CHAN) + $(MP_IO) }')
MP_DIE_H  := $(shell awk 'BEGIN { if ("$(MP_TILE_H)" != "") print $(MP_EDGE) + 4 * $(MP_TILE_H) + 2 * $(MP_CHAN) + $(MP_CENTER) + $(MP_IO) }')
export MP_TILE_W MP_TILE_H
export DIE_AREA  = 0 0 $(MP_DIE_W) $(MP_DIE_H)
export CORE_AREA = 2 2 $(shell awk 'BEGIN { print $(or $(MP_DIE_W),4) - 2, $(or $(MP_DIE_H),4) - 2 }')
export MACRO_PLACEMENT_TCL = $(abspath $(GROUP_DIR)/macro-placement.tcl)
export MACRO_PLACE_HALO    = 4 4
export IO_CONSTRAINTS      = $(abspath $(GROUP_DIR)/io.tcl)

# D-0046: the tiles are obstructed to M5 over their whole area (they were to
# M7, which left the group M8-M9 alone over 16 x 316 um tiles, job 6500934), so
# the group routes in the channels on M2-M9 and over the tiles on M6-M9.
export MIN_ROUTING_LAYER = M2
export MAX_ROUTING_LAYER = M9

# The platform's standard-cell grid without its default macro grids, its M6
# straps tied to each tile's M5 VDD/VSS pins (pdn.tcl, D-0046), and the RO
# cache's SRAM to the M5 straps.
export PDN_TCL = $(abspath $(GROUP_DIR)/pdn.tcl)

# D-0038: global placement without routability-driven mode. With it the
# group's placement diverged (job 6026068); with timing-driven mode off as
# well, detailed placement failed (job 6189769).
export GPL_ROUTABILITY_DRIVEN = 0

# D-0047: a fixed global-placement density, not the platform's utilisation
# plus an addon. The addon's 0.209 spread the glue thin over the whole die
# and flooded the left strip (2.27 M GRT overflow in the probe); 0.5 and above
# pack it into the channels' central crossing (0.24-0.62 M); 0.35 left 96 k.
# pnr/group/density-probe.sh measures a value.
export PLACE_DENSITY          = 0.35
export TNS_END_PERCENT        = 100
export SLEW_MARGIN = 20
export CAP_MARGIN  = 20

# D-0048: a small residual global-route overflow goes on to detailed routing.
# Job 6626483 (D-0047's density) ended 5_1_grt's 30 iterations at a total
# overflow of 93 (86 gcells, one track each, the channels' central crossing)
# and ORFS stopped on GRT-0116. The hook passes -allow_congestion to every
# global_route and repair_antennas call; detailed routing's DRC count judges.
export PRE_GLOBAL_ROUTE_TCL = $(abspath $(GROUP_DIR)/grt-overflow-to-drt.tcl)
