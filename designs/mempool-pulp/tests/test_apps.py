"""The applications and the OpenMP runtime (RT-OMP-001, RT-APP-001, D-0029).

Each runs its work on all cores and serially on core 0 and checks the two
agree; the speed-ups are VER-APP-001's to judge (TODO #141g).
"""
import shutil

import pytest

import mempool_sim as ms

pytestmark = pytest.mark.skipif(
    any(shutil.which(t) is None for t in ("verilator", "clang", f"{ms.CROSS}gcc")),
    reason="needs verilator, clang and the RISC-V GNU toolchain")


@pytest.fixture(scope="module", params=["g4t2c2", "g1t4c4"])
def sim(request):
    cfg = ms.Config.parse(request.param)
    return cfg, ms.build_sim(cfg)


@pytest.mark.parametrize("app", ms.APPS)
def test_app(sim, app):
    cfg, exe = sim
    if ms.known_hang(app, cfg):
        pytest.xfail(ms.known_hang(app, cfg))
    rc, out = ms.run(exe, ms.build_program(app, cfg, app=True), max_cycles=6_000_000)
    assert rc == 0 and "EOC 0" in out and " ok" in out, f"{app} on {cfg.name}:\n{out}"
