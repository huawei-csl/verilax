# ISA Conformance Surface

What architecture this design implements, what fixes the vector geometry, and —
separately and explicitly — what evidence exists that it does.

## The architectural base {#ISA-BASE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000
     origin=xiangshan:src/main/scala/xiangshan/Parameters.scala#L52,xiangshan:src/main/scala/top/Configs.scala#L55
     origin-status=verbatim -->

The design MUST implement a 64-bit RISC-V hart with the multiply, compressed,
vector and hypervisor extensions, none of which the configuration of record
overrides:

```text ndf:normative
XLEN         64      Parameters.scala:52   and Configs.scala:55, case XLen
M extension  yes     Parameters.scala:58
C extension  yes     Parameters.scala:59
H extension  yes     Parameters.scala:60
HSXLEN       64      Parameters.scala:55
```

These are architectural properties of the Kunminghu family and are inherited, not
chosen, at this configuration ([[DEF-KMH-001]]). A clause here MUST NOT redefine
what any of them means: the RISC-V specifications named under
`sources.architecture-authoritative` own that, and this tree states only which of
them this elaboration carries ([[CHR-SCOPE-002]]).

The hypervisor extension is why there is a hypervisor TLB to size
([[MEM-TLB-001]]) and is the one extension a reader is most likely to assume
absent from a configuration named "minimal". It is not absent.

## Vector geometry {#ISA-VLEN-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ISA-BASE-001
     origin=xiangshan:src/main/scala/xiangshan/Parameters.scala#L53
     origin-status=verbatim -->

The vector unit MUST be built at:

```text ndf:normative
VLEN   128 bits    Parameters.scala:53
ELEN    64 bits    Parameters.scala:54
```

Both are inherited defaults; the configuration of record overrides neither, and
the vector *physical register file* it does override is a throughput parameter
rather than an architectural one ([[BE-PRF-001]]).

`VLEN = 128` is the architectural minimum-interesting width and is a quarter of
the `VLEN = 2048` the other vector design in this repository carries. No number in
this tree rests on the vector path, because the measured workload is scalar
([[MEM-VEC-001]], [[CON-IPC-001]]).

## Address translation modes {#ISA-PRIV-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=ISA-BASE-001
     origin=xiangshan:src/main/scala/xiangshan/Parameters.scala#L78
     origin-status=paraphrase -->

The design MUST implement Sv48 in addition to Sv39, and MUST provide the
machine, supervisor and user privilege modes the hypervisor extension presumes
([[ISA-BASE-001]]).

`EnableSv48` is a default the configuration of record does not override, so the
translation *reach* is the architecture's while the translation *caching* is the
configuration's and is cut twelvefold ([[MEM-TLB-001]]). Those are independent
facts and a clause reasoning about address-space behavior MUST keep them apart.

## The conformance claim {#ISA-CONF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=ISA-BASE-001
     origin=xiangshan:src/main/scala/xiangshan/Parameters.scala#L52
     origin-status=interpretation -->

The design MUST behave, for every instruction it retires, as the RISC-V
unprivileged, vector and privileged specifications require of a hart with the
extensions [[ISA-BASE-001]] names.

This clause states an intent of the upstream project. What establishes it for
*this* elaboration is [[VER-DIFF-001]], and what that evidence covers is much
narrower than what this clause claims — [[ISA-CONF-002]] is the difference,
stated separately so that the claim is never read as the demonstration.

## What the evidence covers {#ISA-CONF-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=ISA-CONF-001
     origin=soc-workspace:models/xiangshan/RESULTS.md#L408
     origin-status=paraphrase -->

A conformance claim about this design MUST be qualified by what was actually
compared, which is one workload's retired instruction stream:

```text ndf:normative
mechanism      DiffTest, every committed instruction against a golden model
model          NEMU, consumed prebuilt, pinned with the tree
workload       coremark-2-iteration.bin, upstream's own image
instructions   663689 retired, no state divergence
outcome        HIT GOOD TRAP
where          the SoC workspace, not this repository
```

That is real evidence and it is narrow. It exercised the scalar integer path of
one benchmark. It exercised **no** vector instruction, no hypervisor-mode
transition, no Sv48 translation, and no privilege transition beyond what a
bare-metal image performs — so [[ISA-VLEN-001]], [[ISA-PRIV-001]] and the
hypervisor half of [[ISA-BASE-001]] have no evidence behind them at all in this
project.

And the mechanism is not re-runnable here. Neither the simulator, the golden
model, nor the Chisel toolchain that produces either is in this repository
([[CHR-EVID-001]], [[VER-MODEL-001]]). [[Q-006]] holds that, and it is why
`isa` is not a stage this design runs.
