#!/usr/bin/env python3
"""ORFS's `aes_cipher_top` against this design's golden model: the gate before
any layout is measured, and the activity run its power is annotated with.

    orfs_driver.py --out <dir>                          # the RTL, every VER-GOLD-001 request
    orfs_driver.py --out <dir> --netlist <6_final.v>    # a routed netlist, with ASAP7 cell models
    orfs_driver.py --netlist <v> --out <dir> --vcd <vcd> --period-ticks <n> --timescale <ts>
                                                        # hdl/scripts/power.sh --driver

**What is simulated is the core itself.** Without `--netlist` it is ORFS's
Verilog read in place from the submodule (`$ORFS_DIR/designs/src/aes`, the
files ORFS's own config.mk lists: every `*.v` there), so nothing of it is
copied into this tree. With `--netlist` it is a netlist ORFS made of it.

**The protocol is the core's own, and it is not this design's.** The core has
no handshake: `ld` high for one cycle loads `key` and `text_in`; `done` is high
for the one cycle in which `text_out` holds the ciphertext, eleven edges after
the `ld` edge; `text_out` changes every cycle otherwise. `ld` in the cycle that
`done` would rise suppresses `done` (`done <= ... & !ld`), so a stream that
reads its results off `done` issues one request every **12** cycles — one more
than this design's 11 (CON-RATE-001). Every request here is issued in the cycle
after its predecessor's `done`, which is that rate. The reset is active low and
clears only the round counter.

**The judgement is the oracle's.** Each `done` cycle's `text_out` is compared
with `aes_model.encrypt(key, pt)` of the request it answers, in order; a
missing, extra or wrong result is a failure, and no power figure is printed for
a netlist that computes something else.

As power.sh's driver (the `--vcd` form, power.sh's A DESIGN'S OWN DRIVER) it
drives 400 of VER-GOLD-001's random requests back to back — the stimulus
designs/aes/tests/power_driver.py drives through `aes128_top` — and prints
`scope=... cycles=...` last. Stdlib only, plus hdl/scripts/rtlsim.py.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
TESTS = REPO / "designs" / "aes" / "tests"
sys.path.insert(0, str(REPO / "hdl" / "scripts"))
sys.path.insert(0, str(TESTS))
import rtlsim  # noqa: E402
import aes_model  # noqa: E402
import aes_stimulus as stim  # noqa: E402

TOP = "aes_cipher_top"
SIM_SRC = HERE / "sim" / "orfs_sim.cpp"
LATENCY = 12            # ld cycle to the cycle after `done`'s edge, inclusive (see the docstring)
POWER_REQUESTS = 400    # as designs/aes/tests/power_driver.py
RESET_CYCLES = 2        # rst low; their outputs are not judged (see check)


def orfs_dir() -> Path:
    """`$ORFS_DIR/flow`, asked of hdl/scripts/toolchains.sh like every script here."""
    if os.environ.get("ORFS_DIR"):
        return Path(os.environ["ORFS_DIR"])
    out = subprocess.run(["bash", "-c", '. "$1/hdl/scripts/toolchains.sh" >/dev/null 2>&1; '
                          'printf "%s" "${ORFS_DIR}"', "orfs", str(REPO)],
                         text=True, capture_output=True)
    if not out.stdout:
        raise SystemExit("orfs_driver: toolchains.sh named no ORFS_DIR")
    return Path(out.stdout)


def rtl_sources() -> list[Path]:
    """ORFS's own list: `$(sort $(wildcard $(DESIGN_HOME)/src/aes/*.v))`."""
    src = orfs_dir() / "designs" / "src" / "aes"
    files = sorted(src.glob("*.v"))
    if not files:
        raise SystemExit(f"orfs_driver: no Verilog under {src}")
    return files


def cell_models(derive: Path, vt: str) -> list[Path]:
    """`asap7_cell_models`' answer, through the script that owns it."""
    script = ('REPO_DIR="$1"; . "$1/hdl/scripts/toolchains.sh" >/dev/null 2>&1; '
              '. "$1/hdl/scripts/asap7-cells.sh"; '
              'asap7_cell_models "$1" "$2" "$3" || exit 1; printf "%s\\n" "${ASAP7_CELL_V[@]}"')
    out = subprocess.run(["bash", "-c", script, "cells", str(REPO), str(derive), vt],
                         text=True, capture_output=True)
    if out.returncode != 0:
        raise SystemExit(f"orfs_driver: no ASAP7 cell models: {out.stderr.strip()}")
    return [Path(p) for p in out.stdout.split()]


def model(out: Path, netlist: Path | None, timescale: str | None) -> rtlsim.Model:
    if netlist is None:
        src = rtl_sources()
        sources = (*src, SIM_SRC)
        args = (f"+incdir+{src[0].parent}", "--no-timing", "-Wno-STMTDLY")
    else:
        sources = (netlist.resolve(), *cell_models(out / "cells", "RVT"), SIM_SRC)
        args = ("--trace-underscore", "--x-assign", "0", "--x-initial", "0",
                "-Wno-MULTIDRIVEN", "-Wno-PINMISSING")
    if timescale:
        args = (*args, "--timescale", f"{timescale}/{timescale}")
    return rtlsim.Model(top=TOP, sources=sources, out=out, exe="orfs_sim",
                        args=("-Wno-WIDTH", "-Wno-UNOPTFLAT", "-Wno-fatal", *args))


