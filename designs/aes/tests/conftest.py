"""Test bootstrap for the AES-128 accelerator: this directory goes on `sys.path`
so the tests can import the golden model. Nothing outside `designs/aes/` is
imported."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
