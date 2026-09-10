# Execution

The execution contract — what one instruction does, and when — and the halt path
that stands in for the trap mechanism this core does not have. The instruction
set itself is enumerated in
[`../30-interfaces/isa.md`](../30-interfaces/isa.md).

## One instruction per clock {#EXEC-CPI-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000 -->

While the core is running it MUST retire exactly one instruction in every clock
cycle. CPI MUST be exactly 1 ([[DEF-CPI-001]]), for every instruction in the
set, for every operand value, and for every address.

There MUST be no stall cycle, no bubble, no replay, and no repeated fetch of an
instruction that has already been fetched. No instruction MAY take two cycles
and no cycle MAY retire two instructions. The retire rate MUST NOT depend on
whether the previous instruction wrote a register this one reads, on whether a
branch was taken, or on what either memory port returned.

The only departure from this rate is the halt state, which ends execution rather
than delaying it ([[EXEC-HALT-001]]).

## Single-cycle datapath {#EXEC-CPI-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=EXEC-CPI-001 -->

[[EXEC-CPI-001]] MUST be met by a single-cycle datapath: between two rising
edges of `clk_i` the core MUST fetch one instruction, decode it, read its source
registers, compute its result, perform its data-memory access if it has one, and
present its write-back value — all as one settling combinational chain, with the
result captured by the edge that ends the cycle. The only sequential elements
are `pc`, the register file, and the halt flag ([[ARCH-TOP-001]]).

It follows that at most one instruction exists in the core at any instant, and
therefore:

- there MUST be no data hazard, and so no forwarding network, no bypass
  multiplexer, and no scoreboard;
- there MUST be no control hazard, and so no branch predictor, no branch target
  buffer, and no delay slot. The branch condition and the target are both
  resolved in the same cycle as the branch itself ([[EXEC-BR-001]]);
- there MUST be no structural hazard on memory, because the two ports are
  independent and each is used at most once per cycle ([[MEM-ORG-001]]);
- there MUST be no interlock, no pipeline flush, and no recovery state.

The price is stated as a constraint rather than hidden here: one cycle must be
long enough for the whole chain, so the clock period is set by it
([[CON-FMAX-001]]). [[D-0001]] records why that price was accepted.

## Decode {#EXEC-DEC-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=EXEC-CPI-001,EXEC-ILL-001 -->

Decode MUST be purely combinational on `imem_rdata_i` and MUST produce, in the
same cycle, the register addresses ([[ENC-FMT-001]]), the sign-extended
immediate for the instruction's format ([[ENC-IMM-001]]), the ALU operation, the
memory controls, the next-program-counter selection, and one legality bit.

The legality bit MUST be the complement of a positive match: an encoding is
legal only if it matches one of the 40 rows of [[ENC-MAP-001]], with every field
the base fixes — the `funct7` of a register-register operation, the `imm[11:5]`
of a shift-immediate, the `imm` of `ECALL` and `EBREAK` — checked, not ignored.
Decoding by opcode alone would accept `M`-extension and `Zicsr` encodings that
this core does not implement ([[EXEC-ILL-001]]), which is the failure this
clause exists to forbid.

`HINT` encodings need no case of their own: every one of them is a row of
[[ENC-MAP-001]] with `rd` = `x0` or an empty fence set, so a decoder that
matches the 40 rows accepts them already ([[ISA-HINT-001]]).

An illegal encoding MUST NOT reach the register file or either memory port; the
legality bit MUST suppress every write in the same cycle it is raised
([[EXEC-HALT-002]]).

## Illegal instructions {#EXEC-ILL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 origin=rv32i-v2.1#1.1.2 origin-status=interpretation -->

Any 32-bit value on `imem_rdata_i` that does not match a row of [[ENC-MAP-001]]
MUST be treated as an illegal instruction and MUST halt the core
([[EXEC-HALT-001]]).

The base leaves this open rather than requiring it: the behavior on decoding a
*reserved* instruction is `UNSPECIFIED`, which means some platforms raise an
illegal-instruction exception and others use the space for non-conforming
extensions. This core takes the first reading for every unmatched encoding, so
that a program is never quietly executed as something it does not encode. Two
encodings need no licence, because the base fixes them: a word whose bits
`[15:0]` are all zero, and the all-ones word `0xFFFFFFFF`, are illegal by
definition ([[ENC-MAP-001]]).

This MUST include, and is not limited by, the following: every `M`, `A`, `F`,
`D`, `Q`, `C`, `Zicsr` and `Zifencei` encoding; every reserved opcode; a
shift-immediate or register-register operation whose `funct7` is not the value
[[ENC-MAP-001]] gives for that `funct3` — `SLLI` with `0100000` is illegal, not
an `SRAI` — and a `SYSTEM` encoding other than `ECALL` and `EBREAK`. A
compressed instruction — any 16-bit value whose two low bits are not `11` — is
illegal for the same reason, and there is no `C` extension to reinterpret it
([[CHR-SCOPE-001]]).

