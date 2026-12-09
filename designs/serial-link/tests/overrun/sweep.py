#!/usr/bin/env python3
"""Sweep the two Serial Link clocks and count the flits the receiver drops.

TODO #177b, for Q-002. The suite's `tb_axi_slink` joins two links back to back,
link 1 on a 50 ns system clock and link 2 on 54 ns. This compiles the suite's
sources unchanged, with a copy of the bench whose link 2 period is the sweep
point and with `slink_rx_overrun_check.sv` bound onto both receivers, under the
suite's pinned Verilator. Each point runs one case of the suite's (by default
r0_w100_r0_w0: link 1 writes 100 random bursts to link 2, so link 2's receiver
takes the data), and the result is one row per period:

    period_ns  ratio  verdict  drops_rx1  drops_rx2  first_drop

Only the bench's two clock periods change. The copy is written into the work
directory, never into the fetched package.

    designs/serial-link/tests/overrun/sweep.py --work DIR 54 200 400 ...
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import os
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
SUITE = REPO / "hdl" / "scripts" / "pulp-suite.sh"
BIND = HERE / "slink_rx_overrun_check.sv"
TB = "../../main/test/tb_axi_slink.sv"
FLIT_LOG = False
ORDERED_START = False
TIMEOUT_S = 4 * 3600
SATURATE = False

# With --ordered-start the copy brings the two links up together instead of one
# start_link each, concurrently (TODO #177b). The suite's sequence lets one link
# finish, de-isolate and transmit while the other is still entering or leaving
# reset, and the sweep found two ways that breaks the link once the clocks are
# far enough apart, neither of them an overrun:
#   - a link entering reset raises its forwarded clock once, and a far receiver
#     already out of reset latches that edge as a flit (from 8x);
#   - a link transmits while the far receiver leaves reset mid-flit, and the
#     falling-edge half of that flit is captured as zeros (from 28x).
# Either shifts or corrupts the six-flit framing for the rest of the run. Here
# both links enter reset, then both leave it, then both get their clocks, and
# only once the slower one has had 50 of its cycles are both de-isolated: each
# step is the suite's own register write, only their order across the links
# changes.
START = """    fork
      start_link(apb_master_1, 1);
      start_link(apb_master_2, 2);
    join"""
ORDERED = """    fork
      cfg_write(apb_master_1, `SLINK_REG_CTRL_BASE_ADDR, 32'h300);
      cfg_write(apb_master_2, `SLINK_REG_CTRL_BASE_ADDR, 32'h300);
    join
    #(20 * TckSys1 + 20 * TckSys2);
    fork
      cfg_write(apb_master_1, `SLINK_REG_CTRL_BASE_ADDR, 32'h302);
      cfg_write(apb_master_2, `SLINK_REG_CTRL_BASE_ADDR, 32'h302);
    join
    fork
      cfg_write(apb_master_1, `SLINK_REG_CTRL_BASE_ADDR, 32'h303);
      cfg_write(apb_master_2, `SLINK_REG_CTRL_BASE_ADDR, 32'h303);
    join
    #(50 * TckSys1 + 50 * TckSys2);
    fork
      begin : up_1
        automatic cfg_data_t data;
        cfg_write(apb_master_1, `SLINK_REG_CTRL_BASE_ADDR, 32'h03);
        do cfg_read(apb_master_1, `SLINK_REG_ISOLATED_BASE_ADDR, data); while (data != 0);
      end
      begin : up_2
        automatic cfg_data_t data;
        cfg_write(apb_master_2, `SLINK_REG_CTRL_BASE_ADDR, 32'h03);
        do cfg_read(apb_master_2, `SLINK_REG_ISOLATED_BASE_ADDR, data); while (data != 0);
      end
    join"""


def suite(*args: str) -> str:
    return subprocess.run(["bash", str(SUITE), *args], capture_output=True, text=True,
                          check=True).stdout.strip()


def point(variant: Path, verilator: str, z3: Path, work: Path, tck1: int, tck2: int,
          case_args: list[str]) -> dict:
    d = work / f"tck2_{tck2}"
    d.mkdir(parents=True, exist_ok=True)
    tb = (variant / TB).read_text()
    tb, n1 = re.subn(r"(localparam time\s+TckSys1\s*=\s*)\d+ns;", rf"\g<1>{tck1}ns;", tb)
    tb, n2 = re.subn(r"(localparam time\s+TckSys2\s*=\s*)\d+ns;", rf"\g<1>{tck2}ns;", tb)
    assert n1 == n2 == 1, "the bench's clock periods were not where expected"
    if SATURATE:
        # The suite's master keeps at most 2 transactions in flight and waits up
        # to 100 cycles between beats, which never fills the receive FIFO (its
        # peak is 7 of 32 at every ratio). This lets it keep 16 in flight and
        # wait for nothing, so the credits, not the master, bound the traffic.
        tb, n = re.subn(r"\.MAX_(READ|WRITE)_TXNS(\s*)\(\s*\d+\s*\)", r".MAX_\1_TXNS\2( 16 )", tb)
        assert n >= 2, "the master's transaction limits were not where expected"
        tb, n = re.subn(r"\.(\w+)_MAX_WAIT_CYCLES(\s*)\(\s*\d+\s*\)", r".\1_MAX_WAIT_CYCLES\2( 0 )", tb)
        assert n >= 6, "the masters' wait ranges were not where expected"
    if ORDERED_START:
        assert tb.count(START) == 1, "the bench's start-up fork was not where expected"
        tb = tb.replace(START, ORDERED)
    (d / "tb_axi_slink.sv").write_text(tb)
    flist = []
    for line in (variant / "verilator" / "tb_axi_slink" / "filelist.f").read_text().splitlines():
        line = line.strip()
        if line == TB:
            line = str(d / "tb_axi_slink.sv")
        elif line.startswith("+incdir+"):
            line = "+incdir+" + str((variant / line[len("+incdir+"):]).resolve())
        elif line and not line.startswith("+"):
            line = str((variant / line).resolve())
        flist.append(line)
    flist.append(str(BIND))
    (d / "filelist.f").write_text("\n".join(flist) + "\n")
    env = dict(os.environ, PATH=f"{z3}:{os.environ['PATH']}")
    args = [a for a in (variant / "verilator" / "tb_axi_slink" / "verilator.args").read_text().split()]
    b = subprocess.run([verilator, "-Wno-fatal", "--top-module", "tb_axi_slink", "--Mdir",
                        str(d / "obj"), *args, "-f", str(d / "filelist.f")],
                       capture_output=True, text=True, env=env, cwd=variant)
    if b.returncode:
        return {"tck2": tck2, "verdict": "build-failed", "log": b.stderr[-1500:]}
    extra = [f"+slink_flit_log={d / 'flits.log'}"] if FLIT_LOG else []
    (d / "flits.log").unlink(missing_ok=True)
    # Straight to the log, so a run that stalls can be read while it runs.
    with open(d / "run.log", "w") as log:
        try:
            r = subprocess.run([str(d / "obj" / "Vtb_axi_slink"), "+verilator+seed+1", *case_args,
                                *extra], stdout=log, stderr=subprocess.STDOUT, env=env, cwd=d,
                               timeout=TIMEOUT_S)
            rc = r.returncode
        except subprocess.TimeoutExpired:
            rc = "timeout"
    out = (d / "run.log").read_text()
    drops = [int(m) for m in re.findall(r"\[OVERRUN\] \S+: (\d+) dropped", out)]
    peaks = [int(m) for m in re.findall(r"peak fill (\d+)", out)]
    first = re.search(r"first dropped flit at (\d+)", out)
    passed = bool(re.search(r"^TEST PASSED$", out, re.M))
    verdict = "timeout" if rc == "timeout" else "pass" if passed and rc == 0 else "fail"
    return {"tck2": tck2, "verdict": verdict, "drops": drops, "peaks": peaks,
            "first": first.group(1) if first else "-", "rc": rc}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("periods", nargs="+", type=int, help="link 2 system clock periods, ns")
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--tck1", type=int, default=50)
    ap.add_argument("--case", default="r0_w100_r0_w0")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--flit-log", action="store_true",
                    help="log every flit sent and received to <work>/tck2_<p>/flits.log")
    ap.add_argument("--timeout", type=int, default=4 * 3600, help="seconds per point")
    ap.add_argument("--saturate", action="store_true",
                    help="16 transactions in flight and no waits (see SATURATE)")
    ap.add_argument("--ordered-start", action="store_true",
                    help="bring both links up step by step together (see ORDERED)")
    a = ap.parse_args()
    global FLIT_LOG, ORDERED_START, TIMEOUT_S, SATURATE
    FLIT_LOG, ORDERED_START, TIMEOUT_S = a.flit_log, a.ordered_start, a.timeout
    SATURATE = a.saturate
    suite("check", "serial-link")
    pkg = Path(suite("where", "serial-link"))
    variant = pkg / "variants" / "default"
    verilator = subprocess.run(["bash", str(SUITE), "simulator", "serial-link"],
                               capture_output=True, text=True, check=True).stdout.strip()
    z3 = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "verilax/verilator/z3/bin"
    case_args = (pkg / "data" / "tb_axi_slink" / a.case / "run.args").read_text().split()
    a.work.mkdir(parents=True, exist_ok=True)
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        futs = [ex.submit(point, variant, verilator, z3, a.work, a.tck1, p, case_args)
                for p in a.periods]
        rows = sorted((f.result() for f in futs), key=lambda r: r["tck2"])
    print("period_ns\tratio\tverdict\tdrops_rx2\tdrops_rx1\tpeak_rx2\tpeak_rx1\tfirst_drop_ps")
    for r in rows:
        if r["verdict"] == "build-failed":
            print(f"{r['tck2']}\t-\tbuild-failed\t-\t-\t-\n{r['log']}")
            continue
        d = r["drops"] + ["-"] * (2 - len(r["drops"]))
        k = r["peaks"] + ["-"] * (2 - len(r["peaks"]))
        print(f"{r['tck2']}\t{r['tck2'] / a.tck1:.2f}\t{r['verdict']}\t{d[0]}\t{d[1]}\t"
              f"{k[0]}\t{k[1]}\t{r['first']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
