#!/usr/bin/env python3
"""port_coverage.py — how much of a design's interface an RTL run exercised (TODO #131d).

    port_coverage.py --design <name>             the `coverage` stage
    port_coverage.py --vcd <f> --ports <tsv> [--scope TOP]   one dump, by hand

A pass over an interface that never toggled is a pass over nothing: a port stuck
at its reset value agrees with every reference forever. This replays the
design's own stimulus on the RTL model `hdl/scripts/rtlsim.py` built, with that
model's common per-cycle dump turned on — a VCD of the top-level ports, which
every model carries since #131c — and reports which ports ever took a second
value.

The interface is enumerated from the module header verilator elaborates
(`rtlsim.ports`), never listed here, so a port added to the design cannot leave
the measurement silently. Outputs are the figure: they are what a comparison
compares. Inputs are reported beside them, because an input the stimulus never
moves is the reason an output does not — read `clk` there with care: a dump
sampled once a cycle sees the clock at one phase, and calls it constant.

What stimulus is the design's: its simulator module (the one `design.yaml`
binds as `sim-harness` or `program-runner`) exposes
`coverage_dumps(out: Path) -> list[Path]`, which runs it and returns the VCDs.
A design that carries its own measurement — `designs/<name>/sim/verif/
port_activity.sh`, written against its own driver's dump before this existed —
is handed to it unchanged.

Writes `<build>/coverage/coverage.tsv`, one row per port. The dumps are deleted
afterwards: they are regenerable and can be large. Exit 0 whatever the figure —
the stage is `on-fail: soft`, low coverage is a finding and not a broken gate —
1 when the run itself failed, 42 (MISSING) when the design brings no stimulus.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rtlsim  # noqa: E402
import verdict as V  # noqa: E402  (rtlsim put scripts/ on the path)

REPO = rtlsim.REPO


def read_vcd(path: Path, scope: str, names: set[str]) -> dict[str, int]:
    """Distinct values each signal named in `names`, directly under `scope`, took.

    Counted up to 2: the question is "did it ever move", and a 32-bit bus that
    counts through a million values must not hold them in memory to say yes.
    """
    want = scope.split(".")
    stack: list[str] = []
    code_of: dict[str, list[str]] = {}       # VCD id code -> the port names it carries
    with path.open() as fh:
        for line in fh:
            tok = line.split()
            if not tok:
                continue
            if tok[0] == "$scope":
                stack.append(tok[2])
            elif tok[0] == "$upscope":
                stack.pop()
            elif tok[0] == "$var" and stack == want and tok[4] in names:
                code_of.setdefault(tok[3], []).append(tok[4])
            elif tok[0] == "$enddefinitions":
                break
        seen: dict[str, set[str]] = {c: set() for c in code_of}
        for line in fh:
            c = line[0] if line else ""
            if c in "bBrR":
                val, _, code = line[1:].strip().partition(" ")
            elif c in "01xXzZ":
                val, code = c, line[1:].strip()
            else:
                continue
            s = seen.get(code)
            if s is not None and len(s) < 2:
                s.add(val.lstrip("0") or "0")
    out = {n: 0 for n in names}
    for code, ns in code_of.items():
        for n in ns:
            out[n] = max(out[n], len(seen[code]))
    return out


def measure(vcds: list[Path], ports: list[tuple[str, str]], scope: str) -> dict[str, bool]:
    names = {n for _, n in ports}
    moved = {n: False for n in names}
    found = set()
    for v in vcds:
        vals = read_vcd(v, scope, names)
        for n, k in vals.items():
            found |= {n} if k else set()
            moved[n] |= k > 1
        tog = sum(vals[n] > 1 for d, n in ports if d == "output")
        print(f"{v.name[:46]:48s} toggling: {tog:3d} output(s)")
    lost = sorted(names - found)
    if lost:
        raise rtlsim.RtlsimError(
            f"{len(lost)} port(s) of the module header are not in any dump under scope "
            f"{scope}: {', '.join(lost[:8])} — the dump does not trace the interface "
            f"it is meant to measure")
    return moved


def report(ports, moved, tsv: Path | None, dut: str) -> None:
    outs = [n for d, n in ports if d == "output"]
    ins = [n for d, n in ports if d != "output"]
    k_out = sum(moved[n] for n in outs)
    k_in = sum(moved[n] for n in ins)
    print(f"{'UNION':48s} toggling: {k_out:3d} of {len(outs)} outputs of {dut}")
    print(f"{'inputs':48s} toggling: {k_in:3d} of {len(ins)}")
    quiet = [n for n in outs if not moved[n]]
    if quiet:
        print(f"\nnever toggling in any dump ({len(quiet)}):")
        for n in quiet:
            print(f"  {n}")
    if tsv:
        tsv.parent.mkdir(parents=True, exist_ok=True)
        tsv.write_text("# dir\tport\ttoggled\n" + "".join(
            f"{d}\t{n}\t{int(moved[n])}\n" for d, n in ports))


def for_design(design: str) -> int:
    own = REPO / "designs" / design / "sim" / "verif" / "port_activity.sh"
    if own.is_file():
        # The nested design's measurement predates this one and reads its own
        # driver's dump; it stays the design's (TODO #131d).
        os.execvp("bash", ["bash", str(own), "--design", design])
    mod = rtlsim.design_module(design)
    if mod is None or not hasattr(mod, "coverage_dumps"):
        print(f"[coverage] {design} binds no simulator module with coverage_dumps() "
              f"(harness.sim-harness or harness.program-runner in its design.yaml) — "
              f"there is no stimulus to measure", file=sys.stderr)
        return V.MISSING
    m = mod.model()
    sys.path.insert(0, str(REPO / "scripts"))
    import design as dm                       # scripts/design.py
    # The run's root: `flow.sh --build`/`--hdl` move it (FLOW_BUILD_ROOT), and
    # the manifest's `build:` is the default, as harness.py reads it.
    out = REPO / (os.environ.get("FLOW_BUILD_ROOT") or dm.load(design, REPO).build) / "coverage"
    out.mkdir(parents=True, exist_ok=True)
    try:
        ports = rtlsim.ports(m)
        print(f"[coverage] model    {m.exe_path}")
        vcds = mod.coverage_dumps(out)
        try:
            moved = measure(vcds, ports, m.scope)
        finally:
            for v in vcds:
                v.unlink(missing_ok=True)
    except Exception as e:                     # a design's own harness error included
        print(f"[coverage] FAIL     {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    report(ports, moved, out / "coverage.tsv", m.dut_module)
    print(f"[coverage] wrote    {out / 'coverage.tsv'}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--design")
    ap.add_argument("--vcd", type=Path, nargs="*")
    ap.add_argument("--ports", type=Path, help="`dir<TAB>name` rows, as rtlsim.py --ports prints")
    ap.add_argument("--scope", default="TOP")
    a = ap.parse_args(argv)
    if a.design:
        return for_design(a.design)
    if not (a.vcd and a.ports):
        ap.error("--design, or --vcd with --ports")
    ports = [tuple(l.split("\t")[:2]) for l in a.ports.read_text().splitlines()
             if l and not l.startswith("#")]
    report(ports, measure(a.vcd, ports, a.scope), None, "the module")
    return 0


if __name__ == "__main__":
    sys.exit(main())
