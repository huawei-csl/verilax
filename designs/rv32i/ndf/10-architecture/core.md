# Core Architecture

Topology, external ports, architectural state, and the three datapath structures
that hold or produce it: the register file, the program counter, and the ALU.
Behavior lives in [`../20-behavior/`](../20-behavior/execution.md); this file
says what exists.

## Core topology {#ARCH-TOP-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-000 -->

The core MUST consist of exactly one hart, built from:

- one program counter register ([[CORE-PC-001]]);
- one register file holding `x1`–`x31` ([[CORE-RF-001]]);
- one halt flag ([[EXEC-HALT-002]]);
- combinational logic for decode, register read, address generation, the ALU
  ([[CORE-ALU-001]]), load extension and store lane placement
  ([[MEM-LS-002]]), and next-program-counter selection;
- two memory ports, one for instructions and one for data ([[MEM-ORG-001]]).

Those three registers are the whole of the sequential state. There MUST be no
pipeline register, no queue, no buffer, no cache, no bus interface, and no
arbiter anywhere in the core: a structure of any of those kinds implies more
than one instruction in flight, which the execution contract forbids
([[EXEC-CPI-001]]).

## External ports {#ARCH-PORT-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-001,MEM-ORG-001 -->

The core MUST present exactly these ports and no others:

```text ndf:normative
clk_i          1   clock; every sequential element updates on its rising edge
rst_ni         1   reset, asynchronous assertion, active low

imem_addr_o   32   instruction address; bits [1:0] are always 0
imem_rdata_i  32   instruction word, valid combinationally in the same cycle

dmem_addr_o   32   data address, with bits [1:0] forced to 0 (word address)
dmem_wdata_o  32   store data, pre-placed in the addressed byte lanes
dmem_be_o      4   store byte enables, one bit per lane; 0000 when dmem_we_o=0
dmem_we_o      1   1 = store, 0 = load
dmem_req_o     1   1 only in a cycle that retires a load or a store
dmem_rdata_i  32   load data, valid combinationally in the same cycle

halt_o         1   asserted while the core is halted
fault_o        3   halt cause; encoding in EXEC-HALT-003
```

There is no ready, valid, error, or grant signal in either direction, because
neither port may refuse or delay an access ([[MEM-TIME-001]]). There is no
interrupt input and no debug port ([[CHR-SCOPE-002]]).

## Architectural state {#ARCH-STATE-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 origin=rv32i-v2.1#1.1.1 origin-status=paraphrase -->

The programmer-visible state MUST be exactly:

```text ndf:normative
x0            32b   hardwired zero, not a storage element
x1 .. x31     32b   general-purpose registers
pc            32b   program counter, always a multiple of 4
```

and nothing else. There MUST be no counter, no status register, no mode bit, and
no accessible copy of any of them, because there is no instruction that could
name one ([[CHR-SCOPE-002]]).

The halt flag ([[EXEC-HALT-002]]) is deliberately not on this list. It is
observable on `halt_o` and it is not readable by any instruction, so it is state
of the *implementation* and of the execution environment, not of the
architecture. Calling it architectural would imply a means to read and restore
it, and none exists.

No mechanism clause sits beneath this one, because it enumerates rather than
requires: the structures that hold this state are specified by [[CORE-RF-002]]
and [[CORE-PC-002]], and what this clause adds is that there is nothing else.

## Register file contract {#CORE-RF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 origin=rv32i-v2.1#1.1.1 origin-status=paraphrase -->

The register file MUST present 32 registers of 32 bits, addressed `x0`–`x31`,
with two read ports and one write port — the maximum any RV32I instruction needs
in one cycle.

`x0` MUST read as zero regardless of what any instruction wrote to it, and a
write naming `x0` as its destination MUST have no effect on any other register.
A write naming `x0` MUST NOT suppress the rest of the instruction: a load with
`rd = x0` still performs its memory access and still halts on a misaligned
address ([[MEM-ALIGN-001]]), and a `JAL` with `rd = x0` still jumps.

In the same cycle, both reads MUST observe the register file as it was before
that cycle's write. An instruction that reads and writes the same register —
`ADDI x5, x5, 1` — MUST read the old value.

## Register file mechanism {#CORE-RF-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=CORE-RF-001 -->

The two read ports MUST be combinational: read data MUST be a function of the
read address alone, available within the cycle that presents it, with no clock
edge between address and data. The write port MUST be synchronous: the write
takes effect at the rising edge of `clk_i` that ends the cycle. The
read-before-write ordering of [[CORE-RF-001]] is a consequence of that split and
requires no bypass path.

`x0` MUST be implemented in the read decode, by forcing zero when the read
address is 0, rather than as a storage cell that is written with zero. A cell
would have to survive reset, and [[CORE-RF-003]] states that no cell does.

Whether the 31 writable registers are flip-flops or a memory macro is open
([[PRM-RF-001]]); a macro with synchronous read cannot satisfy the combinational
read above, which is why that option couples to pipeline depth.

## Register state at reset is undefined {#CORE-RF-003}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-NG-001 origin=rv32i-v2.1#intro:harts origin-status=interpretation -->

After reset, `x1`–`x31` MUST be treated as holding no defined value. The core
MUST NOT clear them, MUST NOT preserve them, and MUST NOT make any guarantee
about them; two resets of the same silicon MAY leave different values, and two
implementations of this specification MAY differ.

