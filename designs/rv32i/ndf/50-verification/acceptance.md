# Verification / Acceptance Criteria

A conformance checklist over the L1 contracts. Each criterion names the clauses
it checks with `verifies=`, so `ndf coverage` shows which contracts have one and
which do not; the gaps are deliberate and [[VER-COV-001]] says which.

There is no implementation to run these against yet. They are written as
criteria on a future implementation and on a future model of it, and every one
is `status=draft` until something executes it.

What does the checking is specified beside this file, in
[`model.md`](model.md): the golden model ([[VER-MODEL-001]]), the event stream
the comparison runs over ([[VER-STREAM-001]]), and the corpus contract
([[VER-CORPUS-001]]). An unspecified oracle would let every criterion below
report green over nothing, and no test of the core can catch that
([[VER-SELF-001]]).

## RV32I conformance {#VER-CONF-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=ISA-CONF-001,CORE-ALU-001,CORE-PC-001 -->

For every one of the 40 base instructions ([[ISA-SET-001]]), a differential test
MUST run the core and an independent golden RV32I model from the same initial
architectural state and compare, after every retired instruction, all 32 general
registers and `pc`. The comparison MUST be per instruction, not at the end of
the program: a test that checks only final register values cannot distinguish a
correct core from one whose `pc` sequence differs.

Coverage MUST include, for each instruction, the boundary operands its semantics
turn on: zero, `0x7fffffff`, `0x80000000`, `0xffffffff`, shift amounts 0 and 31,
and — for the compare instructions — operand pairs that differ between the
signed and unsigned interpretations. `x0` MUST be exercised as source and as
destination of every instruction that can name it ([[CORE-RF-001]]).

A test that passes the RISC-V architectural test suite for `rv32ui` and nothing
else does not satisfy this criterion, because that suite does not check `pc`
after every instruction.

## Encoding and instruction semantics {#VER-ENC-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=ENC-FMT-001,EXEC-U-001,EXEC-INT-001 -->

Two tests MUST establish that the encoding this tree states is the encoding the
core implements, and that no other encoding is accepted. This criterion covers
[[ENC-FMT-001]] and the three mechanism clauses beneath it — [[ENC-IMM-001]],
[[ENC-MAP-001]] and [[ENC-FENCE-001]] — together with [[EXEC-U-001]],
[[EXEC-INT-001]] and [[EXEC-NOP-001]].

The first is **exhaustive over the opcode space that matters**. For each of the
40 rows of [[ENC-MAP-001]], a test MUST assemble the instruction word from the
row's own fields, execute it, and confirm the result [[EXEC-U-001]],
[[EXEC-INT-001]], [[EXEC-BR-001]] or [[MEM-LS-001]] specifies. It MUST then
sweep every value of each field the row fixes — all 128 values of `funct7` for a
register-register operation, all 8 of `funct3` for each opcode, all 4096 of
`imm` for `SYSTEM` — and confirm that exactly the tabulated values decode and
every other value halts as illegal ([[EXEC-ILL-001]]). A per-instruction
directed test cannot substitute: it demonstrates that the legal encodings work,
which is the half of the decoder that an opcode-only implementation also passes.

The second checks **immediate assembly against its bit map** ([[ENC-IMM-001]]).
For each of the five immediate forms, a test MUST drive instruction words in
which one instruction bit is set at a time and confirm the immediate the core
produces has exactly the bit [[ENC-IMM-001]] maps it to. This is the only test
that catches a B- or J-immediate wired one position out, because a design that
assembles the immediate by shifting a contiguous field left by one produces the
right answer for every offset whose bits happen to be contiguous, and the wrong
answer for the rest.

A test MUST also confirm the two encodings the base reserves — bits `[15:0]` all
zero, and `0xFFFFFFFF` — halt as illegal, and that `ADDI x0, x0, 0` retires as a
`NOP` with no architectural effect ([[EXEC-NOP-001]]).

