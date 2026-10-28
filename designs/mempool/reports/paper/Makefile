# TODO #R9: the figures, tables and numbers of the MemPool paper, from this
# repository's own records. The paper itself -- the original's text with these
# put in -- lives in the private repo (docs/reports-internal/mempool-paper/mempool/),
# whose Makefile runs scripts/make_figures.py with --out into its own build tree.
#
#   make            figures/*.pdf, generated/*.tex and data/derived.json from data/*.json
#   make measure    re-run the reduced-cluster simulations (~2 min, 8 jobs) and
#                   re-snapshot the routed tile, then redraw everything
#
# Every figure and every number comes from data/runs.json (scripts/measure.py)
# and data/tile.json (scripts/collect_tile.py) through scripts/make_figures.py;
# the architecture diagrams from the RTL's parameters and the NDF (scripts/draw_diagrams.py).

PY      ?= $(shell git rev-parse --show-toplevel)/.venv/bin/python3
DIAGRAMS := figures/fig01_hierarchy.pdf figures/fig02_topologies.pdf figures/fig03_scrambling.pdf \
            figures/fig08_axi.pdf figures/fig09_dma.pdf
FIGURES := $(DIAGRAMS) figures/fig13_scaling.pdf figures/fig14_breakdown.pdf figures/fig15_dbuf.pdf
GEN     := generated/macros.tex generated/tab1_paper.tex generated/tab1_kernels.tex \
           generated/tab_scaling.tex generated/tab_dbuf.tex generated/tab_apps.tex \
           generated/tab_latency.tex generated/diagram_params.tex
# what draw_diagrams.py reads the counts and widths from
DIAGRAM_SRC := $(addprefix ../../hw/rtl/,mempool_pkg.sv mempool_cluster.sv mp_group.sv mp_tile.sv mp_dma.sv) \
               ../../ndf/40-constraints/parameters.md ../../ndf/30-interfaces/system.md

all: $(FIGURES) $(GEN)

$(FIGURES) $(GEN) &: scripts/make_figures.py scripts/draw_diagrams.py data/runs.json data/tile.json $(DIAGRAM_SRC)
	$(PY) scripts/make_figures.py

measure:
	$(PY) scripts/measure.py --jobs 8
	$(PY) scripts/collect_tile.py
	$(MAKE) all

.PHONY: all measure
