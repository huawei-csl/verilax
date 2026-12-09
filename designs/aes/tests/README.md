# aes — verification harness

The oracle [VER-MODEL-001](../ndf/50-verification/model.md) names, the corpus
and stimulus the acceptance criteria of
[`50-verification/`](../ndf/50-verification/acceptance.md) ask for, and the
tests that check all of it before any implementation is judged by it. Written
before the implementation, the way `fir`'s and `rv32i`'s golden models stood
before their RTL.

| File | What it is | harness.yaml role |
| --- | --- | --- |
| [`aes_model.py`](aes_model.py) | the golden model: FIPS-197's Cipher and KeyExpansion for a 128-bit key, one function per clause, the S-box computed from its definition, stdlib only; also returns the eleven round states (VER-MODEL-002) | `oracle` |
| [`aes_kat.py`](aes_kat.py) | the known-answer corpus of VER-KAT-001: the standard's two worked examples, read out of AES-CIPHER-001, and the AESAVS vectors of `data/` | — |
| [`data/aesavs_ecb128.tsv`](data/aesavs_ecb128.tsv) | NIST's AESAVS known-answer vectors for AES-128 encryption (GFSbox, KeySbox, VarTxt, VarKey; 284 vectors), transcribed with the digest of the archive and of each file they came from | — |
| [`aesavs_fetch.py`](aesavs_fetch.py) | how that file was made: fetches NIST's `KAT_AES.zip` (or reads a copy, `--zip`), checks both digests, re-derives the transcription and compares it byte for byte with the committed one. The tests never run it, so the suite needs no network | — |
| [`aes_cycle.py`](aes_cycle.py) | the cycle reference (every port, every cycle, from ARCH-CTRL-001/ROUND-001 and the oracle's round states) and `check_stream`, VER-STREAM-001's and VER-RESET-001's properties checked on a trace against the clauses' wording | — (VER-MODEL-001's `model=` binds the model roles to `aes_model.py`) |
| [`aes_stimulus.py`](aes_stimulus.py) | VER-GOLD-001's request set (the KATs, the four corners, both one-hot sets, 10 000 seeded random requests) and the port programs: back-to-back, `in_valid` random with fresh data every cycle, `out_ready` random with a 150-cycle stall over a result, and reset in each of the eleven cycles of a block | — (the same) |
| [`aes_ndf.py`](aes_ndf.py) | reads a clause by ID, so a test quotes the number the clause states rather than a copy | — |
| [`test_aes_model.py`](test_aes_model.py) | the model against the standard's worked examples (Appendix B, Appendix C.1 round by round, `w[43]`), the S-box exhaustively, and VER-MODEL-001's three properties read off the source | the self-check every later test rests on |
| [`test_aes_kat.py`](test_aes_kat.py) | VER-KAT-001 item 4: the corpus is the pinned transcription and has each set's defining shape, and the oracle reproduces every vector | the same |
| [`test_aes_stimulus.py`](test_aes_stimulus.py) | VER-GOLD-001's set against its normative block row by row; the programs against VER-STREAM-001's and VER-RESET-001's minimums, measured on the reference's trace; and `check_stream` shown to fail five broken traces | the same |
| [`aes_sim.py`](aes_sim.py), [`sim/aes_sim.cpp`](sim/aes_sim.cpp) | the Verilator harness: builds the emitted Verilog (or, under `hdl/scripts/conform.sh`, the mapped or routed netlist with ASAP7's cell models) through `hdl/scripts/rtlsim.py`, drives the programs one cycle per line, and compares every port every cycle with the cycle reference; writes the leg's `stimulus.tsv` tally; `coverage_dumps()` for the `coverage` stage | `sim-harness` |
| [`power_driver.py`](power_driver.py) | the `power` stage's activity run (`hdl/scripts/power.sh`, A DESIGN'S OWN DRIVER): the routed netlist with ASAP7's cell models, traced in real time, driven by VER-GOLD-001's random requests back to back (`streaming`, the default) or by the stall program (`--workload stalls`), and compared with the cycle reference before any figure is printed | — |
| [`test_aes_rtl.py`](test_aes_rtl.py) | the hardware against the oracle (`needs_sim`): VER-GOLD-001's 10 546 requests back to back, the round states of every KAT vector (VER-RES-001), the two random stream programs (VER-STREAM-001 items 4 and 5) and the eleven reset runs (VER-RESET-001) | — |
| [`test_aes_structure.py`](test_aes_structure.py) | what the block is: IO-SIG-001's port list and CON-RES-001's 261 register bits in the emitted Verilog (`needs_rtl`); the S-box table against the oracle at all 256 inputs (and read by indexing), the Rcon arms against KEY-RCON-001, twenty S-box call sites, and every register reset to zero, in the source | — |
| [`test_ndf_surface.py`](test_ndf_surface.py), [`data/ndf_rtl_surface.yaml`](data/ndf_rtl_surface.yaml) | the surface map: every constant in `../hw/aes_params.py` against the clause that owns it, every clause bucketed; the `params` stage | `surface` |
| [`conftest.py`](conftest.py) | puts this directory on `sys.path`; the `needs_sim` / `needs_rtl` markers and the `sim` fixture | — |

The oracle, the corpus, the stimulus and the cycle reference read nothing of
the implementation: none of them imports from `designs/aes/hw/`. Only the
structural tests and the surface map read that directory, and only its source
text and `aes_params.py`.

The model was also compared once by hand with OpenSSL's
AES-128-ECB on three requests; that comparison is not a test here, because
VER-MODEL-001 keeps libraries out of the oracle and a test that skips without
one would report nothing.

**A request or a result in a reset cycle** is not asked by any program
([Q-004](../ndf/open/Q-004.md)): IO-IN-001 and ARCH-RESET-001 do not settle it,
so `in_valid` is low in every reset cycle and no reset cycle takes a result.
