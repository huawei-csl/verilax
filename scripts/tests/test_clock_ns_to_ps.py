"""One ns-to-ps conversion, and it rounds (`hdl/scripts/clock.sh`).

`flow.sh` (twice), `pnr.sh` and `synth.sh` each had their own
`awk '{printf "%d", ns*1000}'`, and `%d` truncates: 2.01 ns came out 2009 ps.
--relax-clock was hit hardest, holding a period in ps, handing it to pnr.sh as
`%.3f` ns and reading it back 1 ps short for 95 of the first 10 000 periods.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CLOCK_SH = REPO_ROOT / "hdl" / "scripts" / "clock.sh"
USERS = [REPO_ROOT / "scripts" / "flow.sh", REPO_ROOT / "hdl" / "scripts" / "pnr.sh",
         REPO_ROOT / "hdl" / "scripts" / "synth.sh"]


def ns_to_ps(*ns: str) -> list[str]:
    script = f'. "{CLOCK_SH}"; for v in "$@"; do ns_to_ps "$v"; echo; done'
    r = subprocess.run(["bash", "-c", script, "_", *ns], capture_output=True, text=True, check=True)
    return r.stdout.split()


@pytest.mark.parametrize("ns, ps", [
    ("2.01", "2010"),       # the case that truncated to 2009
    ("1.001", "1001"),      # --relax-clock's round trip of 1001 ps
    ("0.113", "113"), ("0.66", "660"), ("0.25", "250"), ("3.0", "3000"), ("2.5", "2500"),
    ("1", "1000"), ("0.0004", "0"), ("0.0005", "1"), ("0.2994", "299"), ("0.2996", "300"),
])
def test_ns_to_ps_rounds_to_the_nearest_picosecond(ns, ps):
    assert ns_to_ps(ns) == [ps]


def test_every_whole_ps_period_survives_the_relax_round_trip():
    # flow.sh holds the period in ps and passes pnr.sh `%.3f` ns of it. The
    # periods truncation broke (Python's float is awk's double), and a run of
    # ordinary ones beside them.
    broken = [p for p in range(1, 10001) if int(float(f"{p / 1000:.3f}") * 1000) != p]
    assert len(broken) == 95
    periods = broken + list(range(1, 301))
    assert ns_to_ps(*(f"{p / 1000:.3f}" for p in periods)) == [str(p) for p in periods]


@pytest.mark.parametrize("script", USERS, ids=lambda p: p.name)
def test_the_stage_scripts_source_it_and_keep_no_copy_of_their_own(script):
    text = script.read_text()
    assert re.search(r"^\. .*clock\.sh", text, re.M), f"{script.name} does not source clock.sh"
    assert "ns_to_ps " in text
    assert not re.search(r"ns\s*\*\s*1000", text), f"{script.name} converts ns to ps itself"
