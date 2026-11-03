#!/usr/bin/env python3
"""Verify pyCircuit-generated C++ and Verilog against the Python reference model.

    hdl/verif/verify_rtl.py                      # repro_multiwrite, exhaustive stimulus
    hdl/verif/verify_rtl.py --keep               # keep the build dir and print its path
    hdl/verif/verify_rtl.py --pycircuit <path>   # override the pyCircuit checkout

What it does, per design (pyCircuit 6, PTO-ISA):

  1. pycircuit compile + link the design ONCE        -> <design>.ac, one verified final design
  2. pycircuit emit --target cpp from that .ac       -> C++ model -> g++ with a typed-DUT driver
  3. pycircuit emit --target verilog --rtl-mode physical from the SAME .ac
     -> hdl/scripts/pyc_export.py wrapper -> sv2v -DSYNTHESIS -> one Verilog file,
     exactly as hdl/scripts/gen-rtl.sh produces it -> verilate with a matching driver
  4. run the Python reference model from reference_model.py
  5. drive all three with identical stimulus and diff the per-cycle outputs

The Python model is the **oracle** — see reference_model.py for why neither generated
backend can referee the other. Exit code is 0 only when both backends match Python on
every cycle; any mismatch prints the offending cycles and exits 1. A build or tool
failure exits 2. That makes this usable as a regression gate on the compiler.

Clocking. One stimulus row is one clock cycle, and both drivers spend it the same way:
inputs applied with the clock low, the output sampled (the register's old Q), then the
clock driven high — the rising edge that commits. In the C++ model that is two
Work/Xfer sampling epochs per row (clk=0, then clk=1), because one epoch is one
sampling instant, not a clock period (docs/development/agent-frontend-guide.md, "Typed
DUT and runner"). Both start with a host/power-on state, then one cycle with `rst` high
(the primitives' reset is synchronous) before the first row.

The pyCircuit checkout defaults to `<repo>/toolchains/pycircuit6`, or the main
checkout's when this worktree's submodule is empty (as hdl/scripts/toolchains.sh
does); `PYCIRCUIT6_ROOT` or `--pycircuit` override it, and `PYCIRCUIT6_BIN` overrides
its installed tools (default `<root>/.pycircuit_out/toolchain/install/bin`). It needs
`g++`, `verilator` and `sv2v` on PATH (`SV2V` overrides the last).
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
PYC_EXPORT = REPO_ROOT / "hdl" / "scripts" / "pyc_export.py"
sys.path.insert(0, str(HERE))

import reference_model  # noqa: E402

#: The pyCircuit Module each repro file roots its design at.
ROOT_MODULE = {"repro_multiwrite": "Multiwrite"}

#: pyCircuit's own clock and reset inputs; both drivers run them, the stimulus does not.
CLOCK_RESET = {"pyc_clk", "pyc_rst"}

# --------------------------------------------------------------------------- #
# environment
# --------------------------------------------------------------------------- #


def _main_checkout() -> Path | None:
    r = subprocess.run(["git", "-C", str(REPO_ROOT), "rev-parse", "--path-format=absolute",
                        "--git-common-dir"], capture_output=True, text=True)
    return Path(r.stdout.strip()).parent if r.returncode == 0 and r.stdout.strip() else None


def pycircuit_root(override: str | None) -> Path:
    raw = override or os.environ.get("PYCIRCUIT6_ROOT")
    if raw:
        root = Path(raw).expanduser().resolve()
    else:
        # hdl/scripts/toolchains.sh's rule: this checkout's submodule when it is
        # populated, else the main checkout's (a fresh worktree's is empty).
        root = (REPO_ROOT / "toolchains" / "pycircuit6").resolve()
        main = _main_checkout()
        if not any(root.iterdir() if root.is_dir() else ()) and main is not None:
            alt = main / "toolchains" / "pycircuit6"
            if alt.is_dir() and any(alt.iterdir()):
                root = alt.resolve()
    if not (root / "include" / "verilog").is_dir():
        sys.exit(
            f"{root} has no include/verilog — not a pyCircuit 6 checkout.\n"
            "Populate the submodule (git submodule update --init "
            "toolchains/pycircuit6) or pass --pycircuit."
        )
    return root


def pycircuit_bin(root: Path) -> Path:
    raw = os.environ.get("PYCIRCUIT6_BIN")
    d = Path(raw).expanduser().resolve() if raw else (
        root / ".pycircuit_out" / "toolchain" / "install" / "bin")
    if not (d / "pycircuit").is_file():
        sys.exit(f"pycircuit not built at {d / 'pycircuit'}\n"
                 f"Build it from the same checkout (see toolchains/README.md):\n"
                 f"  PYC_BUILD_TESTING=OFF bash {root}/tools/pyc build")
    return d


def need(tool: str) -> str:
    p = shutil.which(tool)
    if not p:
        sys.exit(f"required tool not on PATH: {tool}")
    return p


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


class ToolFailure(Exception):
    pass


def must(cmd: list[str], what: str, **kw) -> subprocess.CompletedProcess:
    r = run(cmd, **kw)
    if r.returncode != 0:
        raise ToolFailure(f"{what} failed (exit {r.returncode})\n"
                          f"$ {' '.join(cmd)}\n{r.stdout[-4000:]}\n{r.stderr[-4000:]}")
    return r


# --------------------------------------------------------------------------- #
# ports — read from the ports.json `pycircuit emit` writes beside each target
# --------------------------------------------------------------------------- #


class Ports:
    """Data inputs and outputs of the root module, in ports.json order.

    `inputs`/`outputs` are (name, width) pairs, with the clock and reset taken out —
    both drivers run those themselves. `wire` maps a name to its C++ member (pyCircuit
    hex-mangles its own clock/reset there, `pyc_7079635f636c6b` = "pyc_clk").
    """

    def __init__(self, ports_json: Path) -> None:
        doc = json.loads(ports_json.read_text())
        self.wire = {p["name"]: p["wire"] for p in doc["inputs"] + doc["outputs"]}
        self.inputs = [(p["name"], p["width"]) for p in doc["inputs"]
                       if p["name"] not in CLOCK_RESET]
        self.outputs = [(p["name"], p["width"]) for p in doc["outputs"]]
        missing = CLOCK_RESET - set(self.wire)
        if missing:
            raise ToolFailure(f"{ports_json}: no {sorted(missing)} input — the design has "
                              "no register, so there is nothing to clock")
        for _, w in self.inputs + self.outputs:
            if w > 64:
                raise ToolFailure("a port wider than 64 bits; the drivers read uint64")


# --------------------------------------------------------------------------- #
# generated drivers
# --------------------------------------------------------------------------- #

CPP_TB = """// generated by verify_rtl.py — drives the pycircuit C++ model through its typed DUT
#include "pycircuit_system.hpp"
#include "gfsim/SimExecutor.h"

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string_view>
#include <vector>

