#!/usr/bin/env python3
r"""The two pieces of `gen-rtl.sh` that are not shell: the source closure and the port wrapper.

    pyc_export.py closure <rtl-root> <entry.py>
        The design's own Python files that `entry` imports, transitively, one per
        line in dependency order (entry last). `pycircuit compile` publishes one
        source unit per file and a unit can only import units published before
        it, so this is the compile order. Imports that do not resolve to a file
        under <rtl-root> are the toolchain's (`pycircuit`) and are not listed.

    pyc_export.py wrapper <ports.json> <top>
        A Verilog module named <top> around the emitted `pyc_root`, with the
        design's own port names. pyCircuit names its clock and reset `pyc_clk`
        and `pyc_rst` (and hex-mangles them on the wire), and emits a Struct
        result as one packed port; the NDF's signal lists name `clk`, `rst` and
        each field. The wrapper is wiring only — renames and slices — so it adds
        no logic (unless the design asks for `--in-reset`, below), and
        `gen-rtl.sh` flattens it away in the same sv2v pass.

        A result is flattened field by field when it is a Struct, and keeps its
        own name when it is a scalar; a tuple result's `result_<n>` names carry
        nothing an NDF could have meant, so it is refused — return a Struct.

    pyc_export.py wrapper <ports.json> <top> --in-reset "<port>=<value> ..."
        The same wrapper, plus the one thing it does that is not wiring: each
        named port reads <value> while `rst` is high — an output as the core's
        pins show it, an input as the core sees it. pyCircuit 6 source cannot
        read its reset (`pyc_rst` is reserved and has no expression), so a
        clause that constrains a port *during* reset, before the edge that
        resets the state, cannot be met inside the design; the manifest's
        `rtl.in-reset` names those ports and this applies it, one 2:1 mux each
        (TODO #159a). Ports a design does not name stay pure wiring.

    pyc_export.py dead-params <netlist.v>
        Rewrite sv2v's output in place without the parameter overrides nothing
        reads. pyCircuit passes every register primitive `pyc_physical` and
        `pyc_initial`, which only its simulation branches use; under SYNTHESIS
        the parameter is declared and never read. Left in, each distinct value
        makes yosys elaborate its own `$paramod\dff_...\pyc_initial=...` copy,
        so the mapped netlist's module names stop matching the RTL's and
        `lec.sh` cannot pair a register child with itself. Only `pyc_*`
        parameters are touched, and only where the module body never mentions
        the name outside its own declaration.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

CLOCK_RESET = {"pyc_clk": "clk", "pyc_rst": "rst"}


def closure(root: Path, entry: Path) -> list[Path]:
    root = root.resolve()
    order: list[Path] = []
    seen: set[Path] = set()

    def local(name: str) -> Path | None:
        cand = root.joinpath(*name.split(".")).with_suffix(".py")
        return cand if cand.is_file() else None

    def visit(path: Path, stack: tuple[Path, ...]) -> None:
        if path in seen:
            return
        if path in stack:
            raise SystemExit(f"pyc_export: import cycle through {path}")
        deps = []
        for node in ast.walk(ast.parse(path.read_text(), str(path))):
            if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                deps.append(node.module)
            elif isinstance(node, ast.Import):
                deps.extend(a.name for a in node.names)
        for dep in deps:
            p = local(dep)
            if p is not None:
                visit(p, stack + (path,))
        seen.add(path)
        order.append(path)

    visit(entry.resolve(), ())
    return order


def _range(width: int) -> str:
    """A declaration's range: none for one bit.

    A 1-bit port declared `[0:0]` is a vector, so every net a tool derives from
    it is named `clk[0]`-style; OpenROAD's SPEF round trip then fails to match
    the clock tree's nets (`clkbuf_leaf_*_clk\\[0\\]`, STA-1650) and the final
    timing runs with no wire parasitics on the clock (TODO #159b). Scalars, as
    the RTL pyCircuit 4 emitted had them.
    """
    return "" if width == 1 else f"[{width - 1}:0] "


def parse_in_reset(text: str) -> dict[str, int]:
    """`halt_o=0 imem_rdata_i=0x00000013` -> {port: value}; base prefixes as Python."""
    out: dict[str, int] = {}
    for item in text.split():
        name, eq, value = item.partition("=")
        if not eq or not re.fullmatch(r"\w+", name):
            raise SystemExit(f"pyc_export: in-reset entry {item!r} is not <port>=<value>")
        try:
            out[name] = int(value, 0)
        except ValueError:
            raise SystemExit(f"pyc_export: in-reset {name}: {value!r} is not an integer") from None
        if out[name] < 0:
            raise SystemExit(f"pyc_export: in-reset {name}: {value} is negative")
    return out


def wrapper(ports: dict, top: str, in_reset: dict[str, int] | None = None) -> str:
    in_reset = dict(in_reset or {})
    decls: list[str] = []
    binds: list[str] = []
    assigns: list[str] = []
    rst = "rst" if any(p["name"] == "pyc_rst" for p in ports["inputs"]) else None
    if in_reset and rst is None:
        raise SystemExit("pyc_export: in-reset names ports, but the design has no reset")

    def held(name: str, width: int, net: str) -> str:
        """`net`, or `in_reset[name]` while rst is high — and consume the entry."""
        if name not in in_reset:
            return net
        value = in_reset.pop(name)
        if value >> width:
            raise SystemExit(f"pyc_export: in-reset {name}={value:#x} does not fit {width} bit(s)")
        return f"{rst} ? {width}'h{value:x} : {net}"

    for port in ports["inputs"]:
        name = CLOCK_RESET.get(port["name"], port["name"])
        decls.append(f"    input  wire {_range(port['width'])}{name}")
        if name in in_reset and name not in CLOCK_RESET.values():
            net = f"pyc_in_{name}"
            assigns.append(f"    wire {_range(port['width'])}{net};")
            assigns.append(f"    assign {net} = {held(name, port['width'], name)};")
            binds.append(f"        .{port['wire']}({net})")
        else:
            binds.append(f"        .{port['wire']}({name})")
    for port in ports["outputs"]:
        net = f"pyc_out_{port['ordinal']}"
        assigns.append(f"    wire [{port['width'] - 1}:0] {net};")
        binds.append(f"        .{port['wire']}({net})")
        fields = port["fields"]
        if len(fields) == 1 and not fields[0]["path"]:
            if port["name"].startswith("result_"):
                raise SystemExit(
                    f"pyc_export: output {port['wire']} is a tuple position — its name "
                    "is not a signal name. Return a Struct whose fields are the ports.")
            decls.append(f"    output wire {_range(port['width'])}{port['name']}")
            assigns.append(f"    assign {port['name']} = "
                           f"{held(port['name'], port['width'], net)};")
            continue
        for f in fields:
            name = "_".join(f["path"])
            lo, hi = f["low"], f["low"] + f["width"] - 1
            decls.append(f"    output wire {_range(f['width'])}{name}")
            assigns.append(f"    assign {name} = {held(name, f['width'], f'{net}[{hi}:{lo}]')};")
    if in_reset:
        raise SystemExit(f"pyc_export: in-reset names {', '.join(sorted(in_reset))}, "
                         f"which {top} has no data port of (clk and rst cannot be held)")
    return "\n".join([
        "// generated by hdl/scripts/pyc_export.py from pyCircuit's ports.json — do not edit",
        f"module {top} (",
        ",\n".join(decls),
        ");",
        *assigns,
        "    pyc_root core (",
        ",\n".join(binds),
        "    );",
        "endmodule",
        "",
    ])


_MOD = re.compile(r"^module\s+(\w+)\s*\((.*?)^endmodule", re.S | re.M)
_PARAM = re.compile(r"\bparameter\b[^;=]*?\b(pyc_\w+)\s*=")


def dead_params(text: str) -> str:
    """Drop dead `pyc_*` overrides, then specialise the live literal ones.

    A live override — `pyc_no_reset(1'b1)` on a register that has no reset —
    would still make yosys elaborate a `$paramod` copy, with the naming problem
    the docstring above describes. So each distinct set of live literal `pyc_*`
    overrides gets a clone of its module, named for them (`dff_84278_no_reset1`),
    whose parameter defaults are those values, and the instance names the
    clone with no override at all.
    """
    bodies = {m.group(1): m.group(0) for m in _MOD.finditer(text)}
    dead: dict[str, set[str]] = {}
    for name, whole in bodies.items():
        names = {p for p in _PARAM.findall(whole)
                 if len(re.findall(rf"\b{p}\b", whole)) == 1}
        if names:
            dead[name] = names
    clones: dict[str, str] = {}

    def specialise(mod: str, live: list[tuple[str, str]]) -> str | None:
        vals = []
        for pname, val in live:
            lit = re.fullmatch(r"(?:\d+)?'[sS]?([bdhBDH])([0-9a-fA-F_]+)|(\d+)", val)
            if not pname.startswith("pyc_") or lit is None:
                return None
            vals.append((pname, int(lit.group(3)) if lit.group(3) else
                         int(lit.group(2).replace("_", ""),
                             {"b": 2, "d": 10, "h": 16}[lit.group(1).lower()])))
        clone = mod + "".join(f"_{p.removeprefix('pyc_')}{v}" for p, v in vals)
        if clone not in clones:
            body = bodies[mod].replace(f"module {mod}", f"module {clone}", 1)
            for pname, v in vals:
                body, n = re.subn(rf"(\bparameter\b[^;=]*?\b{pname}\s*=\s*)[^;]+;",
                                  rf"\g<1>{v};", body, count=1)
                if n != 1:
                    return None
            clones[clone] = body
        return clone

    def fix(m: re.Match) -> str:
        mod, overrides = m.group(1), m.group(2)
        keep = [o.strip() for o in re.split(r",\s*(?=\.)", overrides.strip())
                if o.strip() and re.match(r"\.(\w+)", o.strip()).group(1)
                not in dead.get(mod, ())]
        if not keep:
            return f"{mod} "
        live = [re.fullmatch(r"\.(\w+)\((.*)\)", o, re.S).groups() for o in keep]
        clone = specialise(mod, live)
        if clone is not None:
            return f"{clone} "
        return f"{mod} #(\n\t\t" + ",\n\t\t".join(keep) + "\n\t) "

    names = [n for n in bodies if n in dead or _PARAM.search(bodies[n])]
    if not names:
        return text
    inst = re.compile(r"^(\s*)(" + "|".join(map(re.escape, names))
                      + r")\s*#\s*\(((?:[^()]|\((?:[^()]|\([^()]*\))*\))*)\)\s*", re.M)
    out = inst.sub(lambda m: m.group(1) + fix(type("M", (), {
        "group": lambda self, i: (m.group(2) if i == 1 else m.group(3))})()), text)
    return out + "".join(c + "\n" for c in clones.values())


def main(argv: list[str]) -> int:
    if len(argv) == 4 and argv[1] == "closure":
        for p in closure(Path(argv[2]), Path(argv[3])):
            print(p)
        return 0
    if len(argv) == 3 and argv[1] == "dead-params":
        path = Path(argv[2])
        path.write_text(dead_params(path.read_text()))
        return 0
    if len(argv) in (4, 6) and argv[1] == "wrapper":
        in_reset = {}
        if len(argv) == 6:
            if argv[4] != "--in-reset":
                sys.stderr.write(__doc__)
                return 2
            in_reset = parse_in_reset(argv[5])
        sys.stdout.write(wrapper(json.loads(Path(argv[2]).read_text()), argv[3], in_reset))
        return 0
    sys.stderr.write(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
