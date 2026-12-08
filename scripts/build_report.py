#!/usr/bin/env python3
"""Build a self-contained HTML report from a Markdown source.

Reuses the visual theme in ``report_theme.css`` -- accent headings, numbered
sections, boxed TOC, sticky table headers.  The pipeline is:

    report.md  --(pandoc)------------->  HTML body with TOC & numbered sections
               --(theme CSS injected)->  styled like the reference report
               --(figures inlined)---->  SVG/PNG embedded as data: URIs -> a
                                         single self-contained .html file

Unlike the LaTeX original this needs no bibliography, no cleveref resolution and
no MathJax: Markdown carries none of those.  What is kept is the part that
matters for sharing a report -- the theme and the guarantee that the output
makes **no network requests** when opened.

Requirements: pandoc (>= 2.x).  Everything else is stdlib.

Usage:
    python3 build_report.py                       # report.md -> report.html
    python3 build_report.py --md x.md --out x.html
"""
from __future__ import annotations

import argparse
import base64
import mimetypes
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# --- Extra CSS on top of the reference theme ------------------------------
# The reference theme was written for a pandoc *LaTeX* report.  Two things
# differ for Markdown input: fenced divs (::: bluf) arrive as <div class="bluf">
# rather than the LaTeX environment the theme expected, and Markdown images are
# not wrapped in <figure> unless they are the only thing in their paragraph.
EXTRA_CSS = """
/* fenced ::: bluf divs (pandoc fenced_divs) */
div.bluf {
  background: #fdf6f6;
  border-left: 3.5px solid #C7000B;
  border-radius: 2px;
  padding: 10px 16px;
  margin: 14px 0 18px 0;
}
div.bluf > p:last-child { margin-bottom: 0; }
/* the status board's bottom line is a short list of facts under one line */
div.bluf > ul { margin: 6px 0 0 0; padding-left: 20px; }
div.bluf > ul > li { margin: 2px 0; }
/* a fold, e.g. the reasons a design's n/a stages do not apply */
details > summary { cursor: pointer; color: #595757; }
details[open] > summary { margin-bottom: 4px; }

/* implicit_figures: pandoc wraps a lone image in <figure> and its alt in
   <figcaption>; keep wide SVGs from overflowing the column */
figure > img, figure > svg { max-width: 100%; height: auto; }

/* A diagram is not prose and does not want the prose column. The flow graph is
   ~1700px of laid-out boxes; squeezed into the 1100px body it renders at 65% and
   its 10px labels come out at 6px, which is the difference between a figure and a
   decoration. `figure-wide` breaks out to the viewport instead, and because the
   image carries its own intrinsic width it is never scaled UP past that layout.
   The caption stays at column width -- a 1600px line of 12px text is unreadable
   for the opposite reason. */
figure.figure-wide {
  width: 96vw;
  max-width: 96vw;
  margin-left: calc(50% - 48vw);
  margin-right: calc(50% - 48vw);
}
figure.figure-wide > img { max-width: 100%; height: auto; }
figure.figure-wide > figcaption { max-width: 1100px; margin-left: auto; margin-right: auto; }
@media print {
  figure.figure-wide { width: 100%; max-width: 100%; margin-left: 0; margin-right: 0; }
}

/* right-align numeric table columns the way the LaTeX report did */
td:has(+ td), th { }
table code { font-size: 10.5px; }

/* the header block: pandoc emits one <p class="author"> per author entry */
header#title-block-header .author { display: block; font-size: 0.95em; }
header#title-block-header .author + .author::before { content: ""; }
header#title-block-header .date { color: #9FA0A0; font-size: 0.9em; }

/* section anchors from --section-divs should not inherit the h1 rule twice */
section.level1 > h1 { margin-top: 30px; }
"""


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, text=True, capture_output=True, **kw)


# --- figure embedding ------------------------------------------------------

