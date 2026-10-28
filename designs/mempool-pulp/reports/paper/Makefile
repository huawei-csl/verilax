# TODO #R9, variant mempool-pulp: the figures, tables and numbers of the MemPool
# paper, from this repository's own records. The paper itself -- the original's
# text with these put in -- lives in the private repo
# (docs/reports-internal/mempool-paper/mempool-pulp/), whose Makefile runs
# scripts/make_figures.py with --out into its own build tree.
#
#   make            figures/*.pdf, generated/*.tex and data/derived.json from data/*.json
#   make measure    re-snapshot the mempool variant's record (it must still
#                   describe the current RTL) and re-run the ISA analysis
#                   (~10 s), then redraw everything
#
# This variant has no RTL. Every measured number is the mempool variant's,
# from data/mempool_runs.json (scripts/import_records.py), drawn only where
# data/isa_delta.json (scripts/isa_delta.py) says this variant's deltas leave
# it unchanged; scripts/make_figures.py draws every figure and table.

PY      ?= $(shell git rev-parse --show-toplevel)/.venv/bin/python3
FIGURES := figures/fig13_scaling.pdf figures/fig14_breakdown.pdf
GEN     := generated/macros.tex generated/tab1_paper.tex generated/tab1_kernels.tex \
           generated/tab_scaling.tex generated/tab_latency.tex generated/tab_isa.tex \
           generated/tab_xcv.tex

all: $(FIGURES) $(GEN)

$(FIGURES) $(GEN) &: scripts/make_figures.py data/mempool_runs.json data/isa_delta.json
	$(PY) scripts/make_figures.py

measure:
	$(PY) scripts/import_records.py
	PYTHONDONTWRITEBYTECODE=1 $(PY) scripts/isa_delta.py
	$(MAKE) all

.PHONY: all measure
