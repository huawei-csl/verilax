# NDF — CVA6 + Ara Vector CPU Complex

This folder is the **normative microarchitecture projection** of the CVA6 + Ara
vector CPU complex as it is integrated in the project's SoC workspace — the
`cva6ara_soc` top,
variant `baseline_cva6`. It describes how that complex implements RV64GCV; it is
not a parallel ISA specification, and it is not a specification of upstream Ara
or upstream CVA6 in general.

## What this tree is a projection *of*

The design of record is one configuration, not a family:

```text
CVA6  cv64a6_imafdcv_sv39   single-issue, in-order, Sv39, M/S/U
                            4 KiB I$ (4-way, 128 b line) / 8 KiB D$ (4-way, 256 b line, write-through)
Ara   NrLanes = 2, VLEN = 2048, ELEN = 64
                            8 KiB vector register file, 32 architectural vector registers
coupling                    CVA6's accelerator port (acc_dispatcher), NOT CVXIF
```

Clauses that would be true of *any* CVA6 or *any* Ara belong upstream, not here.
Clauses here state what **this configuration** guarantees.

## Authority

1. **Architecture authority — external and normative.** The RISC-V unprivileged
   ISA (RV64IMAFDC), the "V" vector extension v1.0, and the privileged
   architecture (Sv39, M/S/U). These own programmer-visible state, instruction
   semantics, legality, faults, and memory ordering. This tree does not redefine
   them; where a clause names something the ISA does not have, it says so.
2. **Microarchitecture authority — the RTL and configuration packages**, listed
   under `sources.authoritative` in [`ndf.yaml`](ndf.yaml). The RTL is the
   design; the prose describing it is not.

   That RTL is now **vendored in this repository**, under
   [`../hw/`](../hw/README.md): upstream Ara as a pinned submodule plus the patch
   set that reproduces the SoC workspace's simulation RTL, and the SoC workspace's own SoC top,
   system and memory-map spec beside it. What a clause cites, a reader can open.
   It does not move the authority: the SoC workspace integrates this complex, and where
   its integrated tree and this one disagree — the synthesis-compatibility
   rewrites its synth flow applies are the known delta — **the SoC workspace's is still
   the design of record**, because the design of record is the thing that gets
   taped out and that is theirs. [`../hw/README.md`](../hw/README.md) measures
   the delta rather than asserting there is none.
3. **Reference only — the SoC workspace's prose.** `docs/adr/`, `docs/architecture/`,
   `docs/report/report.tex`, the synthesis result documents. Used for rationale
   and for measured numbers, never as a tie-breaker against RTL.

**The prose and the RTL disagree, and this is not a detail.** The SoC workspace's report
and its `hw/syn/blocks/ara.hjson` both describe Ara as CVXIF-coupled. The RTL
sets `CvxifEn = 0` and `EnableAccelerator = 1` — mutually exclusive settings, and
CVA6 errors out if both are asserted — and carries the accelerator structs over
the ports that happen to be *named* `cvxif_req_o` / `cvxif_resp_i`. The coupling
is CVA6's `acc_dispatcher`, and this tree says so ([[ACC-PORT-001]], [[D-0001]]).
Anyone reading only the prose would specify the wrong interface.

## Citing the source: `origin=`, not `derived-from=`

The SoC workspace is a **different repository**: the private tree in which this
project integrates the complex and runs its physical implementation (the root
README's *The private half*). `derived-from=` takes a path resolved against this
repository, so pointing it at `../../../../soc-workspace/...` would make every
provenance edge depend on two checkouts sitting side by side on one machine,
and an outside reader has only one of them. Clauses here therefore cite the SoC
workspace with the repository-qualified `origin=` key and an `origin-status=`:

```text
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000
     origin=soc-workspace:hw/vendor/ara/hardware/include/ara_pkg.sv#L17
     origin-status=interpretation -->
```

`origin-status` says what the clause did to the source: `verbatim` (the source
states exactly this), `paraphrase` (restated, same content), `interpretation`
(the clause asserts a contract the RTL implies but never states — the common case
when projecting RTL, which implements behavior without ever declaring it).

A `soc-workspace:` path is relative to that tree's root, as it stood when the
clause was written. What it names can be opened here where the file was carried:
`hw/rtl/soc/` is [`../hw/soc/`](../hw/soc/), `hw/vendor/ara/` is the submodule
[`../hw/ara/`](../hw/README.md) at the same pin, `hw/vendor/ara-patches/` is
[`../hw/ara-patches/`](../hw/ara-patches/README.md), and `hw/spec/`, `hw/tb/` and
`fw/hello_world/` are under [`../hw/`](../hw/README.md) and [`../fw/`](../fw/README.md)
by the same names. The rest — `docs/`, the result documents under `hw/syn/`,
`TODO.md` — is not published, and a clause citing it cites something an outside
reader cannot open ([[Q-001]]).

Whether `derived-from=` should grow a repository-qualified form instead is
[[Q-001]]; until it is answered, `origin=` is the convention here and the linter's
`derived-from` rule stays quiet because no clause uses that key.

## Layout

```text
ndf/
  ndf.yaml              manifest: ID prefixes, layers, sources, lint config
  NDF_changes.md        change log: one entry per landed change to this tree
  00-charter/           scope, goals, non-goals (CHR-*), glossary (DEF-*)
  10-architecture/
    topology.md         ARCH-*   the complex, its two cores, its ports
    scalar-core.md      CVA6-*   the scalar host as configured
    vector-unit.md      ARA-*    lanes, VRF, sequencer, functional units
  20-behavior/
    coupling.md         ACC-*    issue, commit, exceptions, MMU sharing
    vector-execution.md ARA-*    in-flight instructions, hazards, VFU behavior
    vlsu.md             VLSU-*   vector memory access
    memory.md           MEM-*    caches, coherence, ordering
  30-interfaces/
    isa.md              ISA-*    RV64GCV conformance surface and its holes
    soc.md              SOC-*    interconnect, memory map, boot, peripherals
  40-constraints/       CON-*, PRM-*
  50-verification/
    acceptance.md       VER-*    the criteria, and what has actually been run
    model.md            VER-*    the reference models the criteria name,
                                 under D-0004's boundary
  decisions/            D-* decision records (the "why")
  open/                 Q-* open questions and tracked holes
```

## Conventions

Identical to [`../../NDF.md`](../../NDF.md):
clause = heading + `{#ID}` anchor + `<!-- ndf: ... -->` metadata + body;
`[[ID]]` cross-references; RFC-2119 keywords only in `req`/`constraint`/`verif`
clauses; `L0` intent → `L1` contract → `L2` mechanism, linked by `refines=`.
Two differences, both stated above: `origin=` instead of `derived-from=`, and
**no groups** — Ara is not an optional layer over a CVA6 baseline, so every
clause here is baseline.

Lint this tree with:

```sh
scripts/ndf.py --design cva6-ara check
```

## Status

Baseline `spec-v0.1`, `status=draft` throughout. Scope is **L0/L1 across the
whole complex, plus L2 only where the SoC workspace pins a mechanism** — the Ara lane and
VRF structure, the `acc_dispatcher` coupling, the VLSU, the SoC map. Upstream Ara
and CVA6 internals that the SoC workspace merely inherits are *not* projected into
clauses; where a contract needs one, the gap is an `open/Q-*` item rather than an
invented mechanism. That boundary is the single most important thing to
understand about this tree, and [[CHR-SCOPE-002]] states it normatively.
