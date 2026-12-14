# Behaviour — superseded: what upstream says is decoded

The projection's one behaviour clause, kept as superseded. What is decoded is
now [[DEC-SCOPE-002]] and [[DEC-PROC-002]].

## The decoding process {#DEC-PROC-001}
<!-- ndf: kind=req level=must layer=L1 status=superseded-by=DEC-PROC-002 since=0.1 refines=CHR-INTENT-001 origin=mit-h264#readme.txt origin-status=paraphrase -->

The design decodes the baseline profile of ITU-T H.264, and what it produces for
a conforming baseline stream MUST be the frames the standard defines for that
stream — the standard's decoding process is exact, so there is one right answer.

Upstream states three features of the baseline profile that are **not**
implemented, and a stream using any of them is outside this clause:

```text ndf:normative
flexible macroblock ordering
arbitrary slice ordering
redundant slices
```

Upstream also states a limit of 1080p on resolution. Nothing here has decoded a
stream with this design; every statement in this clause is upstream's
([[Q-001]]).
