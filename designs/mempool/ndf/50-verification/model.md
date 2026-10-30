# The Verification Model

[`acceptance.md`](acceptance.md) says what MUST be checked. This file says what
does the checking. Four objects the paper uses and describes only in outline;
each is rebuilt here from that outline, because a reproduction that measured
differently would not be comparing like with like.

## The golden ISA model {#VER-MODEL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 depends-on=ISA-SET-001,ISA-DEV-001 -->

[[VER-ISA-001]]'s comparison MUST be against an executable model of one hart
of [[ISA-SET-001]] — RV32IMA plus Xpulpimg — written from the RISC-V
specifications and this tree's clauses, and from nothing derived from the
reference implementation ([[CHR-CLEAN-001]]). It MUST retire in program order
and so defines the value each register must eventually hold; the core's
out-of-order load retirement is checked against it by register, not by cycle.

## The traffic generator {#VER-TG-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#III-C-1 origin-status=verbatim refines=CHR-GOAL-001 depends-on=ICN-TOP-001 -->

For the network studies ([[VER-NET-001]], [[VER-HYB-001]]) each core MUST be
replaced by a generator that issues new requests following a **Poisson process
of rate λ** req/cycle, each to a bank drawn **uniformly at random** over all
1024 — or, for the hybrid study, uniformly over its own tile's sequential
region with probability `p_local` and uniformly over the rest otherwise. It
MUST record, per request, the issue and response cycles, and report accepted
throughput and average round-trip latency against λ.

Whether a generator stalls or queues when its port is busy, and whether it
bounds its outstanding requests, is not stated; the knee of Fig. 4 depends on
it. In this tree a generator queues: arrivals enter an unbounded queue
independent of acceptance, at most eight requests are outstanding as on the
core ([[PRM-OUTST-001]]), and a refused request is offered again the next
cycle. Latency is counted from generation, and from issue alongside
([[D-0014]], closing [[Q-005]]); the paper's own plot data shows that Fig. 4
plots the first ([[D-0032]]). Every request is a word load.

## The idealized single core {#VER-IDEAL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#VIII-A-2 origin-status=paraphrase refines=CHR-GOAL-001 -->

The scaling baseline ([[VER-SCALE-001]]) MUST be one core running the same
kernel on the per-core problem size, with an idealized, conflict-free memory —
no bank conflicts and no interconnect congestion. It is one core of the same
cluster running alone, on the 256-core problem divided by 256 at the addresses
core 0 works on there, so its accesses take MemPool's zero-load latencies
([[D-0021]] item 5).

## Cycle classification {#VER-CNT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#fig14 origin-status=paraphrase refines=CHR-GOAL-001 -->

Every cycle of every core MUST be classified into exactly one of:

```text ndf:normative
compute          retired an instruction counted in the kernel's arithmetic
                 intensity (additions, multiplications, MACs)
control          retired any other instruction (loads, stores, address
                 increments, branches)
synchronization  asleep at a barrier
I$               stalled on the instruction path
LSU              stalled because the interconnect refused a load or store
RAW              stalled on a read-after-write hazard
```

compute + control is IPC; compute alone is compute-unit utilization. The
simulation MUST produce this classification from the RTL, not from a model.
