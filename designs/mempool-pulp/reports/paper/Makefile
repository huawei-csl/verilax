# TODO #R9, variant mempool-pulp: the figures, tables and numbers of the MemPool
# paper, from this repository's own records. The paper itself -- the original's
# text with these put in -- lives in the private repo
# (docs/reports-internal/mempool-paper/mempool-pulp/), whose Makefile runs
# scripts/make_figures.py with --out into its own build tree.
#
#   make            figures/*.pdf, generated/*.tex and data/derived.json from data/*.json
#   make measure    run this tree's RTL on the reduced clusters (scripts/measure.py,
#                   ~15 min on 8 jobs), re-snapshot the mempool variant's
#                   records (they must still describe its current RTL), re-run
#                   the ISA analysis, then redraw everything
#   make measure256 the same runs on the full 256-core cluster into data/runs256.json
#                   (TODO #148f, as the mempool tree's #141p; ~12 min to build the
#                   model, then hours: raytrace's serial reference is ~33M cycles)
#   make dma        Fig. 10 on this tree's DMA into data/dma.json (TODO #148f; five
#                   256-core models, one at a time, ~15 min each, then the sweep)
#   make axi        §V-E on this tree into data/axi.json (TODO #148f; nine 256-core
#                   models, then 27 runs)
#
# Since edition two (2026-11-03) every run is this tree's own RTL's
# (data/runs.json). The mempool variant's records (scripts/import_records.py)
# are drawn only beside ours and for the network study of Figs. 4 and 5, whose
# interconnect this variant inherits; scripts/make_figures.py draws every
# figure and table, with the mempool paper's figure code imported read-only.

PY      ?= $(shell git rev-parse --show-toplevel)/.venv/bin/python3
FIGURES := figures/fig13_scaling.pdf figures/fig14_breakdown.pdf figures/fig15_dbuf.pdf \
           figures/fig04_network.pdf figures/fig05_hybrid.pdf
GEN     := generated/macros.tex generated/tab1_paper.tex generated/tab1_kernels.tex \
           generated/tab_scaling.tex generated/tab_latency.tex generated/tab_isa.tex \
           generated/tab_xcv.tex generated/tab_network.tex

# the 256-core cluster, once data/runs256.json exists (TODO #148f): the mempool
# paper's Table I and Figs. 13-15 at 256 cores, and this tree's numbers beside its
FULL    := figures/fig13_scaling_256.pdf figures/fig14_breakdown_256.pdf figures/fig15_dbuf_256.pdf \
           generated/tab1_256.tex generated/tab_scaling_256.tex generated/tab_dbuf_256.tex \
           generated/tab_apps_256.tex generated/macros_256.tex generated/tab_vs_256.tex \
           generated/macros_vs_256.tex data/derived256.json

# the two studies of #148f, once their records exist
DMA     := figures/fig10_dma.pdf generated/macros_dma.tex generated/tab_vs_dma.tex generated/macros_vs_dma.tex
AXI     := figures/secVE_axi.pdf generated/tab_axi.tex generated/tab_axi_dma.tex \
           generated/macros_axi.tex generated/tab_vs_axi.tex generated/macros_vs_axi.tex data/derived_axi.json

all: $(FIGURES) $(GEN) $(if $(wildcard data/runs256.json),$(FULL)) \
     $(if $(wildcard data/dma.json),$(DMA)) $(if $(wildcard data/axi.json),$(AXI))

MP_FIGS := ../../../mempool/reports/paper/scripts/make_figures.py

$(FIGURES) $(GEN) $(FULL) $(if $(wildcard data/dma.json),$(DMA)) $(if $(wildcard data/axi.json),$(AXI)) &: scripts/make_figures.py $(MP_FIGS) $(filter-out data/derived%,$(wildcard data/*.json))
	$(PY) scripts/make_figures.py

measure:
	$(PY) scripts/measure.py --jobs 8
	$(PY) scripts/import_records.py
	PYTHONDONTWRITEBYTECODE=1 $(PY) scripts/isa_delta.py
	$(MAKE) all

measure256:
	$(PY) scripts/measure.py --configs g4t16c4 --out data/runs256.json --jobs 8 \
	    --max-cycles 60000000 --timeout 50000
	$(MAKE) all

dma:
	$(PY) scripts/measure_dma.py --jobs 8
	$(MAKE) all

axi:
	$(PY) scripts/axi_study.py --cfg g4t16c4 --jobs 8
	$(MAKE) all

.PHONY: all measure measure256 dma axi
