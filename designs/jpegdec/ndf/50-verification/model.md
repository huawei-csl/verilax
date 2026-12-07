# Verification — the golden model

## The golden model is the oracle {#VER-MODEL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 depends-on=DEC-PROC-001,DEC-IDCT-001,DEC-OUT-001 model=designs/jpegdec/tests/jpegdec_model.py -->

The oracle MUST be a direct transcription of [[DEC-PROC-001]] and the clauses it
depends on:

```text ndf:normative
golden(stream) -> frame      stream  the bytes from SOI to EOI
                             frame   width, height, and DEC-OUT-001's planes
```

1. **Integers only.** Every sample MUST come from [[DEC-IDCT-001]]'s arithmetic;
   no floating-point value may reach a sample.
2. **Independence.** It MUST NOT import an implementation of this design, nor an
   image library. Another decoder is a second opinion on it — within one level
   per sample, since the transforms differ — and for that reason not the oracle.
3. **Refusal.** For a stream outside [[DEC-SCOPE-001]] it MUST raise an error
   and MUST NOT return a frame.