template <unsigned W> static auto known(std::uint64_t v) {{
  return gfsim::wire<gfsim::Bits<W>>::known(gfsim::Bits<W>{{v}});
}}

int main() {{
  pyc_dut dut(1);
  gfsim::SimExecutor executor(dut.system(), dut.observations(), {{}});
  constexpr std::string_view config =
      "{{\\"deadlock_window\\":null,\\"max_domain_cycles\\":{{}},\\"max_ticks\\":{max_ticks},"
      "\\"schema\\":\\"pycircuit-model-config\\",\\"version\\":\\"1\\"}}";
  if (executor.ConfigureJson(reinterpret_cast<const std::uint8_t *>(config.data()),
                             config.size()) != PYCIRCUIT_MODEL_STATUS_V1_OK) {{
    std::fprintf(stderr, "model config rejected\\n");
    return 2;
  }}

  pyc_dut::Inputs in{{}};
{zero_inputs}
  // One Work/Xfer sampling epoch with these inputs and clock/reset levels. The
  // clock is driven explicitly; a register commits on the epoch whose clock level
  // rises from the previous epoch's. Outputs are that Work's old-Q snapshot.
  auto epoch = [&](unsigned clk, unsigned rst) {{
    in.{clk} = known<1>(clk);
    in.{rst} = known<1>(rst);
    dut.drive(in);
    PycircuitModelStepResultV1 r{{sizeof(r)}};
    if (executor.Step(&r) != PYCIRCUIT_MODEL_STATUS_V1_OK) {{
      std::fprintf(stderr, "model step failed at epoch %llu\\n",
                   (unsigned long long)executor.cycles());
      std::exit(2);
    }}
  }};

  dut.drive(in);
  if (executor.Reset() != PYCIRCUIT_MODEL_STATUS_V1_OK) {{
    std::fprintf(stderr, "model reset failed\\n");
    return 2;
  }}
  epoch(0, 1); epoch(1, 1);           // one cycle with the reset pin high

  char line[4096];
  while (std::fgets(line, sizeof line, stdin)) {{
    std::vector<std::uint64_t> v;
    for (char *tok = std::strtok(line, " \\t\\n"); tok; tok = std::strtok(nullptr, " \\t\\n"))
      v.push_back(std::strtoull(tok, nullptr, 0));
    if (v.size() < {n_in}) continue;
    std::size_t k = 0;
{set_inputs}
    epoch(0, 0);                      // clock low: sample old Q
    const auto out = dut.sample();
{print_outputs}
    std::printf("\\n");
    epoch(1, 0);                      // rising edge: commit
  }}
  return 0;
}}
"""

VERILATOR_TB = """// generated by verify_rtl.py — drives the verilated gen-rtl netlist
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include "V{top}.h"
#include "verilated.h"

