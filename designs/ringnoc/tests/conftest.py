"""Test bootstrap for the ringnoc model: `designs/ringnoc/model/` goes on `sys.path`.

The model's modules carry the design's name (`ringnoc_model`, `ringnoc_traffic`),
so a bare `pytest` that collects every design in one process cannot confuse them
with another design's helpers.
"""

from __future__ import annotations

import sys
from pathlib import Path

MODEL = Path(__file__).resolve().parent.parent / "model"
if str(MODEL) not in sys.path:
    sys.path.insert(0, str(MODEL))
