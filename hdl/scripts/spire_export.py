#!/usr/bin/env python3
"""Spire source -> one Verilog file, for `hdl/scripts/gen-rtl.sh` (TODO #168b).

    spire_export.py --root <rtl.root> --entry <rtl.entry> --module <Class> \\
                    --top <top> --reset '<style>' -o <top>.v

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

The emitted text is Spire's, untouched: no rename, no wrapper. A design whose
sub-blocks are `spire_hier.block`s comes out hierarchical: each such module
first, with a clock and the same reset, then the top (`spire_hier.py`); one
with none is the one module `--top`, as Spire inlines it. A module that is
neither `--top` nor registered is refused here rather than handed downstream,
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
    ap.add_argument("-o", "--out", required=True, type=Path)
    args = ap.parse_args(argv)

    import spire
    from spire import Component

    reset = parse_reset(args.reset)
    cls = load_class(args.root.resolve(), args.entry.resolve(), args.module)
    import spire_hier
    spire_hier.emitting()                        # a spire_hier.block is a black-box instance from here
    t0 = time.monotonic()
    design = cls()
    if not isinstance(design, Component):
        raise SystemExit(f"spire_export: {args.module} is not a spire.Component")
    text = spire_hier.emit_all(design, args.top, reset)
    subs = list(spire_hier.REGISTRY)

    modules = re.findall(r"^\s*module\s+(\w+)", text, re.M)
    if modules != subs + [args.top]:
        raise SystemExit(f"spire_export: expected modules {subs + [args.top]}, Spire emitted {modules}")
    if not re.search(r"\balways\s*@", text):
        raise SystemExit("spire_export: the emitted module has no clocked process — "
                         "nothing for the reset to reach")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_suffix(args.out.suffix + ".tmp")
    tmp.write_text(text)
    tmp.replace(args.out)
    print(f"spire_export: {args.module} -> {args.out} as {args.top}, reset "
          f"{'async' if reset.is_async else 'sync'} {'active-low' if reset.active_low else 'active-high'} "
          f"{reset.port_name}, in {time.monotonic() - t0:.1f} s "
          f"(spire {getattr(spire, '__version__', '?')} from {Path(spire.__file__).parent})",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
