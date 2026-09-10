# The Verification Model

[`acceptance.md`](acceptance.md) states ten criteria, and the three that need
an oracle name it as "an independent reference model" and stop. This file
specifies those references — what each must be for its criterion to become
executable — and it does so under [[D-0004]]'s boundary: the references are
named and constrained here, and building or wiring one is not this repository's
work ([[ISA-CONF-002]], [[Q-006]]).

| criterion | names | specified by |
| --- | --- | --- |
| [[VER-RVV-001]] | an RVV 1.0 reference model | [[VER-REF-001]], [[VER-CFG-001]] |
| [[VER-SCALAR-001]] | an RV64GC reference | [[VER-REF-001]], [[VER-CFG-001]] |
| [[VER-DIVSQRT-001]] | an IEEE-754 reference | [[VER-REF-001]] |
| all three | the programs they run | [[VER-CORPUS-001]] |

## The references are vendored authorities, never house-written {#VER-REF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 depends-on=ISA-CONF-002 -->

Each reference model an acceptance criterion names MUST be an executable model
of the ratified specification it stands for, maintained outside this repository
and outside the vendored RTL, and pinned the way the RTL itself is pinned.
Writing one here would cross [[D-0004]]'s boundary twice over: it would specify
the behavior of RTL this repository does not control, and it would put both
streams of a differential test in the hands of one tree.

Two properties MUST hold of any reference before its verdicts are quoted:

1. **Independence.** It MUST NOT take any value from the vendored RTL — not a
   latency, not a rounding behavior confirmed by simulating the design, not the
   behavior of a patch ([[VER-SYNTH-001]] shows the patched and unpatched
   designs differ). A reference that agrees with the design by construction
   reports green over nothing.
2. **A pin of record.** The reference's version MUST be recorded beside every
   result it produced, and a bump to it re-runs the criteria rather than
   inheriting their verdicts — the rule [[VER-SYNTH-001]] states for the
   design's own patches, applied to the other side of the comparison.

No reference is bound today. Until one is, [[VER-RVV-001]], [[VER-SCALAR-001]]
and [[VER-DIVSQRT-001]] MUST keep reporting that no such test exists
([[Q-006]]), and no substitute — a second compilation of the same kernel, a
passing boot — MAY be reported in their place ([[ISA-CONF-002]]).

## The reference is configured to the design point {#VER-CFG-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 depends-on=ARA-CFG-001,ISA-RVV-001 -->

Before any comparison, a reference MUST be configured to exactly the
configuration of record: `VLEN = 2048` and `ELEN = 64` ([[ISA-RVV-001]],
[[ARA-CFG-001]]), the scalar configuration of [[CVA6-CFG-001]], the
floating-point formats of [[ARA-FPU-001]], and the absent architecture of
[[ISA-EXT-001]] absent on the reference's side too. A reference at another
`VLEN` answers a different design, and a reference that models protection or
translation state this configuration disables turns every boundary case into a
mismatch that means nothing.

The comparison joins the two sides per retired instruction, in order, over
exactly the list [[VER-RVV-001]] states — the architectural vector register
state, `vl`, `vtype`, `vstart`, `vxrm`, `vxsat`, `fflags`, the ordered memory
events, and the fault outcome — with the design allowed any number of internal
cycles between matching events. A final-state-only comparison MUST NOT be
reported as meeting a per-instruction criterion.

## Programs come from the specification's surface {#VER-CORPUS-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 depends-on=ISA-RVV-001,VLSU-OPS-001 -->

A conformance corpus MUST be enumerated from the configuration's own surface,
with each program paired with the expected event stream the configured
reference produces for it from an equivalent initial state. The dimensions are
[[VER-RVV-001]]'s coverage list, restated as the corpus's obligation: every
element width the configuration accepts, every `LMUL` setting including the
fractional ones, a non-zero `vstart`, the tail and mask policies, and every
access pattern of [[VLSU-OPS-001]] — fault-only-first and the segment forms
included.

Firmware compiled from C MUST NOT be counted as corpus coverage: it exercises
the encodings the compiler chose, which is [[ISA-CONF-002]]'s point about the
vector-versus-scalar cross-check — evidence about a kernel, never about an
instruction set. Random programs MUST be reproducible from the corpus source
alone: generator named, seed fixed in the source, draw order stated.

Under [[D-0004]] this clause binds no artifact in this repository: the SoC workspace
owns the verification of what it vendors, and the flow here marks the consuming
stages not-applicable with that reason. What the clause fixes is the contract,
so that when a corpus exists its adequacy is a checkable claim rather than a
judgement.
