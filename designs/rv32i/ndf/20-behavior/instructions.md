# Instruction Semantics

What each instruction computes. Together with
[`../30-interfaces/encoding.md`](../30-interfaces/encoding.md), which says how
each is encoded, this file is what lets an implementation be built from this
tree without the RISC-V manual open beside it.

The other four groups have their semantics stated where their hardware is:
control transfer in [[EXEC-BR-001]], loads and stores in [[MEM-LS-001]],
`FENCE` in [[EXEC-FENCE-001]], and `ECALL` / `EBREAK` in [[ISA-EEI-001]]. This
file holds the two groups that have no home elsewhere: the upper-immediate
instructions and the integer computational instructions.

Notation used below, and nowhere else in this tree: `x[r]` is the value read
from register `r` ([[CORE-RF-001]]), `imm` is the immediate the instruction's
format produces ([[ENC-IMM-001]]), and all arithmetic is on 32-bit values that
wrap modulo 2³².

## Upper-immediate instructions {#EXEC-U-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 origin=rv32i-v2.1#norm:lui_op origin-status=verbatim derived-from=docs/rv32i_v2.1/rv32i.md#1.1.4 -->

The two U-type instructions MUST compute:

```text ndf:normative
LUI   rd, imm      x[rd] = imm                     imm[11:0] are zero by encoding
AUIPC rd, imm      x[rd] = pc + imm                pc of the AUIPC itself
```

`LUI` MUST place the 20-bit U-immediate in bits `[31:12]` of `rd` and zero in
bits `[11:0]`; the zero-filling is done by [[ENC-IMM-001]] rather than by a
shift here, so `LUI` is a register write of a decoded constant and needs no
arithmetic at all.

`AUIPC` MUST add that same constant to the address of the `AUIPC` instruction —
its own `pc`, not `pc + 4` ([[CORE-PC-001]]). This is the one instruction other
than a branch or jump for which `pc` is an ALU operand, and an implementation
MUST NOT reuse the link-value adder for it, because that adder computes
`pc + 4` ([[CORE-PC-002]]).

Neither instruction reads a source register and neither can fault. `LUI x0` and
`AUIPC x0` are `HINT` encodings ([[ISA-HINT-001]]).

## Integer computational instructions {#EXEC-INT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 origin=rv32i-v2.1#1.1.4 origin-status=verbatim derived-from=docs/rv32i_v2.1/rv32i.md#1.1.4 -->

Every integer computational instruction MUST write `rd` and MUST NOT access
memory. The register-immediate forms take `x[rs1]` and `imm`; the
register-register forms take `x[rs1]` and `x[rs2]`. The operations are the ones
[[CORE-ALU-001]] builds:

```text ndf:normative
ADDI  rd, rs1, imm   x[rd] = x[rs1] + imm                    wraps; overflow ignored
SLTI  rd, rs1, imm   x[rd] = (signed)  x[rs1] <  (signed) imm   ? 1 : 0
SLTIU rd, rs1, imm   x[rd] = (unsigned)x[rs1] < (unsigned) imm   ? 1 : 0
ANDI  rd, rs1, imm   x[rd] = x[rs1] & imm
ORI   rd, rs1, imm   x[rd] = x[rs1] | imm
XORI  rd, rs1, imm   x[rd] = x[rs1] ^ imm
SLLI  rd, rs1, shamt x[rd] = x[rs1] << shamt                 zero fill
SRLI  rd, rs1, shamt x[rd] = x[rs1] >> shamt                 zero fill
SRAI  rd, rs1, shamt x[rd] = x[rs1] >> shamt                 sign fill from bit 31

ADD   rd, rs1, rs2   x[rd] = x[rs1] + x[rs2]                 wraps; overflow ignored
SUB   rd, rs1, rs2   x[rd] = x[rs1] - x[rs2]                 wraps; overflow ignored
SLT   rd, rs1, rs2   x[rd] = (signed)  x[rs1] <  (signed) x[rs2] ? 1 : 0
SLTU  rd, rs1, rs2   x[rd] = (unsigned)x[rs1] < (unsigned)x[rs2] ? 1 : 0
AND   rd, rs1, rs2   x[rd] = x[rs1] & x[rs2]
OR    rd, rs1, rs2   x[rd] = x[rs1] | x[rs2]
XOR   rd, rs1, rs2   x[rd] = x[rs1] ^ x[rs2]
SLL   rd, rs1, rs2   x[rd] = x[rs1] << x[rs2][4:0]           zero fill
SRL   rd, rs1, rs2   x[rd] = x[rs1] >> x[rs2][4:0]           zero fill
SRA   rd, rs1, rs2   x[rd] = x[rs1] >> x[rs2][4:0]           sign fill from bit 31
```

Four points MUST be read exactly as written, because each is a place an
implementation goes wrong while looking correct:

1. **`SLTIU` sign-extends before it compares unsigned.** `imm` is the
   sign-extended I-immediate ([[ENC-IMM-001]]); the *comparison* is unsigned,
   the *immediate* is not zero-extended. `SLTIU rd, rs1, 1` therefore sets `rd`
   to 1 exactly when `x[rs1]` is zero, and `SLTIU rd, rs1, -1` sets it to 1 for
   every `x[rs1]` other than `0xFFFFFFFF`.
2. **The set-less-than instructions write 0 or 1, not a mask.** Bits `[31:1]` of
   `rd` MUST be zero ([[CORE-ALU-001]]).
3. **A register shift uses only `x[rs2][4:0]`.** Bits `[31:5]` of `x[rs2]` MUST
   be ignored rather than treated as an illegal encoding — a shift of 32 is
   `x[rs2]` = 32, which shifts by 0.
4. **No computational instruction faults.** There is no overflow, divide or
   carry condition to report, and there is no register in which one could be
   reported ([[ARCH-STATE-001]]). Results are the low 32 bits of the
   mathematical result and nothing more.

## NOP {#EXEC-NOP-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=EXEC-INT-001 origin=rv32i-v2.1#norm:nop_enc origin-status=verbatim derived-from=docs/rv32i_v2.1/rv32i.md#1.1.4.3 -->

The canonical no-operation MUST be `ADDI x0, x0, 0` — the instruction word
`0x00000013`. It MUST retire in one cycle and MUST change no architectural state
other than advancing `pc` by 4.

The core MUST NOT decode it specially. It is an `ADDI` whose destination is `x0`
and whose result is therefore discarded by [[CORE-RF-001]], and executing it as
an ordinary `ADDI` produces exactly the required behavior. A dedicated `NOP`
decode would be extra logic that can only introduce a difference from the
instruction it is meant to duplicate.

Every other encoding that writes `x0` behaves the same way for the same reason;
which of them the ISA designates as `HINT` code points is [[ISA-HINT-001]], and
it changes nothing an implementation does.
