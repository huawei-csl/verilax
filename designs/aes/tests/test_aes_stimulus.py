"""The stimulus, and the checks that will judge the hardware, judged first.

Before a program drives anything it has to be the program its clause asks for,
and before `check_stream` judges a trace it has to be able to fail one. So:

* VER-GOLD-001's set against its normative block, row by row, with the
  numbers read out of the clause;
* VER-STREAM-001's and VER-RESET-001's programs against the clauses' own
  minimums (1 000 requests, a 100-cycle stall over a result, all eleven reset
  points), measured on the reference's trace rather than assumed from the
  generator's arguments;
* `check_stream` clean on the reference, and NOT clean on five traces broken
  the five ways VER-STREAM-001 names.

No hardware here: this runs in the `unit` stage.
"""
from __future__ import annotations

import dataclasses

import pytest

import aes_cycle as cyc
import aes_kat
import aes_ndf
import aes_stimulus as stim


# ── VER-GOLD-001 ────────────────────────────────────────────────────────────

def _gold_row(prefix: str) -> str:
    for line in aes_ndf.normative("VER-GOLD-001").splitlines():
        if line.startswith(prefix):
            return line[len(prefix):].strip()
    raise AssertionError(f"VER-GOLD-001 has no row {prefix!r}")


def _tagged(reqs, prefix):
    return [r for r in reqs if r.tag.startswith(prefix)]


GOLD = stim.gold_requests()


def test_gold_holds_every_known_answer():
    assert _gold_row("the vectors of VER-KAT-001") == "every one"
    kat = [(v.key, v.pt) for v in aes_kat.every()]
    assert [(r.key, r.pt) for r in _tagged(GOLD, "kat:")] == kat


def test_gold_holds_the_four_corners():
    assert _gold_row("all-zero and all-one key and plaintext") == "the four combinations"
    ones = (1 << 128) - 1
    assert sorted((r.key, r.pt) for r in _tagged(GOLD, "corner")) == \
        sorted((k, p) for k in (0, ones) for p in (0, ones))


@pytest.mark.parametrize("row,tag,field", [
    ("one-hot plaintext under a fixed key", "onehot-pt:", "pt"),
    ("one-hot key under a fixed plaintext", "onehot-key:", "key"),
])
def test_gold_one_hot_sets_drive_every_bit_alone(row, tag, field):
    want = int(_gold_row(row).split()[0])               # "128 requests"
    reqs = _tagged(GOLD, tag)
    assert len(reqs) == want
    assert sorted(getattr(r, field) for r in reqs) == [1 << b for b in range(want)]
    other = "key" if field == "pt" else "pt"
    assert len({getattr(r, other) for r in reqs}) == 1, "the other operand is fixed"


def test_gold_random_set_meets_its_minimum_and_is_seeded_in_the_source():
    row = _gold_row("pseudo-random key and plaintext")
    minimum = int(row.split("at least ")[1].split(" requests")[0].replace(" ", ""))
    reqs = _tagged(GOLD, "random")
    assert len(reqs) >= minimum
    assert len({(r.key, r.pt) for r in reqs}) == len(reqs)
    assert stim.gold_requests() == GOLD, "two calls drew different values"


# ── VER-STREAM-001 and VER-RESET-001 on the reference ───────────────────────

MIN_REQUESTS = aes_ndf.number("VER-STREAM-001", r"at least ([\d ]+) requests")
MIN_STALL = aes_ndf.number("VER-STREAM-001", r"at least (\d+) cycles over a result")


def _report(prog):
    return cyc.check_stream(cyc.simulate(prog))


def test_back_to_back_accepts_every_eleven_cycles():
    prog = stim.program_back_to_back(GOLD[:200])
    rep = _report(prog)
    assert rep.violations == []
    assert rep.results_checked == 200
    gaps = {b[0] - a[0] for a, b in zip(rep.accepted, rep.accepted[1:])}
    assert gaps == {cyc.LATENCY}


