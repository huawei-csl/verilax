#!/usr/bin/env python3
"""`python -m pytest`, except that a run in which nothing passed is not a pass.

    scripts/pytest_or_gap.py <pytest args...>

pytest exits 0 when every test it collected was skipped. For a flow stage that
is the wrong answer: a design's unit suite whose tests all skip because the
simulator, the C compiler or the cross toolchain is not on this host has
checked nothing, and a green row says it checked everything. The stage's
verdict must not depend on which tools happen to be installed without saying so.

So this runs pytest in-process with every argument passed through and counts
the outcomes. When tests were collected, none failed and none passed (every
one skipped or xfailed), it prints which and why and exits 2, which the `unit`
stage reads as PARTIAL (`on-exit-2: partial`): the stage ran and could not
answer. pytest's own exit 2 (interrupted) is mapped to 1 so that it cannot be
mistaken for that. Every other exit code is pytest's.
"""
from __future__ import annotations

import os
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))   # scripts/verdict.py
import verdict as V  # noqa: E402

GAP = V.PARTIAL


class Tally:
    def __init__(self) -> None:
        self.outcomes: Counter[str] = Counter()
        self.reasons: Counter[str] = Counter()

    @pytest.hookimpl(trylast=True)
    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if report.when == "call" or report.skipped:
            if hasattr(report, "wasxfail"):
                self.outcomes["xfailed" if report.skipped else "xpassed"] += 1
                return
            self.outcomes[report.outcome] += 1
            if report.skipped and isinstance(report.longrepr, tuple):
                self.reasons[str(report.longrepr[2]).removeprefix("Skipped: ")] += 1
        elif report.failed:                      # an error in setup or teardown
            self.outcomes["failed"] += 1


def all_skipped(outcomes: Counter[str]) -> bool:
    """Something was collected and run, and none of it passed or failed."""
    return (sum(outcomes.values()) > 0
            and V.of_counts(outcomes["passed"] + outcomes["xpassed"], outcomes["failed"]) == "PARTIAL")


def main(argv: list[str]) -> int:
    # `python -m pytest` puts the working directory on sys.path; a script puts
    # its own directory there instead. Keep what the suites were written against.
    sys.path.insert(0, os.getcwd())
    tally = Tally()
    rc = int(pytest.main(argv, plugins=[tally]))
    if rc == int(pytest.ExitCode.INTERRUPTED):
        return V.FAIL
    if rc == int(pytest.ExitCode.OK) and all_skipped(tally.outcomes):
        n = sum(tally.outcomes.values())
        print(f"[unit] GAP: all {n} test(s) were skipped or xfailed — nothing was checked",
              file=sys.stderr)
        for reason, count in tally.reasons.most_common():
            print(f"[unit]   {count} x {reason}", file=sys.stderr)
        return GAP
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
