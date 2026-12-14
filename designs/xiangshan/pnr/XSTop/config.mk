# XiangShan XSTop assembled over its eight hardened blocks (TODO #120o, #120r, D-0011).
#
# ../config.mk is the flat XSTop, which flow.sh's `synth` stage still reads;
# this file is that one plus the block abstracts, so the flat synth is left
# as it was.
#
# The assembly is its own FLOW_VARIANT (#144e). It shares the flat run's
# DESIGN_NICKNAME, so under `base` its 1_synth (the glue alone) and every later
# result would overwrite the flat run's in build/pnr/*/asap7/xiangshan/base, and
# the fetch in offload-route.sh would move the flat run aside. Its results are
# build/pnr/*/asap7/xiangshan/assembly.
#
# That is also why this is not ORFS's BLOCKS: BLOCKS looks for the abstracts
# under the top's own FLOW_VARIANT (<nickname>_<Block>/assembly), and the block
# chains wrote them to base. It would also make every abstract a prerequisite of
# synth, and build a missing one by running that block's whole flow on the host.
# So the abstracts are listed here by hand, where the block chains wrote them,
# under the same build root: build/pnr/results/asap7/xiangshan_<Block>/base/
# <Block>.lef, <Block>_typ.lib (or _tc.lib and _bc.lib: corners, below) and
# 6_final.gds (the last for the merge). A missing
# one stops make with no rule to build it. Synth blackboxes the block modules from
# those libs (ORFS's slang path passes --blackboxed-module for every liberty
# cell), so the top's netlist is what is left. Over the first five that was ~1.25 M
# of XSTop's 9.38 M cells of glue (nocMisc, the two CHI bridges, the peripherals),
# and its route never cleared (#155); with the glue's three blocks (#120r) the top
# keeps ~114 k cells of its own.
#
# Run on the cluster: designs/xiangshan/hw/pnr/offload-route.sh XSTop ...
TOP_DIR := $(dir $(lastword $(MAKEFILE_LIST)))
include $(TOP_DIR)/../config.mk

# ASAP7's threshold flavour. ../config.mk, included above, already says RVT; it
# is stated again so this file reads alone, as scripts/design-consistency.py
# reads it, and agrees with `vt:` in designs/xiangshan/design.yaml. RVT is the
# platform default, so stating it changes no result.
export ASAP7_USE_VT = RVT

export FLOW_VARIANT = assembly

# The five D-0011 blocks (#120n) and the glue's three (#120r: MemMisc is nocMisc,
# OpenNCB the LLC bridge, OpenNCB_1 the MMIO bridge).
XS_BLOCKS = Frontend MemBlock Backend L2Top OpenLLC MemMisc OpenNCB OpenNCB_1
# All eight are the variant `tied` (#120s, 2026-12-14): M7 power pins the top's grid
# vias onto (pdn.tcl, ../block-pg-pins.tcl), and every block's pins assigned from this
# floorplan (hw/pnr/assign-pins.py). Before it the four core blocks were `facing`
# (pins assigned, 2026-12-07) and OpenLLC and the glue's three `base`, and no block
# was tied to the top's power.
XS_BLOCK_VARIANT = tied
XS_BLOCK_RES = $(WORK_HOME)/results/$(PLATFORM)/$(DESIGN_NICKNAME)_$(1)/$(call XS_BLOCK_VARIANT,$(1))
export ADDITIONAL_LEFS += $(foreach b,$(XS_BLOCKS),$(call XS_BLOCK_RES,$(b))/$(b).lef)
export ADDITIONAL_LIBS += $(foreach b,$(XS_BLOCKS),$(call XS_BLOCK_TC_LIB,$(b)))
export ADDITIONAL_GDS  += $(foreach b,$(XS_BLOCKS),$(call XS_BLOCK_RES,$(b))/6_final.gds)

