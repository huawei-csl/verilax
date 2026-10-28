# TODO #R9: the MemPool paper rewritten from this repository's own results.
#
#   make            paper.pdf from the committed records (data/*.json)
#   make measure    re-run the reduced-cluster simulations (~2 min, 8 jobs) and
#                   re-snapshot the routed tile, then rebuild everything
#   make clean      remove LaTeX's intermediates
#
# Every figure and every number comes from data/runs.json (scripts/measure.py)
# and data/tile.json (scripts/collect_tile.py) through scripts/make_figures.py.

PY      ?= $(shell git rev-parse --show-toplevel)/.venv/bin/python3
FIGURES := figures/fig13_scaling.pdf figures/fig14_breakdown.pdf figures/fig15_dbuf.pdf
GEN     := generated/macros.tex generated/tab1_kernels.tex generated/tab_scaling.tex \
           generated/tab_dbuf.tex generated/tab_apps.tex generated/tab_latency.tex

all: paper.pdf

paper.pdf: paper.tex $(FIGURES) $(GEN) figures/tile_routing.jpg
	latexmk -pdf -interaction=nonstopmode -halt-on-error paper.tex < /dev/null

$(FIGURES) $(GEN) &: scripts/make_figures.py data/runs.json data/tile.json
	$(PY) scripts/make_figures.py

measure:
	$(PY) scripts/measure.py --jobs 8
	$(PY) scripts/collect_tile.py
	$(MAKE) all

clean:
	latexmk -c paper.tex

.PHONY: all measure clean
