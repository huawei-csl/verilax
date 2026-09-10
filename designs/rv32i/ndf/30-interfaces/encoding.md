# Instruction Encoding

The bit-level encoding of the RV32I base: how an instruction word is divided
into fields, how each format's immediate is assembled from those fields, and
the opcode, `funct3` and `funct7` value of every one of the 40 instructions.

This file exists so that a decoder can be built from this tree alone. It
restates the encoding the RISC-V Unprivileged ISA defines and MUST NOT depart
from it; the archived copy of that text is
[`docs/rv32i_v2.1/`](../../../../docs/rv32i_v2.1/README.md) and every clause
below names the section it restates. What the core *does* with a decoded
instruction is [`../20-behavior/`](../20-behavior/instructions.md); which
instructions exist at all is [[ISA-SET-001]].

## Instruction length, alignment, and instruction formats {#ENC-FMT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 origin=rv32i-v2.1#1.1.2 origin-status=verbatim derived-from=docs/rv32i_v2.1/rv32i.md#1.1.2 -->

Every instruction MUST be exactly 32 bits long and MUST be aligned on a 4-byte
boundary (`IALIGN` = 32, `ILEN` = 32). The two low bits of every base encoding
are `11`; an instruction word whose bits `[1:0]` are not `11` is a 16-bit
parcel of the `C` extension and MUST be illegal here ([[EXEC-ILL-001]]).

Instruction words MUST be fetched little-endian, independently of the byte order
the data port uses ([[MEM-LS-001]]): the ISA stores instructions as
little-endian 16-bit parcels whatever the memory system's endianness. That rule,
and the definitions of `IALIGN` and `ILEN`, come from the Introduction chapter's
*Base Instruction-Length Encoding* rather than from the RV32I chapter
(`rv32i-v2.1#intro:instruction-length`); the format tables below are the RV32I
chapter's.

The four core formats MUST be decoded as:

```text ndf:normative
R-type  31:25  funct7      19:15  rs1         11:7  rd
        24:20  rs2         14:12  funct3      6:0   opcode

I-type  31:20  imm[11:0]   14:12  funct3      6:0   opcode
        19:15  rs1         11:7   rd

S-type  31:25  imm[11:5]   19:15  rs1         11:7  imm[4:0]
        24:20  rs2         14:12  funct3      6:0   opcode

U-type  31:12  imm[31:12]  11:7   rd          6:0   opcode
```

Two further formats differ from those only in how the immediate is assembled
([[ENC-IMM-001]]): **B-type** is S-type re-read as a branch offset, and
**J-type** is U-type re-read as a jump offset.

```text ndf:normative
B-type  31     imm[12]      24:20  rs2         11:8  imm[4:1]
        30:25  imm[10:5]    19:15  rs1         7     imm[11]
                            14:12  funct3      6:0   opcode

J-type  31     imm[20]      19:12  imm[19:12]  11:7  rd
        30:21  imm[10:1]                       6:0   opcode
        20     imm[11]
```

Three properties of this layout MUST be relied on, because they are what makes a
single-cycle decode ([[EXEC-DEC-001]]) cheap:

1. `rs1` is always bits `[19:15]`, `rs2` always `[24:20]`, and `rd` always
   `[11:7]`. Register addresses MAY therefore be extracted before the opcode is
   known, and the register file read MAY start in parallel with decode
   ([[CORE-RF-002]]).
2. The sign bit of every immediate is instruction bit 31, in every format. Sign
   extension MAY therefore proceed in parallel with decode ([[ENC-IMM-001]]).
3. `opcode` is always bits `[6:0]` and `funct3`, where the format has one,
   always bits `[14:12]` ([[ENC-MAP-001]]).

## Immediate construction {#ENC-IMM-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ENC-FMT-001 origin=rv32i-v2.1#1.1.3 origin-status=verbatim derived-from=docs/rv32i_v2.1/rv32i.md#1.1.3 -->

Decode MUST assemble a 32-bit immediate from the instruction word `inst` exactly
as follows, where `{}` is bit concatenation, most significant first, and `sext`
replicates the leftmost bit up to 32. The sign always comes from `inst[31]`, in
every format.

