# ORFS design config for h264_top (h264) — ASAP7.
#
# Read by hdl/scripts/pnr.sh, which runs the vendored flow with WORK_HOME pointed
# at the design's own build root (designs/h264/build/spire/ for the Spire source,
# `scripts/flow.sh --design h264 --hdl spire`), so toolchains/openroad stays clean.
#
# VERILOG_FILES is the netlist hdl/scripts/gen-rtl.sh emits, not synth.sh's mapped
# one: ORFS runs its own yosys, with its own tie-cell and dont-use handling.
# synth.sh stays the measurement path, checked against the same RTL by lec.sh.

export PLATFORM               = asap7
export DESIGN_NAME            = h264_top
export DESIGN_NICKNAME        = h264_top

export VERILOG_FILES          = $(WORK_HOME)/../h264_top.v
export SDC_FILE               = $(dir $(DESIGN_CONFIG))constraint.sdc

DESIGN_DIR := $(dir $(lastword $(MAKEFILE_LIST)))..

# CON-TECH-001: ASAP7 at the typical corner, RVT. designs/h264/design.yaml's
# `vt: RVT` says the same to synth.sh and power.sh (design-consistency.py checks
# the pair). TC is the TT liberty; the platform's default BC is the fast one.
export ASAP7_USE_VT           = RVT
export CORNER                 = TC

# ── THE LINE BUFFERS (ARCH-MEM-002, D-0017) ───────────────────────────
# Five FakeRAM macros: lb_intra one fakeram7_128x256, lb_dbf three, lb_info one
# fakeram7_128x192 (pnr/srams.cfg). The emitted netlist instantiates them and
# defines none of them; ORFS reads ADDITIONAL_LIBS into LIB_FILES, and its yosys
# reads LIB_FILES as black boxes, so each instance stays one cell bound to its
# LEF at floorplan. The wildcards are pnr/lib/ and pnr/lef/ only.
export ADDITIONAL_LEFS        = $(sort $(wildcard $(abspath $(DESIGN_DIR)/pnr/lef)/*.lef))
export ADDITIONAL_LIBS        = $(sort $(wildcard $(abspath $(DESIGN_DIR)/pnr/lib)/*.lib))

# Setup at TT and hold at the fast corner, as designs/fir/pnr/config.mk explains
# in full (VER-TIME-001). The macros' views in pnr/lib/ are TT only; their bc
# views in pnr/lib_ff/ are DERIVED, as cva6-ara's are, by
#   designs/cva6-ara/hw/syn/derate-fakeram-ff.py --pnr designs/h264/pnr
# (clk->q, output transition and setup x0.72, hold kept at TT's), outside the
# pnr/lib/ wildcard that yosys and the single-corner LIB_FILES read.
#
# No slow corner is reported beside them (jpegdec's REPORT_CORNERS = wc): the
# macros have no SS view, and one made up would be the only number in it.
export CORNERS                = tc bc
export TC_LIB_FILES           = $(TC_NLDM_LIB_FILES) $(ADDITIONAL_LIBS)
export BC_LIB_FILES           = $(BC_NLDM_LIB_FILES) \
                                $(sort $(wildcard $(abspath $(DESIGN_DIR)/pnr/lib_ff)/*.lib))

# ORFS refuses any inferred memory over 4096 bits, a guard against a RAM turned
# into flip-flops by accident. The four this design does keep in flip-flops are
# its parameter sets' and dpb's token stores (ARCH-PS-002, ARCH-DPB-001): the
# largest, pps_mem, is 256 x 23 = 5 888 bits. The line buffers are macros and
# never reach this check.
export SYNTH_MEMORY_MAX_BITS  = 8192

# Floorplan: a starting point, not a result. synth.sh's hierarchical count at
# b44ba4b9 is 26 777 um2 of standard cells, 34.9 % of it sequential, and the five
# macros are 5 600 um2 more (33.25 x 33.6 um and 24.89 x 33.6 um each).
export CORE_UTILIZATION       = 40
export CORE_ASPECT_RATIO      = 1
export CORE_MARGIN            = 2
export PLACE_DENSITY          ?= 0.55

# The macros are small beside the core (one is about 1/8 of its side), so the
# platform's 10 um halo would fence off a sixth of their area again; 5 um keeps
# room for their pins' escape.
export MACRO_PLACE_HALO       = 5 5

# ── SLEW HEADROOM ──────────────────────────────────────────────────────
# jpegdec's measured reason (its config.mk): repair_design fixes slew to the
# limit exactly and routing then pushes pins past it; repairing to 20 % inside
# the slew and capacitance limits leaves that much for routing to spend.
# 20 was not enough at 3.6 ns (7bfbd92f, run status_h264_spire_clk3600ps_7bfbd92):
# routed with setup and hold met, it left 46 pins over the 320 ps max-slew limit
# (worst 374 ps, 17 % over), every one a load of one net -- a BUFx10 that
# placement's repair_design put on h264_inter's crow half adder, driving 146 of
# its ~190 loads. Detailed route lengthened it past the margin, as it did
# cva6-ara's buffered trunks (its config.mk: 40 closed them there). The limit itself is
# untouched: a violation still reports against 320 ps.
export SLEW_MARGIN            = 40
export CAP_MARGIN             = 20

# ── THE ROUTER IS TOLD THE RULES THE SIGNOFF DECK CHECKS ───────────────
# The 3.6 ns layout at 21afc360 routed with 0 TritonRoute violations and the
# split deck's metal half found 36 019 outside the power grid, mostly V1.S.4
# (26 460), M4.S.5 (4 664) and M1.S.2 (2 812): rules the vendored tech LEF does
# not state. hdl/scripts/asap7-drc-lef.py derives a copy that states V1.S.4,
# M1.S.2 and M4/M5.S.5 in a form the router checks, as fir's config.mk does (its
# block says what each rule costs); `override` because the platform assigns
# TECH_LEF after this file. Written under WORK_HOME, the platform untouched.
ASAP7_DRC_LEF_SRC := $(or $(FLOW_HOME),$(abspath $(dir $(firstword $(MAKEFILE_LIST)))))/platforms/asap7/lef/asap7_tech_1x_201209.lef
ASAP7_DRC_LEF := $(shell python3 $(dir $(DESIGN_CONFIG))../../../hdl/scripts/asap7-drc-lef.py \
                   $(ASAP7_DRC_LEF_SRC) $(or $(WORK_HOME),.)/asap7_tech_drc.lef)
ifeq ($(ASAP7_DRC_LEF),)
  $(error hdl/scripts/asap7-drc-lef.py could not derive the tech LEF from $(ASAP7_DRC_LEF_SRC))
endif
override export TECH_LEF = $(ASAP7_DRC_LEF)

# ── THE POWER GRID: M5/M6 STRAPS AT 3.6 um ─────────────────────────────
# On the platform's grid (straps at 5.4 um) the 3.6 ns layout's static IR drop
# was 5.14 % of VDD, over CON-IR-001's 5 % (P-0033), and 2.5 ns draws more.
# pnr/pdn.tcl is the platform's grid with the M5/M6 pitch at 3.6 um and nothing
# else changed, fir10ghz's fix for the same miss (its D-0035: 5.11 % -> 2.93 %,
# slack and area unchanged within its floor).
export PDN_TCL                = $(dir $(DESIGN_CONFIG))pdn.tcl
