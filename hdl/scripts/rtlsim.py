#!/usr/bin/env python3
"""rtlsim.py — the one way a design's RTL simulator is built (TODO #131c).

    rtlsim.py --design <name> --build     the `rtlsim` stage for a design with no SoC
    rtlsim.py --design <name> --ports     the compared interface, one `dir<TAB>name` per line

A bare Verilator simulation of the RTL — the RTL level of the README's model
ladder — for any design that has Verilog, and not only for an SoC. Until #131c
each design built its own: fir and fir10ghz in `fir6_sim.py`, rv32i in
`rv32i_sim.py`, mempool in `mempool_sim.py`, four copies of one `verilator`
call that each chose their own flags, their own rebuild rule and their own
answer to "is verilator here". What is shared now is everything that is not the
design's:

* **the rebuild rule.** A model is a function of the bytes of every source, of
  every `.v` on an `+incdir+`, of the flags, and of the verilator that built it.
  Hashed, never compared by mtime: a gate leg must not reuse the RTL leg's
  binary because the netlist happened to be older.
* **the host.** A model directory filled on another machine (a cluster run pulled
  back by `scripts/slurm/pull.sh`) holds `.d` files rooted at that machine's
  checkout, and `make` stops on the first one (TODO #95, `rtlsim.sh`'s marker).
  The stamp records the host and the root, and a model from elsewhere is
  rebuilt from an empty directory.
* **the trace.** Every model is built with `--trace`, so every design's driver
  can write the common per-cycle dump `coverage` reads (#131d): a VCD of the
  design's top-level ports. A driver that is not asked for one writes nothing
  and pays nothing for the option.
* **the port list.** Read from verilator's own elaboration of the same sources
  (`--json-only`), so the compared interface is the module header's and never a
  list somebody keeps.
* **the failure.** No verilator is a failure and never a skip: a conformance
  run that skips reports green over a hole.

What stays the design's: which sources (emitted `<top>.v` or a hand-written
file list), which driver (a C++ `main` or an SV testbench), which parameters.
A design's simulator module — the one `design.yaml` binds as `sim-harness` or
`program-runner` — exposes that as `model() -> Model`, and the stage builds it.
`hdl/scripts/conform.sh` still reaches the gate legs through the `FIR6_*`
variables those modules read; that seam is unchanged.

`hdl/scripts/rtlsim.sh --build` hands a design without `hw/soc` to this script,
so the stage keeps one command. A design that brings neither an SoC nor a
`model()` exits 42, the flow's MISSING.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.append(str(REPO / "scripts"))   # scripts/verdict.py, last so it shadows nothing
import verdict as V  # noqa: E402
MISSING = V.MISSING


class RtlsimError(RuntimeError):
    """The simulator could not be built — a failure, never a skip."""


@dataclass(frozen=True)
class Model:
    """One Verilator model: what it is built from and where it lands.

    `binary` is an SV testbench verilated with `--binary --timing`; otherwise a
    C++ driver among `sources` is linked with `--cc --exe`. `dut` names the
    module whose ports are the interface, and `scope` is where that module's
    ports sit in the VCD: Verilator puts a `--cc` model's top-level ports under
    `TOP`, and a testbench's DUT under `TOP.<tb>.<instance>`.
    """
    top: str
    sources: tuple[Path, ...]
    out: Path
    exe: str
    binary: bool = False
    args: tuple[str, ...] = ()
    dut: str = ""
    scope: str = "TOP"
    hint: str = ""                   # how to make a missing source, for the error
    opt: str = "-O1"                 # the C++ compiler's; "" leaves verilator's default
    jobs: int = 0                    # 0: verilator's own default
    trace_depth: int = 0             # 0: every level; else down to the DUT's own scope
    extra_hash: tuple[str, ...] = field(default=())

    @property
    def exe_path(self) -> Path:
        return self.out / self.exe

    @property
    def obj(self) -> Path:
        return self.out / "obj_dir"

    @property
    def dut_module(self) -> str:
        return self.dut or self.top


def verilator() -> str:
    exe = shutil.which("verilator")
    if exe is None:
        raise RtlsimError("verilator is not on PATH; an RTL simulator cannot be built, "
                          "and a skip would report green over a hole")
    return exe


def _incdirs(args) -> list[Path]:
    return [Path(a[len("+incdir+"):]) for a in args if a.startswith("+incdir+")]


def _version() -> str:
    try:
        return subprocess.run([verilator(), "--version"], text=True,
                              capture_output=True).stdout.strip()
    except RtlsimError:
        return ""


def stamp(m: Model) -> str:
    """What the built model is a function of. The host is not in it — see `_host`."""
    h = hashlib.sha256()
    for src in m.sources:
        h.update(str(src).encode() + b"\0")
        h.update(src.read_bytes())
    for inc in _incdirs(m.args):
        for v in sorted(inc.glob("*.v")) + sorted(inc.glob("*.sv")):
            h.update(v.read_bytes())
    h.update(" ".join((m.top, m.dut, str(m.binary), m.opt, str(m.trace_depth),
                       *m.args, *m.extra_hash)).encode())
    h.update(_version().encode())
    return h.hexdigest()


def _host() -> str:
    return f"{socket.gethostname()} {REPO}"


def _check_sources(m: Model) -> None:
    for src in m.sources:
        if not src.is_file():
            raise RtlsimError(f"{src} does not exist" + (f" — {m.hint}" if m.hint else ""))


@contextlib.contextmanager
def _locked(m: Model):
    """Hold `m.out`'s lock: one builder at a time per model directory.

    Each xdist worker of a whole-repository `pytest -n auto` opens its own
    session, and so its own `sim` fixture: up to 32 processes reach `build`
    for one model at once. Unlocked, they removed and filled one `obj_dir`
    together and most failed (`Vfir6_top__ALL.d: No such file or directory`,
    `FileNotFoundError` on h264's `obj_dir`). Locked, the first builds and the
    rest find its stamp and reuse the binary.
    """
    m.out.mkdir(parents=True, exist_ok=True)
    with open(m.out / ".rtlsim.lock", "w") as fd:
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)


def build(m: Model) -> Path:
    """Verilate `m` into `m.out`, unless the model there is already this one."""
    _check_sources(m)
    with _locked(m):
        return _build(m)


def _build(m: Model) -> Path:
    marker = m.out / "rtlsim.stamp"
    want = stamp(m)
    have = marker.read_text().splitlines() if marker.is_file() else []
    if m.exe_path.is_file() and have[:1] == [want]:
        return m.exe_path
    if have[1:2] != [_host()] and m.obj.exists():
        # Built elsewhere, or by a version of this script that left no marker:
        # its .d files may name another checkout's sources (TODO #95).
        shutil.rmtree(m.obj)
    m.out.mkdir(parents=True, exist_ok=True)
    kind = ["--binary", "--timing"] if m.binary else ["--cc", "--exe", "--build"]
    cmd = [
        verilator(), *kind, "--top-module", m.top, "--trace",
        *(["--trace-depth", str(m.trace_depth)] if m.trace_depth else []),
        "-Mdir", str(m.obj), "-o", str(m.exe_path),
        *(["-CFLAGS", m.opt] if m.opt else []), *(["-j", str(m.jobs)] if m.jobs else []),
        *m.args, *map(str, m.sources),
    ]
    proc = subprocess.run(cmd, cwd=m.out, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if proc.returncode != 0 or not m.exe_path.is_file():
        raise RtlsimError("verilator could not build the model:\n" + proc.stdout[-6000:])
    marker.write_text(f"{want}\n{_host()}\n")
    return m.exe_path


def ports(m: Model) -> list[tuple[str, str]]:
    """`(direction, name)` of every port of `m.dut_module`, in header order.

    From verilator's own parse of the model's sources, so the interface is the
    one the simulator elaborates and nothing is listed by hand. Cached beside
    the model under the same stamp.
    """
    _check_sources(m)
    with _locked(m):
        return _ports(m)


def _ports(m: Model) -> list[tuple[str, str]]:
    cache = m.out / "ports.json"
    want = stamp(m)
    if cache.is_file():
        got = json.loads(cache.read_text())
        if got.get("stamp") == want:
            return [tuple(p) for p in got["ports"]]
    work = m.out / "ports"
    work.mkdir(parents=True, exist_ok=True)
    srcs = [s for s in m.sources if s.suffix in (".v", ".sv", ".svh", ".vh")]
    flags = [a for a in m.args if a.startswith(("+incdir+", "+define+", "-D", "-G", "-Wno"))]
    proc = subprocess.run(
        [verilator(), "--json-only", "--top-module", m.top, "-Mdir", str(work),
         *(["--timing"] if m.binary else []), "-Wno-fatal", *flags, *map(str, srcs)],
        cwd=work, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    tree = work / f"V{m.top}.tree.json"
    if proc.returncode != 0 or not tree.is_file():
        raise RtlsimError("verilator could not elaborate the model for its port list:\n"
                          + proc.stdout[-4000:])
    found = _module_ports(json.loads(tree.read_text()), m.dut_module)
    if not found:
        raise RtlsimError(f"{m.dut_module} has no ports in verilator's elaboration of {m.top}")
    cache.write_text(json.dumps({"stamp": want, "ports": found}) + "\n")
    return [tuple(p) for p in found]


def _module_ports(tree, module: str) -> list[list[str]]:
    """The ports of the first MODULE node called `module` (its `origName`)."""
    stack = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, list):
            stack.extend(reversed(node))
        elif isinstance(node, dict):
            if node.get("type") == "MODULE" and module in (node.get("origName"), node.get("name")):
                return [[s["direction"].lower(), s["name"]] for s in node.get("stmtsp", [])
                        if s.get("type") == "VAR" and s.get("direction") in ("INPUT", "OUTPUT", "INOUT")]
            stack.extend(v for v in node.values() if isinstance(v, (list, dict)))
    return []


# ------------------------------------------------------------ a design's module

def design_module(design: str):
    """The design's simulator module, as `design.yaml` binds it, or None."""
    sys.path.insert(0, str(REPO / "scripts"))
    import design as dm          # scripts/design.py
    d = dm.load(design, REPO)
    rel = d.harness.get("sim-harness") or d.harness.get("program-runner")
    if not rel:
        return None
    path = REPO / rel
    if not path.is_file():
        return None
    sys.path.insert(0, str(path.parent))     # its own siblings (fir6_model, ...)
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = mod
    spec.loader.exec_module(mod)
    return mod if hasattr(mod, "model") else None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--design", required=True)
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--build", action="store_true")
    what.add_argument("--ports", action="store_true")
    a = ap.parse_args(argv)

    mod = design_module(a.design)
    if mod is None:
        print(f"[rtlsim] {a.design} has neither designs/{a.design}/hw/soc nor a simulator module "
              f"with model() bound as harness.sim-harness or harness.program-runner in its "
              f"design.yaml — there is nothing to verilate", file=sys.stderr)
        return MISSING
    m = mod.model()
    try:
        if a.ports:
            for d, n in ports(m):
                print(f"{d}\t{n}")
            return 0
        print(f"[rtlsim] build    {m.top} -> {m.exe_path.relative_to(REPO) if m.exe_path.is_relative_to(REPO) else m.exe_path}")
        exe = build(m)
        outs = [n for d, n in ports(m) if d == "output"]
        print(f"[rtlsim] model    {exe.name}, {len(outs)} output port(s) of {m.dut_module} traceable")
    except RtlsimError as e:
        print(f"[rtlsim] FAIL     {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
