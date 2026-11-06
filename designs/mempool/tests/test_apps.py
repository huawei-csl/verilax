"""The applications and the OpenMP runtime (RT-OMP-001, RT-APP-001, D-0029).

Each runs its work on all cores and serially on core 0 and checks the two
agree; the speed-ups are VER-APP-001's to judge (TODO #141g).
"""
import shutil
import sys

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


@pytest.mark.parametrize("app", ["raytrace", "bfs"])
def test_losses_add_up(sim, app, tmp_path, monkeypatch):
    """D-0037: -DOMP_STATS's shares of the parallel run's core-cycles sum to 1, none of the
    counted ones is negative, and the runtime's counts survive the stacks."""
    sys.path.insert(0, str(ms.DESIGN / "reports" / "paper" / "scripts"))
    import measure_gaps
    cfg, exe = sim
    monkeypatch.setattr(ms, "BUILD", tmp_path)
    rc, out = ms.run(exe, ms.build_program(app, cfg, app=True, extra_defines={"OMP_STATS": 1}),
                     max_cycles=6_000_000)
    assert rc == 0 and "EOC 0" in out and " ok" in out, f"{app} on {cfg.name}:\n{out}"
    s = measure_gaps.split(measure_gaps.parse_stats(out))
    assert s["of_ideal"] + s["imbalance"] + s["scheduling"] + s["alone"] + s["work_excess"] == pytest.approx(1)
    assert s["extra_instructions"] + s["slower_instructions"] == pytest.approx(s["work_excess"])
    assert min(s["imbalance"], s["scheduling"], s["alone"]) >= 0
