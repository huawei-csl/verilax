# rv32i — verification harness

VER-CONF-001's differential test: the independent golden model, the program
corpus, the tests that check the model itself — written before any
implementation existed (TODO #87), the way fir's golden model stood before its
RTL was generated — and, since TODO #135, the harness that runs the corpus on
the core in `../hw/` and compares it, every port every cycle, against the
cycle reference.

| File | What it is | harness.yaml role |
| --- | --- | --- |
| [`rv32i_model.py`](rv32i_model.py) | the golden RV32I model — an executable transcription of this tree's own clauses, one function per clause, importing no implementation | `arch-model` |
| [`rv32i_corpus.py`](rv32i_corpus.py) | the VER-CONF-001 corpus: 594 programs — every instruction at its boundary operands, `x0` as source and destination, every halt path — each with the event stream the model requires of it | `program-corpus` |
| [`rv32i_cycle.py`](rv32i_cycle.py) | the cycle-accurate (`ca`) reference: every output port of ARCH-PORT-001, every cycle, for any `rst_ni` trace — the golden model stepped once per running cycle (EXEC-CPI-001 makes that exact) and projected onto the ports, with declared don't-cares | — (fir's `cycle-reference` role is `dataflow`-only) |
| [`test_rv32i_cycle.py`](test_rv32i_cycle.py) | the reference checked against the golden model first (fir's VER-MODEL-003, rule 2): the retire cycles ARE the golden stream over the corpus, the stores on the port rebuild the golden memory lane by lane, reset and halt timing, and `compare`'s don't-cares | — |
| [`test_rv32i_model.py`](test_rv32i_model.py) | the model and corpus checked against their clauses: independence, exhaustive decode, boundary semantics, the halt path, the stream's shape, reproducibility, and the encoder/decoder mutual pin | the self-check every later test rests on |
| [`rv32i_sim.py`](rv32i_sim.py), [`sim/rv32i_sim.cpp`](sim/rv32i_sim.cpp) | the Verilator harness: the two combinational memories around the artifact under test, every output port every cycle; `conform.sh` points it at the RTL, the mapped and the routed netlist | `program-runner` |
| [`rv32i_boot.py`](rv32i_boot.py) | turns a corpus program into a boot image a port-only core can be judged on: a boot loader that sets all 31 registers, and a register dump on the data port for every program that ends in `ECALL` | — |
| [`test_rv32i_conform.py`](test_rv32i_conform.py) | the core against `rv32i_cycle.py` over the whole corpus, every port every cycle; reset mid-run; the halted hold; ARCH-PORT-001's port list (less [Q-009](../ndf/open/Q-009.md)) | the conformance legs |
| [`conftest.py`](conftest.py) | puts this directory on `sys.path`; derives `needs_sim` from the `sim` fixture; writes the leg's `stimulus.tsv` tally | — |

What a conformance event is, here: after every retired instruction, all 32
general registers and `pc`, ended by the halt and its EXEC-HALT-003 cause.
Comparing only final state is exactly what [VER-CONF-001](../ndf/50-verification/acceptance.md)
forbids — a core whose `pc` sequence differs can still end in the right place.

The corpus is reproducible from its source alone: `splitmix64`, seed fixed in
the file, draw order stated (the registers a program does not care about are
drawn x1..x31 ascending, then the explicit values overwrite theirs). The stated
counts are floors — `test_rv32i_model.py` fails a corpus that lost an instruction
rather than passing the reduced set.

Since TODO #135 the `ca` reference has a core to be compared against
(`designs/rv32i/hw/`): `test_rv32i_conform.py` runs every corpus program on it
and on the reference and compares every port in every cycle. The reference is
still held to the golden model first, so a port-level mismatch means the core
and not the reference.

Run with a bare `pytest designs/rv32i/tests/` from the repository root. The
`needs_sim` tests need Verilator and the generated `build/rv32i_core.v`
(`bash hdl/scripts/gen-rtl.sh --design rv32i`); `-m "not needs_sim and not
needs_rtl"` is the toolchain-free part the `unit` stage runs.

Why `test_rv32i_model.py` and not fir's `test_model.py`: pytest requires unique
module basenames across test roots that are not packages, and fir already owns
`test_model.py` (its name is pinned by harness.yaml's dataflow-only
`model-selfcheck` binding; nothing pins a compute design's, so this one carries
the design's name instead of colliding).

