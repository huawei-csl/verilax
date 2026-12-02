# TODO #R9: the figures, tables and numbers of the MemPool paper, from this
# repository's own records. The paper itself -- the original's text (the TC 2023
# article, doi:10.1109/TC.2023.3307796, from its arXiv source) with these put in --
# is not published here; its private build runs scripts/make_figures.py with --out
# into its own build tree.
#
#   make            figures/*.pdf, generated/*.tex and data/derived.json from data/*.json
#   make measure    re-run the reduced-cluster simulations (~2 min, 8 jobs) and
#                   re-snapshot the routed tile, then redraw everything
#   make axi        the §V-E study on 256 cores into data/axi.json (TODO #141m; nine
#                   models, ~15 min each to build, one at a time), then redraw
#   make measure256 the same runs on the full 256-core cluster into data/runs256.json
#                   (TODO #141p; ~12 min to build the model, then hours: raytrace's
#                   serial reference is ~33M cycles at ~1k cycles/s); once that record
#                   exists, `make` also draws Table I and Figs. 13-15 at 256 cores
#   make gaps256    the 256-core rows no other run makes (TODO #141h): the all-pairs
#                   zero-load sweep and the applications' losses, into data/gaps256.json;
#                   ~12 min to build the model, then ~1 h at ~1k cycles/s
#   make measure-net  re-run the network study of Figs. 4 and 5 (TODO #141k): three
#                   256-generator models (~7 min each to build, ~3 GB), ~650 load
#                   points of ~9 s (12 jobs), into data/net.json; then redraw
#
# Every figure and every number comes from data/runs.json (scripts/measure.py),
# data/tile.json (scripts/collect_tile.py) and data/net.json (tests/mempool_net.py) through scripts/make_figures.py;
# the architecture diagrams from the RTL's parameters and the NDF (scripts/draw_diagrams.py).

PY      ?= $(shell git rev-parse --show-toplevel)/.venv/bin/python3
DIAGRAMS := figures/fig01_hierarchy.pdf figures/fig02_topologies.pdf figures/fig03_scrambling.pdf \
            figures/fig08_axi.pdf figures/fig09_dma.pdf
FIGURES := $(DIAGRAMS) figures/fig04_network.pdf figures/fig05_hybrid.pdf figures/fig10_dma.pdf figures/fig13_scaling.pdf figures/fig14_breakdown.pdf figures/fig15_dbuf.pdf
GEN     := generated/macros.tex generated/tab1_paper.tex generated/tab1_kernels.tex \
           generated/tab_scaling.tex generated/tab_dbuf.tex generated/tab_apps.tex \
           generated/tab_latency.tex generated/tab_network.tex generated/diagram_params.tex \
           generated/macros_dma.tex
# what draw_diagrams.py reads the counts and widths from
DIAGRAM_SRC := $(addprefix ../../hw/rtl/,mempool_pkg.sv mempool_cluster.sv mp_group.sv mp_tile.sv mp_dma.sv) \
               ../../ndf/40-constraints/parameters.md ../../ndf/30-interfaces/system.md

FULL    := figures/fig13_scaling_256.pdf figures/fig14_breakdown_256.pdf figures/fig15_dbuf_256.pdf \
           generated/tab1_256.tex generated/tab_scaling_256.tex generated/tab_dbuf_256.tex \
           generated/tab_apps_256.tex generated/macros_256.tex data/derived256.json

# §V-E (TODO #141m): the AXI radix and the RO cache's line, from data/axi.json
AXI     := figures/secVE_axi.pdf generated/tab_axi.tex generated/tab_axi_dma.tex \
           generated/macros_axi.tex data/derived_axi.json

# §8.2.2's losses and the all-pairs latency sweep (TODO #141h), from data/gaps256.json
GAPS    := generated/macros_gaps.tex

all: $(FIGURES) $(GEN) $(if $(wildcard data/runs256.json),$(FULL)) $(if $(wildcard data/axi.json),$(AXI)) $(if $(wildcard data/gaps256.json),$(GAPS))

$(FIGURES) $(GEN) &: scripts/make_figures.py scripts/draw_diagrams.py data/runs.json data/tile.json data/net.json data/dma.json $(DIAGRAM_SRC)
	$(PY) scripts/make_figures.py

$(FULL) &: scripts/make_figures.py data/runs256.json
	$(PY) scripts/make_figures.py

$(AXI) &: scripts/make_figures.py data/axi.json
	$(PY) scripts/make_figures.py

$(GAPS) &: scripts/make_figures.py data/gaps256.json
	$(PY) scripts/make_figures.py

measure:
	$(PY) scripts/measure.py --jobs 8
	$(PY) scripts/collect_tile.py
	$(MAKE) all

# VER-LAT-001's all-pairs sweep and VER-APP-001's losses split (D-0037) on 256 cores
gaps256:
	$(PY) scripts/measure_gaps.py

measure256:
	$(PY) scripts/measure.py --configs g4t16c4 --out data/runs256.json --jobs 8 \
	    --max-cycles 60000000 --timeout 50000
	$(MAKE) all

measure-net:
	rm -f data/net.json
	$(PY) ../../tests/mempool_net.py fig4 --out data/net.json --jobs 12
	$(PY) ../../tests/mempool_net.py fig5 --out data/net.json --jobs 12
	$(MAKE) all


axi:
	$(PY) scripts/axi_study.py --cfg g4t16c4 --jobs 8
	$(MAKE) all

.PHONY: all measure measure256 measure-net axi
