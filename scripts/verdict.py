"""What a stage's exit code says: the Python half of `hdl/scripts/verdict.sh`.

The same names and the same rules, for the stages whose command is Python
(`pytest_or_gap.py`, `drift.py`, `orfs_checks.py`, `perf_compare.py`,
`port_coverage.py`). `scripts/tests/test_stage_verdict.py` runs one table of
cases through both halves, so the two cannot drift apart.

    exit  verdict   meaning
    0     ok        the stage ran and stands behind its result
    2     PARTIAL   it ran and answered part of its question (`on-exit-2: partial`)
    42    MISSING   owed and not written (`on-exit-42: missing`)
    else  FAIL      a finding, an error, a usage mistake, a signal

A result that cannot be vouched for is never ok: see verdict.sh's header.
"""
from __future__ import annotations

import sys
from pathlib import Path

OK, FAIL, PARTIAL, MISSING = 0, 1, 2, 42


def code(verdict: str) -> int:
    """The exit code for a verdict."""
    return {"ok": OK, "partial": PARTIAL, "missing": MISSING}.get(verdict.lower(), FAIL)


def exit(verdict: str) -> None:  # noqa: A001 - the shell half's verdict_exit
    """End the stage with that verdict's exit code."""
    sys.exit(code(verdict))


def of_rc(rc: int, speaks_2: bool = False, speaks_42: bool = False) -> str:
    """The verdict an exit code stands for, from a stage that does or does not
    speak each protocol."""
    if rc == 0:
        return "ok"
    if rc == 2 and speaks_2:
        return "PARTIAL"
    if rc == 42 and speaks_42:
        return "MISSING"
    return "FAIL"


def of_counts(passed: int, failed: int, unanswered: int = 0) -> str:
    """A check that counts its answers: any failure is FAIL; nothing passed, or
    any question left open, is PARTIAL."""
    if failed > 0:
        return "FAIL"
    if passed == 0 or unanswered > 0:
        return "PARTIAL"
    return "ok"


def of_record(rc: int, record: Path, started: float) -> str:
    """Whether a child's record is its answer: fresh, reused, died, stale or none."""
    if rc not in (0, 2):
        return "died"
    if not record.is_file():
        return "none"
    if int(record.stat().st_mtime) < int(started):
        return "reused" if rc == 0 else "stale"
    return "fresh"


def worst(*verdicts: str) -> str:
    """One verdict for a stage made of several legs."""
    if not verdicts:
        return "PARTIAL"
    v = [x.lower() for x in verdicts]
    if any(x not in ("ok", "partial", "missing") for x in v):
        return "FAIL"
    if all(x == "missing" for x in v):
        return "MISSING"
    if any(x in ("partial", "missing") for x in v):
        return "PARTIAL"
    return "ok"


def run_rc(failed: int, missing: int, unserved: int, partial: int, allow_missing: bool = False) -> int:
    """A flow run's own exit code from its counts."""
    if failed > 0:
        return 1
    if not allow_missing and missing + unserved > 0:
        return 2
    if partial > 0:
        return 3
    return 0
