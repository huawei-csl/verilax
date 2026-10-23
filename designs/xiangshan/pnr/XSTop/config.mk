# XiangShan XSTop assembled over its five hardened blocks (TODO #120o, D-0011).
#
# ../config.mk is the flat XSTop, which flow.sh's `synth` stage still reads;
# this file is that one plus ORFS's BLOCKS, so the flat synth is left as it
# was, and a run of it can never set ORFS hardening the five blocks itself on
# the host (BLOCKS makes every block abstract a prerequisite of synth, and a
# missing one is built by running that block's whole flow).
#
# The abstracts are expected where the block chains wrote them, under the same
# build root: build/pnr/results/asap7/xiangshan_<Block>/base/<Block>.lef and
# <Block>_typ.lib. Synth blackboxes the five modules from those libs (ORFS's
# slang path passes --blackboxed-module for every liberty cell), so the top's
# netlist is the glue: nocMisc, the TileLink/AXI/CHI bridges, the peripherals,
# ~1.25 M of XSTop's 9.38 M cells.
#
# Run on the cluster: designs/xiangshan/hw/pnr/offload-route.sh XSTop ...
TOP_DIR := $(dir $(lastword $(MAKEFILE_LIST)))
include $(TOP_DIR)/../config.mk

export BLOCKS = Frontend MemBlock Backend L2Top OpenLLC

# --- floorplan ---------------------------------------------------------------------
# The five blocks are 5.72 mm2 of the die (OpenLLC alone 1880 um square, its four
# LLC banks), the glue ~0.15 mm2 of cells. So the die is sized by the blocks,
# not by a utilisation: OpenLLC on the left, Backend and MemBlock stacked beside
# it (they share ~10 k pins), Frontend and L2Top to their right. 60 um channels.
# macro-placement.tcl has the coordinates.
# The flat config's CORE_UTILIZATION is emptied: ORFS refuses two floorplan
# methods at once (job 5705829's first floorplan, 2026-10-23).
export CORE_UTILIZATION  =
export CORE_ASPECT_RATIO =
export DIE_AREA  = 0 0 3640 1960
export CORE_AREA = 4 4 3636 1956
export MACRO_PLACEMENT_TCL = $(abspath $(TOP_DIR)/macro-placement.tcl)
export MACRO_PLACE_HALO    = 10 10

# Each block is obstructed on M1-M7 over its whole area, so the top routes in the
# channels on M2-M7 and over the blocks on M8-M9.
export MIN_ROUTING_LAYER = M2
export MAX_ROUTING_LAYER = M9

# The flat design's standard-cell grid without its macro grids (pdn.tcl), not ORFS's BLOCKS one. The BLOCKS grid connects
# a macro's M5 pins to a top M6 grid, the convention of ORFS's own hierarchical
# examples, whose blocks are built with a ring and M5 pins; these blocks were
# hardened with the flat grid (M6 straps, no ring), and every layer to M7 is
# obstructed over them, so the top grid stops at each block's halo. The blocks'
# own grids are not tied to the top's here; that is a known gap of this first
# assembly, recorded in #120o.
export PDN_TCL = $(abspath $(TOP_DIR)/pdn.tcl)