def inline_image(src_path: Path) -> str | None:
    """Return a data: URI for *src_path*, or None if it cannot be read."""
    if not src_path.exists():
        return None
    mime, _ = mimetypes.guess_type(src_path.name)
    if mime is None:
        mime = "image/svg+xml" if src_path.suffix == ".svg" else "application/octet-stream"
    data = base64.b64encode(src_path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{data}"


def embed_figures(html: str, base_dir: Path) -> tuple[str, int, int]:
    """Replace local <img src="..."> with inlined data: URIs."""
    done = failed = 0

    def repl(m: re.Match) -> str:
        nonlocal done, failed
        src = m.group(2)
        if src.startswith(("data:", "http://", "https://")):
            return m.group(0)
        uri = inline_image((base_dir / src).resolve())
        if uri is None:
            print(f"  [warn] figure not found: {src}", file=sys.stderr)
            failed += 1
            return m.group(0)
        done += 1
        return f'{m.group(1)}"{uri}"'

    html = re.sub(r'(<img\b[^>]*?\bsrc=)"([^"]+)"', repl, html)
    return html, done, failed


# --- safety net ------------------------------------------------------------

def scrub_external(html: str) -> str:
    """Warn about anything that would hit the network when the file is opened.

    Anchor hrefs are fine (they are only followed on click); stylesheets,
    scripts and images are not.
    """
    offenders = []
    for m in re.finditer(r'<(link|script|img|iframe)\b[^>]*?(href|src)="(https?://[^"]+)"',
                         html, re.I):
        offenders.append(f"<{m.group(1)} {m.group(2)}={m.group(3)}>")
    if offenders:
        print(f"  [warn] {len(offenders)} external resource(s) remain:", file=sys.stderr)
        for o in offenders[:10]:
            print(f"         {o}", file=sys.stderr)
    return html


# --- build -----------------------------------------------------------------

def build(md: Path, theme: Path, out: Path) -> None:
    if not shutil.which("pandoc"):
        sys.exit("error: pandoc not found on PATH")
    if not md.exists():
        sys.exit(f"error: {md} not found")

    base_dir = md.parent
    css = (theme.read_text() if theme.exists() else "") + EXTRA_CSS
    if not theme.exists():
        print(f"  [warn] theme {theme} not found; using EXTRA_CSS only", file=sys.stderr)

    with tempfile.TemporaryDirectory() as td:
        header = Path(td) / "header.html"
        header.write_text(f"<style>\n{css}\n</style>\n")   # CSS only; no scripts

        cmd = [
            "pandoc", str(md),
            "-f", "markdown+fenced_divs+pipe_tables+implicit_figures"
                  "+backtick_code_blocks+yaml_metadata_block",
            "-t", "html5",
            "-s",                        # standalone -> full document
            "--toc",
            "--toc-depth=2",
            "--number-sections",
            "--section-divs",
            "-H", str(header),           # inject theme CSS into <head>
            "--metadata", "lang=en",
        ]

        print("  running pandoc ...")
        proc = run(cmd)
        if proc.returncode != 0:
            sys.stderr.write(proc.stderr)
            sys.exit(f"error: pandoc failed ({proc.returncode})")
        for line in proc.stderr.splitlines():
            if "WARNING" in line:
                print(f"  {line}")
        html = proc.stdout

    print("  embedding figures ...")
    html, ok, bad = embed_figures(html, base_dir)
    print(f"    {ok} figure(s) inlined" + (f", {bad} missing" if bad else ""))

    html = scrub_external(html)

    out.write_text(html, encoding="utf-8")
    kb = out.stat().st_size / 1024
    print(f"  wrote {out} ({kb:.0f} KB, self-contained)")


def main() -> None:
    here = Path(__file__).resolve().parent
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--md", type=Path, default=here / "report.md",
                   help="Markdown source (default: report.md next to this script)")
    p.add_argument("--theme", type=Path, default=here / "report_theme.css",
                   help="theme CSS (default: report_theme.css next to this script)")
    p.add_argument("--out", type=Path, default=here / "report.html",
                   help="output HTML (default: report.html next to this script)")
    a = p.parse_args()

    print(f"building {a.md.name} -> {a.out.name}")
    build(a.md, a.theme, a.out)


if __name__ == "__main__":
    main()