This is a **programmer contract**, and it is the reason it has no mechanism
clause under it: there is nothing to build. Software MUST write a register
before it reads one. A program whose behavior depends on a register it has not
written is outside this specification, and no acceptance criterion can rescue
it — [[VER-RESET-001]] tests only that the core itself does not depend on such a
value.

Only `pc` is defined at reset ([[CORE-PC-002]]). See [[D-0006]] for why adding a
reset-clear was rejected.

## Program counter contract {#CORE-PC-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000 origin=rv32i-v2.1#1.1.1 origin-status=paraphrase -->

The program counter MUST be a 32-bit register holding the byte address of the
instruction currently executing. Its two low bits MUST always be zero: every
instruction is 4 bytes ([[CHR-SCOPE-001]]) and every value the core may load
into `pc` is checked for 4-byte alignment before it is loaded
([[EXEC-BR-001]]).

While the core is running, `pc` MUST advance on every clock edge — to `pc + 4`,
or to a branch or jump target. There MUST be no cycle in which `pc` is
unchanged, because there is no cycle in which the core does not retire
([[EXEC-CPI-001]]). While the core is halted, `pc` MUST hold the address of the
instruction that halted it and MUST NOT change ([[EXEC-HALT-002]]).

## Program counter mechanism and reset {#CORE-PC-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=CORE-PC-001,EXEC-BR-001,EXEC-RESET-001 -->

`pc` MUST be a clocked register whose input is a selector over three values:

```text ndf:normative
reset          the reset vector             PRM-RESET-001    while rst_ni = 0
branch / jump  computed target              EXEC-BR-001      when the target is taken
sequential     pc + 4                       (default)        otherwise
```

The reset input MUST be asynchronous in assertion, so that `pc` takes the reset
vector without requiring a clock, and MUST be released synchronously. The target
value MUST already have passed the alignment check of [[EXEC-BR-001]] before it
reaches this selector; a misaligned target halts the core and `pc` retains the
address of the jump ([[EXEC-HALT-002]]), so no misaligned value is ever written
here.

The `pc + 4` adder MUST be separate from the ALU: `JAL` and `JALR` need
`pc + 4` as the link value at the same time the ALU or the target adder is
producing the target ([[CORE-ALU-001]]).

## ALU operations {#CORE-ALU-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 origin=rv32i-v2.1#1.1.4 origin-status=paraphrase -->

The ALU MUST compute, for a 32-bit pair of operands:

```text ndf:normative
add            ADD  ADDI                two's complement, wraps, no overflow output
subtract       SUB                      two's complement, wraps
set-less-than  SLT  SLTI                signed compare  -> 0 or 1 in bit 0
set-less-than  SLTU SLTIU               unsigned compare -> 0 or 1 in bit 0
bitwise and    AND  ANDI
bitwise or     OR   ORI
bitwise xor    XOR  XORI
shift left     SLL  SLLI                shift amount = rs2[4:0] or shamt[4:0]
shift right    SRL  SRLI                logical, zero fill
shift right    SRA  SRAI                arithmetic, sign fill
```

Arithmetic MUST wrap on overflow and MUST NOT produce any status output: RV32I
has no condition codes, and there is no register in which one could be recorded
([[ARCH-STATE-001]]). The shift amount MUST be the low 5 bits of the second
operand; higher bits are ignored for the register forms, and for the immediate
forms a non-zero value in `imm[11:5]` other than the `SRAI` pattern is an
illegal instruction ([[EXEC-ILL-001]]).

What each of these operations computes, operand by operand, is
[[EXEC-INT-001]]; this clause fixes only which operations the block provides.
The one operand pairing not in the list above is `LUI` and `AUIPC`
([[EXEC-U-001]]): `LUI` needs no arithmetic at all and `AUIPC` needs `pc` as an
addend, so whether the ALU's adder serves it is the same implementation choice
as the two address adders below.

The branch comparator (`BEQ`, `BNE`, `BLT`, `BGE`, `BLTU`, `BGEU`) and the two
address adders (`pc + immediate`, `rs1 + immediate`) are separate functions and
this clause does not fix whether they reuse the ALU's adder and comparator. That
is an implementation choice, bounded only by the critical path
([[CON-FMAX-001]]). The shifter is the one ALU element that does carry a
specified mechanism, because it is the one whose cheap form breaks the execution
contract ([[CORE-SHIFT-001]]).

## Shifter mechanism {#CORE-SHIFT-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=CORE-ALU-001 -->

The shifter MUST produce a 32-bit result for any shift amount in 0–31 within one
cycle, in the same cycle as every other stage of the datapath
([[EXEC-CPI-002]]). At the default pipeline depth of 1 that MUST be a barrel
shifter: five multiplexer stages, one per bit of the shift amount, with the
`SRA` sign fill selected by the operand's bit 31.

An iterative shifter — one bit position per clock — is substantially smaller and
MUST NOT be used at pipeline depth 1, because it takes up to 32 cycles for one
instruction and no shift instruction could then retire in its fetch cycle
([[EXEC-CPI-001]]). Choosing it is therefore not a local substitution: it
requires a stall mechanism, which requires more than one pipeline stage, which
changes the execution contract. That coupling is recorded as
[[PRM-SHIFT-001]] ↔ [[PRM-PIPE-001]].
