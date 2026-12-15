#!/usr/bin/env python3
"""The evidence Q-004 and Q-010 ask for, from the ringnoc model.

    python3 designs/ringnoc/model/campaign.py --out designs/ringnoc/model/results

Every run is deterministic in (experiment, configuration, seed); the output
directory gets one `runs.tsv` row per run, `summary.json`, and a text trace of
the first proven deadlock of the headline configuration. `--jobs` sets the
worker processes (default 8), `--quick` cuts every budget by 10x for a smoke run.

Experiments:

- `dlk`     VER-DLK-001 on one die: the Fig. 9 traffic (every agent sending across
            the turn at full rate), from an idle network, on ARCH-REF-001 and on
            variations of its parameters and bridge placement. Each run stops at
            the first cycle `Network.permanent_deadlock` proves a deadlock, or at
            its budget.
- `rate`    the same traffic and VER-DELIV-001's uniform traffic at offered loads
            below full rate: does a deadlock still form, and when.
- `closed`  Q-004's first reading: closed-loop request/response traffic with at
            most k requests outstanding per requester.
- `long`    the closed loop for 10^7 cycles at the k between the counting bound
            and the first k seen to deadlock.
- `lap`     VER-LAP-001's extra-lap histogram at the defaults, on traffic that does
            not deadlock.
- `starve`  VER-STARVE-001's maxima under adversarial traffic, read at growing run
            lengths, on one ring and on the mesh's one-turn hot spot (Q-010).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import asdict, replace
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from ringnoc_model import Network, Params  # noqa: E402
import ringnoc_traffic as T  # noqa: E402

CHECK_EVERY = 32          # cycles between deadlock proofs
STALL = 50_000            # an accepted flit older than this, with no proof, is a stall


def _pattern(net: Network, spec: dict):
    kind = spec["traffic"]
    args = {k: v for k, v in spec.items() if k not in ("traffic",)}
    fn = {
        "fig9": T.fig9, "fig9_focus": T.fig9_focus, "uniform": T.uniform,
        "closed": T.closed_loop, "hot_responder": T.hot_responder,
        "ring_uniform": T.ring_uniform, "ring_starve": T.ring_starve_injection,
        "ring_hotspot": T.ring_hotspot,
    }[kind]
    fn(net, **args)


def _inflight_max_laps(net: Network) -> int:
    m = 0
    for f in net.inflight.values():
        laps = f.defl + f.defl_bridge
        if laps > m:
            m = laps
    return m


def run_one(job: dict) -> dict:
    """One run: build, drive, watch for a deadlock proof or a stall, record."""
    p = Params(**job["params"])
    net = Network(p, seed=job["seed"])
    _pattern(net, job["traffic"])
    budget = job["cycles"]
    checkpoints = sorted(job.get("checkpoints", []))
    marks = []
    t0 = time.time()
    outcome, proof, at = "ok", None, None
    while net.t < budget:
        chunk = min(CHECK_EVERY, budget - net.t)
        if checkpoints:
            chunk = min(chunk, checkpoints[0] - net.t) if checkpoints[0] > net.t else chunk
        net.run(chunk)
        if checkpoints and net.t >= checkpoints[0]:
            checkpoints.pop(0)
            s = net.stats
            marks.append({
                "cycle": net.t, "delivered": s.delivered,
                "max_head_wait_agent": s.max_head_wait_agent,
                "max_head_wait_bridge": s.max_head_wait_bridge,
                "max_latency": s.max_latency,
                "max_laps_delivered": s.max_laps,
                "max_laps_inflight": _inflight_max_laps(net),
                "oldest_inflight_age": net.oldest_inflight_age(),
            })
        if job.get("watch", True) and not p.single_ring:
            proof = net.permanent_deadlock()
            if proof:
                outcome, at = "deadlock", net.t
                break
        if net.oldest_inflight_age() > STALL:
            outcome, at = "stall", net.t
            break
    net.check_conservation()
    s = net.stats
    return {
        "exp": job["exp"], "config": job["config"], "seed": job["seed"],
        "params": job["params"], "traffic": job["traffic"], "budget": budget,
        "outcome": outcome, "at": at, "cycles": net.t,
        "last_bridge_progress": s.last_bridge_progress if net.bridges else None,
        "delivered": s.delivered, "accepted": s.accepted, "inflight": len(net.inflight),
        "throughput": s.delivered / max(net.t, 1),
        "mean_latency": s.sum_latency / max(s.delivered, 1),
        "max_latency": s.max_latency, "max_head_wait_agent": s.max_head_wait_agent,
        "max_head_wait_bridge": s.max_head_wait_bridge, "max_laps": s.max_laps,
        "lap_hist": dict(sorted(s.lap_hist.items())),
        "lap_hist_dest": dict(sorted(s.lap_hist_dest.items())),
        "lap_hist_bridge": dict(sorted(s.lap_hist_bridge.items())),
        "marks": marks, "proof": proof, "wall_s": round(time.time() - t0, 2),
    }


# ---------------------------------------------------------------- the experiments


def ref(**kw) -> dict:
    return asdict(replace(Params(), **kw))


def experiments(scale: float) -> list[dict]:
    jobs = []
    S = lambda n: max(int(n * scale), 1000)

    def add(exp, config, params, traffic, seeds, cycles, **extra):
        for seed in seeds:
            jobs.append({"exp": exp, "config": config, "params": params, "traffic": traffic,
                         "seed": seed, "cycles": cycles, **extra})

    # --- dlk: VER-DLK-001's one-die test, the reference instance and its neighbours
    seeds = range(1, 101)
    fig9 = {"traffic": "fig9", "rate": 1.0, "tdrain": 0}
    focus = {"traffic": "fig9_focus", "h": 0, "v": 0, "rate": 1.0, "tdrain": 0}
    add("dlk", "ref fig9", ref(), fig9, seeds, S(100_000))
    add("dlk", "ref fig9 one crossing (0,0)", ref(), focus, seeds, S(100_000))
    add("dlk", "ref fig9 clustered bridges", ref(placement="clustered"), fig9, seeds, S(100_000))
    add("dlk", "ref fig9 Tdrain=16", ref(), {**fig9, "tdrain": 16}, seeds, S(100_000))
    for kw in ({"Qi": 8, "Qe": 8, "Bb": 8}, {"Qi": 1, "Qe": 1, "Bb": 1}, {"Bb": 8},
               {"Er": 4}, {"Ti": 8}, {"H": 2}, {"H": 3}, {"full": False}):
        name = "ref fig9 " + " ".join(f"{k}={v}" for k, v in kw.items())
        add("dlk", name, ref(**kw), fig9, range(1, 21), S(100_000))
    add("dlk", "mesh 1x1 (one bridge) fig9", ref(Rh=1, Rv=1), fig9, range(1, 21), S(100_000))
    add("dlk", "mesh 4x8 Nh=16 Nv=8 fig9", ref(Rh=4, Rv=8, Nh=16, Nv=8), fig9, range(1, 11), S(100_000))

    # --- rate: below full rate
    for rate in (0.01, 0.02, 0.05, 0.1, 0.2, 0.3, 0.5):
        add("rate", f"fig9 rate={rate}", ref(), {"traffic": "fig9", "rate": rate, "tdrain": 0},
            range(1, 11), S(1_000_000))
        add("rate", f"uniform rate={rate}", ref(),
            {"traffic": "uniform", "rate": rate, "tdrain": 0, "local": 0.25},
            range(1, 11), S(1_000_000))

    # --- closed: Q-004's first reading
    for k in (1, 2, 4, 6, 7, 8, 10, 12, 16, 32):
        add("closed", f"closed k={k}", ref(),
            {"traffic": "closed", "outstanding": k, "rate": 1.0, "tdrain": 0},
            range(1, 11), S(1_000_000))
    for k in (4, 16):
        add("closed", f"closed k={k} Tdrain=16", ref(),
            {"traffic": "closed", "outstanding": k, "rate": 1.0, "tdrain": 16},
            range(1, 11), S(1_000_000))

    # --- long: the closed loop between the counting bound (k <= 5 cannot form the
    # proven deadlock at the defaults) and the first k that deadlocked in 10^6 cycles
    for k in (6, 8, 10, 11):
        for td in (0, 16):
            add("long", f"closed k={k} Tdrain={td}", ref(),
                {"traffic": "closed", "outstanding": k, "rate": 1.0, "tdrain": td},
                range(1, 9), S(10_000_000))

    # --- lap: VER-LAP-001 at the defaults, on traffic that does not deadlock
    for k in (1, 4):
        add("lap", f"closed k={k}", ref(),
            {"traffic": "closed", "outstanding": k, "rate": 1.0, "tdrain": 0},
            range(1, 6), S(1_000_000))
    for rate in (0.02, 0.05):
        add("lap", f"uniform rate={rate}", ref(),
            {"traffic": "uniform", "rate": rate, "tdrain": 0, "local": 0.25},
            range(1, 6), S(1_000_000))
    add("lap", "ring N=8 uniform rate=0.2", ref(single_ring=8),
        {"traffic": "ring_uniform", "rate": 0.2, "tdrain": 0}, range(1, 6), S(1_000_000))

    # --- starve: VER-STARVE-001, maxima at growing run lengths
    cps = [S(10_000), S(100_000), S(1_000_000), S(4_000_000)]
    for N in (8, 16):
        for slow in (0, 4, 16):
            add("starve", f"ring N={N} injection victim, Tdrain={slow}", ref(single_ring=N),
                {"traffic": "ring_starve", "victim": 0, "slow": slow},
                range(1, 4), cps[-1], checkpoints=cps)
        for slow in (1, 4, 16):
            add("starve", f"ring N={N} hot spot, Tdrain={slow}", ref(single_ring=N),
                {"traffic": "ring_hotspot", "target": 0, "slow": slow},
                range(1, 4), cps[-1], checkpoints=cps)
    for slow in (0, 4, 16):
        add("starve", f"mesh hot responder, Tdrain={slow}", ref(),
            {"traffic": "hot_responder", "slow": slow}, range(1, 4), cps[-1], checkpoints=cps)
    return jobs


# ---------------------------------------------------------------- summary


def summarise(rows: list[dict]) -> dict:
    out = {}
    for r in rows:
        key = f"{r['exp']} | {r['config']}"
        g = out.setdefault(key, {"exp": r["exp"], "config": r["config"], "runs": 0,
                                 "deadlock": 0, "stall": 0, "ok": 0, "at": [],
                                 "budget": r["budget"], "throughput": [], "max_latency": 0,
                                 "max_head_wait_agent": 0, "max_head_wait_bridge": 0,
                                 "max_laps": 0, "lap_hist": {}, "lap_hist_dest": {},
                                 "lap_hist_bridge": {}, "delivered": 0, "marks": {}})
        g["runs"] += 1
        g[r["outcome"]] += 1
        if r["at"] is not None:
            g["at"].append(r["at"])
        g["throughput"].append(r["throughput"])
        g["delivered"] += r["delivered"]
        for k in ("max_latency", "max_head_wait_agent", "max_head_wait_bridge", "max_laps"):
            g[k] = max(g[k], r[k])
        for hk in ("lap_hist", "lap_hist_dest", "lap_hist_bridge"):
            for lap, n in r[hk].items():
                g[hk][str(lap)] = g[hk].get(str(lap), 0) + n
        for m in r["marks"]:
            c = str(m["cycle"])
            agg = g["marks"].setdefault(c, {})
            for k, v in m.items():
                if k != "cycle":
                    agg[k] = max(agg.get(k, 0), v)
    for g in out.values():
        at = sorted(g.pop("at"))
        tp = g.pop("throughput")
        g["deadlock_at"] = ({"min": at[0], "median": at[len(at) // 2], "max": at[-1]} if at else None)
        g["throughput_mean"] = sum(tp) / len(tp)
    return out


def write_trace(job: dict, path: Path):
    """Re-run `job` with an event trace and write the state at its proven deadlock."""
    p = Params(**job["params"])
    net = Network(p, seed=job["seed"], trace=600)
    _pattern(net, job["traffic"])
    proof = None
    while net.t < job["cycles"]:
        net.run(1)
        proof = net.permanent_deadlock()
        if proof:
            break
    lines = [
        f"ringnoc model — the first proven deadlock of '{job['config']}', seed {job['seed']}",
        f"instance: {p.describe()}",
        f"traffic: {json.dumps(job['traffic'])}",
        f"proved at cycle {net.t} (checked every cycle); last bridge move at cycle "
        f"{net.stats.last_bridge_progress}",
        "",
        "the proof (Network.permanent_deadlock):",
        json.dumps(proof, indent=2),
        "",
        "the state; a slot shows the flit's leaving point on this ring — Bhv the bridge",
        "at crossing (h, v), aN agent N — with * for an E-tag mark and [Is] for an I-tag",
        "held by station s; positions p are station*H:",
        net.snapshot(),
        "",
        "the last events before the proof (cycle, event, where, flit or direction):",
    ]
    lines += [" ".join(str(x) for x in e) for e in net.trace]
    path.write_text("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(HERE / "results"))
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--quick", action="store_true", help="every budget / 10")
    ap.add_argument("--only", default="", help="comma-separated experiments to run")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    jobs = experiments(0.1 if a.quick else 1.0)
    if a.only:
        keep = set(a.only.split(","))
        jobs = [j for j in jobs if j["exp"] in keep]
    # the longest first, so the pool's tail is short
    jobs.sort(key=lambda j: -j["cycles"])
    t0 = time.time()
    rows = []
    with Pool(a.jobs) as pool:
        for i, r in enumerate(pool.imap_unordered(run_one, jobs), 1):
            rows.append(r)
            if i % 50 == 0 or i == len(jobs):
                print(f"{i}/{len(jobs)} runs, {time.time() - t0:.0f} s", file=sys.stderr, flush=True)
    rows.sort(key=lambda r: (r["exp"], r["config"], r["seed"]))
    cols = ["exp", "config", "seed", "budget", "outcome", "at", "cycles", "last_bridge_progress",
            "delivered", "inflight", "throughput", "mean_latency", "max_latency",
            "max_head_wait_agent", "max_head_wait_bridge", "max_laps", "wall_s"]
    with open(out / "runs.tsv", "w") as fh:
        fh.write("\t".join(cols) + "\n")
        for r in rows:
            fh.write("\t".join(f"{r[c]:.4f}" if isinstance(r[c], float) else str(r[c]) for c in cols) + "\n")
    summary = summarise(rows)
    meta = {"command": " ".join([Path(sys.argv[0]).name] + sys.argv[1:]),
            "quick": a.quick, "runs": len(rows), "wall_s": round(time.time() - t0, 1),
            "check_every": CHECK_EVERY, "stall": STALL}
    (out / "summary.json").write_text(json.dumps({"meta": meta, "groups": summary}, indent=1) + "\n")
    # the headline trace: the first deadlocking seed of the reference fig9 runs
    for cfg, fname in (("ref fig9", "trace_ref_fig9.txt"),
                       ("ref fig9 one crossing (0,0)", "trace_one_crossing.txt"),
                       ("closed k=12", "trace_closed_k12.txt")):
        dead = [r for r in rows if r["config"] == cfg and r["outcome"] == "deadlock"]
        if dead:
            job = next(j for j in jobs if j["config"] == cfg and j["seed"] == dead[0]["seed"])
            write_trace(job, out / fname)
    print(f"{len(rows)} runs in {time.time() - t0:.0f} s -> {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
