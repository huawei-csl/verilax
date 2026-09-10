"""HTML -> Markdown for the archived RISC-V manual pages.

The manual is published as Antora/Asciidoctor HTML: every paragraph, note and
figure is wrapped in `<div class="...">`, admonitions are two-cell tables, and
the normative sentences carry `id="norm:..."` anchors. Pandoc alone reproduces
all of that wrapping in the Markdown; this module strips it first so the
archived text reads as prose, and keeps the `norm:` ids as inline tags because
they are the finest-grained thing an NDF clause can cite.

Bitfield figures are `<img>` tags pointing at kroki-rendered SVGs. They are
replaced here by `@@SVG:<file>@@` placeholders, which `build.py` swaps for the
tables `bitfield_svg.py` reconstructs.
"""

import html
import re
import subprocess

CELL = re.compile(r"<td\b([^>]*)>(.*?)</td>", re.S)
ROW = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S)


def article(s):
    """The page's <article> element, which holds the chapter and nothing else."""
    m = re.search(r"<article[^>]*>", s)
    if not m:
        raise ValueError("no <article> element")
    depth = 0
    for mm in re.finditer(r"</?article\b[^>]*>", s[m.start():]):
        depth += 1 if not mm.group(0).startswith("</") else -1
        if depth == 0:
            return s[m.start():m.start() + mm.end()]
    raise ValueError("unbalanced <article>")


def _replace_div(s, cls_re, repl):
    """Replace every balanced `<div class="cls_re"> ... </div>` via repl(inner)."""
    out = []
    i = 0
    pat = re.compile(r'<div\b[^>]*\bclass="%s"[^>]*>' % cls_re)
    while True:
        m = pat.search(s, i)
        if not m:
            out.append(s[i:])
            return "".join(out)
        out.append(s[i:m.start()])
        depth = 0
        end = len(s)
        for mm in re.finditer(r"</?div\b[^>]*>", s[m.start():]):
            depth += 1 if not mm.group(0).startswith("</") else -1
            if depth == 0:
                end = m.start() + mm.end()
                break
        out.append(repl(s[m.end():end - len("</div>")]))
        i = end


def _admonition(inner):
    kind = re.search(r"icon-(\w+)", inner)
    body = re.search(r'<td class="content">(.*)</td>', inner, re.S)
    return "<blockquote><p><strong>%s</strong></p>%s</blockquote>" % (
        kind.group(1).capitalize() if kind else "Note",
        body.group(1) if body else inner,
    )


def _figure(inner):
    m = re.search(r'src="_images/([^"]+)"', inner)
    return "<p>@@SVG:%s@@</p>" % m.group(1) if m else ""


def to_markdown(page_html):
    s = article(page_html)
    s = _replace_div(s, "breadcrumbs-container", lambda inner: "")
    s = _replace_div(s, r"admonitionblock \w+", _admonition)
    s = _replace_div(s, "imageblock kroki", _figure)
    s = re.sub(r'<a class="anchor"[^>]*></a>', "", s)
    s = re.sub(r'<nav\b.*?</nav>', "", s, flags=re.S)
    s = re.sub(r'<span class="(?:prev|next)">.*?</span>', "", s, flags=re.S)
    # keep the manual's normative-sentence ids as greppable inline tags
    s = re.sub(r'<span id="(norm:[^"]+)">(.*?)</span>', r"\2 <code>[\1]</code>", s, flags=re.S)
    s = re.sub(r'<div id="(norm:[^"]+)"([^>]*)>', r"<div\2><p><code>[\1]</code></p>", s)
    s = re.sub(r'<span class="small">(.*?)</span>', r"\1", s, flags=re.S)
    s = re.sub(r'(<a [^>]*?)\s+class="[^"]*"', r"\1", s)   # so pandoc emits real links
    s = re.sub(r"<div\b[^>]*>", "<div>", s)

    md = subprocess.run(
        ["pandoc", "-f", "html", "-t", "gfm", "--wrap=none"],
        input=s, capture_output=True, text=True, check=True,
    ).stdout

    md = re.sub(r"^[^\S\n]*(?:>[^\S\n]*)?</?div>[^\S\n]*\n", "", md, flags=re.M)
    md = re.sub(r"(?:^>[^\S\n]*\n){2,}", ">\n", md, flags=re.M)
    md = re.sub(r"(?:^>[^\S\n]*\n)+(?=\n)", "", md, flags=re.M)
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md.strip() + "\n"


def colspan_tables(page_html):
    """Every <table> on the page as rows of (colspan, text)."""
    out = []
    for m in re.finditer(r"<table\b[^>]*>(.*?)</table>", page_html, re.S):
        rows = []
        for r in ROW.finditer(m.group(1)):
            cells = []
            for c in CELL.finditer(r.group(1)):
                span = re.search(r'colspan="(\d+)"', c.group(1))
                text = html.unescape(re.sub(r"<[^>]+>", "", c.group(2))).strip()
                cells.append((int(span.group(1)) if span else 1, text))
            if cells:
                rows.append(cells)
        if rows:
            out.append(rows)
    return out


def render_colspan_table(rows):
    """Fixed-width rendering of a colspan grid.

    The instruction listing is a 15-column grid in which every row partitions
    the 32 bits differently, so the columns only line up in a monospace block.
    """
    ncols = max(sum(span for span, _ in r) for r in rows)
    width = [1] * ncols
    for r in rows:
        col = 0
        for span, text in r:
            if span == 1:
                width[col] = max(width[col], len(text))
            col += span
    for _ in range(4):                       # grow columns until no cell overflows
        for r in rows:
            col = 0
            for span, text in r:
                if span > 1:
                    have = sum(width[col:col + span]) + 3 * (span - 1)
                    for i in range(max(0, len(text) - have)):
                        width[col + i % span] += 1
                col += span
    lines = []
    for r in rows:
        parts = []
        col = 0
        for span, text in r:
            parts.append(text.center(sum(width[col:col + span]) + 3 * (span - 1)))
            col += span
        lines.append("| " + " | ".join(parts) + " |")
    return "\n".join(lines)
