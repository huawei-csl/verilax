# ORFS configuration for ringnoc, ARCH-REF-001's one-die reference instance.
#
# The netlist is the one `gen-rtl.sh` emits into the design's build root; the
# SDC is beside this file and states the clock the flow builds against (D-0008;
# CON-TIME-001 is level=tbd and Q-007 holds it).
#
# The threshold flavour is RVT, ASAP7's default, named here and as `vt:` in
# designs/ringnoc/design.yaml so synthesis and P&R measure against one library.
export PLATFORM               = asap7
export DESIGN_NAME            = ringnoc_top
export DESIGN_NICKNAME        = ringnoc_top
export VERILOG_FILES          = $(WORK_HOME)/../ringnoc_top.v
export SDC_FILE               = $(dir $(DESIGN_CONFIG))constraint.sdc
# Setup is mapped, placed and repaired at TT; FF is the hold corner only; the
# slow corner is reported beside them (hdl/scripts/pnr.sh's REPORT_CORNERS).
export CORNER                 = TC
export CORNERS                = tc bc
export TC_LIB_FILES           = $(TC_NLDM_LIB_FILES)
export BC_LIB_FILES           = $(BC_NLDM_LIB_FILES)
export WC_LIB_FILES           = $(WC_NLDM_LIB_FILES)
export REPORT_CORNERS         = wc

export ASAP7_USE_VT           = RVT

# Most of the area is flops: 80 hop registers, 24 x 8 node-interface queue
# entries and 16 x 12 bridge entries of a 524-bit flit. The 24 node interfaces
# are 25 248 signal pins, which want a die edge long enough to hold them at
# the pin layers' pitch, so utilisation is moderate.
export CORE_UTILIZATION       = 40
export CORE_ASPECT_RATIO      = 1
export CORE_MARGIN            = 2
export PLACE_DENSITY          ?= 0.55

export SETUP_SLACK_MARGIN     = 50
export TNS_END_PERCENT        = 100
