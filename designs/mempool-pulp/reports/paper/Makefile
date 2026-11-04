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

all: $(FIGURES) $(GEN)

MP_FIGS := ../../../mempool/reports/paper/scripts/make_figures.py

$(FIGURES) $(GEN) &: scripts/make_figures.py $(MP_FIGS) $(wildcard data/*.json)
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

.PHONY: all measure measure256