def test_random_valid_offers_while_busy_and_is_long_enough():
    prog = stim.program_random_valid()
    trace = cyc.simulate(prog)
    rep = cyc.check_stream(trace)
    assert rep.violations == []
    assert len(rep.accepted) >= MIN_REQUESTS and rep.results_checked == len(rep.accepted)
    refused = sum(1 for inp, out in trace if inp.in_valid and not out.in_ready)
    assert refused > MIN_REQUESTS, "requests offered while busy are what item 4 is about"
    keys = [inp.key for inp, _ in trace]
    assert len(set(keys)) == len(keys), "key and pt change every cycle"


def test_random_ready_stalls_a_result_and_ignores_out_valid():
    prog = stim.program_random_ready()
    trace = cyc.simulate(prog)
    rep = cyc.check_stream(trace)
    assert rep.violations == []
    assert len(rep.accepted) >= MIN_REQUESTS and rep.results_checked == len(rep.accepted)
    assert rep.longest_wait >= MIN_STALL
    # out_ready is not derived from out_valid: both values occur with each.
    seen = {(out.out_valid, inp.out_ready) for inp, out in trace}
    assert seen == {(0, 0), (0, 1), (1, 0), (1, 1)}


def test_reset_lands_in_each_of_the_eleven_cycles():
    runs = stim.programs_reset()
    assert [k for k, _ in runs] == list(range(1, cyc.LATENCY + 1))
    for k, prog in runs:
        trace = cyc.simulate(prog)
        rep = cyc.check_stream(trace)
        assert rep.violations == [], (k, rep.violations)
        (t0, _, _), (t1, key, pt) = rep.accepted
        resets = [t for t, (inp, _) in enumerate(trace) if inp.rst]
        assert resets == [t0 + k], k
        assert rep.taken == [(t1 + cyc.LATENCY, cyc.aes_model.encrypt(key, pt))], k
    # out_ready in the reset cycle takes both values over the eleven runs
    assert {prog[[i for i, x in enumerate(prog) if x.rst][1]].out_ready
            for _, prog in runs} == {0, 1}


def test_no_program_offers_a_request_in_a_reset_cycle():
    progs = [stim.program_back_to_back(GOLD[:20]), stim.program_random_valid(50),
             stim.program_random_ready(50)] + [p for _, p in stim.programs_reset()]
    assert all(not (x.rst and x.in_valid) for p in progs for x in p)   # Q-004


# ── the checker can fail ─────────────────────────────────────────────────────

def _broken(trace, t, **change):
    inp, out = trace[t]
    trace = list(trace)
    trace[t] = (inp, dataclasses.replace(out, **change))
    return trace


@pytest.fixture(scope="module")
def stalled():
    return cyc.simulate(stim.program_random_ready(40))


def _first(trace, pred):
    return next(t for t, (inp, out) in enumerate(trace) if pred(inp, out))


def test_checker_catches_a_late_result(stalled):
    t = _first(stalled, lambda i, o: o.out_valid)
    assert cyc.check_stream(_broken(stalled, t, out_valid=0)).violations


def test_checker_catches_ct_moving_under_a_stall(stalled):
    t = _first(stalled, lambda i, o: o.out_valid and not i.out_ready)
    assert cyc.check_stream(_broken(stalled, t + 1, ct=stalled[t + 1][1].ct ^ 1)).violations


def test_checker_catches_in_ready_while_busy(stalled):
    t = _first(stalled, lambda i, o: not o.in_ready and not o.out_valid)
    assert cyc.check_stream(_broken(stalled, t, in_ready=1)).violations


def test_checker_catches_a_wrong_ciphertext(stalled):
    t = _first(stalled, lambda i, o: o.out_valid and i.out_ready)
    assert cyc.check_stream(_broken(stalled, t, ct=stalled[t][1].ct ^ (1 << 127))).violations


def test_checker_catches_a_result_after_reset():
    k, prog = stim.programs_reset()[4]
    trace = cyc.simulate(prog)
    t = next(t for t, (i, _) in enumerate(trace) if i.rst)
    assert cyc.check_stream(_broken(trace, t + 1, out_valid=1)).violations
