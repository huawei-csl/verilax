"""The port reference can fail — a check of the checker every other test rests on.

`aes_sim.check_ports` is what judges VER-GOLD-001, VER-STREAM-001 and
VER-RESET-001 cycle by cycle. A judge that accepts anything would turn every one
of those tests green over a hole, so here it is handed a real trace of the
design, which it must accept, and then the same trace with one defect each —
one per kind of claim it makes — which it must reject.

Written by `scripts/ndf2rtl.py`'s clean-room regeneration of `aes` from
`designs/aes/ndf/` alone. Committed source, not a build artifact: nothing in the
flow regenerates this file, and `designs/aes/build/` is where generated files go.
"""

from __future__ import annotations

import dataclasses

import pytest

import aes_sim
from aes_sim import Drive, LATENCY, PortMismatch
from test_aes_model import FIPS_EXAMPLES


@pytest.fixture(scope="module")
def trace(model):
    """Two requests back to back, then a result held for five cycles."""
    (k0, p0, _), (k1, p1, _) = FIPS_EXAMPLES
    drives = aes_sim.reset_cycles() + [Drive(in_valid=1, out_ready=1, key=k0, pt=p0)]
    drives += [Drive(in_valid=1, out_ready=1, key=k1, pt=p1)] * LATENCY
    drives += [Drive(out_ready=0)] * (LATENCY + 5) + [Drive(out_ready=1)] * 3
    samples = aes_sim.simulate(model, drives)
    aes_sim.check_ports(drives, samples)            # the genuine trace passes
    return drives, samples


def doctored(samples, t, **change):
    out = list(samples)
    out[t] = dataclasses.replace(out[t], **change)
    return out


@pytest.mark.parametrize("cycle, change, claim", [
    (12, {"out_valid": 0}, "out_valid at t+11 (AES-LAT-001)"),
    (11, {"out_valid": 1}, "no out_valid before t+11 (IO-OUT-001)"),
    (5, {"in_ready": 1}, "in_ready low while busy (IO-IN-001)"),
    (12, {"in_ready": 0}, "in_ready in the cycle a result is taken (IO-BP-001)"),
    (12, {"ct": 0}, "ct the golden result (VER-GOLD-001)"),
    (23 + 3, {"ct": 1}, "ct unchanged while a result waits (IO-OUT-001)"),
    (23 + 3, {"in_ready": 1}, "nothing accepted while a result waits (IO-BP-001)"),
])
def test_reference_rejects(trace, cycle, change, claim):
    drives, samples = trace
    with pytest.raises(PortMismatch):
        aes_sim.check_ports(drives, doctored(samples, cycle, **change))
