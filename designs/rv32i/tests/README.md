# rv32i — verification harness

The half of VER-CONF-001's differential test that can exist before any
implementation does: the independent golden model, the program corpus, and the
tests that check the model itself. Nothing here simulates hardware — TODO #47
delivered a specification and `design.yaml` says so — but everything a future
`ndf2rtl` run needs to be *judged* is standing, the way fir's golden model
stood before its RTL was generated (TODO #87).

| File | What it is | harness.yaml role |
| --- | --- | --- |
| [`rv32i_model.py`](rv32i_model.py) | the golden RV32I model — an executable transcription of this tree's own clauses, one function per clause, importing no implementation | `arch-model` |
| [`rv32i_corpus.py`](rv32i_corpus.py) | the VER-CONF-001 corpus: 594 programs — every instruction at its boundary operands, `x0` as source and destination, every halt path — each with the event stream the model requires of it | `program-corpus` |
| [`rv32i_cycle.py`](rv32i_cycle.py) | the cycle-accurate (`ca`) reference: every output port of ARCH-PORT-001, every cycle, for any `rst_ni` trace — the golden model stepped once per running cycle (EXEC-CPI-001 makes that exact) and projected onto the ports, with declared don't-cares | — (fir's `cycle-reference` role is `dataflow`-only) |
| [`test_rv32i_cycle.py`](test_rv32i_cycle.py) | the reference checked against the golden model first (fir's VER-MODEL-003, rule 2): the retire cycles ARE the golden stream over the corpus, the stores on the port rebuild the golden memory lane by lane, reset and halt timing, and `compare`'s don't-cares | — |
| [`test_rv32i_model.py`](test_rv32i_model.py) | the model and corpus checked against their clauses: independence, exhaustive decode, boundary semantics, the halt path, the stream's shape, reproducibility, and the encoder/decoder mutual pin | the self-check every later test rests on |
| [`conftest.py`](conftest.py) | puts this directory on `sys.path`, nothing else | — |

What a conformance event is, here: after every retired instruction, all 32
general registers and `pc`, ended by the halt and its EXEC-HALT-003 cause.
Comparing only final state is exactly what [VER-CONF-001](../ndf/50-verification/acceptance.md)
forbids — a core whose `pc` sequence differs can still end in the right place.

The corpus is reproducible from its source alone: `splitmix64`, seed fixed in
the file, draw order stated (the registers a program does not care about are
drawn x1..x31 ascending, then the explicit values overwrite theirs). The stated
counts are floors — `test_rv32i_model.py` fails a corpus that lost an instruction
rather than passing the reduced set.

The `ca` reference has nothing to be compared against yet: `conform-rtl`'s `ca`
level for this design waits for an implementation (TODO #131f). Until then it is
held to the golden model, so that the day an RTL exists, a port-level mismatch
means the core and not the reference.

Run with a bare `pytest designs/rv32i/tests/` from the repository root; no
simulator and no toolchain is needed.

Why `test_rv32i_model.py` and not fir's `test_model.py`: pytest requires unique
module basenames across test roots that are not packages, and fir already owns
`test_model.py` (its name is pinned by harness.yaml's dataflow-only
`model-selfcheck` binding; nothing pins a compute design's, so this one carries
the design's name instead of colliding).

