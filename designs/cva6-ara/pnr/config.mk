# cva6ara_soc — full SoC (CVA6 + Ara + ROM/RAM/UART/CSR) RTL->GDS on ASAP7.
#
# This is the place & route recipe for TODO #17. It is the SoC analogue of the
# proven cva6ara_csr smoke design (#15), scaled up with SRAM-macro handling:
# the big arrays (ROM, RAM, Ara VRF, CVA6 I$/D$ — see MEMORY-INVENTORY.md) are
# blackboxed for synthesis and bound as hard macros at floorplan, then placed
# automatically by OpenROAD's hierarchical RTL-MP macro placer.
#
# Modeled on ORFS' own asap7/cva6 + asap7/swerv_wrapper (a CPU + SRAM macros) —
# same SYNTH_HDL_FRONTEND=slang + ADDITIONAL_LEFS/LIBS structure; fakeram_bb.sv
# declares the macro interfaces and they are auto-blackboxed from ADDITIONAL_LIBS.
#
# ┌─ STATUS (2026-06-30, TODO #41) ──────────────────────────────────────────┐
# │ Migrated to ORFS 26Q2's NATIVE slang front-end. Synthesis now reads the   │
# │ SoC's SystemVerilog directly via `SYNTH_HDL_FRONTEND=slang` (yosys 0.63's │
# │ built-in slang plugin, synth_preamble.tcl), elaborating HIERARCHICALLY —  │
# │ so there is no flat 258k-cell blob and `proc` is a no-op (read_slang emits │
# │ $aldff/$dff/$dlatch cells directly), which is what dodges the #38/#41      │
# │ PROC_DLATCH SIGSEGV that killed the old JSON-via-read_verilog path on both │
# │ yosys 0.38 and 0.63. Sources are assembled by gen-sources.sh into a slang  │
# │ -F command file (work/cva6ara_soc.slang.f); no separate yosys netlist, no   │
# │ JSON, no cva6ara-fe env. The 34 fakeram7_* macros (1x32768x64 RAM, 1x8192x64│
# │ ROM, 4x64x256 D$, 4x64x128 I$, 16x64x64 VRF, 4x64x47+4x64x46 tag) come from│
# │ lef/ + lib/ (gen-srams.sh) and are auto-blackboxed from ADDITIONAL_LIBS.   │
# │ Validated: read_slang elaborates the SoC in ~49s / ~1GB, hierarchy clean,  │
# │ all 34 macros preserved. Run: `scripts/flow.sh --design cva6-ara --to synth`│
# └──────────────────────────────────────────────────────────────────────────┘

export PLATFORM        = asap7

# PVT corner. The vendored asap7 platform defaults to `CORNER ?= BC`, which is
# the FF (fast) liberty PVT_0P77V_0C -- not a typical-case view. TC is the TT
# liberty, PVT_0P7V_25C, and it is the corner this SoC's own SRAM macro views
# are characterised at: designs/cva6-ara/pnr/lib/fakeram7_*.lib declare
# `operating_conditions(tt_1.0_25.0)`, nom_voltage 0.7, nom_temperature 25. Left
# at BC the flow timed TT macros against FF standard cells, which is not a corner
# at all.
#
# This moves the design's numbers and is meant to. NDF CON-FREQ-001 already
# records that the 117.4 MHz artifact of record is the FF figure and MUST NOT be
# quoted as this design's frequency, with the same routed database at -1.875 ns
# WNS at TT; a run under this line reports the TT view directly instead of
# needing that caveat. The recorded FF numbers are not re-derived by this change
# -- they stay what they were measured at until the design is re-run.
export CORNER          = TC

# ASAP7's threshold flavour, stated rather than left to the platform default
# so that pnr.sh records it as this file's choice and the reports name it.
# This is what synth reads too, through ORFS's front-end. It must agree with
# `vt:` in designs/cva6-ara/design.yaml, which the scripts that read the
# manifest use (scripts/design-consistency.py checks the pair). RVT is the
# platform default, so stating it changes no result.
export ASAP7_USE_VT    = RVT

