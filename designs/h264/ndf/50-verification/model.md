# Verification — the oracle

## The oracle is a conforming decoder {#VER-MODEL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 depends-on=DEC-PROC-001 model=designs/h264/tests/h264_oracle.py -->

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
