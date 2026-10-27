# Behavior — the tile's instruction path

A private L0 per core and a shared L1 per tile, refilled over the tile's AXI
port. The paper evaluates six configurations and keeps the last, *Serial L1*
([[D-0004]]); this file states that one. The others are the ablation
[[VER-IC-001]] reproduces.

## Every core fetches independently {#IC-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#IV origin-status=paraphrase refines=CHR-SCOPE-001 -->

Each core MUST fetch its own instruction stream with no dependence on any other
core's program counter, and the instruction path MUST sustain one instruction
per cycle per core whenever the core's working set is in its L0. Instruction
stalls SHOULD be a few percent of cycles or less on the benchmark kernels
([[VER-BRK-001]]).

## The L0 cache {#IC-L0-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#IV-A origin-status=paraphrase refines=IC-001 depends-on=PRM-L0-001 -->

Each core MUST have a private L0 instruction cache that is:

```text ndf:normative
organization   fully associative
capacity       32 instructions = 4 lines × 256 bit        PRM-L0-001
storage        latch-based SCM
lookup         combinational, in series with the single-stage core
prefetch       next line, predicted by scanning the current line for
               backward branches (loops) and predictable jumps
```

The line count follows from the paper: the baseline had "four 128-bit lines"
and the final design doubles the line width to 256 bit and the capacity from 16
to 32 instructions, so the count stays four.

What the prefetcher treats as a "predictable jump", its replacement policy, and
how an L0 miss is presented to the L1 are not stated. In this tree
([[D-0017]], closing [[Q-010]]):

```text ndf:normative
replacement   round-robin over the four lines, never the line being executed
miss          the core stalls; one line request to the L1; the line arrives whole
prefetch      the next line, and the line of the first predictable target at or
              after the PC in the current line: a backward conditional branch
              (predicted taken) or a jal; jalr and forward branches are not
              predictable; one prefetch outstanding per L0
```

## The shared L1 instruction cache {#IC-L1-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#IV-B origin-status=paraphrase refines=IC-001 depends-on=PRM-L1I-001 -->

Each tile MUST have one L1 instruction cache shared by its four L0s:

```text ndf:normative
capacity       2 KiB                                       PRM-L1I-001
associativity  2-way set-associative
line           256 bit                                     = the L0 line
tags           latch-based SCM
data           SRAM, both ways merged into one bank
lookup         serial: all tags checked in parallel, then only the hit
               way's data read — fully pipelined, one lookup per cycle,
               one cycle more latency than a parallel lookup
refill         coalesces outstanding refill requests for one line, and
               answers every waiting L0 in parallel
refill port    the tile's AXI master port                  AXI-TILE-001
```

2 KiB in 256-bit lines over two ways is 32 sets; the paper does not state the
set count, the replacement policy, or the number of outstanding refills. In
this tree a refill fills an invalid way first, else a per-set round-robin way;
it is one single-beat 512-bit AXI read carrying the line; and one refill is in
flight, requests for its line joined to it — that count interim until
[[VER-IC-001]] runs ([[D-0017]], closing [[Q-010]]).

## Area and power of the instruction path {#IC-COST-001}
<!-- ndf: kind=constraint level=should layer=L2 status=draft since=0.1 origin=tc23#IV-B origin-status=verbatim refines=IC-L1-001 -->

The paper's final configuration measures:

```text ndf:normative
area, instruction cache per tile          123 kGE (Serial L1)
  in the group breakdown, Fig. 12         115 kGE: L1 lookup 63, L0 ×4 45,
                                          L1 handler 5, refill 2
power per tile, small kernel (fits L0)    −75 % vs baseline (−5.9 mW; also 6.2 mW)
power per tile, big kernel                −48 % vs baseline (−4.4 mW; also 4.5 mW)
tile energy, Fig. 7                       ≈ −28 % small, ≈ −24 % big
performance                               +2 % on both kernels
```

A reproduction SHOULD show the same direction and rank for each step
([[VER-IC-001]]). The two area figures for the same design differ, 123 against
115 kGE; the first is from the cache study and the second from the full
group's layout, and the paper does not reconcile them. §IV-B also gives the
power saving twice — 6.2 mW and 4.5 mW in its evaluation, 5.9 mW and 4.4 mW
in its summary (and 64× those, 378 and 282 mW, for the cluster); Fig. 6 reads
closer to the first pair. And it calls the tile's gains "energy efficiency
gains of 28 % and 24 %" where Fig. 7 plots energy falling to ≈ 72 % and
≈ 76 %; this tree states the figure's reading.
