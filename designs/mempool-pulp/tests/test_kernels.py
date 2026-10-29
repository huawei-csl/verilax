"""The paper's five kernels (RT-KERN-001, D-0018, D-0027) on the reduced clusters.

Each kernel is weak-scaled to the paper's per-core problem, built with Clang
-O3 from designs/mempool-pulp/sw/kernels/, and checks its own outputs after its
timed region. This test holds them to correctness only; their cycle counts
are the reproduction runs' to judge (VER-KERN-001, TODO #141g).
"""
import shutil

import pytest

import mempool_sim as ms

pytestmark = pytest.mark.skipif(
    any(shutil.which(t) is None for t in ("verilator", "clang", f"{ms.CROSS}gcc")),
    reason="needs verilator, clang and the RISC-V GNU toolchain")


@pytest.fixture(scope="module", params=["g4t2c2", "g1t4c4", "g2t2c4"])
def sim(request):
    cfg = ms.Config.parse(request.param)
    return cfg, ms.build_sim(cfg)


@pytest.mark.parametrize("kernel", ms.KERNELS)
def test_kernel(sim, kernel):
    cfg, exe = sim
    if ms.known_hang(kernel, cfg):
        pytest.xfail(ms.known_hang(kernel, cfg))
    rc, out = ms.run(exe, ms.build_program(kernel, cfg, kernel=True))
    assert rc == 0 and "EOC 0" in out and " ok " in out, f"{kernel} on {cfg.name}:\n{out}"
