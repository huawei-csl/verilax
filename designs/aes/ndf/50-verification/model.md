# Verification — the golden model

What does the checking. [[CHR-SCOPE-002]] defines conformance as equality with a
function, so the executable form of that function is part of the specification
and not a convenience beside it.

## The golden model is the oracle {#VER-MODEL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 depends-on=AES-CIPHER-001,KEY-EXP-001 model=designs/aes/tests/aes_model.py -->

The oracle MUST be a direct transcription of [[AES-CIPHER-001]] and
[[KEY-EXP-001]] and nothing else:

```text ndf:normative
golden(key, pt) -> ct        key, pt, ct   128-bit values, DEF-BLOCK-001's byte order
```

Three properties MUST hold of it, and each is a way an oracle stops being one:

1. **Independence.** It MUST NOT read the implementation: no import that
   resolves under `designs/aes/hw/`, no value taken from generated Verilog or
   from a simulation of it.
2. **No table.** It MUST compute the S-box from [[AES-SBOX-001]]'s definition
   and MUST NOT contain the 256 values as literals. A copied table is the one
   place an implementation and its oracle could share a transcription error, and
   the three values the clause states are too few to notice one.
3. **No library.** It MUST NOT call a cryptographic library. A library is a
   legitimate second opinion on the oracle ([[VER-KAT-001]]) and is exactly for
   that reason not the oracle.

## The oracle exposes the round states {#VER-MODEL-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=VER-MODEL-001 depends-on=ARCH-ROUND-001 -->

The oracle MUST also return, for one request, the eleven states after the
AddRoundKey of rounds 0 to 10. They are the values [[ARCH-ROUND-001]]'s register
holds in the eleven cycles after acceptance, so a mismatch at the result can be
located to a round without reading the implementation.
