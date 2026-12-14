"""The `isa` stage's projection, checked without the core (VER-OBS-001).

`sim/verif/isa_streams.py` reads the core's event stream off its ports, as
VER-OBS-001 states. Before that projection is trusted on a core, it is run
over the cycle reference (`rv32i_cycle.py`, the golden model stepped once per
cycle and projected onto ARCH-PORT-001), whose events are known: the stream it
reads back MUST be the golden model's own, field for field wherever the ports
reach, over the whole corpus booted as the stage boots it. A projection that
dropped, shifted or invented an event fails here and not as a finding about the
core.
"""

from __future__ import annotations

import sys
from pathlib import Path

import rv32i_boot
import rv32i_cycle
import rv32i_model as arch
from rv32i_corpus import corpus

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sim" / "verif"))
import isa_streams  # noqa: E402

OBSERVED = {"retire": ("pc", "next_pc"), "halt": ("pc", "fault")}
BOUND = 2000


def _reference_cycles(image: dict, max_after: int) -> list[dict]:
    """The reference driven exactly as the stage drives the core."""
    model = arch.RV32I(dict(image), regs=[0] * 32)
    cycles = rv32i_cycle.simulate(model, [0] * isa_streams.RESET_CYCLES)
    for _ in range(max_after):
        cycles += rv32i_cycle.simulate(model, [1])
        if cycles[-1].halt:
            break
    return [c._asdict() for c in cycles]


def _strip(stream: list[dict]) -> list[tuple]:
    return [(r["event"], *(r[f] for f in OBSERVED[r["event"]])) if "event" in r
            else ("end", r["end"]) for r in stream]


def test_the_projection_of_the_reference_is_the_model_stream():
    for prog in corpus():
        image = rv32i_boot.composite(prog)
        got = isa_streams.project(prog.name, _reference_cycles(image, BOUND + 1))
        want = isa_streams.model_stream(prog.name, image, BOUND)
        assert want[-1] == {"stream": prog.name, "end": "halt"}, prog.name
        assert _strip(got) == _strip(want), prog.name


def test_a_stream_cut_by_the_bound_ends_bound_and_drops_its_last_cycle():
    prog = corpus()[0]
    image = rv32i_boot.composite(prog)
    got = isa_streams.project(prog.name, _reference_cycles(image, 10))
    assert got[-1] == {"stream": prog.name, "end": "bound"}
    assert [r["event"] for r in got[:-1]] == ["retire"] * 9
    want = isa_streams.model_stream(prog.name, image, 10)
    assert want[-1]["end"] == "bound"
    assert _strip(got[:-1]) == _strip(want[:9])


def test_program_names_are_unique():
    """A stream is keyed by its program's name; two programs under one name
    would join one program's events to the other's."""
    names = [p.name for p in corpus()]
    assert len(names) == len(set(names))
