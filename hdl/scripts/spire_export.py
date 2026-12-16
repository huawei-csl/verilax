#!/usr/bin/env python3
"""Spire source -> one Verilog file, for `hdl/scripts/gen-rtl.sh` (TODO #168b).

    spire_export.py --root <rtl.root> --entry <rtl.entry> --module <Class> \\
                    --top <top> --reset '<style>' [--in-reset '<port>=<value> ...'] -o <top>.v

Runs under Spire's own interpreter (`hdl/scripts/spire-toolchain.sh python`),
with `$SPIRE_ROOT/src` on `PYTHONPATH`; `gen-rtl.sh` arranges both. Names no
design: everything comes from the manifest's `rtl-spire:` block through
`scripts/design.py env`.

It imports `--entry` with `--root` first on `sys.path` (so a design's files
import each other by bare name, as pyCircuit sources do), instantiates
`--module` with no arguments, and emits it as `--top` with a clock and with
the reset `--reset` names:

    sync | async  [active-low]  [port=<name>]

`sync` is pyCircuit's style: `always @(posedge clk)`, `if (rst)`. The port
defaults to `rst`, or `rst_n` when active low (spire.Reset).

The emitted text is Spire's, untouched: no rename, no wrapper -- unless the
design names `rtl.in-reset` (TODO #168h). What a port reads while reset is
asserted is the design's (rv32i's EXEC-RESET-001), but a Spire source cannot
read the reset Spire attaches, so then Spire's module is emitted as
`<top>_core` and a generated `<top>` around it holds each named port at its
value while the reset is asserted, one 2:1 mux each -- the pyCircuit route's
wrapper, the same logic (hdl/scripts/pyc_export.py `wrapper`). A design whose
sub-blocks are `spire_hier.block`s comes out hierarchical: each such module
first, with a clock and the same reset, then the top (`spire_hier.py`); one
with none is the one module `--top`, as Spire inlines it. A module that is
neither `--top` nor registered is refused here rather than handed downstream,
except a technology macro (`spire_hier.macro`), which is instantiated and never
defined: those are listed in `<out>.macros`, one a line, for the flow to bind,
and so is a design that emits no register at all, which for a clocked design
means the reset style named nothing.
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import sys
import time
from pathlib import Path


def parse_reset(text: str):
    """`sync|async [active-low] [port=<name>]` -> a spire.Reset."""
    from spire import Reset

    words = text.split()
    if not words or words[0] not in ("sync", "async"):
        raise SystemExit(f"spire_export: --reset {text!r}: wants `sync` or `async` first")
    kind, active_low, name = words[0], False, None
    for w in words[1:]:
        if w == "active-low":
            active_low = True
        elif w.startswith("port="):
            name = w[len("port="):]
        else:
            raise SystemExit(f"spire_export: --reset {text!r}: unknown word {w!r} "
                             "(sync|async [active-low] [port=<name>])")
    try:
        return Reset(kind=kind, active_low=active_low, name=name)
    except (TypeError, ValueError) as exc:
        raise SystemExit(f"spire_export: --reset {text!r}: {exc}")


def parse_in_reset(text: str) -> dict[str, int]:
    """`<port>=<value> ...` -> {port: value}; scripts/design.py checks the grammar."""
    out: dict[str, int] = {}
    for item in text.split():
        port, eq, value = item.partition("=")
        try:
            out[port] = int(value, 0)
        except ValueError:
            raise SystemExit(f"spire_export: --in-reset entry {item!r} is not <port>=<integer>")
        if not eq or out[port] < 0:
            raise SystemExit(f"spire_export: --in-reset entry {item!r} is not <port>=<value>")
    return out


def ports_of(text: str, module: str) -> tuple[list[str], dict[str, tuple[str, int]]]:
    """The port order and {port: (direction, width)} of one module Spire emitted."""
    m = re.search(r"^\s*module\s+" + module + r"\s*\(([^)]*)\)\s*;(.*?)^\s*endmodule",
                  text, re.M | re.S)
    if m is None:
        raise SystemExit(f"spire_export: no module {module} in Spire's text")
    order = [p.strip() for p in m.group(1).split(",") if p.strip()]
    dirs: dict[str, tuple[str, int]] = {}
    for d, rng, name in re.findall(r"^\s*(input|output)\s*(\[\s*\d+\s*:\s*\d+\s*\])?\s*(\w+)\s*;",
                                   m.group(2), re.M):
        width = 1
        if rng:
            hi, lo = (int(v) for v in re.findall(r"\d+", rng))
            width = abs(hi - lo) + 1
        dirs[name] = (d, width)
    missing = [p for p in order if p not in dirs]
    if missing:
        raise SystemExit(f"spire_export: {module}: no declaration for port(s) {missing}")
    return order, dirs


def in_reset_wrapper(text: str, core: str, top: str, reset, holds: dict[str, int]) -> str:
    """`top` around `core`: every port passed through, each port `holds` names
    held at its value while `reset` is asserted."""
    order, dirs = ports_of(text, core)
    holds = dict(holds)
    rst = reset.port_name
    if rst not in dirs or dirs[rst][0] != "input":
        raise SystemExit(f"spire_export: {core} has no reset input {rst!r} to hold ports by")
    asserted = f"!{rst}" if reset.active_low else rst
    decls, nets, binds = [], [], []
    for name in order:
        d, w = dirs[name]
        rng = f"[{w - 1}:0] " if w > 1 else ""
        decls.append(f"  {d} {rng}{name};")
        if name in holds and name not in ("clk", rst):
            value = holds.pop(name)
            if value >> w:
                raise SystemExit(f"spire_export: --in-reset {name}={value:#x} does not fit {w} bit(s)")
            inner = f"spire_{'in' if d == 'input' else 'out'}_{name}"
            nets.append(f"  wire {rng}{inner};")
            if d == "input":
                nets.append(f"  assign {inner} = {asserted} ? {w}'h{value:x} : {name};")
            else:
                nets.append(f"  assign {name} = {asserted} ? {w}'h{value:x} : {inner};")
            binds.append(f"    .{name}({inner})")
        else:
            binds.append(f"    .{name}({name})")
    if holds:
        raise SystemExit(f"spire_export: --in-reset names {', '.join(sorted(holds))}, which "
                         f"{core} has no data port of (the clock and the reset cannot be held)")
    return "\n".join([
        "",
        "// generated by hdl/scripts/spire_export.py from rtl.in-reset — do not edit",
        f"module {top} ({', '.join(order)});",
        *decls,
        *nets,
        f"  {core} core (",
        ",\n".join(binds),
        "  );",
        "endmodule",
        "",
    ])


def load_class(root: Path, entry: Path, module: str):
    sys.path.insert(0, str(root))
    spec = importlib.util.spec_from_file_location(entry.stem, entry)
    if spec is None or spec.loader is None:
        raise SystemExit(f"spire_export: cannot import {entry}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[entry.stem] = mod
    spec.loader.exec_module(mod)
    try:
        return getattr(mod, module)
    except AttributeError:
        raise SystemExit(f"spire_export: {entry} defines no {module!r} (rtl-spire.module)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", required=True, type=Path)
    ap.add_argument("--entry", required=True, type=Path)
    ap.add_argument("--module", required=True)
    ap.add_argument("--top", required=True)
    ap.add_argument("--reset", required=True)
    ap.add_argument("--in-reset", default="")
    ap.add_argument("-o", "--out", required=True, type=Path)
    args = ap.parse_args(argv)

    import spire
    from spire import Component

    reset = parse_reset(args.reset)
    holds = parse_in_reset(args.in_reset)
    core = f"{args.top}_core" if holds else args.top
    cls = load_class(args.root.resolve(), args.entry.resolve(), args.module)
    import spire_hier
    spire_hier.emitting()                        # a spire_hier.block is a black-box instance from here
    t0 = time.monotonic()
    design = cls()
    if not isinstance(design, Component):
        raise SystemExit(f"spire_export: {args.module} is not a spire.Component")
    text = spire_hier.emit_all(design, core, reset)
    subs = list(spire_hier.REGISTRY)

    modules = re.findall(r"^\s*module\s+(\w+)", text, re.M)
    if modules != subs + [core]:
        raise SystemExit(f"spire_export: expected modules {subs + [core]}, Spire emitted {modules}")
    if holds:
        text += in_reset_wrapper(text, core, args.top, reset, holds)
    if not re.search(r"\balways\s*@", text):
        raise SystemExit("spire_export: the emitted module has no clocked process — "
                         "nothing for the reset to reach")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_suffix(args.out.suffix + ".tmp")
    tmp.write_text(text)
    tmp.replace(args.out)
    # The technology macros it instantiates and does not define, one a line
    # (spire_hier.macro): the flow binds each to the design's macro-views.
    # Written every time, empty for none, so a stale list never survives.
    macros = args.out.with_suffix(".macros")
    macros.write_text("".join(f"{m}\n" for m in sorted(spire_hier.MACROS)))
    for m in sorted(spire_hier.MACROS):
        n = len(re.findall(r"^\s*" + m + r"\s+u_", text, re.M))
        print(f"spire_export: macro {m}: {n} instance(s)", file=sys.stderr)
    print(f"spire_export: {args.module} -> {args.out} as {args.top}, reset "
          f"{'async' if reset.is_async else 'sync'} {'active-low' if reset.active_low else 'active-high'} "
          f"{reset.port_name}, in {time.monotonic() - t0:.1f} s "
          f"(spire {getattr(spire, '__version__', '?')} from {Path(spire.__file__).parent})",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