A privileged implementation would raise an illegal-instruction exception and
continue in a handler. This one halts, and that substitution is declared in
[[ISA-DEV-001]].

## Branches and jumps {#EXEC-BR-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 origin=rv32i-v2.1#1.1.5 origin-status=verbatim derived-from=docs/rv32i_v2.1/rv32i.md#1.1.5 -->

The eight control-transfer instructions MUST compute, where `imm` is the
immediate the instruction's format produces ([[ENC-IMM-001]]):

```text ndf:normative
JAL  rd, imm         x[rd] = pc + 4;  pc = pc + imm          J-immediate, even
JALR rd, rs1, imm    x[rd] = pc + 4;  pc = (x[rs1] + imm) & ~1
                                                             I-immediate, in bytes
BEQ  rs1, rs2, imm   pc = (x[rs1] == x[rs2])          ? pc + imm : pc + 4
BNE  rs1, rs2, imm   pc = (x[rs1] != x[rs2])          ? pc + imm : pc + 4
BLT  rs1, rs2, imm   pc = ((signed)  x[rs1] <  (signed)  x[rs2]) ? pc + imm : pc + 4
BGE  rs1, rs2, imm   pc = ((signed)  x[rs1] >= (signed)  x[rs2]) ? pc + imm : pc + 4
BLTU rs1, rs2, imm   pc = ((unsigned)x[rs1] <  (unsigned)x[rs2]) ? pc + imm : pc + 4
BGEU rs1, rs2, imm   pc = ((unsigned)x[rs1] >= (unsigned)x[rs2]) ? pc + imm : pc + 4
```

`pc` above is the address of the branch or jump itself, never `pc + 4`
([[CORE-PC-001]]). The `JAL` and branch offsets come from the J- and
B-immediates and are therefore even by construction; `JALR`'s comes from the
I-immediate and is in bytes, which is why it is the one that needs bit 0 cleared
([[ENC-IMM-001]]). The write to `rd` MUST use the value `pc + 4` computed before
the target, so `JALR x1, x1, 0` is well defined.

There MUST be no delay slot. When a branch is taken or a jump executes, the
instruction at `pc + 4` MUST NOT execute; the next instruction retired is the
one at the target ([[EXEC-CPI-002]]). RV32I has no architecturally visible delay
slot and this core adds none.

The ISA's return-address-stack convention — a `JAL` or `JALR` naming `x1` or
`x5` hints at a call or a return — is advice to a prediction structure. This core
has none ([[EXEC-CPI-002]]), so the register numbers carry no meaning here beyond
the ones every other instruction gives them.

A computed target whose two low bits are not both zero is an
**instruction-address-misaligned** condition and MUST halt the core
([[EXEC-HALT-001]]). Because there is no `C` extension, 4-byte alignment is
required rather than 2-byte ([[CHR-SCOPE-001]]). Only bit 1 can ever be at
fault: the `JAL` and branch immediates are encoded as multiples of 2, and `JALR`
clears bit 0 itself — so a target of `pc + 2` halts, and a target ending in an
odd byte cannot be constructed.

A conditional branch whose condition is false MUST NOT halt, whatever its
immediate encodes. The check MUST be on the target the core is about to take,
not on the target it computed and discarded: a not-taken `BEQ` with a misaligned
offset retires normally and goes to `pc + 4`. The ISA states this explicitly, and
an implementation that checks the target adder's output unconditionally halts on
a program that is correct.

The condition MUST be reported against the branch or jump, not against the
target: `pc` retains the address of the instruction that computed the bad target
([[EXEC-HALT-002]]), which is where a privileged implementation would also point
`mepc`.

## Halt conditions {#EXEC-HALT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 -->

The core MUST enter the halt state ([[DEF-HALT-001]]) on any of exactly five
conditions, and on no other:

```text ndf:normative
1  ECALL executed                                          ISA-EEI-001
2  EBREAK executed                                         ISA-EEI-001
3  illegal or unimplemented encoding                       EXEC-ILL-001
4  misaligned data address on a load or a store            MEM-ALIGN-001
5  misaligned branch or jump target                        EXEC-BR-001
```

On any of them the core MUST assert `halt_o`, MUST retire no further
instruction, MUST issue no further access on either memory port, and MUST remain
halted until reset ([[EXEC-RESET-001]]). The cause MUST be reported on `fault_o`
([[EXEC-HALT-003]]).

