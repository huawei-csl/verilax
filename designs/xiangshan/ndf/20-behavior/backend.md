# Backend

Rename, the rename buffer, the reorder buffer, the physical register files, the
issue queues and the execution units, at the configuration of record
([[CHR-SCOPE-003]]).

## Rename {#BE-RENAME-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=ARCH-CORE-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L85,xiangshan:src/main/scala/xiangshan/Parameters.scala#L82
     origin-status=paraphrase -->

The backend MUST rename **8** instructions per cycle, matching the decode width
([[FE-DEC-001]]).

Renaming maps each architectural destination register onto a free physical
register of the same class and rewrites each source to the physical register that
last wrote it. Five register classes are renamed independently onto five
physical files ([[BE-PRF-001]]), so the renamer's stall condition is per class:
running out of free integer registers does not stall a floating-point
instruction, and running out of reorder-buffer entries stalls all of them
([[BE-ROB-001]]).

The mapping structures themselves — the rename map's banking, the free list's
allocation policy, the busy table — are upstream's and are not projected
([[CHR-SCOPE-002]]).

## The rename buffer {#BE-RAB-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=BE-RENAME-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L104,xiangshan:src/main/scala/xiangshan/Parameters.scala#L115
     origin-status=interpretation -->

The rename buffer MUST hold **96** entries at the configuration of record, against
a default of 352.

Its ratio to the reorder buffer is what makes it a separate structure and not a
derived one: 96 against 48 is **two rename-buffer entries per reorder-buffer
entry**, where the default configuration has one (352 against 352). A single
instruction may produce more than one architectural mapping update — a vector
instruction split into micro-operations is the ordinary case — so the two
structures are sized against different quantities, and this configuration budgets
for twice as many updates per in-flight instruction as the default does.

No clause in this tree states the commit-side rebuild protocol that consumes
these entries; it is upstream's ([[CHR-SCOPE-002]]).

## The reorder buffer {#BE-ROB-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=BE-RENAME-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L103,xiangshan:src/main/scala/xiangshan/Parameters.scala#L114
     origin-status=verbatim -->

The reorder buffer MUST hold **48** entries at the configuration of record,
against a default of 352, and MUST retire up to **8** per cycle:

```text ndf:normative
reorder buffer entries      48      Configs.scala:103   default 352
retirement width             8      Configs.scala:86    default 8
```

This is the number that most changes what the design *is*, and every throughput
figure this tree carries is a property of it. A 48-entry window retires in order,
so a long-latency miss at the head bounds the whole machine after 48 further
instructions have been renamed — six cycles of eight-wide decode
([[FE-DEC-001]]). The default configuration's window is more than seven times
deeper.

The measured per-clock throughput of 1.389 instructions per cycle
([[CON-IPC-001]]) is therefore **this** machine's, and MUST NOT be quoted as the
Kunminghu core's ([[CHR-SCOPE-003]], [[D-0001]]).

## The physical register files {#BE-PRF-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=BE-RENAME-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L167,xiangshan:src/main/scala/xiangshan/Parameters.scala#L121
     origin-status=verbatim -->

Five physical register files MUST be provided, sized as follows at the
configuration of record:

```text ndf:normative
integer       64 entries, 4 banks     Configs.scala:168   default 224, 4 banks
floating-point 64 entries, 1 bank     Configs.scala:174   default 256, 1 bank
vector        160 entries, 1 bank     Configs.scala:180   default 128, 1 bank
v0             22 entries, 1 bank     Parameters.scala:140  inherited, not overridden
vl             32 entries, 1 bank     Parameters.scala:146  inherited, not overridden
```

The vector file is the one row in this whole configuration where the
configuration of record is **larger** than the default — 160 against 128 — and it
is not an accident of composition: the same `alter` block that cuts the integer
file from 224 to 64 raises the vector file. Any reading of `MinimalConfig` as
"the default, scaled down" is falsified by this row alone.

`v0` and `vl` are not overridden at all, so they carry the inherited defaults.
A clause citing either MUST cite `Parameters.scala` and not `Configs.scala`,
because there is nothing in the configuration to cite ([[CFG-PREC-001]]).

## The issue queues {#BE-IQ-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=BE-RENAME-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L165,xiangshan:src/main/scala/xiangshan/Parameters.scala#L117
     origin-status=paraphrase -->

Each issue queue MUST hold **10** entries at the configuration of record, of which
**4** are compressed entries, against defaults of 20 and 12:

```text ndf:normative
issue queue size              10    Configs.scala:165   default 20
compressed entry size          4    Configs.scala:166   default 12
```

`IssueQueueSize` is a **per-queue** depth. XiangShan distributes its scheduling
across several queues bound to execution-unit groups rather than keeping one
central window ([[DEF-IQ-001]]), so this number is not the machine's total
out-of-order window and MUST NOT be compared with a centrally-scheduled core's
window size as though it were.

How many queues there are, and which execution units each feeds, follows from the
backend's execution-unit description, which this tree does not project
([[BE-EXU-001]], [[CHR-SCOPE-002]]).

## Execution units {#BE-EXU-001}
<!-- ndf: kind=req level=tbd layer=L2 status=draft since=0.1 refines=BE-RENAME-001
     origin=xiangshan:src/main/scala/xiangshan/backend/BackendParams.scala#L1
     origin-status=interpretation -->

⟨TBD: the count and mix of execution units at the configuration of record.⟩

This clause exists as a hole rather than as a number, and the hole is deliberate.
The execution-unit mix is assembled in `BackendParams` from per-unit
configurations rather than written as a parameter a configuration overrides, so
reading it is an elaboration question and not a source-reading one — and nothing
in this repository elaborates this design ([[CHR-EVID-001]], [[Q-003]]).

The Chisel is vendored ([[D-0006]]) and this clause is still a hole, which is the
distinction worth taking from it: having the source is not having the
elaboration. `BackendParams` assembles the mix from per-unit configurations that
the composition supplies, so reading it off the file the way
`designs/xiangshan/hw/xs_params.py` reads a parameter is not available here —
the answer is produced by elaborating, not by parsing. [[Q-003]] is what would
close it.

## Redirect recovery {#BE-SNAP-001}
<!-- ndf: kind=req level=tbd layer=L2 status=draft since=0.1 refines=BE-RENAME-001
     origin=xiangshan:src/main/scala/xiangshan/Parameters.scala#L114
     origin-status=interpretation -->

⟨TBD: the number of rename snapshots, and the recovery path a redirect takes.⟩

A mispredicted branch or a memory-ordering violation redirects the frontend and
must restore the rename map. Two mechanisms coexist upstream — checkpointed
snapshots for the fast path and a walk of the rename buffer for the rest — and
`MinimalConfig` overrides neither, so both carry inherited defaults.

The clause is `level=tbd` rather than absent because the recovery cost is what
turns the 48-entry window ([[BE-ROB-001]]) into a throughput number, and a tree
that stated the window without stating what a misprediction costs would read as
if the two were unrelated. [[Q-003]] closes this the same way it closes
[[BE-EXU-001]]: by elaborating, not by reading further.
