"""`build_report.py`: Markdown to one self-contained HTML file.

Every status board's HTML goes through it, and its promise is the one the
docstring makes: the file opens with no network request, its figures inlined as
`data:` URIs. These pin that promise piece by piece, then end to end through
pandoc.
"""
from __future__ import annotations

import base64
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "build_report.py"
_SPEC = importlib.util.spec_from_file_location("build_report", SCRIPT)
BR = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(BR)

SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"/>'


def test_an_svg_inlines_as_svg_and_a_missing_file_as_nothing(tmp_path):
    (tmp_path / "f.svg").write_text(SVG)
    uri = BR.inline_image(tmp_path / "f.svg")
    assert uri.startswith("data:image/svg+xml;base64,")
    assert base64.b64decode(uri.split(",", 1)[1]).decode() == SVG
    assert BR.inline_image(tmp_path / "absent.svg") is None


def test_local_figures_are_inlined_and_remote_or_inline_ones_left_alone(tmp_path, capsys):
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "g.svg").write_text(SVG)
    html = ('<img src="logs/g.svg" alt="g" />'
            '<img src="data:image/png;base64,AAAA" />'
            '<img src="https://example.org/x.png" />'
            '<img class="x" src="logs/missing.svg" />')
    out, done, failed = BR.embed_figures(html, tmp_path)
    assert (done, failed) == (1, 1)
    assert 'src="logs/g.svg"' not in out and 'src="data:image/svg+xml;base64,' in out
    assert 'src="data:image/png;base64,AAAA"' in out
    assert 'src="https://example.org/x.png"' in out
    assert 'src="logs/missing.svg"' in out              # left as it was, and said
    assert "figure not found: logs/missing.svg" in capsys.readouterr().err


def test_an_external_resource_is_warned_about_and_a_link_is_not(capsys):
    html = ('<a href="https://example.org/">a link is followed only on a click</a>'
            '<script src="https://cdn.example.org/x.js"></script>')
    assert BR.scrub_external(html) == html               # warns, never rewrites
    err = capsys.readouterr().err
    assert "1 external resource(s) remain" in err and "<script src=https://cdn" in err
    BR.scrub_external('<a href="https://example.org/">x</a>')
    assert capsys.readouterr().err == ""


def test_a_missing_source_is_an_error(tmp_path):
    with pytest.raises(SystemExit) as e:
        BR.build(tmp_path / "absent.md", tmp_path / "t.css", tmp_path / "o.html")
    assert "not found" in str(e.value)


@pytest.mark.skipif(shutil.which("pandoc") is None, reason="pandoc not on PATH")
def test_a_board_builds_to_one_file_with_its_figure_and_theme_inside(tmp_path):
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "flow-graph.svg").write_text(SVG)
    md = tmp_path / "status.md"
    md.write_text('---\ntitle: "x — Flow Status"\n---\n\n::: bluf\n**Bottom line**\n:::\n\n'
                  '# Stages\n\n| Stage | Status |\n| --- | :-: |\n| `deps` | ok |\n\n'
                  '<figure><img src="logs/flow-graph.svg" alt="graph" /></figure>\n')
    (tmp_path / "theme.css").write_text("h1 { color: #123456; }\n")
    out = tmp_path / "status.html"
    r = subprocess.run([sys.executable, str(SCRIPT), "--md", str(md),
                        "--theme", str(tmp_path / "theme.css"), "--out", str(out)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    html = out.read_text()
    assert "#123456" in html and "div.bluf" in html     # the theme, then EXTRA_CSS
    assert '<div class="bluf">' in html
    assert "data:image/svg+xml;base64," in html and "logs/flow-graph.svg" not in html
    assert "<table" in html and 'id="TOC"' in html
