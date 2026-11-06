"""MemPool's RTL in simulation: test programs on reduced configurations.

Each configuration keeps the paper's tile (16 banks of 1 KiB) and shrinks the
counts around it (D-0006). g4t2c2 is TopH complete — four groups, all three
remote directions — at 16 cores; g1t4c4 is one group of the paper's 4-core
tiles; g2t2c4 is two groups joined east only; `tile` is the configuration the flow
hardens, mp_tile alone in the design point's address map with the rest of
the SPM modelled (tb/mp_tile_world.sv). What each program checks is
in its own header under sw/.
"""
import shutil
import subprocess

import pytest

import mempool_sim as ms

pytestmark = pytest.mark.skipif(
    shutil.which("verilator") is None or shutil.which(f"{ms.CROSS}gcc") is None,
    reason="needs verilator and the RISC-V GNU toolchain")

CONFIGS = ["g4t2c2", "g1t4c4", "g2t2c4", "tile"]


@pytest.fixture(scope="module", params=CONFIGS)
def sim(request):
    cfg = ms.Config.parse(request.param)
    return cfg, ms.build_sim(cfg)


@pytest.mark.parametrize("prog", ms.PROGRAMS)
def test_program(sim, prog):
    cfg, exe = sim
    if prog in ms.GROUP_ONLY and cfg.tile_only:
        pytest.skip(f"{prog} needs a group: the tile alone has no RO cache")
    if ms.known_hang(prog, cfg):
        pytest.xfail(ms.known_hang(prog, cfg))
    rc, out = ms.run(exe, ms.build_program(prog, cfg))
    assert rc == 0, f"{prog} on {cfg.name}:\n{out}"
    assert "EOC 0" in out, out


def test_latency_is_1_3_5(sim):
    """ICN-LAT-001 / VER-LAT-001: zero-load round trip by distance."""
    cfg, exe = sim
    rc, out = ms.run(exe, ms.build_program("latency", cfg))
    lat = {l.split()[1]: int(l.split()[2]) for l in out.splitlines() if l.startswith("latency ")}
    assert lat["local"] == 1
    if cfg.tiles > 1:
        assert lat["group"] == 3
    if cfg.groups > 1:
        assert lat["remote-group"] == 5


def test_latency_all_pairs(sim):
    """VER-LAT-001 as written: every core to every tile at zero load, and every core
    to every bank (ICN-REACH-001). On the design point: reports/paper/scripts/measure_gaps.py."""
    cfg, exe = sim
    if cfg.tile_only:
        pytest.skip("the tile alone is one tile: the others are modelled")
    rc, out = ms.run(exe, ms.build_program("latency_all", cfg))
    assert rc == 0 and "EOC 0" in out, out
    assert f"local {cfg.num_cores} loads min 1 max 1" in out
    assert f"reach {cfg.num_cores} cores x {cfg.num_tiles * ms.BANKS_PER_TILE} banks, wrong 0" in out


def test_design_point_elaborates():
    """ARCH-HIER-001: the 256-core cluster, every default, elaborates cleanly."""
    srcs = [str(s) for s in ms.sources()[:-1]]
    srcs += [str(p) for p in sorted((ms.DESIGN / "pnr" / "verilog").glob("fakeram7_*.v"))]
    p = subprocess.run(["verilator", "--lint-only", "-Wno-fatal", "-Wno-lint", "-Wno-style",
                        "-Wno-UNOPTFLAT", "-Wno-SPECIFYIGN", "--top-module", "mempool_cluster",
                        *srcs], text=True, capture_output=True, timeout=900)
    assert p.returncode == 0, p.stderr
    assert "%Error" not in p.stderr, p.stderr


@pytest.mark.parametrize("nbe", [1, 2])
def test_dma_backend_count(nbe):
    """VER-DMA-001's sweep (TODO #141n): the DMA with NumDmaBackends other than the
    design's own four, here one backend of four tiles and two of two on g1t4c4."""
    cfg = ms.Config.parse("g1t4c4")
    exe = ms.build_sim(cfg, tag=f"be{nbe}", params=(f"NumDmaBackends={nbe}",))
    rc, out = ms.run(exe, ms.build_program("dma", cfg))
    assert rc == 0, out
    assert "EOC 0" in out and " ok 0" in out, out