## Exactly one instruction per clock {#VER-CPI-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=EXEC-CPI-001,CON-CPI-001 -->

Over every test in the conformance suite, a test MUST confirm that the count of
retired instructions equals the count of clock cycles between the release of
reset and the assertion of `halt_o`, exactly, with no tolerance. Any difference
is a failure, whether it is a stall or a double retire.

The test MUST include the cases where a pipelined core would lose a cycle:
back-to-back dependent instructions, a taken branch followed immediately by
another taken branch, a load whose result the next instruction reads, and a
store immediately followed by a load of the same address. Each MUST cost exactly
one cycle.

## Halt conditions {#VER-HALT-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=EXEC-HALT-001,EXEC-ILL-001 -->

A directed test MUST exercise each of the five halt conditions
([[EXEC-HALT-001]]) and MUST confirm, for each: `halt_o` asserts in the cycle
after the offending instruction; `fault_o` carries the code
[[EXEC-HALT-003]] assigns; `pc` holds the address of the offending instruction;
no general register and no memory location changed in that cycle; `dmem_req_o`
stayed at 0; and the core stays halted for at least 1000 further cycles and
leaves that state only on reset.

The illegal-instruction case MUST include the encodings an opcode-only decoder
would wrongly accept ([[EXEC-DEC-001]]): an `M`-extension `MUL`, a `Zicsr`
`CSRRW`, a `Zicsr` `rdcycle`, a shift-immediate with a bad `imm[11:5]`, a
register-register operation with a bad `funct7`, a `SYSTEM` encoding that is
neither `ECALL` nor `EBREAK`, and a 16-bit compressed encoding.

A negative test MUST confirm that no other condition halts the core: in
particular that every `HINT` encoding ([[ISA-HINT-001]]) and every `FENCE`
variant ([[EXEC-FENCE-001]]) retires normally.

## Alignment {#VER-ALIGN-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=MEM-ALIGN-001,EXEC-BR-001 -->

An exhaustive test MUST cover all four values of `addr[1:0]` for each of the
eight access instructions ([[MEM-LS-001]]) and MUST confirm that exactly the
combinations [[MEM-LS-002]] tabulates complete, and that every other combination
halts with the load or store misalignment code and writes nothing
([[EXEC-HALT-002]]).

For instruction addresses, a test MUST confirm that a `JAL`, a `JALR` and a
taken conditional branch to a target with bit 1 set each halt with the fetch
misalignment code, and that `JALR` to an odd address does **not** halt, because
the instruction clears bit 0 itself ([[EXEC-BR-001]]). That last case is the one
an implementation is most likely to get wrong, in either direction.

## Load and store semantics {#VER-MEM-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=MEM-LS-001,MEM-DPORT-001,MEM-IPORT-001,MEM-ORG-001 -->

A test MUST write a known pattern to memory and read every aligned byte, half
and word position back with `LB`, `LBU`, `LH`, `LHU` and `LW`, confirming
little-endian placement and correct sign or zero extension in each case —
including the values where the two extensions differ, so that `LB` of `0x80` and
`LBU` of `0x80` are distinguished.

A test MUST confirm that `SB` and `SH` leave every unaddressed byte of the
containing word unchanged, by writing a byte into each lane of a pre-filled word
and reading the whole word back ([[MEM-LS-002]]).

A test MUST confirm the two ports are independent ([[MEM-ORG-001]]): in the
cycle that retires a load or a store, `imem_addr_o` carries `pc` and
`dmem_addr_o` carries the data address, both valid, neither delayed by the
other. It MUST also confirm `dmem_req_o` is 0 in every cycle that retires a
non-memory instruction.

## Programmer-visible state is exactly what is claimed {#VER-STATE-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=ARCH-STATE-001,CORE-RF-001,ISA-DEV-001,ISA-DEV-002 -->

