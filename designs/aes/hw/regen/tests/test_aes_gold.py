"""The RTL against the oracle — VER-GOLD-001.

For every request in the stimulus set, the implementation's `ct` in its
`out_valid` cycle MUST equal `golden(key, pt)`. The set is the clause's, row for
row:

    the vectors of VER-KAT-001                   FIPS_EXAMPLES here; the AESAVS corpus
                                                 in test_aesavs_on_the_rtl (Q-006)
    all-zero and all-one key and plaintext       the four combinations
    one-hot plaintext under a fixed key          128 requests
    one-hot key under a fixed plaintext          128 requests
    pseudo-random key and plaintext              RANDOM_REQUESTS, seed RANDOM_SEED

Every request is driven back to back with `in_valid` and `out_ready` held high,
and `aes_sim.check_ports` compares every port in every cycle — not only `ct` in
the result cycles — with what the interface clauses require, so a result that
is right but late, early, or presented twice fails here too.

The random set is also checked for what makes it worth running: that between
them its requests drive every one of the 256 byte values into every one of the
twenty S-box instances, so a wrong entry in any instance's table is exercised
(the clause: "the random set is what finds an error in a single S-box output
bit"). Which byte reaches which instance is read from the oracle's round states,
not from the design.

Written by `scripts/ndf2rtl.py`'s clean-room regeneration of `aes` from
`designs/aes/ndf/` alone. Committed source, not a build artifact: nothing in the
flow regenerates this file, and `designs/aes/build/` is where generated files go.
"""

from __future__ import annotations

import random

import aes_model
import aes_sim
from test_aes_model import FIPS_EXAMPLES

MASK128 = (1 << 128) - 1
RANDOM_SEED = 0xAE5_0128             # VER-GOLD-001: "seed fixed in the source"
RANDOM_REQUESTS = 10_000             # VER-GOLD-001: "at least 10 000 requests"

# The fixed key of the one-hot plaintext set and the fixed plaintext of the
# one-hot key set: VER-GOLD-001 says "fixed" and does not say which, so they
# are Appendix B's key and plaintext (AES-CIPHER-001) — values a reader can
# check against the standard, and neither all-zero nor all-one, so the one-hot
# sets do not repeat the edge set.
FIXED_KEY, FIXED_PT, _ = FIPS_EXAMPLES[0]


def run_and_check(model, pairs):
    drives = aes_sim.back_to_back(pairs)
    samples = aes_sim.simulate(model, drives)
    trace = aes_sim.check_ports(drives, samples)
    assert [(r.key, r.pt) for r in trace.requests] == list(pairs), \
        "the requests accepted are not the requests offered, in order"
    assert all(r.taken is not None for r in trace.requests), "a result was never taken"
    return trace


def test_kat_vectors_on_the_rtl(model):
    run_and_check(model, [(k, p) for k, p, _ in FIPS_EXAMPLES])


def test_aesavs_on_the_rtl(model, aesavs_vectors):
    run_and_check(model, [(v.key, v.pt) for v in aesavs_vectors])


def test_all_zero_and_all_one(model):
    run_and_check(model, [(0, 0), (0, MASK128), (MASK128, 0), (MASK128, MASK128)])


def test_one_hot_plaintext(model):
    run_and_check(model, [(FIXED_KEY, 1 << b) for b in range(128)])


def test_one_hot_key(model):
    run_and_check(model, [(1 << b, FIXED_PT) for b in range(128)])


def sbox_inputs(key: int, pt: int) -> list[list[int]]:
    """The byte each of the twenty S-boxes reads in each of the ten rounds, per the oracle.

    0..15: SubBytes of byte n of the state after round j-1 (AES-SUB-001).
    16..19: SubWord(RotWord(w[4j-1])) — bytes 1, 2, 3, 0 of the last word of
    round key j-1 (KEY-EXP-001), in the order the key step reads them.
    """
    states = aes_model.round_states(key, pt)
    w = aes_model.key_expansion(key)
    seen = [[] for _ in range(20)]
    for j in range(1, 11):
        prev = aes_model.to_bytes16(states[j - 1])
        for n in range(16):
            seen[n].append(prev[n])
        last = w[4 * j - 1]
        for slot, byte in enumerate((1, 2, 3, 0)):
            seen[16 + slot].append((last >> (24 - 8 * byte)) & 0xFF)
    return seen


def test_random(model):
    rng = random.Random(RANDOM_SEED)
    pairs = [(rng.getrandbits(128), rng.getrandbits(128)) for _ in range(RANDOM_REQUESTS)]
    run_and_check(model, pairs)

    coverage = [set() for _ in range(20)]
    for key, pt in pairs:
        for instance, values in enumerate(sbox_inputs(key, pt)):
            coverage[instance].update(values)
    short = {i: 256 - len(c) for i, c in enumerate(coverage) if len(c) != 256}
    assert not short, f"S-box instances not driven with every byte value: {short}"
