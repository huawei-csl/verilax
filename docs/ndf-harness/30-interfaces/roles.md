# Roles, bindings and generators — the shape of their entries

What a `roles:` or `generators:` entry in `harness.yaml` is made of, and how a
role is resolved to a path. These clauses fix the schema. Which roles and
generators exist stays in the manifest ([[D-0004]]).

Each field table below is read by `scripts/tests/test_harness_ndf_schema.py`.
Every key that an entry in `harness.yaml` uses MUST be a row of its table, and
every row marked `required` MUST be on every entry ([[VER-SCHEMA-001]]).

## A role entry {#HAR-ROLE-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-PROV-001
     derived-from=harness.yaml -->

Each key under `roles:` is a role's name. Its entry MUST use no field outside
this table, and MUST carry every `required` one:

```text ndf:normative
title        required   what the part is, in one line
classes      required   the classes that require it, or admit it when optional (HAR-CLASS-001); a list
scope        required   design | repository: one artifact per design, or one shared
bound-by     required   the bindings to try, in order (HAR-BIND-001); a list
stages       required   the stages that consume it; a list of names under stages:
generator    required   a name under generators:, or none
provenance   required   generated | agentic | hand | vendored (HAR-PROV-001)
why          required   why the role exists and where its provenance comes from
optional     optional   true: admissible for the class, not owed by it
```

`optional: true` weakens `classes:` from *require* to *admit*. The role is not
owed, and while nothing binds it, `report` and `ndf2harness.py` MUST say `n/a`
and not `unbound` ([[HAR-VRD-001]], [[D-0008]]). Once a binding resolves, the
role is judged like any other. It is on one role today, `bulk-engine`.

## Binding kinds and their order {#HAR-BIND-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-VRD-001
     derived-from=harness.yaml -->

Each entry of a role's `bound-by:` MUST be one of four kinds, written as
`<kind>:<argument>`:

```text ndf:normative
ndf-meta     <key>        a metadata key on the NDF clause that names the file, e.g. model=
manifest     <field>      a field of the design's design.yaml, or harness.<role> (DES-MAN-001)
derived      <template>   a function of the design's name or top module alone
repository   <path>       one fixed path shared by every design
```

The bindings MUST be tried in the order listed, and the first one that resolves
to a path gives the role its path. A later binding that also resolves MUST
agree with it ([[HAR-BIND-002]]), so the order decides only which binding is
reported as the source. A role none of whose bindings resolves is `unbound`. A role that
resolves to a path that is not on disk is `MISSING` ([[HAR-VRD-001]]). A
`derived` binding resolves whether or not its file exists.

## Two addresses for one artifact are a defect {#HAR-BIND-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-BIND-001
     derived-from=harness.yaml -->

If two of a role's bindings resolve, and to different paths, `scripts/harness.py
check` MUST fail. Two addresses for one artifact is how a gate ends up testing
the file nobody edits.

## A shared binding is shared through its stage {#HAR-BIND-003}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-VRD-002
     derived-from=harness.yaml -->

A `repository:` binding MUST resolve for a design only if at least one of the
role's consuming stages runs for that design. A design whose consuming stages
are all `unserved` is not served by the shared script either. That a shared
driver exists does not give the design what the stage would.

## A generator entry {#HAR-GEN-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=DEF-GEN-001
     derived-from=harness.yaml -->

Each key under `generators:` is a generator's name. Its entry MUST use no field
outside this table, and MUST carry every `required` one:

```text ndf:normative
script       required   the script's repo-relative path, or none if it is not written
provenance   required   what its roles are today: generated | agentic, or hand while script is none
reads        required   what it reads, as repo-relative path templates; a list
writes       required   the roles it produces; a list of names under roles:
gate         required   the fixed gate that decides it is done, or none
evidence     required   the file the gate's verdict is written to, or none
note         required   what it is and what it is not
reproduce    optional   the command writing its roles under <out> for <name>, or exempt by D-NNNN
```

`reproduce:` MUST be present on every generator that writes a role marked
`generated` ([[HAR-PROV-002]], [[D-0009]]). The command runs under `bash` from
the repository root, with `<name>`, `<out>` and `<python>` substituted. An
exemption MUST name a decision record under `decisions/` that says why the
generator cannot be run that way.

Each role in `writes:` MUST name this generator as its `generator:`. Each role
that names a generator MUST be in that generator's `writes:`.
