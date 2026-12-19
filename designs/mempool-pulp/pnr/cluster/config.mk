# COPIED from designs/mempool/pnr/ at 3adf0e1 (TODO #148e), paths renamed and
# nothing else changed but the per-corner abstract libs (_tc/_bc, not _typ),
# ASAP7_USE_VT stated and IR drop skipped (D-0014);
# D-* and clause references are the mempool tree's.
#
# MemPool's cluster, assembled over four hardened groups (TODO #141f, D-0031).
#
# CON-FLOW-001: the four groups integrated into the cluster as hard macros.
# ../group/config.mk builds one group over sixteen tile abstracts; this file
# is the cluster around four of the group's abstracts: the cluster's DMA
# (frontend and distributor) and the wires between the groups. Those are
# wires only at this level: each link leaves its group through a boundary
# register (mp_group.sv's i_req_reg/i_rsp_reg) and enters the far group
# straight to its tiles, so a link's path is one register in one group to the
# tiles' crossbars in another, across the channel (mempool_cluster.sv,
# ICN-DIR-001). Synth blackboxes mp_group from its
# liberty view, as the group blackboxes mp_tile, so the cluster's netlist is
# that glue alone. One abstract serves all four groups: group_id_i is a port.
#
# The abstract is listed by hand, where the group's run wrote it, rather than
# through ORFS's BLOCKS, for the group's reason (../group/config.mk).
#
# Run by designs/mempool-pulp/pnr/harden.sh cluster, which needs the group's
# abstract (harden.sh group) and stops without it.
CLUSTER_DIR := $(dir $(lastword $(MAKEFILE_LIST)))
DESIGN_DIR := $(abspath $(CLUSTER_DIR)/../..)
MP_SYN := $(DESIGN_DIR)/build/syn

export PLATFORM        = asap7
export DESIGN_NAME     = mempool_cluster
export DESIGN_NICKNAME = mempool_cluster

# mp_tile.files.f with mp_group's RTL swapped for a port-only stub: harden.sh writes
# it with macro-sources.py (a delta from mempool's copy, TODO #148e).
export VERILOG_FILES        = $(shell cat $(DESIGN_DIR)/build/pnr/macro-src/mp_group.files.f 2>/dev/null)
export VERILOG_INCLUDE_DIRS = $(DESIGN_DIR)/hw/rtl
export SDC_FILE      = $(abspath $(CLUSTER_DIR)/constraint.sdc)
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
export BC_LIB_FILES = $(BC_NLDM_LIB_FILES) $(MP_GROUP_RES)/mp_group_bc.lib

# The group, from its own run (../group/config.mk, WORK_HOME build/pnr). Its
# 6_final.gds already carries the sixteen tiles' GDS, merged at its finish.
MP_GROUP_RES := $(DESIGN_DIR)/build/pnr/results/asap7/mp_group/base
export ADDITIONAL_LEFS = $(MP_GROUP_RES)/mp_group.lef
# ORFS's generate_abstract writes one lib per corner, <macro>_<corner>.lib, when
# CORNERS is set (never <macro>_typ.lib), so each corner reads its own model.
# A delta from mempool's copy (TODO #148e).
export ADDITIONAL_LIBS = $(MP_GROUP_RES)/mp_group_tc.lib
export ADDITIONAL_GDS  = $(MP_GROUP_RES)/6_final.gds

# --- floorplan ---------------------------------------------------------------
# CON-FLOOR-001's cluster (Fig. 11): the four groups 2x2 with routing channels
# between them. Group g sits at column g & 1 and row g >> 1, so the group it
# reaches east (g ^ 1), north (g ^ 2) and north-east (g ^ 3) is its
# neighbour in that direction, and each is mirrored so that the edge
# ../group/io.tcl gives a direction faces the group it reaches
# (macro-placement.tcl). The die is sized from the group's abstract:
#
#   MP_CCHAN   the channel between the columns and between the rows: the
#              east and north links cross it, the north-east links run along
#              it to the diagonal group, and the DMA sits in it
#   MP_EDGE    the margin on the outer sides, where the AXI ports leave
#
# MP_CCHAN is a first guess from the wires that run along a channel: the
# north-east requests, 2 x 2 x 16 x (ReqW 68 + 2) = 4480 in the vertical one,
# on M3/M5/M7/M9 at about half their tracks, are some 120 um. The first
# floorplan measures it.
export MP_CCHAN ?= 150
export MP_EDGE  ?= 20
MP_GROUP_W := $(shell awk '/^ *SIZE/ { print $$2; exit }' $(MP_GROUP_RES)/mp_group.lef 2>/dev/null)
MP_GROUP_H := $(shell awk '/^ *SIZE/ { print $$4; exit }' $(MP_GROUP_RES)/mp_group.lef 2>/dev/null)
MP_DIE_W   := $(shell awk 'BEGIN { if ("$(MP_GROUP_W)" != "") print 2 * $(MP_EDGE) + 2 * $(MP_GROUP_W) + $(MP_CCHAN) }')
MP_DIE_H   := $(shell awk 'BEGIN { if ("$(MP_GROUP_H)" != "") print 2 * $(MP_EDGE) + 2 * $(MP_GROUP_H) + $(MP_CCHAN) }')
export MP_GROUP_W MP_GROUP_H
export DIE_AREA  = 0 0 $(MP_DIE_W) $(MP_DIE_H)
export CORE_AREA = 2 2 $(shell awk 'BEGIN { print $(or $(MP_DIE_W),4) - 2, $(or $(MP_DIE_H),4) - 2 }')
export MACRO_PLACEMENT_TCL = $(abspath $(CLUSTER_DIR)/macro-placement.tcl)
export MACRO_PLACE_HALO    = 4 4
export IO_CONSTRAINTS      = $(abspath $(CLUSTER_DIR)/io.tcl)

# The groups route M2-M9 over their whole area, so the cluster has only the
# channels and the margins, on the same layers.
export MIN_ROUTING_LAYER = M2
export MAX_ROUTING_LAYER = M9

# The standard-cell grid without macro grids, as the group's (pdn.tcl).
export PDN_TCL = $(abspath $(CLUSTER_DIR)/pdn.tcl)
# D-0014 item 3 (a delta from mempool's copy, TODO #148e): the groups' grids
# are not tied to this one, as the tiles' are not tied to the group's, so the
# final report skips IR drop rather than stop on PSM-0069. Empty, not unset.
export PWR_NETS_VOLTAGES =
export GND_NETS_VOLTAGES =

export PLACE_DENSITY_LB_ADDON = 0.10
export TNS_END_PERCENT        = 100
export SLEW_MARGIN = 20
export CAP_MARGIN  = 20
