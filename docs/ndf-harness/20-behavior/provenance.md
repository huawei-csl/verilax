# Provenance — how a role came to exist

"The design has an oracle" and "the repository can produce an oracle for a
design it has never seen" are different claims, and only the second one is
[[CHR-GOAL-001]]. Provenance is the field that tells the two apart.

## Every role declares one provenance {#HAR-PROV-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001
     derived-from=harness.yaml -->

Every role MUST declare exactly one provenance, and it MUST be one of the four
below. A role without one cannot be counted towards or against [[CHR-GOAL-001]].

```text ndf:normative
generated   a script here writes it from the NDF, reproducibly      HAR-PROV-002
agentic     an agent writes it, a fixed gate here decides it        HAR-PROV-003
hand        nothing regenerates it                                  HAR-PROV-004
vendored    another repository owns it, and this one pins it        HAR-PROV-005
```

## `generated` means reproducible {#HAR-PROV-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=HAR-PROV-001
     derived-from=harness.yaml -->

A role marked `generated` MUST be written by a script in this repository from the
design's NDF tree, and running that script again over an unchanged tree MUST
reproduce it. It is the only provenance that makes a role a function of the
specification, so it MUST NOT be claimed for an artifact that a run reproduces
only in substance.

[[VER-GEN-001]] checks the second sentence by running the generator twice
([[D-0009]]).

## `agentic` means the verdict reproduces {#HAR-PROV-003}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=HAR-PROV-001
     derived-from=harness.yaml -->

A role marked `agentic` is written by an agent, and a fixed gate in this
repository MUST decide whether it is done. The gate is a script that the agent
does not write, such as `scripts/ndf2rtl.py`'s gates. The agent's own report of
success MUST NOT count as the verdict.

Such a role is not byte-reproducible, and it is not called `generated` for that
reason ([[D-0001]]). What reproduces is the verdict, which is the property the
flow needs.

## `hand` is an item of work {#HAR-PROV-004}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-002
     derived-from=harness.yaml -->

Every role marked `hand` MUST appear in `scripts/harness.py report`, as a role
that a new NDF tree arrives without. For a design that needs such a role,
[[CHR-GOAL-001]] is false, and the report MUST say so rather than leave it to be
inferred.

## `vendored` is not a gap {#HAR-PROV-005}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=HAR-PROV-001
     derived-from=harness.yaml -->

A role marked `vendored` MUST name, in its `why:`, the specification or
repository that owns it. It MUST NOT be counted as a gap against
[[CHR-GOAL-001]], because generating it here would be wrong.

There is one such role today, `arch-model`. It is the executable architecture
model a compute design is tested against, and the RISC-V unprivileged
specification owns it. The same reasoning covers things the flow uses that are
not roles at all. ASAP7, pinned through the ORFS submodule, is an example: no
design's skeleton is owed a PDK, so it has no row under `roles:` to carry a
provenance.

`why:` is prose, so the owner is something a reader can find but a check
cannot. `harness.yaml` has no structured owner or pin field yet.
