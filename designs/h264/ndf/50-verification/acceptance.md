# Verification — acceptance criteria

## The vendored sources are the pinned ones {#VER-PIN-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 verifies=CHR-INTENT-001 -->

The files under `hw/upstream/` MUST be checked against a digest of the whole
vendored tree on every test run, and every `.bsv` among them MUST carry the
licence notice it was published with. A changed, added or missing file fails the
check: a change to upstream is a recorded patch beside the sources, never an
edit in place ([[CHR-SCOPE-001]]).

## The decoder against the oracle {#VER-GOLD-001}
<!-- ndf: kind=verif level=tbd layer=L3 status=draft since=0.1 verifies=DEC-PROC-001 depends-on=VER-MODEL-001 -->

The check that the compiled design's frames equal the oracle's is ⟨TBD⟩: there
is no compiled design, no oracle run and no stream this repository may
redistribute ([[Q-001]]).
