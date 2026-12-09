# ORFS configuration for MemPool's reduced configuration: ONE TILE, the paper's
# own (4 cores, 16 banks of 1 KiB, the L1 instruction cache), elaborated with
# the full cluster's address map (16 tiles per group, 4 groups) so that its
# remote ports carry exactly the fields they carry at the design point
# (D-0006). The group and the cluster around it are not hardened here.
#
# The RTL is hand-written SystemVerilog read by ORFS's slang front-end; the two
# SRAM geometries are FakeRAM2.0 black boxes generated from pnr/srams.cfg by
# hdl/scripts/gen-srams.sh (byte-masked, which the stock fakeram7_256x32 is not).
export PLATFORM        = asap7
export DESIGN_NAME     = mp_tile
export DESIGN_NICKNAME = mp_tile

DESIGN_DIR := $(dir $(lastword $(MAKEFILE_LIST)))..
MP_SYN := $(abspath $(DESIGN_DIR)/build/syn)

# The source set hw/syn/gen-sources.sh assembles from hw/rtl/mempool.f
# (hdl/scripts/synth.sh runs it first).
export VERILOG_FILES        = $(shell cat $(MP_SYN)/mp_tile.files.f 2>/dev/null)
export VERILOG_INCLUDE_DIRS = $(abspath $(DESIGN_DIR)/hw/rtl)
export SDC_FILE      = $(abspath $(DESIGN_DIR)/pnr/constraint.sdc)
export SYNTH_HDL_FRONTEND = slang
export SYNTH_BLACKBOXES   = fakeram7_256x32m fakeram7_64x256m

export CORNER          = TC

# ASAP7's threshold flavour, stated rather than left to the platform default
# so that pnr.sh records it as this file's choice and the reports name it.
# This is what synth reads too, through ORFS's front-end. It must agree with
# `vt:` in designs/mempool-pulp/design.yaml, which the scripts that read the
# manifest use (scripts/design-consistency.py checks the pair). RVT is the
# platform default, so stating it changes no result.
export ASAP7_USE_VT    = RVT

export CORNERS         = tc bc
export TC_LIB_FILES    = $(TC_NLDM_LIB_FILES) $(ADDITIONAL_LIBS)
export BC_LIB_FILES    = $(BC_NLDM_LIB_FILES) $(ADDITIONAL_LIBS)
export ADDITIONAL_LEFS = $(sort $(wildcard $(abspath $(DESIGN_DIR)/pnr/lef)/*.lef))
export ADDITIONAL_LIBS = $(sort $(wildcard $(abspath $(DESIGN_DIR)/pnr/lib)/*.lib))

export SYNTH_HIERARCHICAL = 0
export CORE_UTILIZATION   = 30
export CORE_ASPECT_RATIO  = 1
export CORE_MARGIN        = 4
export PLACE_DENSITY_LB_ADDON = 0.10
export MACRO_PLACE_HALO   = 4 4
export TNS_END_PERCENT    = 100

# Global routing. The first complete run (3000 ps, 40 %) placed and closed
# CTS, then global routing ended with 775 overflowed GCells, at most 4 deep,
# spread over M2-M7 (the 2200 port pins and the 17 macros' pin columns). A
# lower layer adjustment gives the global router back capacity the default
# 0.5 holds in reserve, and more congestion iterations let it rip up and
# reroute the hot spots.
export GLOBAL_ROUTE_ARGS        = -congestion_iterations 100 -congestion_report_iter_step 10 -verbose

# 100 iterations at 0.3 brought the overflow down to 398 GCells and no
# further: the hot spot is a pin-placement corner (pnr/io.tcl says which), so
# each wide port family now has an edge of its own, and the die grows from
# 40 % to 35 % utilisation for the perimeter those 2200 pins need.
export IO_CONSTRAINTS = $(abspath $(DESIGN_DIR)/pnr/io.tcl)

# Detailed routing then needed more memory than this host gives a job: at 35 %
# with layer adjustment 0.3 it started from 62 214 violations (29 k of them M2
# end-of-line keep-outs) and grew past 55 GB at eight threads and past a 44 GB
# cap at four -- the ramp does not follow the thread count. The global router
# had been allowed to pack wires the detailed router then could not place, and
# the cells sat too close for pin access. So: the default layer adjustment
# again, 30 % utilisation, and cell padding in both placements, the values
# designs/cva6-ara/pnr/config.mk uses for the same router.
export CELL_PAD_IN_SITES_GLOBAL_PLACEMENT = 3
export CELL_PAD_IN_SITES_DETAIL_PLACEMENT = 2

# The first routed GDS (2026-10-24: setup +36 ps, hold met, 0 DRC) carried 142
# max-slew violations, the worst 369 ps against the library's 320 ps -- nets
# the detailed router lengthened after the post-global-route repair had sized
# them to the limit exactly. Over-fix slew and capacitance there by a margin.
export SLEW_MARGIN = 20
export CAP_MARGIN  = 20