int main(int argc, char **argv) {{
  Verilated::commandArgs(argc, argv);
  V{top} *dut = new V{top};

  dut->clk = 0; dut->rst = 1; dut->eval();
  dut->clk = 1; dut->eval();          // one cycle with the reset pin high
  dut->clk = 0; dut->rst = 0; dut->eval();

  char line[4096];
  while (std::fgets(line, sizeof line, stdin)) {{
    std::vector<std::uint64_t> v;
    for (char *tok = std::strtok(line, " \\t\\n"); tok; tok = std::strtok(nullptr, " \\t\\n"))
      v.push_back(std::strtoull(tok, nullptr, 0));
    if (v.size() < {n_in}) continue;
    std::size_t k = 0;
{set_inputs}
    dut->clk = 0; dut->eval();        // clock low: sample old Q
    std::printf("{fmt}\\n"{read_outputs});
    dut->clk = 1; dut->eval();        // rising edge: commit
  }}
  delete dut;
  return 0;
}}
"""


def gen_cpp_tb(ports: Ports, max_ticks: int) -> str:
    zero = "\n".join(f"  in.{ports.wire[n]} = known<{w}>(0);" for n, w in ports.inputs)
    sets = "\n".join(f"    in.{ports.wire[n]} = known<{w}>(v[k++]);" for n, w in ports.inputs)
    # An output with an X/Z bit prints as "x": it cannot equal any reference value.
    prints = "\n".join(
        f'    if (out.{ports.wire[n]}.isFullyKnown()) '
        f'std::printf("{"" if i == 0 else " "}%llu", '
        f'(unsigned long long)out.{ports.wire[n]}.value().value());\n'
        f'    else std::printf("{"" if i == 0 else " "}x");'
        for i, (n, _) in enumerate(ports.outputs))
    return CPP_TB.format(max_ticks=max_ticks, zero_inputs=zero, set_inputs=sets,
                         print_outputs=prints, n_in=len(ports.inputs),
                         clk=ports.wire["pyc_clk"], rst=ports.wire["pyc_rst"])


def gen_verilator_tb(ports: Ports, top: str) -> str:
    sets = "\n".join(f"    dut->{n} = v[k++];" for n, _ in ports.inputs)
    fmt = " ".join("%llu" for _ in ports.outputs)
    reads = "".join(f", (unsigned long long)dut->{n}" for n, _ in ports.outputs)
    return VERILATOR_TB.format(top=top, n_in=len(ports.inputs), set_inputs=sets,
                               fmt=fmt, read_outputs=reads)


# --------------------------------------------------------------------------- #
# stimulus
# --------------------------------------------------------------------------- #


def exhaustive_multiwrite(n_ports: int = 3, width: int = 8) -> list[dict[str, int]]:
    """Every combination of the guards, with per-port distinguishable data.

    Distinct data values matter: if two ports carried the same payload a wrong winner
    would be invisible. `0x11, 0x22, 0x33` make the winner readable straight off the
    output. Each write cycle is followed by an all-quiet cycle, which checks the hold
    path.
    """
    data = {f"data{i}": 0x11 * (i + 1) for i in range(n_ports)}
    rows: list[dict[str, int]] = []
    for bits in itertools.product([0, 1], repeat=n_ports):
        row = dict(data)
        row.update({f"we{i}": bits[i] for i in range(n_ports)})
        rows.append(row)
        quiet = dict(data)
        quiet.update({f"we{i}": 0 for i in range(n_ports)})
        rows.append(quiet)          # observe the write, then confirm it holds
    return rows


STIMULUS = {"repro_multiwrite": exhaustive_multiwrite}


# --------------------------------------------------------------------------- #
# main flow
# --------------------------------------------------------------------------- #


def write_tally(path: Path, **fields) -> None:
    """The stimulus tally, in the shape `hdl/scripts/conform.sh` documents.

    Two fields are the contract — `compared`, comparisons made against an
    independent oracle, and `matched`, those of them that agreed. The rest is
    this checker's own context. `scripts/flow.sh` reads it to state what the
    stage drove beside whether it passed, because "PASS" over sixteen cycles and
    "PASS" over six million are the same word for different claims.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{k}\t{v}\n" for k, v in fields.items()))


