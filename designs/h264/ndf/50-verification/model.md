# Verification — the golden model

## The golden model is the oracle {#VER-MODEL-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-004 depends-on=DEC-PROC-002,DEC-ERR-002,DEC-OUT-002 model=designs/h264/tests/h264_model.py -->

The oracle MUST be a direct transcription of [[DEC-PROC-002]] and the clauses it
depends on:

```text ndf:normative
golden(stream) -> events     stream  the bytes of one byte stream
                             events  in order: each announcement of DEC-OUT-002 with
                                     its frame's planes, and each refusal with its
                                     class (IO-ERR-001)
```

1. **Integers only**, and every value as the clauses compute it.
2. **Independence.** It MUST NOT import an implementation of this design, the
   vendored sources, or a video library. Another decoder is a second opinion on
   it ([[VER-XDEC-001]]), not the oracle.
3. **Refusal.** It MUST raise its refusals exactly where [[DEC-ERR-002]] says,
   with [[IO-ERR-001]]'s class, and continue as that clause says.
4. **No store indices.** Which frame store holds a frame depends on when the
   consumer takes announcements; the model reports frames, not stores.

---

## Superseded: the oracle as an installed decoder

## The oracle is a conforming decoder {#VER-MODEL-001}
<!-- ndf: kind=req level=must layer=L1 status=superseded-by=VER-MODEL-002 since=0.1 refines=CHR-INTENT-001 depends-on=DEC-PROC-001 -->

H.264 defines its decoding process in exact integer arithmetic, so all
conforming decoders agree to the bit on a conforming stream. The oracle MUST be
such a decoder, independent of the vendored sources, and not a model written
for this design:

```text ndf:normative
golden(stream) -> frames      frames in output order, each as three planes, 4:2:0
```

The binding is a driver that runs one and returns its frames in that shape. With
no decoder installed it MUST fail, and a caller MUST report that as a gap and
never as agreement. The driver has not decoded a stream in this repository
([[Q-001]]); upstream's own reference model is not used, because it is not
redistributable here and upstream warns that it decodes 1080p incorrectly.
