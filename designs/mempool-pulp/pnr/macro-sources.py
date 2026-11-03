#!/usr/bin/env python3
"""The sources a level synthesises over a hardened macro (TODO #148e).

  macro-sources.py <files.f> <macro> <macro's 6_final.v> <outdir>

Writes <outdir>/<macro>.files.f: the same list, with
  * the RTL definition of <macro> renamed <macro>__rtl (its file keeps the other
    modules it defines, e.g. mp_tile.sv's mp_tile_axi),
  * every instance `<macro> #( ... ) name (` written `<macro> name (`,
  * a port-only `module <macro>` stub, cut from the routed macro's own netlist,
    appended.

Why: ORFS's slang frontend blackboxes every ADDITIONAL_LIBS cell, and
yosys-slang then puts every parameter of the RTL module on the cell, localparams
too (CW, ReqW, a genvar's k ...). The macro read from its liberty view has none,
so `hierarchy -check` refuses ("does not have a parameter named 'k'"). A cell
with no parameters, of a module with none, passes. Dropping the overrides is
sound only because the macro was hardened at its defaults, which are the design
point's (pnr/config.mk sets no VERILOG_TOP_PARAMS); the stub's port widths come
from that netlist, so a level that wanted other widths would show as a slang
width warning in the canonicalize log, never silently as a different macro.
A delta from mempool's copy of the machinery, which has the same failure.
"""
import pathlib
import re
import sys


def die(msg):
    sys.exit(f"macro-sources.py: {msg}")


def stub_from_netlist(netlist, macro):
    text = pathlib.Path(netlist).read_text()
    m = re.search(rf"^module {re.escape(macro)} \((.*?)\);", text, re.S | re.M)
    if not m:
        die(f"no `module {macro} (` in {netlist}")
    decls = []
    for line in text[m.end():].splitlines():
        s = line.strip()
        if not s:
            continue
        if re.match(r"(input|output|inout)\b", s):
            decls.append("  " + s)
        else:
            break
    ports = [p.strip() for p in m.group(1).split(",")]
    if len(decls) != len(ports):
        die(f"{netlist}: {len(ports)} ports but {len(decls)} declarations")
    return (f"// port-only stub of the hardened {macro}, from {netlist}\n"
            f"module {macro} ({', '.join(ports)});\n" + "\n".join(decls) +
            "\nendmodule\n")


def strip_overrides(text, macro):
    """`macro #( ... ) inst (` -> `macro inst (`, parentheses balanced."""
    out, pos, n = [], 0, 0
    pat = re.compile(rf"\b{re.escape(macro)}\s*#\s*\(")
    while (m := pat.search(text, pos)):
        depth, i = 1, m.end()
        while depth:
            if i >= len(text):
                die(f"unbalanced #( after {macro}")
            depth += {"(": 1, ")": -1}.get(text[i], 0)
            i += 1
        out.append(text[pos:m.start()] + macro)
        pos, n = i, n + 1
    out.append(text[pos:])
    return "".join(out), n


def main():
    if len(sys.argv) != 5:
        die(__doc__.strip().splitlines()[2].strip())
    files_f, macro, netlist, outdir = sys.argv[1:]
    out = pathlib.Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    defined = inst = 0
    listed = []
    for src in pathlib.Path(files_f).read_text().split():
        text = pathlib.Path(src).read_text()
        # rename first, so the definition's own `#(` is no instance's
        new, d = re.subn(rf"^(\s*module\s+){re.escape(macro)}\b",
                         rf"\g<1>{macro}__rtl", text, flags=re.M)
        new, k = strip_overrides(new, macro)
        defined, inst = defined + d, inst + k
        if new != text:
            dst = out / pathlib.Path(src).name
            dst.write_text(new)
            listed.append(str(dst.resolve()))
        else:
            listed.append(src)
    if defined != 1:
        die(f"{defined} definitions of module {macro} in {files_f}, expected 1")
    if inst == 0:
        die(f"no `{macro} #(` instance in {files_f}")
    stub = out / f"{macro}_stub.sv"
    stub.write_text(stub_from_netlist(netlist, macro))
    listed.append(str(stub.resolve()))
    (out / f"{macro}.files.f").write_text("\n".join(listed) + "\n")
    print(f"{out}/{macro}.files.f: {inst} instance(s) without overrides, stub {stub.name}")


if __name__ == "__main__":
    main()
