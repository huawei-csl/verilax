# ORFS design config for fir6_top (fir10ghz) on nangate45 — the second-pdk
# experiment's, never the design's (designs/fir10ghz/pnr/config.mk is that, and
# CON-TECH-001 pins ASAP7).
#
# It is the design's config.mk with everything ASAP7-only taken out and nothing
# else changed, so a difference between the two platforms is the platform's:
#
#   kept      utilisation 45 %, aspect 1, margin 2 um, PLACE_DENSITY 0.85,
#             SYNTH_KEEP_MODULES (the enable copies and sample registers, D-0019,
#             D-0021) — none of them names a cell or a unit
#   scaled    SETUP_SLACK_MARGIN, D-0025's 10 ps: run.sh passes it on the command
#             line in nangate45's unit (ns), scaled by the same factor as the period
#   dropped   ASAP7_USE_VT, CORNER, CORNERS and the TC/BC aliases — nangate45 ships
#             one typical library and no threshold flavours, so it has one corner
#             for setup and hold alike
#   per arm   ADDER_MAP_FILE: run.sh passes the platform's own cells_adders.v
#             (FA_X1 / HA_X1) for the `fa` arm and nothing for the `nofa` arm,
#             which is D-0025's choice
#
# VERILOG_FILES and SDC_FILE also come from run.sh: a scrambled netlist per seed,
# and the design's SDC converted to ns.

export PLATFORM               = nangate45
export DESIGN_NAME            = fir6_top
export DESIGN_NICKNAME        = fir6_top

export CORE_UTILIZATION       = 45
export CORE_ASPECT_RATIO      = 1
export CORE_MARGIN            = 2
export PLACE_DENSITY          ?= 0.85

export SYNTH_KEEP_MODULES     = ac_mac_cell_AccEnReg ac_mac_cell_SampleReg ac_mac_cell_BitReg