```text ndf:normative
I  imm = sext({inst[31:20]})                                    12-bit, any value
S  imm = sext({inst[31:25], inst[11:7]})                        12-bit, any value
B  imm = sext({inst[31], inst[7], inst[30:25], inst[11:8], 0})  13-bit, even
U  imm =      {inst[31:12], 12'b0}                              32-bit, low 12 zero
J  imm = sext({inst[31], inst[19:12], inst[20], inst[30:25], inst[24:21], 0})
                                                                21-bit, even
```

Read as a map from immediate bit to instruction bit, which is the form a
decoder is wired from:

```text ndf:normative
imm bit      31:20         19:12        11         10:5         4:1          0
I-immediate  inst[31]      inst[31]     inst[31]   inst[30:25]  inst[24:21]  inst[20]
S-immediate  inst[31]      inst[31]     inst[31]   inst[30:25]  inst[11:8]   inst[7]
B-immediate  inst[31]      inst[31]     inst[7]    inst[30:25]  inst[11:8]   0
J-immediate  inst[31]      inst[19:12]  inst[20]   inst[30:25]  inst[24:21]  0
U-immediate  inst[31:20]   inst[19:12]  0          0            0            0
```

The B and J immediates MUST be assembled by wiring, not by shifting: bit 0 is a
constant zero rather than a shifted-out bit, which is why the B format moves the
S format's `inst[7]` to immediate bit 11 and the J format scatters its bits the
way it does. An implementation that instead builds a 12-bit or 20-bit value and
shifts it left by one produces the same numbers and costs a shifter that this
encoding was designed to remove ([[CON-FMAX-001]]).

`JALR` MUST use the I-immediate, **not** a multiple-of-2 immediate: unlike the
branches and `JAL`, its offset is in bytes ([[EXEC-BR-001]]).

## Opcode map {#ENC-MAP-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ENC-FMT-001,ISA-SET-001 origin=rv32i-v2.1#1.1.4 origin-status=verbatim derived-from=docs/rv32i_v2.1/rv32i-opcodes.md -->

The core MUST decode exactly the following encodings, and MUST treat every other
32-bit value as illegal ([[EXEC-ILL-001]]). `funct7` is instruction bits
`[31:25]`; for the shift-immediates it is the upper seven bits of the
I-immediate, `imm[11:5]`.

```text ndf:normative
opcode   name      fmt funct3 funct7    instruction
0110111  LUI       U    -      -        LUI    rd, imm
0010111  AUIPC     U    -      -        AUIPC  rd, imm
1101111  JAL       J    -      -        JAL    rd, imm
1100111  JALR      I   000     -        JALR   rd, rs1, imm
1100011  BRANCH    B   000     -        BEQ    rs1, rs2, imm
1100011  BRANCH    B   001     -        BNE    rs1, rs2, imm
1100011  BRANCH    B   100     -        BLT    rs1, rs2, imm
1100011  BRANCH    B   101     -        BGE    rs1, rs2, imm
1100011  BRANCH    B   110     -        BLTU   rs1, rs2, imm
1100011  BRANCH    B   111     -        BGEU   rs1, rs2, imm
0000011  LOAD      I   000     -        LB     rd, imm(rs1)
0000011  LOAD      I   001     -        LH     rd, imm(rs1)
0000011  LOAD      I   010     -        LW     rd, imm(rs1)
0000011  LOAD      I   100     -        LBU    rd, imm(rs1)
0000011  LOAD      I   101     -        LHU    rd, imm(rs1)
0100011  STORE     S   000     -        SB     rs2, imm(rs1)
0100011  STORE     S   001     -        SH     rs2, imm(rs1)
0100011  STORE     S   010     -        SW     rs2, imm(rs1)
0010011  OP-IMM    I   000     -        ADDI   rd, rs1, imm
0010011  OP-IMM    I   010     -        SLTI   rd, rs1, imm
0010011  OP-IMM    I   011     -        SLTIU  rd, rs1, imm
0010011  OP-IMM    I   100     -        XORI   rd, rs1, imm
0010011  OP-IMM    I   110     -        ORI    rd, rs1, imm
0010011  OP-IMM    I   111     -        ANDI   rd, rs1, imm
0010011  OP-IMM    I   001    0000000   SLLI   rd, rs1, shamt
0010011  OP-IMM    I   101    0000000   SRLI   rd, rs1, shamt
0010011  OP-IMM    I   101    0100000   SRAI   rd, rs1, shamt
0110011  OP        R   000    0000000   ADD    rd, rs1, rs2
0110011  OP        R   000    0100000   SUB    rd, rs1, rs2
0110011  OP        R   001    0000000   SLL    rd, rs1, rs2
0110011  OP        R   010    0000000   SLT    rd, rs1, rs2
0110011  OP        R   011    0000000   SLTU   rd, rs1, rs2
0110011  OP        R   100    0000000   XOR    rd, rs1, rs2
0110011  OP        R   101    0000000   SRL    rd, rs1, rs2
0110011  OP        R   101    0100000   SRA    rd, rs1, rs2
0110011  OP        R   110    0000000   OR     rd, rs1, rs2
0110011  OP        R   111    0000000   AND    rd, rs1, rs2
0001111  MISC-MEM  I   000     -        FENCE                    ENC-FENCE-001
1110011  SYSTEM    I   000     -        ECALL   imm = 000000000000
1110011  SYSTEM    I   000     -        EBREAK  imm = 000000000001
```

