"""Reconstruct a wavedrom bitfield SVG (as emitted by kroki for the RISC-V
manual) into a Markdown table, so an offline copy of the specification stays
readable and greppable as text.

The SVGs place every label as a <text> node under nested translate() groups.
Rows are the distinct y coordinates -- bit ruler, field names, field widths,
then zero or more encoding rows -- and columns are the field centres. A label
under a `text-anchor="start"` group is the diagram's caption, not a cell.
"""
import html
import re
import sys

TOK = re.compile(r"<g\b[^>]*>|</g>|<text\b[^>]*>.*?</text>", re.S)
TR = re.compile(r"translate\(\s*(-?[\d.]+)(?:[ ,]+(-?[\d.]+))?\s*\)")


def nodes(path):
    """[(y, x, text, is_caption)] for every <text> in the file."""
    s = open(path, encoding="utf-8").read()
    stack = [(0.0, 0.0, False)]
    out = []
    for m in TOK.finditer(s):
        t = m.group(0)
        if t.startswith("</g"):
            stack.pop()
        elif t.startswith("<g"):
            x, y, cap = stack[-1]
            tr = TR.search(t)
            if tr:
                x += float(tr.group(1))
                y += float(tr.group(2) or 0)
            stack.append((x, y, cap or 'text-anchor="start"' in t))
        else:
            txt = html.unescape(re.sub(r"<[^>]+>", "", t)).strip()
            if not txt:
                continue
            x, y, cap = stack[-1]
            ya = re.search(r'\by="(-?[\d.]+)"', t)
            xa = re.search(r'\bx="(-?[\d.]+)"', t)
            out.append((y + float(ya.group(1) if ya else 0), x + float(xa.group(1) if xa else 0), txt, cap))
    return out


def group_rows(items, tol=4.0):
    rows = []
    for y, x, t in sorted(items):
        if rows and abs(y - rows[-1][0]) <= tol:
            rows[-1][1].append((x, t))
        else:
            rows.append((y, [(x, t)]))
    return [sorted(r[1]) for r in rows]


def fields_from_ruler(ruler, nfields):
    """Partition bits 0..31 into `nfields` contiguous ranges whose boundary
    labels are exactly `ruler` (a single-bit field prints one label, not two)."""

    def walk(i, lo, left, acc):
        if left == 0:
            return acc if i == len(ruler) and lo == 32 else None
        if i >= len(ruler) or ruler[i] != lo:
            return None
        got = walk(i + 1, lo + 1, left - 1, acc + [(lo, lo)])
        if got is not None:
            return got
        if i + 1 < len(ruler) and ruler[i + 1] > lo:
            return walk(i + 2, ruler[i + 1] + 1, left - 1, acc + [(lo, ruler[i + 1])])
        return None

    return walk(0, 0, nfields, [])


def render(path):
    ns = nodes(path)
    caption = " ".join(t for _, _, t, c in sorted(ns) if c) or None
    rows = group_rows([(y, x, t) for y, x, t, c in ns if not c])
    if len(rows) < 2:
        return None
    ruler = [int(t) for _, t in rows[0] if re.fullmatch(r"\d+", t)]
    ruler.sort()
    names = rows[1]                       # x ascending == MSB first
    rng = fields_from_ruler(ruler, len(names))
    if rng is None:
        return None
    rng = rng[::-1]                       # match the MSB-first column order
    centres = [x for x, _ in names]

    def place(row):
        parts = [[] for _ in centres]
        for x, t in row:
            i = min(range(len(centres)), key=lambda j: abs(centres[j] - x))
            parts[i].append(t)
        # a constant field is drawn one <text> per bit; rejoin it undivided
        return ["".join(p) if all(c in "01" for c in "".join(p)) else " ".join(p) for p in parts]

    bits = ["%d" % hi if hi == lo else "%d:%d" % (hi, lo) for lo, hi in rng]
    body = [place(r) for r in rows[2:]]
    grid = [["bits"] + bits, ["field"] + [t for _, t in names]]
    if body:
        grid.append(["width"] + body[0])
        grid += [[""] + b for b in body[1:]]
    w = [max(len(r[j]) for r in grid) for j in range(len(grid[0]))]
    out = []
    if caption:
        out += ["**%s**" % caption, ""]
    out.append("| " + " | ".join(c.ljust(w[j]) for j, c in enumerate(grid[0])) + " |")
    out.append("|" + "|".join("-" * (w[j] + 2) for j in range(len(w))) + "|")
    for r in grid[1:]:
        out.append("| " + " | ".join(c.ljust(w[j]) for j, c in enumerate(r)) + " |")
    return "\n".join(out)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print("=== " + p.split("/")[-1])
        print(render(p))
        print()
