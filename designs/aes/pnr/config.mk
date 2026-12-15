# ORFS configuration for the AES-128 encryption accelerator.
#
# The netlist is the one `gen-rtl.sh` emits into the design's build root; the
# SDC is beside this file and states the clock (CON-TIME-001, D-0005).
#
# The threshold flavour is RVT, ASAP7's default, named here and as `vt:` in
# designs/aes/design.yaml so synthesis and P&R measure against one library
# (scripts/design-consistency.py checks the pair). CON-TECH-001 asks that the
# flavour be named beside every figure; which flavour the requirement is stated
# against is Q-001's, and RVT is what is measured until it closes.
export PLATFORM               = asap7
export DESIGN_NAME            = aes128_top
export DESIGN_NICKNAME        = aes128_top
export VERILOG_FILES          = $(WORK_HOME)/../aes128_top.v
export SDC_FILE               = $(dir $(DESIGN_CONFIG))constraint.sdc
# Setup is mapped, placed and repaired at TT; FF is the hold corner only
# (scripts/tests/test_pnr_corner.py — the platform's default is BC).
export CORNER                 = TC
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

export ASAP7_USE_VT           = RVT

export CORE_UTILIZATION       = 45
export CORE_ASPECT_RATIO      = 1
export CORE_MARGIN            = 2
# 0.58, not 0.60: with the derived tech LEF below the 0.60 route closed at
# -7.6 ps, inside the spread of the tool's own noise (two name-permuted samples
# of that recipe gave +8 and +25 ps). At util 45, 0.55/0.58/0.62/0.65 gave
# +28/+38/+5/+17 ps and 0.58 and 0.55 had no KLayout violation in this design's
# cells; util 50 closed (+15 ps) but added 19 (GATE.S.1, M4.W.5, M4.S.5).
# Single runs each: the margin is not known to be outside the noise floor.
export PLACE_DENSITY          ?= 0.58

# ── REPAIR AIMS PAST ZERO ──────────────────────────────────────────────
# ORFS's repair_timing (after CTS and after global route) stops at zero slack
# by default, and routing then costs this design tens of picoseconds: at a
# 600 ps target the CTS-stage worst path was 613 ps and the routed one 652 ps.
# A tighter target alone does not help either, because the 380 ps run reached
# 597 ps and no further. So repair aims 100 ps past zero, every violating path
# included. It is a target for the repair, not for the sign-off: every slack
# this design reports is against the SDC as written (D-0005). Leaving slew and
# capacitance headroom as well (SLEW_MARGIN, CAP_MARGIN 20) was tried and
# changed no result at 620 or 640 ps, so it is not set.
export SETUP_SLACK_MARGIN     = 100
export TNS_END_PERCENT        = 100

# ── THE ROUTER IS TOLD THE RULES THE SIGNOFF DECK CHECKS ───────────────
# The same derived tech LEF fir routes against (designs/fir/pnr/config.mk;
# hdl/scripts/asap7-drc-lef.py's docstring has each rule and what it costs).
# With ORFS's stock asap7 tech LEF TritonRoute reported 0 violations on the
# 660 ps layout and KLayout's deck found 1 238 in this design's own cells, the
# families fir had: 708 x M4.S.5 and 8 x M5.S.5 (a wire overlapping a
# neighbour's on the adjacent track by 1 nm against 44), 352 x M1.S.2 and
# 111 x M1.S.6 (a VIA12 at a cell pin's edge), 42 x V1.S.4 (two V1 diagonal on
# the 36 nm grid). Routed against fir's LEF, 54 were left, all M1 at the pins of
# AO31x2, AOI211x1 and OR2x6 (an 11 nm step where fir's was 9), and the script's
# M1 minimum step went from 10 to 12 nm for both designs; then none. `override` because the platform assigns TECH_LEF with a
# plain `=` after this file; the copy is written under WORK_HOME only when its
# content changes, and the vendored platform is not edited.
ASAP7_DRC_LEF_SRC := $(or $(FLOW_HOME),$(abspath $(dir $(firstword $(MAKEFILE_LIST)))))/platforms/asap7/lef/asap7_tech_1x_201209.lef
ASAP7_DRC_LEF := $(shell python3 $(dir $(DESIGN_CONFIG))../../../hdl/scripts/asap7-drc-lef.py \
                   $(ASAP7_DRC_LEF_SRC) $(or $(WORK_HOME),.)/asap7_tech_drc.lef)
ifeq ($(ASAP7_DRC_LEF),)
  $(error hdl/scripts/asap7-drc-lef.py could not derive the tech LEF from $(ASAP7_DRC_LEF_SRC))
endif
override export TECH_LEF = $(ASAP7_DRC_LEF)
