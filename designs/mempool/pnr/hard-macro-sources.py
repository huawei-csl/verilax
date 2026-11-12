#!/usr/bin/env python3
"""The source set for a level built over a hardened macro (TODO #141f, D-0031).

    hard-macro-sources.py --macro mp_tile --stub build/pnr/mp_tile.stub.v \
        --files build/syn/mp_tile.files.f --out build/pnr/mp_group.files.f

The group is synthesised over the tile's liberty view: ORFS's slang front end
passes --blackboxed-module for every ADDITIONAL_LIBS cell. yosys-slang then
puts every parameter it finds in the macro's RTL on each instance (its
overrides, its defaults, even a genvar of its body), and the liberty cell has
none, so `hierarchy -check` stops ("mp_tile ... does not have a parameter
named 'k'"). A body-less copy of the RTL header fails the same way, on
Topology. So the level is given what it really instantiates, a fixed macro:

  * the macro's own module is cut out of the file that defines it (the file's
    other modules stay; mp_group.sv also holds mp_axi_mux);
  * each instance's `#( ... )` is removed, after checking that every override
    is a pass-through `.P (P)` whose default in the instantiating module is
    the macro's own default, so the instance means exactly what the hardened
    macro was built with; anything else is an error, not a silent change;
  * --stub, the macro's port list as the abstract wrote it (yosys
    `write_verilog -blackboxes` from the liberty view; harden.sh writes it),
    stands in for the module.

The copies go beside --out (<out>.d/), never over hw/rtl. Every file is
written only when its content changes, through a rename, so a second run of
the level (another FLOW_VARIANT) starting while one runs neither truncates a
file the first is reading nor makes its sources look newer to make.
"""
import argparse
import os
import re
import sys
from pathlib import Path


def die(msg):
    sys.exit(f"hard-macro-sources: {msg}")


def write_if_changed(path, text):
    """Write text to path unless it already holds it, through a rename."""
    try:
        if path.read_text() == text:
            return
    except FileNotFoundError:
        pass
    tmp = path.with_name(f".{path.name}.{os.getpid()}")
    tmp.write_text(text)
    os.replace(tmp, path)


def strip_comments(text):
    # Blanks comments character for character, so offsets into the result
    # are offsets into the original text.
    blank = lambda m: re.sub(r"[^\n]", " ", m.group())
    text = re.sub(r"/\*.*?\*/", blank, text, flags=re.S)
    return re.sub(r"//[^\n]*", blank, text)


def module_span(text, name):
    """(start, end) of `module <name> ... endmodule`, or None."""
    m = re.search(rf"^\s*module\s+{re.escape(name)}\b", text, re.M)
    if not m:
        return None
    e = re.search(r"\bendmodule\b[^\n]*\n?", text[m.start():])
    if not e:
        die(f"module {name} has no endmodule")
    return m.start(), m.start() + e.end()


def balanced(text, i):
    """Index just past the parenthesis group opening at text[i] == '('."""
    depth = 0
    for j in range(i, len(text)):
        c = text[j]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return j + 1
    die("unbalanced parentheses")


def norm(s):
    return re.sub(r"\s+", "", s)


def param_defaults(text):
    """{name: default text} of the `parameter` declarations in a module's header."""
    out = {}
    for m in re.finditer(r"\bparameter\b([^=;]*?)\b(\w+)\s*=\s*([^,;)]+(?:\([^)]*\)[^,;)]*)*)", text):
        out[m.group(2)] = norm(m.group(3))
    return out


def header(text):
    """The text of a module from `module` to the end of its parameter list."""
    m = re.search(r"#\s*\(", text)
    return text[: balanced(text, m.end() - 1)] if m else ""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--macro", required=True)
    ap.add_argument("--stub", required=True, type=Path)
    ap.add_argument("--files", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()

    files = [Path(l.strip()) for l in a.files.read_text().splitlines() if l.strip()]
    texts = {f: f.read_text() for f in files}

    owners = [f for f in files if module_span(strip_comments(texts[f]), a.macro)]
    if len(owners) != 1:
        die(f"{a.macro} is defined in {len(owners)} files of {a.files}, not one")
    owner = owners[0]
    s, e = module_span(strip_comments(texts[owner]), a.macro)
    macro_defaults = param_defaults(strip_comments(header(texts[owner][s:e])))

    inst_re = re.compile(rf"\b{re.escape(a.macro)}\s*#\s*\(")
    d = Path(str(a.out) + ".d")
    d.mkdir(parents=True, exist_ok=True)
    out_files, n_inst = [], 0
    for f in files:
        text = texts[f]
        changed = False
        if f == owner:
            text = text[:s] + f"// {a.macro}: cut by hard-macro-sources.py; the hardened macro stands in\n" + text[e:]
            changed = True
        clean = strip_comments(text)
        edits = []
        for m in inst_re.finditer(clean):
            p0 = m.end() - 1
            p1 = balanced(clean, p0)
            # The instantiating module: the last `module` before the instance.
            mods = list(re.finditer(r"^\s*module\s+(\w+)", clean[: m.start()], re.M))
            if not mods:
                die(f"{f}: an instance of {a.macro} outside any module")
            host = clean[mods[-1].start():]
            host_defaults = param_defaults(header(host))
            for o in re.finditer(r"\.\s*(\w+)\s*\(([^()]*)\)", clean[p0 + 1 : p1 - 1]):
                p, val = o.group(1), norm(o.group(2))
                if val != p:
                    die(f"{f}: {a.macro}'s .{p} is set to `{val}`, not passed through")
                if p not in macro_defaults:
                    die(f"{f}: {a.macro} has no parameter {p}")
                if host_defaults.get(p) != macro_defaults[p]:
                    die(f"{f}: {mods[-1].group(1)}'s default for {p} is "
                        f"`{host_defaults.get(p)}`, the hardened {a.macro}'s is `{macro_defaults[p]}`")
            edits.append((m.start() + len(a.macro), p1))
            n_inst += 1
        for i, j in reversed(edits):
            text = text[:i] + text[j:]
            changed = True
        if changed:
            g = d / f.name
            write_if_changed(g, text)
            out_files.append(g.resolve())
        else:
            out_files.append(f)
    if n_inst == 0:
        die(f"no instance of {a.macro} in {a.files}")

    stub = a.stub.read_text()
    if not re.search(rf"^\s*module\s+{re.escape(a.macro)}\b", stub, re.M):
        die(f"{a.stub} does not declare {a.macro}")
    out_files.append(a.stub.resolve())
    write_if_changed(a.out, "".join(f"{p}\n" for p in out_files))
    print(f"{a.out}: {len(out_files)} files, {n_inst} instance(s) of {a.macro} made fixed")


if __name__ == "__main__":
    main()
