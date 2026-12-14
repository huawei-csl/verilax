"""The tree's tables, for the hardware generators.

Spire elaborates by running Python, so a decoder can be built straight from
the clause that states its table. This reads them with designs/h264/tests/
h264_ndf.py — the one reader of the tree's normative blocks, which the golden
model uses too — so no table is copied into the hardware source.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parents[1] / "tests" / "h264_ndf.py"
_spec = importlib.util.spec_from_file_location("h264_ndf", _PATH)
ndf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ndf)
