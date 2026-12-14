"""Reset, in every cycle of a block in progress, and the port list — VER-RESET-001.

"Reset MUST be applied in each of the eleven cycles of a block in progress, in
separate runs." A request accepted in cycle `t` is in progress through the ten
busy cycles `t+1 .. t+10` and the cycle `t+11` that presents its result, so the
eleven runs here reset in cycle `t + k` for k = 1 .. 11. Which eleven cycles the
clause means is not stated; the reading taken is Q-007's, and the acceptance
cycle `t` itself is left out because a reset there is a request offered in a
reset cycle — Q-004, which no stimulus here asks.

Each run is repeated with `out_ready` held low and held high ("whatever
out_ready was"), so 22 runs in all. In every run, after the reset edge:

  * `out_valid` is low in the next cycle and stays low until a request accepted
    after the reset completes (no result of the abandoned block ever appears);
  * `in_ready` is high in the next cycle;
  * the first result after reset is the golden result of the first request
    accepted after it.

`aes_sim.check_ports` compares every port in every cycle besides, which is what
makes "stays low" hold over the whole run and not at one sampled cycle.

Written by `scripts/ndf2rtl.py`'s clean-room regeneration of `aes` from
`designs/aes/ndf/` alone. Committed source, not a build artifact: nothing in the
flow regenerates this file, and `designs/aes/build/` is where generated files go.
"""

from __future__ import annotations

import random
import re

import pytest

import aes_model
import aes_sim
from aes_sim import Drive, LATENCY

# IO-SIG-001, verbatim: name, direction, width.
SIGNALS = {
    "clk": ("input", 1),
    "rst": ("input", 1),
    "in_valid": ("input", 1),
    "in_ready": ("output", 1),
    "key": ("input", 128),
    "pt": ("input", 128),
    "out_valid": ("output", 1),
    "out_ready": ("input", 1),
    "ct": ("output", 128),
}


@pytest.mark.parametrize("out_ready", [0, 1])
@pytest.mark.parametrize("k", range(1, LATENCY + 1))
def test_reset_in_block(model, k, out_ready):
    rng = random.Random(1000 * k + out_ready)
    key_a, pt_a = rng.getrandbits(128), rng.getrandbits(128)
    key_b, pt_b = rng.getrandbits(128), rng.getrandbits(128)

    drives = aes_sim.reset_cycles()                          # cycle 0: power-up reset
    accepted = len(drives)                                   # cycle t = 1 accepts A
    drives.append(Drive(in_valid=1, out_ready=out_ready, key=key_a, pt=pt_a))
    # Busy cycles until the reset; key and pt keep changing, nothing is offered.
    while len(drives) < accepted + k:
        drives.append(Drive(out_ready=out_ready, key=rng.getrandbits(128),
                            pt=rng.getrandbits(128)))
    reset_at = len(drives)
    drives.append(Drive(rst=1, out_ready=out_ready))          # the reset cycle t + k
    after = len(drives)
    drives.append(Drive(in_valid=1, out_ready=out_ready, key=key_b, pt=pt_b))
    drives += [Drive(out_ready=1) for _ in range(LATENCY + 4)]

    samples = aes_sim.simulate(model, drives)
    trace = aes_sim.check_ports(drives, samples)

    assert reset_at == accepted + k
    assert samples[after].out_valid == 0, "out_valid high in the cycle after the reset edge"
    assert samples[after].in_ready == 1, "in_ready low in the cycle after the reset edge"
    first_valid = next(t for t in range(after, len(samples)) if samples[t].out_valid)
    b = trace.requests[-1]
    assert (b.key, b.pt, b.accepted) == (key_b, pt_b, after)
    assert first_valid == b.accepted + LATENCY, \
        "out_valid rose before the first request after reset completed"
    assert samples[first_valid].ct == aes_model.golden(key_b, pt_b)
    # Nothing of A survives the edge: it was accepted and abandoned, and never
    # taken. In the k = 11 run its result is on the ports in the reset cycle
    # itself — the edge that ends that cycle is what abandons it.
    a = trace.requests[0]
    assert a.accepted == accepted and a.taken is None
    assert a.presented == (reset_at if k == LATENCY else None)


def test_port_list():
    """The emitted top's ports against IO-SIG-001, name for name and width for width."""
    text = aes_sim.VERILOG.read_text()
    header = re.search(r"^module\s+aes128_top\b(.*?)^endmodule", text, re.S | re.M)
    assert header, "no module aes128_top in the emitted Verilog"
    ports = {}
    for direction, msb, lsb, name in re.findall(
            r"^\s*(input|output)\s+wire\s+(?:\[(\d+):(\d+)\]\s+)?(\w+)\s*;",
            header.group(1), re.M):
        width = int(msb) - int(lsb) + 1 if msb else 1
        ports[name] = (direction, width)
    assert ports == SIGNALS
