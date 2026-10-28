# TODO #R9, variant mempool-pulp: the MemPool paper rewritten from this
# repository's own results.
#
#   make            paper.pdf from the committed records (data/*.json)
#   make measure    re-snapshot the mempool variant's record (it must still
#                   describe the current RTL) and re-run the ISA analysis
#                   (~10 s), then rebuild everything
#   make clean      remove LaTeX's intermediates
#
# This variant has no RTL. Every measured number is the mempool variant's,
# from data/mempool_runs.json (scripts/import_records.py), drawn only where
# data/isa_delta.json (scripts/isa_delta.py) says this variant's deltas leave
# it unchanged; scripts/make_figures.py draws every figure and table.

PY      ?= $(shell git rev-parse --show-toplevel)/.venv/bin/python3
FIGURES := figures/fig13_scaling.pdf figures/fig14_breakdown.pdf
GEN     := generated/macros.tex generated/tab1_kernels.tex generated/tab_scaling.tex \
           generated/tab_latency.tex generated/tab_isa.tex generated/tab_xcv.tex

all: paper.pdf

paper.pdf: paper.tex $(FIGURES) $(GEN)
	latexmk -pdf -interaction=nonstopmode -halt-on-error paper.tex < /dev/null

$(FIGURES) $(GEN) &: scripts/make_figures.py data/mempool_runs.json data/isa_delta.json
	$(PY) scripts/make_figures.py

measure:
	$(PY) scripts/import_records.py
	PYTHONDONTWRITEBYTECODE=1 $(PY) scripts/isa_delta.py
	$(MAKE) all

clean:
	latexmk -c paper.tex

.PHONY: all measure clean
