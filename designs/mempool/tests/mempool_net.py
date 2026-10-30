"""The network study (VER-NET-001, VER-HYB-001, D-0032): traffic generators in
place of the cores (VER-TG-001, tests/tb/mp_tg.sv), on TopH as built and on
Top1 and Top4 as configurations of the same tiles (tests/tb/mp_net_tb.sv).

One Verilator model per topology and configuration, built through
hdl/scripts/rtlsim.py into designs/mempool/build/sim/net-<topo>-<cfg>/; one
simulation per load point, the points run in parallel.

    python designs/mempool/tests/mempool_net.py fig4 --out net.json
    python designs/mempool/tests/mempool_net.py fig5 --out net.json   # merges
    python designs/mempool/tests/mempool_net.py point --topo toph --lam 0.01
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "hdl" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rtlsim  # noqa: E402
import mempool_sim  # noqa: E402

HERE = Path(__file__).resolve().parent
TOPOLOGY = {"toph": 0, "top1": 1, "top4": 4}
LINE = re.compile(r"MP_TG (\d+) gen (\d+) iss (\d+) done (\d+) lat_gen (\d+) lat_iss (\d+) cyc (\d+)")
DESIGN_POINT = mempool_sim.Config(4, 16, 4)        # 256 cores, 64 tiles (ARCH-HIER-001)


def model(topo: str, cfg: mempool_sim.Config = DESIGN_POINT, jobs: int = 8) -> rtlsim.Model:
    rtl = [p for p in mempool_sim.sources() if p.parent.name == "rtl"]
    return rtlsim.Model(
        top="mp_net_tb", sources=(*rtl, HERE / "tb" / "mp_tg.sv", HERE / "tb" / "mp_net_tb.sv"),
        out=mempool_sim.BUILD / f"net-{topo}-{cfg.name}", exe="Vmp_net_tb", binary=True,
        args=("-O3", "-Wno-fatal", "-Wno-lint", "-Wno-style", "-Wno-UNOPTFLAT", "-DMP_BEHAV_SRAM", "-DMP_TRAFFIC_GEN",
              f"-GTopology={TOPOLOGY[topo]}", f"-GNumGroups={cfg.groups}",
              f"-GNumTilesPerGroup={cfg.tiles}", f"-GNumCoresPerTile={cfg.cores}",
              f"-GSeqBits={mempool_sim.SEQ_BITS}"),
        dut="mp_net_tb", opt="", jobs=jobs,
    )


def build(topo: str, cfg: mempool_sim.Config = DESIGN_POINT, jobs: int = 8) -> Path:
    return rtlsim.build(model(topo, cfg, jobs))


def run(exe: Path, lam: float, plocal: float = 0.0, cycles: int = 10000, warmup: int = 1000,
        seed: int = 1) -> dict:
    """One load point: every generator's counts, summed, as rates per core per cycle."""
    p = subprocess.run([str(exe), f"+lambda={lam}", f"+plocal={plocal}", f"+cycles={cycles}",
                        f"+tg_warmup={warmup}", f"+seed={seed}"],
                       text=True, capture_output=True, cwd=exe.parent)
    rows = [tuple(map(int, m.groups())) for m in LINE.finditer(p.stdout)]
    if p.returncode or not rows:
        raise RuntimeError(f"{exe.name} +lambda={lam} failed ({p.returncode}):\n{p.stdout[-2000:]}{p.stderr[-2000:]}")
    n = len(rows)
    gen, iss, done, lg, li, cyc = (sum(r[i] for r in rows) for i in range(1, 7))
    cyc //= n
    return {"lambda": lam, "plocal": plocal, "cores": n, "cycles": cyc, "seed": seed,
            "issued": iss / (n * cyc), "throughput": done / (n * cyc),
            "latency": lg / done if done else None, "latency_issue": li / done if done else None}


def sweep(topo: str, lams: list[float], plocal: float = 0.0, jobs: int = 16, **kw) -> list[dict]:
    exe = build(topo)
    with ThreadPoolExecutor(jobs) as ex:
        return list(ex.map(lambda l: run(exe, l, plocal, **kw), lams))


def grid(top: float, step: float) -> list[float]:
    n = round(top / step)
    return [round(step * i, 6) for i in range(1, n + 1)]


def merge(out: Path, key: str, value) -> None:
    data = json.loads(out.read_text()) if out.is_file() else {}
    data[key] = value
    data["vehicle"] = {"config": DESIGN_POINT.name, "cores": DESIGN_POINT.num_cores,
                       "tiles": DESIGN_POINT.num_tiles, "seq_bits": mempool_sim.SEQ_BITS}
    out.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("fig4", "fig5", "point", "build"))
    ap.add_argument("--out", type=Path)
    ap.add_argument("--topo", default="toph", choices=tuple(TOPOLOGY))
    ap.add_argument("--lam", type=float, default=0.01)
    ap.add_argument("--plocal", type=float, default=0.0)
    ap.add_argument("--cycles", type=int, default=10000)
    ap.add_argument("--warmup", type=int, default=1000)
    ap.add_argument("--step", type=float, default=0.01)
    ap.add_argument("--jobs", type=int, default=16)
    a = ap.parse_args(argv)
    kw = {"cycles": a.cycles, "warmup": a.warmup}
    t0 = time.time()
    if a.what == "build":
        print(build(a.topo))
    elif a.what == "point":
        print(json.dumps(run(build(a.topo), a.lam, a.plocal, **kw)))
    elif a.what == "fig4":
        res = {t: sweep(t, grid(0.5, a.step), jobs=a.jobs, **kw) for t in ("toph", "top4", "top1")}
        merge(a.out, "fig4", {"cycles": a.cycles, "warmup": a.warmup, "curves": res})
    else:
        res = {f"{p:.2f}": sweep("toph", grid(1.0, a.step), plocal=p, jobs=a.jobs, **kw)
               for p in (0.0, 0.25, 0.5, 0.75, 1.0)}
        merge(a.out, "fig5", {"cycles": a.cycles, "warmup": a.warmup, "curves": res})
    print(f"done in {time.time() - t0:.0f} s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
