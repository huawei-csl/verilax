# ORFS design config for jpegdec_top (jpegdec) — ASAP7.
#
# Read by hdl/scripts/pnr.sh, which runs the vendored flow with WORK_HOME pointed
# at the design's own build root so toolchains/openroad stays clean.
#
# VERILOG_FILES is the netlist hdl/scripts/gen-rtl.sh emits, not synth.sh's mapped
# one: ORFS runs its own yosys, with its own tie-cell and dont-use handling.
# synth.sh stays the measurement path, checked against the same RTL by lec.sh.
#
# Memories: none. Every store of this design is flip-flops (NDF D-0010) — the
# tables, the coefficient buffer and the transposition array, about 9 000 bits
# in all — because pyCircuit 6's physical RTL admits no memory macro. So there
# is no FakeRAM view and no macro placement here.

export PLATFORM               = asap7
export DESIGN_NAME            = jpegdec_top
export DESIGN_NICKNAME        = jpegdec_top

export VERILOG_FILES          = $(WORK_HOME)/../jpegdec_top.v
export SDC_FILE               = $(dir $(DESIGN_CONFIG))constraint.sdc

# CON-TECH-001: ASAP7 at the typical corner, RVT. designs/jpegdec/design.yaml's
# `vt: RVT` says the same to synth.sh and power.sh (design-consistency.py checks
# the pair). TC is the TT liberty; the platform's default BC is the fast one.
export ASAP7_USE_VT           = RVT
export CORNER                 = TC

# Setup is read at TT and hold at the fast corner: ORFS's own multi-corner
# mechanism, as designs/fir/pnr/config.mk explains in full.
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

# Floorplan: a starting point, not a result. The design is mostly flip-flops
# and their read multiplexers, with one 33-bit pass unit.
export CORE_UTILIZATION       = 45
export CORE_ASPECT_RATIO      = 1
export CORE_MARGIN            = 2
export PLACE_DENSITY          ?= 0.60

# ── SLEW HEADROOM ──────────────────────────────────────────────────────
# Measured 2026-12-09 at 2500 ps: the routed layout met setup (+146 ps) and
# hold, and left 29 pins over ASAP7's 320 ps max-slew limit, none by more than
# 10 ps — slew that repair_design had fixed to the limit exactly and routing
# then pushed past it. Repairing to 20 % inside the slew and capacitance
# limits leaves that much for routing to spend.
export SLEW_MARGIN            = 20
export CAP_MARGIN             = 20
