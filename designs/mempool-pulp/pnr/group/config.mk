# COPIED from designs/mempool/pnr/ at 3adf0e1 (TODO #148e), paths renamed and
# nothing else changed but the per-corner abstract libs (_tc/_bc, not _typ),
# the RO cache's SRAM (D-0007), the wider channels (D-0009, then D-0011),
# placement without routability mode (D-0010), at a fixed density (D-0012),
# ASAP7_USE_VT stated, and the route settings and IR-drop skip of D-0014;
# D-* and clause references are the mempool tree's.
#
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
# Run by designs/mempool-pulp/pnr/harden.sh group, which generates the tile's
# abstract first if it is missing.
GROUP_DIR := $(dir $(lastword $(MAKEFILE_LIST)))
DESIGN_DIR := $(abspath $(GROUP_DIR)/../..)
MP_SYN := $(DESIGN_DIR)/build/syn

export PLATFORM        = asap7
export DESIGN_NAME     = mp_group
export DESIGN_NICKNAME = mp_group

# mp_tile.files.f with mp_tile's RTL swapped for a port-only stub: harden.sh writes
# it with macro-sources.py (a delta from mempool's copy, TODO #148e).
export VERILOG_FILES        = $(shell cat $(DESIGN_DIR)/build/pnr/macro-src/mp_tile.files.f 2>/dev/null)
export VERILOG_INCLUDE_DIRS = $(DESIGN_DIR)/hw/rtl
export SDC_FILE      = $(abspath $(GROUP_DIR)/constraint.sdc)
export SYNTH_HDL_FRONTEND = slang
export SYNTH_HIERARCHICAL = 0

export CORNER       = TC

# ASAP7's threshold flavour, stated so the reports name it: the same as
# ../config.mk and `vt:` in designs/mempool-pulp/design.yaml, and
# scripts/design-consistency.py checks every config.mk under pnr/. RVT is the
# platform default, so stating it changes no result.
export ASAP7_USE_VT = RVT

export CORNERS      = tc bc
export TC_LIB_FILES = $(TC_NLDM_LIB_FILES) $(ADDITIONAL_LIBS)
export BC_LIB_FILES = $(BC_NLDM_LIB_FILES) $(MP_TILE_RES)/mp_tile_bc.lib $(MP_ROC_LIB)

# The tile, from its own run (../config.mk, WORK_HOME build/pnr). The group's
# WORK_HOME is the same build root, so its results sit beside the tile's
# under results/asap7/mp_group/base.
MP_TILE_RES := $(DESIGN_DIR)/build/pnr/results/asap7/mp_tile/base
# The RO cache's data array, its own SRAM macro (D-0007): views generated from
# srams.cfg here, apart from the tile's pnr/lib and pnr/lef. FakeRAM's lib is
# one corner, read in both, as the tile does with its own.
MP_ROC_LIB := $(abspath $(GROUP_DIR)/lib/fakeram7_128x512m.lib)
export ADDITIONAL_LEFS = $(MP_TILE_RES)/mp_tile.lef $(abspath $(GROUP_DIR)/lef/fakeram7_128x512m.lef)
# ORFS's generate_abstract writes one lib per corner, <macro>_<corner>.lib, when
# CORNERS is set (never <macro>_typ.lib), so each corner reads its own model.
# A delta from mempool's copy (TODO #148e).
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
# not for cells. The first guess, MP_CHAN 30 and MP_CENTER 100, did not route:
# global route stalled at about 36 000 overflow from its 15th congestion
# iteration on (job 5986674), worst in the central channel and the channels
# between the rows. D-0009 doubles both (a delta from mempool's copy, TODO
# #148e): the die grows from 1497.5 x 1457.5 to 1587.5 x 1617.5 um, +18 %.
# D-0011 takes the mempool tree's D-0044 (job 6132887 did not route either: nine
# GRT passes in 20 days, as mempool's job 6294333 plateaued at ~35k): MP_CHAN 90,
# MP_CENTER 200, and the right and top edges get their own 80 um margin, MP_IO.
# The floorplan is the mempool tree's again.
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

# The tiles are obstructed to M7 over their whole area, so the group routes in
# the channels on M2-M7 and over the tiles on M8-M9.
export MIN_ROUTING_LAYER = M2
export MAX_ROUTING_LAYER = M9

# The platform's standard-cell grid without its macro grids, as XSTop's: the
# tile's VDD/VSS are M6 straps under an abstract that obstructs M1-M7, which
# the default macro grid cannot reach (PDN-0006). The tiles' grids are not
# tied to the group's here; power analysis reads activity, not IR drop, and
# the gap is #141f's to close before the group is signed off.
export PDN_TCL = $(abspath $(GROUP_DIR)/pdn.tcl)
# D-0014 item 3 (a delta from mempool's copy, TODO #148e): that gap makes
# PSM's connectivity check fail on every tile (PSM-0069), so the final report
# skips IR drop instead of stopping there. Empty, not unset: the platform's
# `?=` default would otherwise fill them in.
export PWR_NETS_VOLTAGES =
export GND_NETS_VOLTAGES =

# D-0012 (a delta from mempool's copy, TODO #148e): a fixed density, not the
# lower bound plus an addon. The addon gave 0.19 over a die that is 92 % free,
# so the glue spread over every channel and its wires crossed the tiles (job
# 6544366: 2.6 M overflow at congestion iteration 0). Probed at 0.19/0.28/0.35/
# 0.42/0.50/0.65 (2.63/0.40/0.56/0.69/0.80/0.94 M): tighter fills the central
# channel; 0.28 has 75 % more wire and larger worst gcells, the fallback.
export PLACE_DENSITY = 0.35
# D-0010 (P-0010, a delta from mempool's copy, TODO #148e): global placement
# without routability mode. On D-0009's floorplan it never reached its target
# (congestion >= 1.18 over 33 rounds), gave up, and the restored snapshot then
# diverged (HPWL x12, overflow flat at 0.33 for 23 h, job 6088391). Timing-driven
# placement stays; congestion is left to global route to judge.
export GPL_ROUTABILITY_DRIVEN = 0
export TNS_END_PERCENT        = 100
export SLEW_MARGIN = 20
export CAP_MARGIN  = 20

# D-0014 item 2 (a delta from mempool's copy, TODO #148e): the settings the
# group routed with (DRT 0 violations, 2026-12-17), kept here so that
# harden.sh group repeats that run, not only its command line. No repair
# after global route (D-0009); global route may end with overflow, left to
# detailed route, and the clock nets lose their non-default rule first, so
# FastRoute's relax-one-net-and-restart loop cannot hold it for days (D-0013
# item 6: the flat route spent seven days in it).
export SKIP_INCREMENTAL_REPAIR = 1
export GLOBAL_ROUTE_ARGS    = -congestion_iterations 30 -congestion_report_iter_step 5 -verbose -allow_congestion
export PRE_GLOBAL_ROUTE_TCL = $(abspath $(GROUP_DIR)/grt-allow-congestion.tcl)
