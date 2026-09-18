# ORFS design config for fir6_top (fir) — ASAP7.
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
# designs/fir/design.yaml's `vt:` says the same thing to hdl/scripts/synth.sh.
# Both exist because the two legs read different libraries otherwise, and a
# synthesis number measured against a library P&R did not use is worse than no
# number at all.
export ASAP7_USE_VT           = SLVT

# Floorplan. 45 % is a starting point, not a result: the right utilisation is
# whatever routes, and finding it is part of the first run rather than something to
# assert up front. Raise it once a run completes and reports slack to spare.
export CORE_UTILIZATION       = 45
export CORE_ASPECT_RATIO      = 1
export CORE_MARGIN            = 2
export PLACE_DENSITY          ?= 0.60