# THE SECOND CORNER, WHICH IS WHAT HOLD IS READ AT (TODO #113, the user's call on
# 2026-10-05: hold closes at FF, not only at TT). fir's block explains the mechanism:
# read_liberty.tcl defines one STA corner per CORNERS entry and reads
# <UPPER>_LIB_FILES into each, so max analysis reports setup at tc and min analysis
# reports hold at bc, and every repair_timing repairs each against the corner that
# bounds it. CORNER stays TC for the single-corner consumers (yosys, VOLTAGE).
#
# The macros. Their 34 instances have 7 views, pnr/lib/fakeram7_*.lib, all TT, and
# FakeRAM2.0 characterises nothing, so the bc views in pnr/lib_ff/ are DERIVED by
# hw/syn/derate-fakeram-ff.py: clk->q, output transition and setup x0.72 (ASAP7's own
# stdcell FF/TT ratio), hold kept at TT's 50 ps, which is pessimistic for hold on both
# sides of the macro. They live outside pnr/lib/ so ADDITIONAL_LIBS, which yosys and
# the single-corner LIB_FILES read, stays TT. Both aliases are `=` (lazy): the platform
# is included after this file.
#
# Not bought: one RC corner still serves both (Q-010, as for fir), and there is no SS
# view, so setup is read at TT as before.
export CORNERS         = tc bc
export TC_LIB_FILES    = $(TC_NLDM_LIB_FILES) $(ADDITIONAL_LIBS)
export BC_LIB_FILES    = $(BC_NLDM_LIB_FILES) \
                         $(sort $(wildcard $(abspath $(DESIGN_DIR)/pnr/lib_ff)/*.lib))

export DESIGN_NAME     = cva6ara_soc
export DESIGN_NICKNAME = cva6ara_soc

# --- inputs (#41: native slang front-end) -----------------------------------
# ORFS reads the SoC's SystemVerilog directly via SYNTH_HDL_FRONTEND=slang. The
# source set, +defines and include dirs are assembled by gen-sources.sh (bender
# flist + our SoC RTL + the OpenTitan prim/tlul subset + the tc_sram->fakeram
# wrapper) into three token files under work/, which we read here. VERILOG_FILES
# holds *real* file paths (not slang's `-F` form) because ORFS lists them as
# Makefile prerequisites (YOSYS_DEPENDENCIES) — mirrors ORFS' asap7/cva6 design.
# gen-sources.sh is run by this repository's synth stage before this config is
# consumed; the files always exist by parse time.
# The flow's own build root, not a tree beside the source: gen-sources.sh
# writes these three lists there and `synth` is what runs it.
DESIGN_DIR := $(dir $(lastword $(MAKEFILE_LIST)))..
SOC_WORK := $(abspath $(DESIGN_DIR)/build/syn)
export VERILOG_FILES        = $(shell cat $(SOC_WORK)/cva6ara_soc.files.f 2>/dev/null)
export VERILOG_DEFINES      = $(shell cat $(SOC_WORK)/cva6ara_soc.defines.f 2>/dev/null)
export VERILOG_INCLUDE_DIRS = $(shell cat $(SOC_WORK)/cva6ara_soc.incdirs.f 2>/dev/null)
export SDC_FILE        = $(abspath $(DESIGN_DIR)/pnr/constraint.sdc)

export SYNTH_HDL_FRONTEND = slang

# slang read flags (appended after ORFS' own `-D SYNTHESIS --keep-hierarchy
# --compat=vcs --ignore-assertions --top cva6ara_soc`):
#   --relax-enum-conversions : Ara assigns '0 to enum-typed nets in case defaults
#                              (accepted by Verilator; slang is stricter).
#   -Wno-error=range-width-oob: config-dependent part-selects on a width-1 .user
#                              field in CVA6's wt_dcache_wbuffer (dead when user
#                              width == 1, our config); downgrade to warning.
#   --error-limit=0          : report all diagnostics, don't stop at the default cap.
export SYNTH_SLANG_ARGS = --relax-enum-conversions -Wno-error=range-width-oob --error-limit=0

# SRAM macros: physical (LEF) + timing (LIB) views generated by #14's macro
# generator (gen-srams.sh -> lef/ lib/, one per geometry in MEMORY-INVENTORY.md).
# Wildcards so adding a new fakeram geometry needs no edit here. ORFS' slang
# preamble auto-blackboxes every liberty cell name from ADDITIONAL_LIBS, so the
# fakeram7_* modules (declared in fakeram_bb.sv, read via the command file) are
# imported as black boxes and bound to these LEF/LIB views at floorplan.
export ADDITIONAL_LEFS = $(sort $(wildcard $(abspath $(DESIGN_DIR)/pnr/lef)/*.lef))
export ADDITIONAL_LIBS = $(sort $(wildcard $(abspath $(DESIGN_DIR)/pnr/lib)/*.lib))

# Belt-and-braces: also name the macros explicitly as blackboxes (idempotent with
# the ADDITIONAL_LIBS auto-blackbox above). Module names match the liberty cells.
export SYNTH_BLACKBOXES = fakeram7_32768x64 fakeram7_8192x64 fakeram7_64x256 \
                          fakeram7_64x128 fakeram7_64x64 fakeram7_64x47 fakeram7_64x46

# --- synthesis --------------------------------------------------------------
# Flat synthesis (SYNTH_HIERARCHICAL=0, below).
#
# `-noshare` is REQUIRED — re-added 2026-08-03 (#68). The bet recorded here
# previously was that the native slang front-end made the #16-era guard
# unnecessary (yosys 0.38's SAT-based `share` pass blew past 88 GB on a flat
# 510k-cell blob fed as round-tripped Verilog; slang reads the design
# hierarchically into cell-level RTLIL, so `synth` sees far more tractable
# structure). That bet did not hold on this design: the 2026-07-17 #68 synth
# rerun reached `3.14. Executing SHARE pass (SAT-based resource sharing)` and
# died there — the log stops mid-pass with no error, no `1_2_yosys` netlist was
# produced, and the flow left the status table reading RUN for 17 days. (The
# kernel OOM record has since rotated away, so "killed by the SHARE pass" is
# inference from where the log stops, not a captured OOM line — but it is the
# one pass documented to exceed this 91 GB host, and every sibling design that
# synthesises comparable RTL sets this same flag.) The #17 run that actually
# reached `6_final.gds` used `-noshare` too; see the report's
# "Full SoC signs off" section, which lists it as one of two things carried over.
export SYNTH_ARGS = -noshare

# Inferred-memory guard. ORFS' stock synth.tcl errors if any single Yosys-inferred
# $mem exceeds SYNTH_MEMORY_MAX_BITS (default 4096) — a safety net against a large
# RAM accidentally becoming a flop array. The CVA6/Ara RTL has ~255 small register-
# file / table arrays that are *meant* to synthesise to flops (they made up part of
# #16's 62.8k FFs; the real 32768x64 / 8192x64 SRAMs are separate blackboxed macros,
# far larger than any of these). The largest inferred array is 83x128 = 10624 bits,
# so lift the threshold above it (still well under the smallest true SRAM, so a
# genuinely mis-inferred macro would still trip the guard). ORFS' own microwatt
# design raises this knob the same way (42000). The retired #16 synth.tcl had no
# such check, hence this only surfaced on the #41 native-ORFS flow.
export SYNTH_MEMORY_MAX_BITS = 16384

# --- floorplan + macro placement --------------------------------------------
# Auto-size the core from utilization (no hand-placed DIE_AREA yet — the real
# die size depends on the macro count/area from #14, so confirm this once the
# fakerams exist; swerv_wrapper uses a fixed 550x600um die for reference).
# Util kept low: a 64-bit OoO core + vector unit is routing-heavy and the SRAM
# macros eat a lot of the core, so leave standard-cell headroom.
export CORE_UTILIZATION      = 30
export CORE_ASPECT_RATIO     = 1
export CORE_MARGIN           = 4
export PLACE_DENSITY_LB_ADDON = 0.20

# Macro placement: automatic, ORFS-native (no hand-written MACRO_PLACEMENT.tcl).
# SYNTH_HIERARCHICAL stays 0 (flat synth — see the synthesis note above).
export SYNTH_HIERARCHICAL    = 0
#
# #41: lifted the 2024-02 macro-placer workaround. The from-source 26Q2 OpenROAD
# (#40) DOES provide the HierRTLMP `rtl_macro_placer` command, and ORFS' modern
# macro_place_util.tcl unconditionally drives `rtl_macro_placer` whenever macros
# are present (it no longer keys off RTLMP_FLOW). So we simply leave macro
# placement to ORFS' native HierRTLMP — no MACRO_PLACEMENT_TCL override (sourcing
# our old seed-GP + TritonMacroPlace script would now run *in addition* to the
# native placer, double-placing). The legacy macro_place.tcl is retained in this
# dir for reference only; it is no longer wired in.
# RTLMP_* tuning knobs (max/min inst & macro, weights) can be set here if the
# native placement needs steering for this macro count — left at ORFS defaults.
#
# ONE EXCEPTION (#113e, the user's call on 2026-09-30): the system RAM `i_ram` is
# pinned in the top-right corner before HierRTLMP runs. HierRTLMP placed it between
# the left macro column and the logic, and the three max-slew pins that
# SLEW_MARGIN/CAP_MARGIN could not close were all repeater hops across it
# (status_cva6-ara_66cec4c). macro_pin_ram.tcl places that one macro only. ORFS sources
# this file ahead of rtl_macro_placer, not in place of it, so the double-placing
# described above does not arise.
export MACRO_PLACEMENT_TCL   = $(abspath $(DESIGN_DIR)/pnr/macro_pin_ram.tcl)
export MACRO_PLACE_HALO      = 10 10
export MACRO_PLACE_CHANNEL   = 12 12

# --- IO / placement / CTS ---------------------------------------------------
# Keep pins off the left/right edges (macro channels often run there).
export HAS_IO_CONSTRAINTS    = 1
export PLACE_PINS_ARGS       = -exclude left:* -exclude right:*
export CTS_BUF_CELL          = BUFx8_ASAP7_75t_R
# CTS left 128 um clock stars whose far leaves arrived 250 ps late, and at FF that was
# hold that 54,883 hold buffers could not repair. cts_cap_clock_wires.tcl splits every
# clock wire over 60 um before hold repair runs (#113e sixth try).
export PRE_CTS_TCL           = $(abspath $(DESIGN_DIR)/pnr/cts_cap_clock_wires.tcl)

# Repair margins (TODO #113e). The TC route (status_cva6-ara_7e8c39d) left 90 pins over
# the 320 ps max-slew limit and 1 over max cap. 76 of the pins sit on five buffered
# select/enable trunks that repair_design sized at placement and global route, and
# detailed route then made longer. The worst is 401 ps, 25 % over. These make
# repair_design aim that far BELOW the liberty limits (ORFS passes -slew_margin /
# -cap_margin, its 'overfix'). The limits themselves are untouched, so a violation
# still reports against 320 ps. Never relax the limit instead: that is TODO #71's
# failure mode.
# 25/10 took slew from 90 pins to 2 and left cap at 1 (status_cva6-ara_100470f): three
# nets that detailed route lengthened past the margin. Hence 40/30.
export SLEW_MARGIN           = 40
export CAP_MARGIN            = 30
# 40/30 plus i_ram in the corner (status_cva6-ara_f053d31) closed cap, but left two
# slew pins: 147 um hops that detailed route put on M3, which global route had not
# expected. Hence a length cap at placement, repair_long_wires.tcl (#113e fourth try).
export POST_RESIZE_TCL       = $(abspath $(DESIGN_DIR)/pnr/repair_long_wires.tcl)
# The same run had 0 hold violations after global route but 53 after detailed route
# (worst -46 ps, mostly data into the VRF SRAMs, whose clock pins CTS delays by up to
# 1.13 ns). Make hold repair overfix by 60 ps (ASAP7 time unit is ps), so the
# detailed-route parasitics have something to eat into. This is a repair target, not a
# constraint: hold is still checked against 0.
export HOLD_SLACK_MARGIN     = 60
# 60 left 23 hold violations after detailed route (worst -15.04 ps, into a VRF SRAM,
# status_cva6-ara_da40722), after global route's repair had reached +60.03 ps. Detailed
# route moves those paths by up to ~75 ps. The fifth try raised the post-global-route
# target to 110 ps and spent three days in hold repair, reaching +76.7 ps after 20.6k
# iterations. So no global-route estimate is trusted further: hold_eco_drt.tcl repairs
# hold after detailed route, on OpenRCX-extracted wires, and routes the change (#113e
# sixth try).
export POST_DETAIL_ROUTE_TCL = $(abspath $(DESIGN_DIR)/pnr/hold_eco_drt.tcl)
export CELL_PAD_IN_SITES_GLOBAL_PLACEMENT = 3
export CELL_PAD_IN_SITES_DETAIL_PLACEMENT = 2

# Report full TNS (don't sample) so signoff numbers are honest.
export TNS_END_PERCENT       = 100

# --- host budget: this design does not share the machine (#80) --------------
# NOT exported — these are read by hw/syn/Makefile, never by ORFS.
#
# Detailed route on this design peaks at **71.36 GiB** (74,826,628 KB, 32
# threads, 36:41) — measured, from the one surviving log of a `5_2_route` that
# ran to the END of detailed routing instead of being killed:
# `hw/syn/logs/closure-sweep-50-12000ps.log` (#50's 12 ns sweep, 2026-07-08; it
# exited on DRT-0206, not on memory). That corroborates PNR-RESULTS.md's "72 GB"
# prose, whose own log is gone.
#
# 76 GiB = that peak plus ~6 % headroom. It is the *measured* requirement, not a
# number chosen to make the design look like it fits: on a 91 GiB host it fits
# only when the host is quiesced, which is exactly why the lease exists. When
# the flow is started through hw/syn/Makefile this becomes a cgroup MemoryMax,
# so a run that exceeds it dies alone at a recorded number instead of letting
# the kernel pick a victim (on 2026-08-03 the kernel picked the six-hour job).
CVA6ARA_LEASE_GB      = 76
CVA6ARA_LEASE_ETA_MIN = 400

# NO detailed-route thread cap is set here, deliberately. #80(b) asked for one,
# and the evidence does not support it: the pre-route phases are
# thread-insensitive to <0.5 % (four runs, 32 and 8 threads, agree at every
# DRT-0267 checkpoint), and the memory ramp that killed both 08-03 attempts is
# inside FlexDR::optimizationFlow's *serial* worker-creation loop, which scales
# with the GCell grid rather than MAX_THREADS. The "32 -> 8 threads moved the
# peak 52 -> 41 GB" reading was an artifact of two kernel OOM kills at different
# host pressures, not a curve. Committing a cap on that basis would replace one
# unmeasured mitigation with another; see ROUTE-MEMORY.md § 4. `NUM_CORES=<n>`
# is a documented hw/syn/Makefile knob if a future measurement settles it, and
# ORFS' PRE_DETAIL_ROUTE_TCL hook (+ `set_thread_count`) is the place to make it
# stick for the route stage alone.
