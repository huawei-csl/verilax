# ORFS design config for fir6_top (fir10ghz) on firn7p5t, Firn's platform — the
# second-pdk experiment's, never the design's (designs/fir10ghz/pnr/config.mk is
# that, and CON-TECH-001 pins ASAP7).
#
# Firn is our own predictive 7 nm PDK, an ASAP7 twin with its own device cards,
# cells and Liberty. It is not public yet, so it is not in this repository: run.sh
# reads the platform from a host-local clone, $FIRN_ROOT/stage5/platform/firn7p5t
# (set FIRN_ROOT in hdl/scripts/local.env), through ORFS's PLATFORM_HOME, and
# records the clone's commit beside the results.
#
# It is the design's config.mk with everything ASAP7-only replaced by Firn's
# equivalent and nothing else changed, as nangate45.mk is:
#
#   kept      utilisation 45 %, aspect 1, margin 2 um, PLACE_DENSITY 0.85,
#             SYNTH_KEEP_MODULES (D-0019, D-0021)
#   mapped    ASAP7_USE_VT = SLVT -> VT_LIST = SLVT, the same threshold flavour
#             (Firn's cells carry _firn_SL as ASAP7's carry _SL)
#   chosen    LIB_MODEL = NLDM — Firn's platform refuses to run without one; NLDM
#             is what the ASAP7 arm reads (TC_NLDM_LIB_FILES) and Firn's own
#             baseline
#   dropped   CORNER / CORNERS: Firn's default is its single typ corner (TT
#             0.70 V / 25 C) for setup and hold alike, as nangate45 has one
#   scaled    SETUP_SLACK_MARGIN, D-0025's 10 ps: run.sh passes it in ns, scaled
#             by the same factor as the period
#   per arm   ADDER_MAP_FILE: run.sh passes Firn's cells_adders_SL.v (FAx1_firn /
#             HAx1_firn) for the `fa` arm and nothing for the `nofa` arm
#
# What the platform itself sets and nangate45/ASAP7 do not: SKIP_ANTENNA_REPAIR
# (Firn has no diode cell). VERILOG_FILES and SDC_FILE come from run.sh.

export PLATFORM               = firn7p5t
export DESIGN_NAME            = fir6_top
export DESIGN_NICKNAME        = fir6_top

export VT_LIST                = SLVT
export LIB_MODEL              = NLDM

export CORE_UTILIZATION       = 45
export CORE_ASPECT_RATIO      = 1
export CORE_MARGIN            = 2
export PLACE_DENSITY          ?= 0.85

export SYNTH_KEEP_MODULES     = ac_mac_cell_AccEnReg ac_mac_cell_SampleReg ac_mac_cell_BitReg
