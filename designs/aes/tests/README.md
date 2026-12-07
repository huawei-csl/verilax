# aes — verification harness

The oracle [VER-MODEL-001](../ndf/50-verification/model.md) names, and the tests
that check the oracle itself. Written before any implementation exists, the way
`fir`'s and `rv32i`'s golden models stood before their RTL.

| File | What it is | harness.yaml role |
| --- | --- | --- |
| [`aes_model.py`](aes_model.py) | the golden model: FIPS-197's Cipher and KeyExpansion for a 128-bit key, one function per clause, the S-box computed from its definition, stdlib only; also returns the eleven round states (VER-MODEL-002) | `oracle` |
| [`test_aes_model.py`](test_aes_model.py) | the model against the standard's worked examples (Appendix B, Appendix C.1 round by round, `w[43]`), the S-box exhaustively, and VER-MODEL-001's three properties read off the source | the self-check every later test rests on |
| [`conftest.py`](conftest.py) | puts this directory on `sys.path` | — |

What is not here yet, each owed by a clause: the NIST AESAVS known-answer
vectors (VER-KAT-001, item 4), the stimulus set of VER-GOLD-001, and the
simulation harness that would run either on an implementation. The model was
also compared once by hand with OpenSSL's AES-128-ECB on three requests; that
comparison is not a test here, because VER-MODEL-001 keeps libraries out of the
oracle and a test that skips without one would report nothing.
