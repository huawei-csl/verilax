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
export PLACE_DENSITY          ?= 0.60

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
