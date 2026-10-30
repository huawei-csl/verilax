"""The network study's machinery (VER-TG-001, D-0032) on small models: at a
load low enough for no request to wait, the generators' average latency is
the zero-load mix of 1, 3 and 5 cycles their uniform destinations imply
(ICN-LAT-001), on TopH as built and on the Top1/Top4 butterflies; with
p_local = 1 every request stays in its tile's sequential region; and past
saturation the accepted throughput stops following the load. The 256-core
curves are `mempool_net.py fig4` / `fig5` (reports/paper, `make measure-net`).
"""
from __future__ import annotations

import pytest

import mempool_net as mn
import mempool_sim as ms

LOW = 0.002


def zero_load(groups: int, tiles: int) -> float:
    """1 cycle to the own tile, 3 to the group's others, 5 to other groups;
    for Top1/Top4 (one group of all tiles here) 5 to every other tile."""
    n = groups * tiles
    return (1 + 3 * (tiles - 1) + 5 * (n - tiles)) / n


@pytest.fixture(scope="module")
def toph():
    return mn.rtlsim.build(mn.model("toph", ms.Config(4, 2, 2)))


@pytest.mark.parametrize("topo", ("top1", "top4"))
def test_butterfly_zero_load(topo):
    exe = mn.rtlsim.build(mn.model(topo, ms.Config(1, 4, 4)))
    r = mn.run(exe, LOW, cycles=20000)
    want = (1 + 5 * 3) / 4
    assert r["latency"] == pytest.approx(want, abs=0.2)
    assert r["throughput"] == pytest.approx(LOW, rel=0.15)


def test_toph_zero_load(toph):
    r = mn.run(toph, LOW, cycles=20000)
    assert r["latency"] == pytest.approx(zero_load(4, 2), abs=0.2)
    assert r["latency_issue"] == pytest.approx(r["latency"], abs=0.05)


def test_local_region_is_one_cycle(toph):
    r = mn.run(toph, LOW, plocal=1.0, cycles=20000)
    assert r["latency"] == pytest.approx(1.0, abs=0.02)


def test_saturation(toph):
    r = mn.run(toph, 0.9, cycles=4000)
    assert r["throughput"] < 0.8
    assert r["latency"] > 50          # generation-counted: the queue is in it
    assert r["latency_issue"] < 20    # at most eight outstanding