Every one of these five is a condition a RISC-V implementation with a privileged
architecture would take as a trap, and would return from. This core has no trap
mechanism and no privilege mode to trap into ([[CHR-SCOPE-002]]), so it has
three options and only three: ignore the condition and produce a wrong result,
invent a trap mechanism and stop being minimal, or stop. It stops. [[D-0003]]
records the choice and [[ISA-DEV-001]] declares it as a deviation. Whether a
minimal recoverable path should exist after all is [[Q-004]].

## Halt mechanism {#EXEC-HALT-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=EXEC-HALT-001 -->

The halt flag MUST be a single clocked bit, cleared only by reset. In the cycle
in which a halt condition is detected, the offending instruction MUST NOT
complete: the register file write MUST be suppressed, `dmem_req_o` MUST be 0,
and `pc` MUST NOT advance. At the edge that ends that cycle the halt flag MUST
be set, and `pc` MUST still hold the address of the offending instruction.

The suppression MUST be complete rather than partial. A misaligned store MUST
NOT write any byte lane, not even the aligned ones; a misaligned load MUST NOT
write `rd`; an illegal instruction MUST NOT write anything at all. Because there
is no cycle in which an instruction is half-executed, the architectural state at
the moment of the halt is exactly the state before the offending instruction
([[EXEC-CPI-002]]), and an external agent reading it through some other means
sees a consistent picture.

While the halt flag is set the core MUST drive `halt_o` high, MUST hold
`dmem_req_o` at 0, and MUST leave `pc` and the register file unchanged. It MAY
continue to drive `imem_addr_o` with the held `pc`; nothing observes the
returned word.

## Fault indication {#EXEC-HALT-003}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=EXEC-HALT-001 -->

`fault_o` MUST carry the cause of the halt, encoded as:

```text ndf:normative
000  none              the core is running; halt_o is 0
001  illegal           encoding outside the RV32I base set
010  ecall             ECALL executed
011  ebreak            EBREAK executed
100  load-misaligned   misaligned address on a load
101  store-misaligned  misaligned address on a store
110  fetch-misaligned  branch or jump target with bit 1 set
111  reserved          MUST NOT be driven
```

`fault_o` MUST be valid from the edge that sets the halt flag and MUST hold that
value until reset. When `halt_o` is 0, `fault_o` MUST be `000`.

Loads and stores are given separate codes so that the cause is distinguishable
without inspecting the instruction, which a halted core gives no means to fetch.
This encoding is this design's own; whether it should instead reuse the
privileged architecture's `mcause` numbering, so that a debugger written for a
conventional core can read it, is [[Q-003]].

## FENCE executes as a no-operation {#EXEC-FENCE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 origin=rv32i-v2.1#1.1.7 origin-status=interpretation -->

`FENCE` MUST retire in one cycle, MUST change no architectural state except
`pc`, and MUST issue no memory access. It is a no-operation. Its field layout —
`fm`, `pred`, `succ`, and the two fields a base implementation ignores — is
[[ENC-FENCE-001]].

This is permitted, not merely convenient, and the reason is the three properties
that make a fence necessary elsewhere and that are all absent here. There is one
hart ([[DEF-HART-001]]), so there is no other agent whose view of memory could
be ordered against this one. There is no store buffer, no cache and no
outstanding transaction ([[MEM-ORG-001]]), so every access is already complete
before the next instruction begins ([[MEM-MODEL-001]]). And there is no
instruction cache and no prefetch, so there is no stale copy of an instruction
for a fence to invalidate — that is `Zifencei`'s job in any case, and
`Zifencei` is out of scope ([[CHR-SCOPE-001]]). A `FENCE` therefore has nothing
to order that program order does not already order, and an implementation that
does nothing implements it exactly.

The core MUST decode every `FENCE` encoding this way, including `FENCE.TSO`
(`fm = 1000`) and any reserved `fm` value: the base permits an implementation
that does not implement `FENCE.TSO` to execute it as a plain `FENCE`, and a
plain `FENCE` here is a no-operation. The `PAUSE` encoding is a `HINT` and is
covered by [[ISA-HINT-001]].

This clause has no mechanism clause beneath it because there is no mechanism:
the requirement is that nothing be built. [[D-0005]] records the decision.

## Reset {#EXEC-RESET-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000 -->

While `rst_ni` is low the core MUST retire nothing and MUST issue no access on
either port. On release of `rst_ni` the core MUST begin executing at the reset
vector ([[PRM-RESET-001]]) on the next clock edge, with the halt flag cleared
and `fault_o` at `000`.

Reset MUST set `pc` and MUST clear the halt flag, and MUST do nothing else. In
particular it MUST NOT write the register file: `x1`–`x31` keep whatever they
held, which is undefined ([[CORE-RF-003]]).

Reset is the only exit from the halt state ([[EXEC-HALT-001]]). A halted core
that is reset resumes from the reset vector, not from where it halted; there is
no resumption address anywhere in the machine because there is no register that
could hold one ([[ARCH-STATE-001]]).
