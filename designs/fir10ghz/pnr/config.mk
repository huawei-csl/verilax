# ORFS design config for fir6_top (fir10ghz) — ASAP7.
#
# Read by hdl/scripts/pnr.sh, which runs the vendored flow with WORK_HOME pointed
# at the design's own build root so toolchains/openroad stays clean (TODO #15).
#
# VERILOG_FILES is the netlist hdl/scripts/gen-rtl.sh emits, NOT synth.sh's mapped
# one: ORFS runs its own yosys and needs to do its own tie-cell and dont-use
# handling to hand a legal netlist to placement. synth.sh remains the measurement
# path, checked against this same RTL by hdl/scripts/lec.sh.

export PLATFORM               = asap7
export DESIGN_NAME            = fir6_top
export DESIGN_NICKNAME        = fir6_top

export VERILOG_FILES          = $(WORK_HOME)/../fir6_top.v
export SDC_FILE               = $(dir $(DESIGN_CONFIG))constraint.sdc

# ASAP7's threshold flavour. NDF CON-TECH-001 names SLVT and every timing and
# area figure the tree states is against it; the platform defaults to RVT, which
# misses CON-TIME-001's 500 ps by 239 ps. D-0009 is the decision and names the
# cost (leakage, which nothing here measures — Q-010).
#
# designs/fir10ghz/design.yaml's `vt:` says the same thing to hdl/scripts/synth.sh.
# Both exist because the two legs read different libraries otherwise, and a
# synthesis number measured against a library P&R did not use is worse than no
# number at all.
export ASAP7_USE_VT           = SLVT

# ASAP7's PVT corner, and it is NDF CON-TECH-001 rather than a tuning knob.
#
# ORFS labels its corners BC/TC/WC and the vendored asap7 platform defaults to
# `CORNER ?= BC` (flow/platforms/asap7/config.mk). BC is the *FF* liberty --
# PVT_0P77V_0C, the FAST corner. Left at that default this design placed, sized,
# built its clock tree, repaired setup and repaired hold all against a fast
# library, and every timing figure it reported was optimistic by that much. The
# 2026-09-18 closing run did exactly that: 950 `_FF_` liberty reads in
# <build>/pnr/logs, none at TT, and 6_report.log's `Supply voltage 7.70e-01 V`.
#
# TC is the TT liberty, PVT_0P7V_25C, which is the corner NDF CON-TECH-001 states as
# a MUST -- "corner TT, nominal voltage and temperature" -- and against which
# every timing and area figure in that tree is read. hdl/scripts/synth.sh and
# hdl/scripts/power.sh already default to TT; this is the leg that did not.
#
# It is set HERE, not in the platform, because flow/Makefile includes the design
# config at :89 and only reaches the platform's `?=` at :154 via variables.mk, so
# a plain `=` here wins. hdl/scripts/pnr.sh resolves the value back out of make
# and says which corner a run is at, so a design that omits this line cannot
# inherit BC in silence.
#
# Hold is the one thing TT is the wrong corner for. That wants a second corner
# beside this one (ORFS `CORNERS` -> define_corners), not a different single one,
# and nothing here does it yet -- Q-010 is where that gap is held.
export CORNER                 = TC

# ── AND THE SECOND CORNER, WHICH IS WHAT HOLD IS ANALYSED AT ───────────
# `CORNER` above picks ONE library, and one library cannot answer both timing
# questions: setup is worst where the silicon is slow and hold is worst where it
# is fast. A single-corner run therefore gets one of the two right by accident.
# Until this line the flow ran entirely at BC/FF, so hold was incidentally right
# and setup was wrong; setting CORNER=TC alone would have traded that the other
# way round, which is why these arrive together.
#
# `CORNERS` is ORFS's own multi-corner mechanism: flow/scripts/read_liberty.tcl
# calls `define_corners` with this list and then reads <UPPER>_LIB_FILES per
# corner, and load.tcl sources it, so every OpenROAD stage sees both. The aliases
# below exist because the asap7 platform names its sets TC_NLDM_LIB_FILES /
# BC_NLDM_LIB_FILES and read_liberty.tcl looks for TC_LIB_FILES / BC_LIB_FILES.
# They are `=` (lazy) on purpose -- the platform is included AFTER this file, so
# the right-hand side must not be expanded until use.
#
# What this buys, and it is not a setting but the semantics of the STA: OpenSTA's
# max analysis reports the worst setup across every defined corner (tc, the slow
# one) and its min analysis the worst hold (bc, the fast one). `repair_timing`
# in 4_1_cts and 5_1_grt then repairs each against the corner that actually
# bounds it, and report_metrics.tcl's `endpoint_violation_count max|min` counts
# them the same way. Nothing here selects which corner fixes what; declaring both
# is what makes the question well posed.
#
# CORNER stays TC because it is what the SINGLE-corner consumers read: yosys maps
# against LIB_FILES and DFF_LIB_FILE, and PWR_NETS_VOLTAGES against VOLTAGE.
# Synthesis at the typical corner is what NDF CON-TECH-001 asks for.
#
# What this does NOT buy: parasitics are still extracted at one RC corner
# (flow/scripts/final_report.tcl defines process corner `X` alone) and the
# platform's setRC.tcl states one set of layer RC, so both timing corners are
# read against the same wire model. That is a real remaining approximation and
# Q-010 holds it.
#
# TT decides setup and FF hold: those two are what OpenSTA analyses and
# repair_timing repairs against. The slow corner (SS, 0.63 V, 100 C) is
# REPORTED beside them, never optimised against: REPORT_CORNERS (read by
# hdl/scripts/pnr.sh alone, not by ORFS) adds it to the per-corner STA of the
# finished layout, and pnr.txt carries its slack as setup_slack_ns_ss.
export CORNERS                = tc bc
export TC_LIB_FILES           = $(TC_NLDM_LIB_FILES)
export BC_LIB_FILES           = $(BC_NLDM_LIB_FILES)
export WC_LIB_FILES           = $(WC_NLDM_LIB_FILES)
export REPORT_CORNERS         = wc

