# ISA Conformance Surface

What this core claims against the RISC-V Unprivileged ISA, and — as importantly
— what it does not claim: the conformance boundary, the execution environment
the core presents, and every point at which its behavior departs from what the
specification prescribes.

The instruction set itself is stated in this tree rather than referred to. The
encodings are [`encoding.md`](encoding.md) and the semantics are
[`../20-behavior/instructions.md`](../20-behavior/instructions.md),
[[EXEC-BR-001]], [[MEM-LS-001]], [[EXEC-FENCE-001]] and [[ISA-EEI-001]]. Those
clauses restate the ISA and MUST NOT depart from it; the copy they are checked
against is [`docs/rv32i_v2.1/`](../../../../docs/rv32i_v2.1/README.md).

## Conformance claim {#ISA-CONF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 origin=rv32i-v2.1#1.1 origin-status=paraphrase -->

The core MUST implement the RV32I base integer instruction set, version 2.1, in
full. For every one of its 40 instructions, executed on an argument for which
this specification does not require a halt, the architectural state the core
produces MUST equal the state the ISA prescribes: the same register values, the
same memory values, the same next `pc`.

The core conforms to the base instruction set and to **no RISC-V profile**.
RVA20U64, RVA22U64 and every other profile mandate extensions this core does not
implement — at minimum `Zicsr`, `Zicntr` and the counters
([[ISA-DEV-002]]) — and a profile claim would be false. Nor does it conform to
any privileged specification, since it implements none of one
([[CHR-SCOPE-002]]).

Conformance is claimed against this boundary and against nothing wider. The
document it is claimed against is pinned and in the repository
([`docs/rv32i_v2.1/`](../../../../docs/rv32i_v2.1/README.md)), and every ISA
clause here cites a section of it; [[D-0007]] records the pin and [[Q-007]],
which asked for it, is resolved.

Behavior outside the boundary — a halt condition ([[EXEC-HALT-001]]), a register
read before any write ([[CORE-RF-003]]), an address neither memory can serve
([[MEM-IPORT-001]]) — is specified by this tree or by nothing, and
[[ISA-DEV-001]] lists the places where this tree's answer differs from the
ISA's.

## The instruction set {#ISA-SET-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ISA-CONF-001 origin=rv32i-v2.1#1.1 origin-status=verbatim -->

The core MUST implement exactly these 40 instructions and MUST treat every other
encoding as illegal ([[EXEC-ILL-001]]):

```text ndf:normative
format  instructions                                                   count
U       LUI  AUIPC                                                       2
J       JAL                                                              1
I       JALR                                                             1
B       BEQ  BNE  BLT  BGE  BLTU  BGEU                                   6
I       LB   LH   LW   LBU  LHU                                          5
S       SB   SH   SW                                                     3
I       ADDI SLTI SLTIU XORI ORI ANDI                                    6
I       SLLI SRLI SRAI                    (shamt = imm[4:0])             3
R       ADD  SUB  SLL  SLT  SLTU XOR  SRL  SRA  OR  AND                 10
I       FENCE                             (fm/pred/succ)                 1
I       ECALL  EBREAK                                                    2
                                                                 total  40
```

Field checking MUST be exhaustive, not opcode-only ([[EXEC-DEC-001]]): `SLLI`,
`SRLI` and `SRAI` MUST require `imm[11:5]` to be `0000000` or, for `SRAI`,
`0100000`; `ADD`/`SUB` and `SRL`/`SRA` are distinguished by `funct7` and MUST
require it to be one of those two values; `ECALL` and `EBREAK` MUST require
`rd`, `rs1` and `funct3` to be zero and `imm` to be `0` or `1`.

The encoding of each — opcode, `funct3`, `funct7`, and the format its immediate
comes from — is [[ENC-MAP-001]]. The semantics of each are stated in this tree
and MUST match the ISA's ([[ISA-CONF-001]]): the upper-immediate pair in
[[EXEC-U-001]], the integer computational instructions in [[EXEC-INT-001]],
control transfer in [[EXEC-BR-001]], loads and stores in [[MEM-LS-001]]. The
three whose behavior this core changes are `FENCE` ([[EXEC-FENCE-001]]), `ECALL`
and `EBREAK` ([[ISA-EEI-001]]).

## HINT encodings {#ISA-HINT-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ISA-CONF-001 origin=rv32i-v2.1#1.1.9 origin-status=verbatim derived-from=docs/rv32i_v2.1/rv32i.md#1.1.9 -->

RV32I reserves a large part of its encoding space for `HINT` instructions, which
carry advice to a microarchitecture and change no architectural state other than
`pc`. An implementation is always allowed to ignore them. The `HINT` code points
are exactly:

```text ndf:normative
LUI  AUIPC                              rd = x0
ADDI                                    rd = x0, and rs1 != x0 or imm != 0
ANDI ORI XORI SLTI SLTIU                rd = x0
SLLI SRLI SRAI                          rd = x0
ADD SUB AND OR XOR SLL SRL SRA SLT SLTU rd = x0
FENCE                                   fm = 0000 and pred = 0 or succ = 0,
                                        excluding rd = rs1 = x0, pred = succ = 0
```

The core MUST decode every one of them as the ordinary instruction it is
encoded as, and MUST NOT treat any of them as illegal ([[EXEC-ILL-001]]). No
separate `HINT` decode is required or permitted: an `ADD` that writes `x0` has
no effect because `x0` discards it ([[CORE-RF-001]]), and a `FENCE` with an
empty predecessor or successor set orders nothing — so executing a `HINT` as its
base instruction *is* ignoring it, exactly. `PAUSE` (`fm` = `0000`, `pred` = `W`,
`succ` = `0`, `rd` = `rs1` = `x0`) is one of the `FENCE`-encoded hints and is
covered by [[EXEC-FENCE-001]] with the rest; the core has nothing to yield to
([[DEF-HART-001]]).

