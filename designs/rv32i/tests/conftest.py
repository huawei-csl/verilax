"""Test bootstrap for the rv32i tree.

One root goes on `sys.path`: this directory, so the tests can import the golden
model and the corpus generator. There is no rtl/ to add — TODO #47 delivered a
specification, and the model here is the gate a future `ndf2rtl` run will be
measured against, the way fir's golden model gated its generation. Paths are
expressed from this file's own tree, never from a counted repository root
(`.agents/rules/repository.md`, Source and Test Contracts).
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
