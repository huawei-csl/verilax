"""Latency, order and rate, and both handshakes — VER-STREAM-001.

Four runs, each of at least `MIN_REQUESTS` accepted requests (the clause: "a run
of at least 1 000 requests"), each observed at every port in every cycle by
`aes_sim.check_ports`. That check is the clause's items 1, 2 and the result half
of 4 and 5 in every run: `out_valid` high exactly from 11 cycles after an
acceptance up to and including the first cycle `out_ready` is high, `in_ready`
low in the ten cycles after an acceptance and `NOT out_valid OR out_ready` in
every other, and `ct` the golden result of the accepted request, unchanged, in
every cycle `out_valid` is high. What each run adds is the stimulus its item asks
for and the assertion only that item makes:

    test_held_high         item 3: in_valid and out_ready held high, acceptances 11 apart
    test_random_requests   items 1, 4: in_valid random, key/pt changing every cycle
    test_random_consumer   item 5: out_ready random and independent of out_valid,
                           plus a stall of at least STALL cycles over a result
    test_held_high_result_waits_for_out_ready
                           item 5's long stall on its own, from a single request

In every run `key` and `pt` change every cycle, busy or not, so a design that
reads them anywhere but in the acceptance cycle returns a wrong ciphertext
(IO-IN-001: "read in that cycle and in no other").

Written by `scripts/ndf2rtl.py`'s clean-room regeneration of `aes` from
`designs/aes/ndf/` alone. Committed source, not a build artifact: nothing in the
flow regenerates this file, and `designs/aes/build/` is where generated files go.
"""

from __future__ import annotations

import random

import aes_sim
from aes_sim import Drive, LATENCY

MIN_REQUESTS = 1000      # VER-STREAM-001: "a run of at least 1 000 requests"
STALL = 150              # VER-STREAM-001 item 5: out_ready low "for at least 100 cycles"


def stimulus(rng: random.Random, cycles: int, in_valid, out_ready) -> list[Drive]:
    """A reset, then `cycles` cycles whose in_valid/out_ready come from the two
    callables (cycle number -> 0/1) and whose key and pt are fresh random values
    every cycle. Nothing here reads an output: the requester and consumer are
    open-loop, which is what "independently of out_valid" asks of the consumer."""
    drives = aes_sim.reset_cycles()
    for t in range(cycles):
        drives.append(Drive(in_valid=in_valid(t), out_ready=out_ready(t),
                            key=rng.getrandbits(128), pt=rng.getrandbits(128)))
    return drives


def run(model, drives):
    samples = aes_sim.simulate(model, drives)
    trace = aes_sim.check_ports(drives, samples)
    assert len(trace.requests) >= MIN_REQUESTS, \
        f"only {len(trace.requests)} requests accepted; the clause asks for {MIN_REQUESTS}"
    taken = [r.taken for r in trace.requests if r.taken is not None]
    assert taken == sorted(taken), "results were taken out of order"
    # Every request but those still in flight at the end of the run was taken, once.
    in_flight = [r for r in trace.requests if r.taken is None]
    assert len(in_flight) <= 1, f"{len(in_flight)} results were never taken"
    return trace, samples


def test_held_high(model):
    """Item 3 (and CON-RATE-001): acceptances exactly 11 cycles apart, indefinitely."""
    rng = random.Random(3)
    drives = stimulus(rng, LATENCY * (MIN_REQUESTS + 2), lambda t: 1, lambda t: 1)
    trace, _ = run(model, drives)
    gaps = {b - a for a, b in zip(trace.acceptances, trace.acceptances[1:])}
    assert gaps == {LATENCY}, f"acceptance spacing {sorted(gaps)}, CON-RATE-001 says {LATENCY}"


def test_random_requests(model):
    """Item 4: in_valid in a pseudo-random pattern, raised during busy cycles too,
    with key and pt changing: every result is the golden result of the request
    accepted, and requests offered while busy leave no trace."""
    rng = random.Random(4)
    pattern = random.Random(40)
    offers = [pattern.random() < 0.3 for _ in range(LATENCY * 4 * MIN_REQUESTS)]
    drives = stimulus(rng, len(offers), lambda t: int(offers[t]), lambda t: 1)
    trace, samples = run(model, drives)
    # The run must actually offer requests the block refuses, or "leave no trace"
    # was never tested: count the offers made in busy cycles (in_ready low).
    refused = sum(1 for d, s in zip(drives, samples) if d.in_valid and not s.in_ready)
    assert refused >= MIN_REQUESTS, f"only {refused} requests were offered while busy"


def test_random_consumer(model):
    """Item 5: out_ready random and independent of out_valid, and held low for
    STALL cycles over a result. No request is accepted while a result waits, and
    the results taken are the golden results of the accepted requests, each
    exactly once, in order."""
    rng = random.Random(5)
    pattern = random.Random(50)
    cycles = LATENCY * 3 * MIN_REQUESTS
    stall_from = cycles // 2
    ready = [pattern.random() < 0.4 for _ in range(cycles)]
    for t in range(stall_from, stall_from + STALL):
        ready[t] = False
    offers = [pattern.random() < 0.8 for _ in range(cycles)]
    drives = stimulus(rng, cycles, lambda t: int(offers[t]), lambda t: int(ready[t]))
    trace, samples = run(model, drives)

    # The stall was over a result: some request presented its ciphertext and was
    # not taken for at least 100 cycles, holding it throughout (check_ports has
    # compared ct with the golden value in each of those cycles).
    longest = max(r.taken - r.presented for r in trace.requests if r.taken is not None)
    assert longest >= 100, f"no result waited 100 cycles (longest {longest})"
    # And it was not offered requests in vain: requests were offered while it waited.
    waiting_offers = sum(1 for d, s in zip(drives, samples)
                         if s.out_valid and not d.out_ready and d.in_valid)
    assert waiting_offers >= 100


def test_held_high_result_waits_for_out_ready(model):
    """Item 5's stall in isolation: one request, out_ready low for STALL cycles
    after its result appears, a fresh request offered in every one of them. The
    result holds, nothing is accepted, and the cycle that takes it accepts the next
    (IO-BP-001)."""
    rng = random.Random(6)
    first = Drive(in_valid=1, out_ready=0, key=rng.getrandbits(128), pt=rng.getrandbits(128))
    drives = aes_sim.reset_cycles() + [first]
    drives += [Drive(in_valid=1, out_ready=0, key=rng.getrandbits(128), pt=rng.getrandbits(128))
               for _ in range(LATENCY - 1 + STALL)]
    drives += [Drive(in_valid=1, out_ready=1, key=rng.getrandbits(128), pt=rng.getrandbits(128))
               for _ in range(LATENCY + 2)]
    samples = aes_sim.simulate(model, drives)
    trace = aes_sim.check_ports(drives, samples)
    a, b = trace.requests[0], trace.requests[1]
    assert a.presented == a.accepted + LATENCY
    assert a.taken - a.presented == STALL
    assert b.accepted == a.taken, "the cycle that takes a result accepts the next request"
    held = {s.ct for s in samples[a.presented:a.taken + 1]}
    assert len(held) == 1, "ct changed while the result waited"