# --- corners (D-0013) ---------------------------------------------------------------
# ../config.mk declares CORNERS = tc bc, so that hold is read at FF. The top can only
# do that where every block has an FF timing model too. A block hardened under its
# config's CORNERS has two, <Block>_tc.lib and <Block>_bc.lib (ORFS's
# generate_abstract writes one per corner); one hardened before D-0013 has a single
# <Block>_typ.lib, timed at TT. So the tc corner (and synth's blackboxing, through
# ADDITIONAL_LIBS) reads _tc.lib where it exists and _typ.lib otherwise, the bc
# corner reads every _bc.lib, and while any block has none the assembly runs at TC
# alone, with a warning naming the blocks, rather than timing those blocks' boundary
# at bc against their TT models. Re-hardening the named blocks is what lifts it.
XS_BLOCK_TC_LIB = $(or $(wildcard $(call XS_BLOCK_RES,$(1))/$(1)_tc.lib),$(call XS_BLOCK_RES,$(1))/$(1)_typ.lib)
XS_BLOCK_BC_LIB = $(wildcard $(call XS_BLOCK_RES,$(1))/$(1)_bc.lib)
XS_BLOCKS_NO_BC = $(strip $(foreach b,$(XS_BLOCKS),$(if $(call XS_BLOCK_BC_LIB,$(b)),,$(b))))
export BC_LIB_FILES += $(foreach b,$(XS_BLOCKS),$(call XS_BLOCK_BC_LIB,$(b)))
# CORNERS is lazy (the abstracts are looked for when it is read, not when this file
# is) and ORFS expands it, and every other variable, thousands of times, so the
# warning carries its own condition and is said once per make.
export CORNERS = $(if $(XS_BLOCKS_NO_BC),$(XS_SINGLE_CORNER_WARNING),tc bc)
XS_SINGLE_CORNER_WARNING = $(if $(XS_WARNED)$(if $(XS_BLOCKS_NO_BC),,no),,$(eval XS_WARNED := 1)$(warning \
    xiangshan XSTop: single corner (TC), hold NOT read at FF -- no <Block>_bc.lib for: \
    $(XS_BLOCKS_NO_BC) (D-0013)))

# --- floorplan ---------------------------------------------------------------------
# The five blocks are 5.72 mm2 of the die (OpenLLC alone 1880 um square, its four
# LLC banks). So the die is sized by the blocks, not by a utilisation: OpenLLC on
# the left, Backend and MemBlock stacked beside it (they share ~10 k pins),
# Frontend and L2Top to their right. #120r's three glue blocks (~0.38 mm2) add a
# row above MemBlock and L2Top, which grows the die from 1960 to 2260 um tall:
# OpenNCB beside OpenLLC, OpenNCB_1 next to it, MemMisc over L2Top. 60 um
# channels. Its global route overflowed ~3 M at the core blocks' pin edges, which
# wider channels did not fix (#120o, 2026-12-07). The die and the block positions are
# now generated with the core blocks' pins by hw/pnr/assign-pins.py: die.mk here,
# block-positions.tcl beside macro-placement.tcl, ~104 um channels.
# The flat config's CORE_UTILIZATION is emptied: ORFS refuses two floorplan
# methods at once (job 5705829's first floorplan, 2026-10-23).
export CORE_UTILIZATION  =
export CORE_ASPECT_RATIO =
include $(TOP_DIR)/die.mk
export MACRO_PLACEMENT_TCL = $(abspath $(TOP_DIR)/macro-placement.tcl)
export MACRO_PLACE_HALO    = 10 10

# Each block is obstructed on M1-M7 over its whole area, so the top routes in the
# channels on M2-M7 and over the blocks on M8-M9.
export MIN_ROUTING_LAYER = M2
export MAX_ROUTING_LAYER = M9

# The flat design's standard-cell grid plus M7/M8 straps, and the blocks tied in:
# the top's M8 vias onto each block's M7 power pins (pdn.tcl). ORFS's BLOCKS grid is
# the same idea one layer lower (block pins on M5, top grid on M6, for blocks built
# with a ring); these blocks keep the flat grid and obstruct every layer to M7, so
# their pins are M7 straps and the top reaches them from M8. Until #120s the blocks'
# pins were M6 straps under the obstruction and nothing tied them in.
export PDN_TCL = $(abspath $(TOP_DIR)/pdn.tcl)

# --- placement ---------------------------------------------------------------------
# Job 5707787 (2026-10-23) aborted 2 h 09 into timing-driven global placement:
# its repair_design had inserted ~300 k buffers, then [CRITICAL RSZ-2008]
# buffering pin input42884/Y: wire step options empty -- a port buffer's output
# (P-0002). The top is glue between fixed macros, not a timing-closed netlist,
# and ORFS itself leaves chip-level ports unbuffered. So placement is not
# timing-driven and the ports are not buffered. The run that tried it first was
# submitted with these as ORFS_VARS on 2026-10-28 (#120o).
export GPL_TIMING_DRIVEN = 0
export DONT_BUFFER_PORTS = 1

# Job 5896018 (2026-10-29..31) cleared global placement over the 4_cts OpenLLC
# abstract, but its repair_design inserted 808 276 wire buffers in 124 360 of the
# glue's inter-block nets (31 h 20), and detailed placement then failed (DPL-0036)
# on 2203 of them, 965 in nocMisc/axi4deint: they pile up where the long nets
# cross the 60 um channels, and ORFS's default search (+/- 500 sites, 100 rows,
# ~27 um) does not reach free rows. The die is ~85 % blocks with the rest free, so
# the search is widened to 300 um rather than re-running the 34 h placement
# (P-0002). The buffer count itself is the top's real QoR question, not this one.
export DETAIL_PLACEMENT_ARGS = -max_displacement 300