def build_and_run(design: str, root: Path, work: Path, verbose: bool,
                  tally: Path | None = None) -> int:
    bindir = pycircuit_bin(root)
    pyc = str(bindir / "pycircuit")
    prefix = bindir.parent                  # the install prefix: include/, lib/
    primitives = sorted((root / "include" / "verilog").glob("*.v"))
    sv2v = os.environ.get("SV2V") or need("sv2v")
    python = sys.executable
    top = design.replace("repro_", "")       # the Verilog wrapper's module name
    src = HERE / f"{design}.py"

    # 1. one linked design
    print(f"[1/5] pycircuit compile + link {design}.py "
          f"(pyCircuit {_rev(root)})")
    unit = work / "units" / design
    final = work / f"{design}.ac"
    unit.parent.mkdir(parents=True, exist_ok=True)
    must([pyc, "compile", "-c", str(src), "--source-root", str(HERE), "-o", str(unit)],
         "pycircuit compile")
    must([pyc, "link", str(unit), "--top", f"{design}.{ROOT_MODULE[design]}",
          "-o", str(final)], "pycircuit link")

    # 2. C++ backend
    print(f"[2/5] pycircuit emit --target cpp      from {final.name} + compile driver")
    cpp = work / "cpp"
    must([pyc, "emit", str(final), "--target", "cpp", "-o", str(cpp)], "pycircuit emit cpp")
    ports = Ports(cpp / "ports.json")
    print(f"      inputs={[n for n, _ in ports.inputs]}  outputs={[n for n, _ in ports.outputs]}")
    stim = STIMULUS[design]()
    max_ticks = 2 * (len(stim) + 1) + 16    # two epochs per cycle, plus the reset cycle
    (work / "tb_cpp.cpp").write_text(gen_cpp_tb(ports, max_ticks))
    must([need("g++"), "-std=c++20", "-O1", "-I", str(cpp), "-I", str(prefix / "include"),
          str(work / "tb_cpp.cpp"), *map(str, sorted((cpp / "sources").glob("*.cpp"))),
          str(prefix / "lib" / "libpyc6_runtime.a"), "-pthread",
          "-o", str(work / "sim_cpp")], "g++ (C++ model)", cwd=work)

    # 3. Verilog backend, the gen-rtl.sh route
    print(f"[3/5] pycircuit emit --target verilog --rtl-mode physical from {final.name}"
          " + sv2v + verilate")
    vout = work / "verilog"
    must([pyc, "emit", str(final), "--target", "verilog", "--rtl-mode", "physical",
          "-o", str(vout)], "pycircuit emit verilog")
    vports = Ports(vout / "ports.json")
    if (vports.inputs, vports.outputs) != (ports.inputs, ports.outputs):
        raise ToolFailure("the C++ and Verilog emits disagree on the port list "
                          "(cpp/ports.json vs verilog/ports.json)")
    wrapper = work / f"{top}_ports.sv"
    wrapper.write_text(must([python, str(PYC_EXPORT), "wrapper", str(vout / "ports.json"), top],
                            "pyc_export.py wrapper").stdout)
    emitted = sorted(p for p in vout.rglob("*") if p.suffix in (".v", ".sv"))
    gen_v = work / f"{top}.v"
    gen_v.write_text(must([sv2v, "-DSYNTHESIS", "--top", top, *map(str, emitted),
                           str(wrapper), *map(str, primitives)], "sv2v").stdout)
    (work / "tb_verilog.cpp").write_text(gen_verilator_tb(ports, top))
    vdir = work / "obj_dir"
    # -j1 deliberately: this host is shared with multi-hour, tens-of-GiB OpenROAD runs
    # and the kernel OOM killer picks the largest RSS. A small module does not need
    # parallelism, and one rule beats a per-run judgement call (#H80).
    vres = run([need("verilator"), "--cc", "--exe", "--build", "-j", "1",
                "-Wno-WIDTH", "-Wno-UNOPTFLAT", "-Wno-fatal",
                "--top-module", top, "-Mdir", str(vdir),
                "-o", "sim_verilog", str(gen_v), str(work / "tb_verilog.cpp")],
               cwd=work)
    if vres.returncode != 0:
        print("      verilator FAILED:\n" + vres.stdout[-3000:] + vres.stderr[-3000:])
        return 2
    multidriven = [ln for ln in (vres.stdout + vres.stderr).splitlines()
                   if "MULTIDRIVEN" in ln]
    if multidriven:
        print(f"      ⚠ verilator reports {len(multidriven)} MULTIDRIVEN warning(s) — "
              "the multi-driver defect, visible at elaboration:")
        for ln in multidriven[:4]:
            print("        " + ln.strip()[:150])

    # 4. reference
    print("[4/5] run reference model")
    ref_rows = reference_model.REFERENCES[design](stim)
    lines = "".join(
        " ".join(str(vec.get(n, 0)) for n, _ in ports.inputs) + "\n" for vec in stim
    )

    # 5. run both backends
    print("[5/5] run both backends and diff")
    out_cpp = must([str(work / "sim_cpp")], "C++ sim", input=lines, cwd=work).stdout
    out_v = must([str(vdir / "sim_verilog")], "verilated sim", input=lines, cwd=work).stdout

    names = [n for n, _ in ports.outputs]

    def parse(out: str) -> list[dict[str, int | str]]:
        return [dict(zip(names, (int(x) if x != "x" else "x" for x in line.split())))
                for line in out.strip().splitlines()]

    cpp_rows, v_rows = parse(out_cpp), parse(out_v)
    n = min(len(ref_rows), len(cpp_rows), len(v_rows))
    if n == 0:
        print("no output rows — nothing compared")
        if tally:
            write_tally(tally, compared=0, matched=0, cycles=0, backends=2)
        return 2
    if not (len(ref_rows) == len(cpp_rows) == len(v_rows)):
        print(f"row counts differ: python {len(ref_rows)}, c++ {len(cpp_rows)}, "
              f"verilog {len(v_rows)} — comparing the first {n}")

    bad_cpp = [i for i in range(n) if cpp_rows[i] != ref_rows[i]]
    bad_v = [i for i in range(n) if v_rows[i] != ref_rows[i]]
    bad_xx = [i for i in range(n) if cpp_rows[i] != v_rows[i]]

    hdr = f"{'cyc':>4} {'stimulus':<40} {'python':>8} {'c++':>8} {'verilog':>8}"
    print("\n" + hdr)
    print("-" * len(hdr))
    out0 = names[0]
    for i in range(n):
        if verbose or i in bad_cpp or i in bad_v:
            # "we=101 data0=0x11 data2=0x33": the guards, port 0 first, then the
            # payload of each enabled port.
            wes = sorted(k for k in stim[i] if k.startswith("we"))
            st = " ".join([f"we={''.join(str(stim[i][k]) for k in wes)}"] + [
                f"data{k[2:]}={stim[i][f'data{k[2:]}']:#x}" for k in wes if stim[i][k]])
            flag = "" if (i not in bad_cpp and i not in bad_v) else "  <-- MISMATCH"
            print(f"{i:>4} {st[:40]:<40} "
                  f"{ref_rows[i][out0]!s:>8} "
                  f"{cpp_rows[i].get(out0)!s:>8} "
                  f"{v_rows[i].get(out0)!s:>8}{flag}")

    print(f"\ncycles compared        : {n}")
    print(f"C++     vs python      : {len(bad_cpp)} mismatch(es)")
    print(f"verilog vs python      : {len(bad_v)} mismatch(es)")
    print(f"verilog vs C++         : {len(bad_xx)} mismatch(es)")

    # Two comparisons per cycle, because two backends are each checked against
    # the oracle. `bad_xx` is not a third: it is the two above restated, and
    # counting it would inflate the denominator with a comparison that has no
    # independent oracle behind it.
    if tally:
        # `subject` names what was compared, and it is not the design under the
        # build root this file is written into: this check is a fixed pyCircuit
        # regression, the same stimulus for every design in the repository.
        write_tally(tally, subject=f"the pyCircuit code generator (`{design}`)",
                    compared=2 * n, matched=2 * n - len(bad_cpp) - len(bad_v),
                    cycles=n, backends=2)

    if not bad_cpp and not bad_v:
        print("\nPASS — both backends match the Python reference on every cycle.")
        return 0
    print("\nFAIL — a generated backend does not implement the source language's semantics.")
    if bad_cpp and bad_v and not bad_xx:
        print("Both backends agree with each other and not with Python: the fault is "
              "upstream of emission (capture, Rule lowering or link), which both "
              "targets inherit from the one linked design.")
    return 1