`ADDI x0, x0, 0` is **not** a `HINT`. It is the canonical `NOP`
([[EXEC-NOP-001]]), which is why the `ADDI` line above excludes it.

A load whose destination is `x0` is **not** a `HINT` either, and this one is
normative rather than a reading: the ISA requires that a load with `rd` = `x0`
still raise any exception and cause any other side effect, the loaded value
being discarded and nothing else. It MUST therefore perform its memory access
and MUST still halt if its address is misaligned ([[MEM-ALIGN-001]]). This is
the case most likely to be got wrong by an implementation that suppresses
everything when `rd` is `x0` ([[CORE-RF-001]]).

## The execution environment this core presents {#ISA-EEI-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 origin=rv32i-v2.1#intro:harts origin-status=interpretation -->

RV32I is defined relative to an **EEI (execution environment interface)**: the
ISA leaves the initial state, the address space, and the meaning of an
environment call to whatever surrounds the hart. This core's EEI is the
narrowest one that can exist, and it MUST be understood as follows.

```text ndf:normative
initial state      pc = reset vector; x1..x31 undefined      PRM-RESET-001
address space      2^32 bytes, byte-addressed, circular;     MEM-ORG-001
                   whatever the two ports answer; physical
                   no reserved region, no memory map here
byte order         little-endian on the data port            MEM-LS-001
                   instructions are little-endian regardless ENC-FMT-001
misaligned access  neither performed nor trapped: halt       MEM-ALIGN-001
environment call   ECALL halts the core, fault_o = 010       EXEC-HALT-001
breakpoint         EBREAK halts the core, fault_o = 011      EXEC-HALT-001
termination        the halt state; observed on halt_o        DEF-HALT-001
restart            reset only; no resumption of a halted run EXEC-RESET-001
```

Three of those rows are EEI *choices*, not consequences: the ISA leaves byte
order to the execution environment, leaves the treatment of a misaligned access
to it, and leaves the meaning of `ECALL` to it. This core answers all three, and
answering them is what makes the tree complete rather than partial. Only the
misaligned-access answer is a deviation ([[ISA-DEV-001]]); little-endian and a
flat physical address space are ordinary EEI choices that no clause has to
defend.

The consequence a programmer MUST plan around is that `ECALL` is a one-way
instruction here. In a conventional environment it requests a service and
returns; there is no agent to answer it and no mechanism to return through
([[CHR-NG-001]]), so it is a program-termination instruction and nothing else.
`EBREAK` is the same, minus a debugger. The ISA permits this — an EEI defines
what these instructions do — but no conventional RISC-V EEI defines it this way,
and [[ISA-DEV-001]] therefore records it alongside the genuine deviations rather
than passing it over.

## Declared deviations {#ISA-DEV-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 origin=rv32i-v2.1#intro:exceptions origin-status=interpretation -->

The core's behavior departs from what the RISC-V specification prescribes at
exactly these four points, and this clause MUST be read as the complete list:

```text ndf:normative
condition                   ISA prescribes                this core     clause
illegal instruction         illegal-instruction exception halt, 001     EXEC-ILL-001
misaligned load/store       perform it, or raise an       halt, 100/101 MEM-ALIGN-001
                            address-misaligned exception
misaligned jump target      instruction-address-          halt, 110     EXEC-BR-001
                            misaligned exception
ECALL / EBREAK              EEI-defined; conventionally   halt, 010/011 ISA-EEI-001
                            a trap to a handler
```

The first three are deviations in the strict sense: the specification names an
outcome and this core produces a different one. The fourth is permitted by the
letter of the specification and violates every convention built on it, which is
why it is listed here rather than defended as conformant.

All four have the same cause and the same substitute. The cause is
[[CHR-SCOPE-002]]: with no trap mechanism there is no exception to raise and
nowhere to raise it to. The substitute is the halt state ([[EXEC-HALT-001]]),
which is detectable from outside the core and never silently wrong, and which is
strictly weaker than a trap because nothing resumes ([[DEF-HALT-001]]).
[[D-0003]] records the decision; [[Q-004]] asks whether it should be revisited.

This clause has no mechanism clause beneath it. It is a declaration about the
tree, not a requirement on the hardware; the hardware requirements it points at
carry their own mechanisms ([[EXEC-HALT-002]], [[EXEC-HALT-003]]).

## No counters: software cannot time itself {#ISA-DEV-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 origin=riscv-unpriv-v20260120#zicntr origin-status=interpretation -->

`rdcycle`, `rdtime` and `rdinstret` — and their `h` variants — do not exist on
this core and MUST halt as illegal instructions ([[EXEC-ILL-001]]). They are
`Zicsr` reads of `Zicntr` registers, both out of scope ([[CHR-SCOPE-001]]), and
there is no CSR address space for them to name ([[CHR-SCOPE-002]]).

The consequence MUST be planned for rather than discovered: **a program running
on this core cannot measure elapsed time, cycles, or instructions, by any
means.** There is no counter, no timer, no interrupt to sample against, and no
CSR to read; and because CPI is exactly 1 ([[CON-CPI-001]]), a program cannot
even infer time from its own progress without a clock reference it has no way to
obtain. Anything that needs a measurement MUST take it from outside the core —
by counting cycles of `clk_i`, or by observing `halt_o` ([[DEF-HALT-001]]).

This clause needs no mechanism clause beneath it: it requires that something not
exist. The only implementation obligation is that the encodings decode as
illegal rather than as no-operations ([[EXEC-DEC-001]]), which is where an
implementation that ignores `funct3` would go wrong.