`shamt` MUST be instruction bits `[24:20]`, the low five bits of the
I-immediate. `SLLI`, `SRLI` and `SRAI` MUST require `imm[11:5]` to be exactly
the `funct7` column above; `SRAI` and `SRA` are distinguished from `SRLI` and
`SRL` by instruction bit 30 alone, and every other bit of that field MUST be
zero.

`ECALL` MUST require the whole instruction word to be `0x00000073` and `EBREAK`
to be `0x00100073` — `rd`, `rs1` and `funct3` all zero, `imm` 0 or 1
([[ISA-SET-001]]). Any other `SYSTEM` encoding belongs to `Zicsr` or to the
privileged architecture and MUST be illegal ([[ISA-DEV-002]]).

Two encodings the base itself names as illegal MUST be illegal here for that
reason rather than by falling through the table: an instruction word whose bits
`[15:0]` are all zero, and the all-ones word `0xFFFFFFFF`.

## FENCE encoding {#ENC-FENCE-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ENC-FMT-001,EXEC-FENCE-001 origin=rv32i-v2.1#1.1.7 origin-status=verbatim derived-from=docs/rv32i_v2.1/rv32i.md#1.1.7 -->

`FENCE` occupies the `MISC-MEM` opcode with `funct3` = `000` and subdivides the
I-immediate field into an ordering specification:

```text ndf:normative
31..28  fm      fence mode: 0000 normal, 1000 FENCE.TSO, others reserved
27..24  pred    PI PO PR PW — predecessor set: device in, device out, read, write
23..20  succ    SI SO SR SW — successor set, same four bits
19..15  rs1     reserved for finer-grain fences; MUST be ignored
14..12  funct3  000
11..7   rd      reserved for finer-grain fences; MUST be ignored
6..0    opcode  0001111 MISC-MEM
```

The core MUST decode every value of `fm`, `pred`, `succ`, `rs1` and `rd` as a
legal `FENCE` and MUST execute all of them identically
([[EXEC-FENCE-001]]). Three separate licences in the ISA make this exact rather
than lax: a base implementation ignores `rs1` and `rd`; a base implementation
treats every reserved `fm` and every reserved predecessor/successor combination
as a normal `FENCE` with `fm` = `0000`; and `FENCE.TSO` may be implemented as
`FENCE RW,RW`, because `FENCE RW,RW` imposes a superset of `FENCE.TSO`'s
orderings.

`PAUSE` — `fm` = `0000`, `pred` = `W`, `succ` = `0`, `rs1` = `rd` = `x0` — falls
out of this as a `FENCE` with an empty successor set. It is a `HINT`
([[ISA-HINT-001]]) and needs no separate decode.