def program(reqs: list[stim.Request]) -> list[tuple[int, int, int, int]]:
    """(rst, ld, key, pt) per cycle: two reset cycles, then each request's `ld`
    cycle and eleven idle ones, then one cycle to see the last `done`. Key and
    text stay on the ports between loads, as a bus that holds its last value."""
    cyc = [(0, 0, 0, 0)] * RESET_CYCLES
    for r in reqs:
        cyc.append((1, 1, r.key, r.pt))
        cyc += [(1, 0, r.key, r.pt)] * (LATENCY - 1)
    cyc.append((1, 0, reqs[-1].key, reqs[-1].pt))
    return cyc


def run(exe: Path, cyc, vcd: Path | None, half_ticks: int) -> list[tuple[int, int]]:
    text = f"P {len(cyc)}\n" + "".join(f"{a} {b} {k:032x} {p:032x}\n" for a, b, k, p in cyc)
    env = dict(os.environ)
    if vcd:
        env["RTLSIM_VCD"] = str(vcd)
        if half_ticks:
            env["RTLSIM_HALF_TICKS"] = str(half_ticks)
    proc = subprocess.run([str(exe)], input=text, text=True, env=env,
                          capture_output=True)
    if proc.returncode != 0:
        raise SystemExit(f"orfs_driver: the harness exited {proc.returncode}: {proc.stderr[-2000:]}")
    lines = proc.stdout.splitlines()
    if lines[-1:] != ["E"] or len(lines) != len(cyc) + 1:
        raise SystemExit("orfs_driver: the harness's output does not match the program")
    return [(int(d), int(ct, 16)) for d, ct in (l.split() for l in lines[:-1])]


def check(reqs: list[stim.Request], trace) -> tuple[list[str], list[int]]:
    """Every `done` cycle against the oracle, in order; and the cycle each came in.

    The reset cycles' outputs are not judged. The core resets only its round
    counter, and `done` is a flop of its own whose value before the first edge
    is whatever the simulator starts it at: a routed netlist started at zero
    can present `done = 1` in cycle 0 (ORFS's 660 ps layout does, through an
    inverting flop), which is power-up state, not a result. From the first
    cycle after reset every output is defined, and every one is judged."""
    got = [(t, ct) for t, (d, ct) in enumerate(trace) if d == 1 and t >= RESET_CYCLES]
    bad = []
    if len(got) != len(reqs):
        bad.append(f"{len(got)} done cycles for {len(reqs)} requests")
    for i, (r, (t, ct)) in enumerate(zip(reqs, got)):
        want = aes_model.encrypt(r.key, r.pt)
        if ct != want:
            bad.append(f"request {i} ({r.tag}) at cycle {t}: {ct:032x}, oracle {want:032x}")
    return bad, [t for t, _ in got]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--netlist", type=Path)
    ap.add_argument("--vcd", type=Path)
    ap.add_argument("--period-ticks", type=int, default=0)
    ap.add_argument("--timescale")
    ap.add_argument("--workload", default="streaming", choices=("streaming",))
    ap.add_argument("--requests", type=int, help="the first N of VER-GOLD-001's set (default: all "
                    "without --vcd, 400 random with it)")
    a = ap.parse_args(argv)
    if a.vcd and (a.period_ticks <= 0 or a.period_ticks % 2):
        raise SystemExit(f"orfs_driver: --period-ticks {a.period_ticks} is not an even tick count")

    a.out.mkdir(parents=True, exist_ok=True)
    try:
        exe = rtlsim.build(model(a.out, a.netlist, a.timescale if a.vcd else None))
    except rtlsim.RtlsimError as e:
        raise SystemExit(f"orfs_driver: {e}") from None
    reqs = stim.gold_requests()
    if a.vcd:
        reqs = [r for r in reqs if r.tag == "random"][:a.requests or POWER_REQUESTS]
    elif a.requests:
        reqs = reqs[:a.requests]
    cyc = program(reqs)
    trace = run(exe, cyc, a.vcd, a.period_ticks // 2)
    bad, when = check(reqs, trace)
    if bad:
        for b in bad[:10]:
            print(f"orfs_driver: {b}", file=sys.stderr)
        raise SystemExit("orfs_driver: the core disagrees with the oracle; "
                         "no figure for a block that computes something else")
    gaps = {b - a for a, b in zip(when, when[1:])}
    what = "netlist" if a.netlist else "rtl"
    # scope= first: power.sh reads it as the line's leading field.
    print(f"scope=TOP/{TOP} workload={a.workload} streams=1 cycles={len(cyc)} "
          f"samples={len(reqs)} matched={len(reqs)} of={what} "
          f"cycles_per_block={','.join(map(str, sorted(gaps)))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
