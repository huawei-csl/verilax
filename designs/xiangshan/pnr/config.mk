# XiangShan Kunminghu, MinimalConfig, XSTop -- RTL->GDS on ASAP7 (TODO #120).
#
# The RTL is the elaboration of the vendored Chisel (hw/elaborate.sh); its
# memories are bound as FakeRAM2.0 macros (hw/syn/gen_sources.py, D-0008); the
# synth stage regenerates both before ORFS reads this file
# (hw/syn/gen-sources.sh). Modeled on designs/cva6-ara/pnr/config.mk, the
# nearest precedent: a vendored CPU through ORFS's native slang front-end, with
# macros auto-blackboxed from ADDITIONAL_LIBS.

export PLATFORM        = asap7

# TT, as cva6-ara: the corner NDF D-0009/D-0012 time this design at, and the one
# the generated macro views are characterised at (tt_1.0_25.0, D-0008). CORNER is
# what the single-corner consumers read: yosys maps against LIB_FILES, and
# PWR_NETS_VOLTAGES against VOLTAGE.
export CORNER          = TC

# ASAP7's threshold flavour, stated rather than left to the platform default
# so that pnr.sh records it as this file's choice and the reports name it.
# This is what synth reads too, through ORFS's front-end. It must agree with
# `vt:` in designs/xiangshan/design.yaml, which the scripts that read the
# manifest use (scripts/design-consistency.py checks the pair). RVT is the
# platform default, so stating it changes no result.
export ASAP7_USE_VT    = RVT

# THE SECOND CORNER, WHICH IS WHAT HOLD IS READ AT (D-0013), as fir and cva6-ara.
# fir's config explains the mechanism: read_liberty.tcl defines one STA corner per
# CORNERS entry and reads <UPPER>_LIB_FILES into each, so max analysis reports setup
# at tc and min analysis reports hold at bc, and every repair_timing repairs each
# against the corner that bounds it. Until this line hold was read at TT only.
#
# The macros. FakeRAM2.0 writes a TT view and nothing else, so the bc corner reads
# views/lib_ff/, which hw/syn/derate-views-ff.py derives from views/lib/ on every
# synth (gen-sources.sh) by cva6-ara's derivation: clk->q, output transition and
# setup x0.72, hold kept at TT's 50 ps. It lives outside views/lib/ so
# ADDITIONAL_LIBS, which yosys and the single-corner LIB_FILES read, stays TT. A
# build root whose views predate the derivation has views/lib/ without lib_ff/, and
# the bc corner would then time every macro arc at nothing; XS_FF_GUARD stops make
# instead, naming the one command that fixes it. Every alias is `=` (lazy): the
# platform is included after this file, and the views exist only once synth ran.
#
# Not bought: one RC corner still serves both, and there is no SS view, so setup is
# read at TT as before. The block configs (pnr/<Block>/config.mk) carry the same
# lines; XSTop/config.mk inherits these and reads the blocks' own bc abstracts.
XS_TT_MACRO_LIBS = $(sort $(wildcard $(XS_WORK)/views/lib/*.lib))
XS_FF_MACRO_LIBS = $(sort $(wildcard $(XS_WORK)/views/lib_ff/*.lib))
XS_FF_GUARD      = $(if $(filter-out $(notdir $(XS_FF_MACRO_LIBS)),$(notdir $(XS_TT_MACRO_LIBS))),$(error \
    xiangshan: $(XS_WORK)/views/lib has macro views with no FF twin in lib_ff, so the bc \
    corner cannot time them -- run designs/xiangshan/hw/syn/derate-views-ff.py $(XS_WORK)))
export CORNERS         = tc bc
export TC_LIB_FILES    = $(TC_NLDM_LIB_FILES) $(ADDITIONAL_LIBS)
export BC_LIB_FILES    = $(BC_NLDM_LIB_FILES) $(XS_FF_MACRO_LIBS)$(XS_FF_GUARD)

export DESIGN_NAME     = XSTop
export DESIGN_NICKNAME = xiangshan

# --- inputs ------------------------------------------------------------------
# Written by hw/syn/gen-sources.sh under the build root before ORFS parses this
# file; real paths, one per line, as ORFS lists them as make prerequisites.
DESIGN_DIR := $(dir $(lastword $(MAKEFILE_LIST)))..
XS_WORK := $(abspath $(DESIGN_DIR)/build/syn)
export VERILOG_FILES        = $(shell cat $(XS_WORK)/xstop.files.f 2>/dev/null)
export VERILOG_DEFINES      = $(shell cat $(XS_WORK)/xstop.defines.f 2>/dev/null)
export VERILOG_INCLUDE_DIRS = $(shell cat $(XS_WORK)/xstop.incdirs.f 2>/dev/null)
export SDC_FILE        = $(abspath $(DESIGN_DIR)/pnr/constraint.sdc)

export SYNTH_HDL_FRONTEND = slang
export SYNTH_SLANG_ARGS   = --error-limit=0

# The macro views, generated per run from the elaboration's own memory list.
export ADDITIONAL_LEFS = $(sort $(wildcard $(XS_WORK)/views/lef/*.lef))
export ADDITIONAL_LIBS = $(sort $(wildcard $(XS_WORK)/views/lib/*.lib))

# --- synthesis -----------------------------------------------------------------
# HIERARCHICAL, unlike cva6-ara. 2.1 M lines of elaborated SystemVerilog is
# several times that design, whose FLAT synthesis already needed -noshare to
# stay under this host's memory. Keeping modules above SYNTH_MINIMUM_KEEP_SIZE
# (NAND2 equivalents) gives abc one module at a time instead of the whole core.
export SYNTH_HIERARCHICAL     = 1
export SYNTH_MINIMUM_KEEP_SIZE = 20000
export SYNTH_ARGS             = -noshare

# Memories left as flops (D-0008: below the macro threshold). The largest is
# ram_15x422, 6,330 bits. The large combinational-read memories are stubbed
# (D-0010): the first synthesis, with them as flops, ran 8.6 h and reached a
# 44 GiB anonymous peak on the 65540x21 AXI4UserYanker queue before it had to
# be stopped (#120j). The guard sits just above the largest inferred memory, so
# a memory that should have been a macro or a stub is refused, not mapped.
#
# That largest one is not storage: TLToAXI4 on the peripheral bus carries a
# 32768 x 7 CONSTANT table (`wire [32767:0][6:0] _GEN = {...}`, a source-ID
# map sized by the same oversized TileLink source space as the yanker queues),
# which yosys turns into a ROM: 229,376 bits. At 8192 the second synthesis
# refused it after 3.4 h (#120l). It becomes decode logic, not flip-flops, so
# it is allowed rather than stubbed.
export SYNTH_MEMORY_MAX_BITS = 262144

# --- floorplan + macro placement ------------------------------------------------
export CORE_UTILIZATION       = 40
export CORE_ASPECT_RATIO      = 1
export CORE_MARGIN            = 4
export PLACE_DENSITY_LB_ADDON = 0.20
export MACRO_PLACE_HALO       = 10 10
export MACRO_PLACE_CHANNEL    = 12 12

export HAS_IO_CONSTRAINTS    = 1
export PLACE_PINS_ARGS       = -exclude left:* -exclude right:*
export CTS_BUF_CELL          = BUFx8_ASAP7_75t_R
export TNS_END_PERCENT       = 100
