# XiangShan Kunminghu, MinimalConfig, XSTop -- RTL->GDS on ASAP7 (TODO #120).
#
# The RTL is the elaboration of the vendored Chisel (hw/elaborate.sh); its
# memories are bound as FakeRAM2.0 macros (hw/syn/gen_sources.py, D-0008); the
# synth stage regenerates both before ORFS reads this file
# (hw/syn/gen-sources.sh). Modeled on designs/cva6-ara/pnr/config.mk, the
# nearest precedent: a vendored CPU through ORFS's native slang front-end, with
# macros auto-blackboxed from ADDITIONAL_LIBS.

export PLATFORM        = asap7

# TT, as cva6-ara: the generated macro views are characterised at
# tt_1.0_25.0 only, so a second corner would leave every macro without liberty.
export CORNER          = TC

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