# Floorplan. 45 % is a starting point, not a result: the right utilisation is
# whatever routes, and finding it is part of the first run rather than something to
# assert up front. Raise it once a run completes and reports slack to spare.
export CORE_UTILIZATION       = 45
export CORE_ASPECT_RATIO      = 1
export CORE_MARGIN            = 2
#
# Placement density 0.85 since 2026-11-13 (TODO #160, D-0032): on the netlist
# with `c_shift` registered, 113 ps at D-0025's margin of 10 missed by 0.8-4.5 ps
# at every density from 0.60 to 0.80 and closed at 0.85 (+0.86 ps, hold +13, no
# DRC or DRV). The densities scatter by several picoseconds; it is the one that
# closes, not a trend, and runs at one setting and one core count repeat exactly.
export PLACE_DENSITY          ?= 0.85

# The power grid: the platform's, with the M5/M6 straps at a 3.6 µm pitch rather
# than 5.4 µm (D-0035). The platform's grid let the static IR drop reach 5.11 %
# of VDD at 113 ps, over CON-IR-001's 5 %; this one reads 2.93 %, at no
# measurable cost in slack or area (experiments/pdn-straps).
export PDN_TCL                = $(dir $(DESIGN_CONFIG))pdn.tcl

# ── THE SIX ENABLE COPIES AND THE SIX SAMPLE REGISTERS, KEPT (D-0019, D-0021) ──
# SampleReg is the same case: each cell's own register of x_data (D-0021).
# Each MacCell registers its own copy of the accumulator enable in an
# `AccEnReg` instance, so that one flop does not drive all 199 pair enable
# muxes. Six flip-flops with the same input are one flip-flop to yosys, whose
# opt_merge folds them back together once the design is flattened; keeping the
# module's hierarchy (ORFS's SYNTH_KEEP_MODULES -> keep_hierarchy) stops that,
# and OpenROAD links the netlist flat afterwards. The names are the emitted
# modules', which pyCircuit 6 spells `ac_<file>_<Module>`. tests/test_params.py
# checks that this line is here.
#
# A `--hdl spire` run (FLOW_HDL=spire, the design's rtl-spire: block) has none of
# these modules: Spire emits one flat module and marks the same registers
# `(* keep *)` instead, which yosys carries onto each flip-flop (hw-spire/,
# TODO #168g). ORFS's `select -module` stops on a module that does not exist,
# so that run names none.
ifneq ($(FLOW_HDL),spire)
export SYNTH_KEEP_MODULES     = ac_mac_cell_AccEnReg ac_mac_cell_SampleReg ac_mac_cell_BitReg
endif

# ── REPAIR AIMS 10 PS PAST ZERO (D-0025) ─────────────────────────────────
# ORFS's repair_timing (after CTS and after global route) stops at zero slack
# by default. At 166.7 ps two paths sit within a few picoseconds of the period,
# the `rst` port's tree and the accumulator pair, and each moved 3-5 ps from
# route to route (I4a-I7); with repair asked for +10 ps the `rst` port closes
# by +5-6 ps where it missed by 1-4 (I8b-I8f). It is a target for the repair,
# not for the sign-off: every slack this design reports is against the SDC as
# written.
export SETUP_SLACK_MARGIN     = 10

# ── NO FULL-ADDER CELLS (D-0025) ─────────────────────────────────────────
# The platform sets ADDER_MAP_FILE, and ORFS's synthesis then runs yosys's
# extract_fa and maps every 3:2 compressor of this tree onto ASAP7's FAx1, a
# weak cell (35-44 ps a layer here). Left empty, the XOR3/majority logic goes
# to ABC like the rest and is mapped against the period: the accumulator pair,
# two layers and the enable gate, went from -1.81 to +16.52 ps at 166.7 ps,
# for ~45 um^2 (I8g, I8). The arithmetic is the RTL's either way; lec and
# conform-synth / conform-pnr check the mapped and routed netlists against it.
export ADDER_MAP_FILE         =