A test MUST confirm that no state outside the 32 general registers and `pc` is
reachable by any instruction. Concretely: every `CSRRW` / `CSRRS` / `CSRRC`
encoding and both immediate forms MUST halt as illegal; `rdcycle`, `rdtime` and
`rdinstret` MUST halt as illegal ([[ISA-DEV-002]]); and there MUST be no
instruction sequence after which the core behaves differently from a fresh core
given the same 33 state values.

A test MUST confirm `x0` behaves as [[CORE-RF-001]] requires under every
instruction that can write it, and specifically that `LW x0, 0(x1)` still drives
`dmem_req_o` and still halts when `x1` is misaligned ([[ISA-HINT-001]]), while
`ADDI x0, x1, 1` does neither.

The four declared deviations ([[ISA-DEV-001]]) MUST each be shown to be the
*only* departure at their point: for each, the ISA-prescribed condition is
provoked and the observed outcome is the halt this tree specifies, with no
partial architectural effect.

## Reset {#VER-RESET-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=EXEC-RESET-001,CORE-RF-003,PRM-RESET-001 -->

A test MUST confirm that on release of reset the first instruction fetched is at
the configured reset vector ([[PRM-RESET-001]]), that `halt_o` is 0 and
`fault_o` is `000`, and that a reset asserted while the core is halted returns
it to that state.

The undefined register state ([[CORE-RF-003]]) MUST be checked from the core's
side, not the program's: the same test program MUST be run at least twice with
`x1`–`x31` initialised to different random patterns, and the two runs MUST
produce identical retired-instruction sequences and identical final state.
A difference means the core, or the test program, depends on a value this
specification does not define. No criterion can check the programmer contract
itself — a program that reads before writing is outside the specification and
its behavior is not a defect of the core.

## FENCE and memory ordering {#VER-FENCE-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=EXEC-FENCE-001,MEM-MODEL-001 -->

A test MUST confirm that `FENCE` with every combination of `pred` and `succ`,
`FENCE.TSO`, `PAUSE`, and a `FENCE` with a reserved `fm` value each retire in
one cycle, change no register, drive `dmem_req_o` low, and advance `pc` by 4
([[EXEC-FENCE-001]]).

A test MUST confirm the ordering property [[MEM-MODEL-001]] claims by
construction: a store followed immediately by a load of the same address returns
the stored value with no intervening `FENCE`, for all three access widths and
every lane.

## Coverage note {#VER-COV-001}
<!-- ndf: kind=info level=may layer=L3 status=draft since=0.1 -->

Deliberate gaps at `spec-v0.1`, which `ndf coverage` reports and which are not
defects. Only the clauses named by a cross-reference below are counted as
declared gaps; the rest of this note is prose about them.

- [[ARCH-TOP-001]] and [[ISA-EEI-001]] are structural declarations. What they
  claim is checked indirectly by every other criterion — a core with a hidden
  pipeline register fails `VER-CPI-001`, and an `ECALL` that returns fails
  `VER-HALT-001` — so a criterion of their own would restate those.
- [[CON-FMAX-001]] cannot be checked without an implementation and a technology.
  It becomes checkable when `Q-001` is answered, and not before.
- [[PRM-PIPE-001]], [[PRM-SHIFT-001]] and [[PRM-RF-001]] are design-space
  parameters, not behavior. What is checkable about them is the constraint they
  are bounded by, `CON-CPI-001`, which `VER-CPI-001` covers at the default
  configuration. A non-default configuration is a different design and needs its
  own criteria.

Seven further contracts appear in the `ndf coverage` denominator and carry no
criterion by construction: the `DEF-*` clauses in
[`../00-charter/glossary.md`](../00-charter/glossary.md). They are definitions,
and they are counted only because `level=must layer=L1` is the house convention
for a glossary entry. They are left out of the declared-gap list above so that
list stays a list of things that could one day be verified.

That accounts for all 13 unverified L1 must-level contracts. The remaining 25
each have at least one criterion, above or in [`model.md`](model.md).