def _rev(root: Path) -> str:
    r = run(["git", "-C", str(root), "rev-parse", "--short=7", "HEAD"])
    return r.stdout.strip() if r.returncode == 0 else "?"


def flow_design_pycircuit() -> str:
    """The pyCircuit the flow's design is written in, "6" when there is none.

    check-pycc vouches for the compiler THIS run's design is about to trust, so
    under `scripts/flow.sh` (which exports DESIGN) a pyCircuit 4 design gets the
    pyCircuit 4 repro, kept whole under hdl/verif/pyc4/ (TODO #152). Run by
    hand, with no DESIGN, it checks pyCircuit 6.
    """
    name = os.environ.get("DESIGN")
    if not name:
        return "6"
    r = subprocess.run([sys.executable, str(REPO_ROOT / "scripts" / "design.py"), "env", name],
                       capture_output=True, text=True)
    for line in r.stdout.splitlines():
        if line.startswith("DESIGN_PYCIRCUIT="):
            return line.split("=", 1)[1].strip("'\"")
    return "4"


def main() -> int:
    if flow_design_pycircuit() != "6":
        pyc4 = HERE / "pyc4" / "verify_rtl.py"
        os.execv(sys.executable, [sys.executable, str(pyc4), *sys.argv[1:]])
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--design", default="repro_multiwrite", choices=sorted(STIMULUS))
    ap.add_argument("--tally", default=None, type=Path,
                    help="write the stimulus tally here (default: none)")
    ap.add_argument("--pycircuit", default=None,
                    help="path to a pyCircuit checkout (default: toolchains/pycircuit6)")
    ap.add_argument("--keep", action="store_true", help="keep the build directory")
    ap.add_argument("-v", "--verbose", action="store_true", help="print every cycle")
    args = ap.parse_args()
    sys.stdout.reconfigure(line_buffering=True)   # progress before any tool's stderr

    root = pycircuit_root(args.pycircuit)
    work = Path(tempfile.mkdtemp(prefix="verify_rtl_"))
    try:
        rc = build_and_run(args.design, root, work, args.verbose, args.tally)
    except ToolFailure as e:
        print(str(e), file=sys.stderr)
        rc = 2
    finally:
        if args.keep:
            print(f"\nbuild dir kept: {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
