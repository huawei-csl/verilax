# Memory

The two memory ports, the load and store semantics they carry, the alignment
rule, and the memory model — which for one hart with no buffering is almost
entirely a set of negative statements.

## Harvard organisation {#MEM-ORG-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-000 -->

The core MUST have two independent memory ports: an instruction port
([[MEM-IPORT-001]]) and a data port ([[MEM-DPORT-001]]). Each MUST have its own
address, its own data path, and its own control, and neither MUST ever wait for
the other. In a cycle that retires a load or a store, both ports MUST be active
at once ([[EXEC-CPI-002]]).

Addressing MUST be physical on both ports: the address the core drives is the
address the memory sees, with no translation and no permission check
([[CHR-SCOPE-002]]). There MUST be no cache, no write buffer, no arbiter, no
bus protocol, and no transaction that outlives the cycle in which it was issued.

The two ports MAY be backed by the same physical memory, and this specification
says nothing about whether they are. If they are, self-modifying code becomes
possible and nothing in this core makes it coherent: there is no instruction
cache to invalidate, so a store to an address already fetched is visible to the
next fetch of it, but the design does not require the surrounding system to
arrange that. [[D-0004]] records the choice of two ports over one.

## Instruction port {#MEM-IPORT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000 -->

The instruction port MUST be read-only, 32 bits wide, and word-addressed: the
core MUST drive `imem_addr_o` with the current `pc`, whose two low bits are
always zero ([[CORE-PC-001]]), and the memory MUST return the 32-bit
little-endian instruction word at that address on `imem_rdata_i` within the same
cycle ([[MEM-TIME-001]]).

The core MUST perform exactly one instruction read per cycle while running, and
none while halted. There MUST be no write path, no prefetch, no second
outstanding read, and no way for the memory to signal an error: an address the
memory cannot serve is outside this specification, and the core has no fault
code for it ([[EXEC-HALT-003]]).

## Data port {#MEM-DPORT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000 -->

The data port MUST be 32 bits wide with per-byte write enables, and it MUST
carry at most one access per cycle — the access of the load or store being
retired, and nothing else. `dmem_req_o` MUST be 1 only in a cycle that retires a
load or a store, and 0 in every other cycle, including every cycle in which the
core is halted ([[EXEC-HALT-002]]).

`dmem_addr_o` MUST carry the effective address `rs1 + sign_extend(imm)` with its
two low bits forced to zero, so the port is word-addressed and byte position is
expressed in `dmem_be_o` and in the lane placement of `dmem_wdata_o`
([[MEM-LS-002]]). On a load, `dmem_we_o` MUST be 0 and `dmem_be_o` MUST be
`0000`; the memory MUST return the whole addressed word and the core MUST
extract and extend the requested part. On a store, `dmem_we_o` MUST be 1 and the
memory MUST write exactly the lanes `dmem_be_o` selects and MUST leave the
others unchanged.

There MUST be no read-modify-write, no atomic access, and no exclusive
reservation: those are the `A` extension ([[CHR-SCOPE-001]]).

## Port timing {#MEM-TIME-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=MEM-IPORT-001,MEM-DPORT-001 -->

Both ports MUST be combinational within the cycle. The core MUST drive its
outputs from the state established by the rising edge that began the cycle, and
each memory MUST present its read data on the same cycle's inputs early enough
for the rest of the datapath to settle before the edge that ends it
([[CON-MEMLAT-001]]).

Neither port MUST have a handshake. There is no ready, no valid, no grant, no
error, and no wait state ([[ARCH-PORT-001]]), because a memory that could delay
a response would insert a cycle in which no instruction retires, and that is
forbidden ([[EXEC-CPI-001]]). A memory that cannot answer combinationally — a
synchronous-read macro, anything off-chip, anything shared with another
requester — is outside this contract; attaching one requires a pipeline depth
greater than 1 ([[PRM-PIPE-001]]) and therefore a different execution contract.
That is the sharpest practical limit the single-cycle choice imposes, and
[[Q-006]] tracks it.

## Load and store semantics {#MEM-LS-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 origin=rv32i-v2.1#1.1.6 origin-status=paraphrase -->

Memory MUST be byte-addressed, 2³² bytes in size, and **little-endian**. The
address space MUST be circular: address arithmetic wraps modulo 2³², so the byte
at `0xFFFFFFFF` is adjacent to the byte at `0x00000000`.

Byte order is not the ISA's to fix — the base leaves it to the execution
environment, and a RISC-V core may be either — so little-endian here is a choice
this tree makes and records ([[ISA-EEI-001]]), not a requirement it inherits.
Instruction fetch is unaffected either way: instruction words are little-endian
in every RISC-V memory system ([[ENC-FMT-001]]).

The core MUST implement exactly eight access instructions and no others:

- `LW` MUST load 32 bits into `rd`.
- `LH` MUST load 16 bits and sign-extend to 32; `LHU` MUST zero-extend.
- `LB` MUST load 8 bits and sign-extend to 32; `LBU` MUST zero-extend.
- `SW`, `SH`, `SB` MUST store the low 32, 16 or 8 bits of `rs2` and MUST leave
  every other byte of memory unchanged.

The effective address MUST be `rs1 + sign_extend(imm)`, computed as a 32-bit
two's-complement sum that wraps — the I-immediate for a load, the S-immediate
for a store ([[ENC-IMM-001]]). A load MUST write `rd` in the same cycle it reads
memory, and a load naming `x0` MUST still perform the access
([[CORE-RF-001]], [[ISA-HINT-001]]). A store MUST write no register.

An aligned access MUST be atomic: it is one indivisible access on the data port
([[MEM-DPORT-001]]), which is what the ISA requires of a naturally aligned load
or store. The misaligned case does not arise, because it halts
([[MEM-ALIGN-001]]).

## Byte lanes and enables {#MEM-LS-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=MEM-LS-001,MEM-ALIGN-001 -->

Byte position MUST be resolved from the low two bits of the effective address,
before those bits are dropped from `dmem_addr_o`:

```text ndf:normative
width  instructions   addr[1:0]  dmem_be_o  store: rs2 ->   load: extract
word   LW  SW         00         1111       lanes 3..0      dmem_rdata_i[31:0]
half   LH  LHU  SH    00         0011       lanes 1,0       dmem_rdata_i[15:0]
half   LH  LHU  SH    10         1100       lanes 3,2       dmem_rdata_i[31:16]
byte   LB  LBU  SB    00         0001       lane 0          dmem_rdata_i[7:0]
byte   LB  LBU  SB    01         0010       lane 1          dmem_rdata_i[15:8]
byte   LB  LBU  SB    10         0100       lane 2          dmem_rdata_i[23:16]
byte   LB  LBU  SB    11         1000       lane 3          dmem_rdata_i[31:24]
```

A store MUST replicate its source bytes into the addressed lanes of
`dmem_wdata_o`; the bytes in the unselected lanes are unspecified and the memory
MUST ignore them because `dmem_be_o` does not select them. A load MUST select
the addressed part of `dmem_rdata_i` and MUST then sign- or zero-extend it
according to the instruction ([[MEM-LS-001]]).

Any `addr[1:0]` combination absent from the table above MUST raise the
misaligned condition of [[MEM-ALIGN-001]] instead, in the same cycle, before any
value reaches `dmem_addr_o` or `dmem_req_o`. The check is two bits of comparison
against the access width and is therefore not on the critical path
([[CON-FMAX-001]]).

## Alignment {#MEM-ALIGN-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 origin=rv32i-v2.1#1.1.6 origin-status=interpretation -->

Every data access MUST be naturally aligned. `LW` and `SW` MUST use an address
that is a multiple of 4; `LH`, `LHU` and `SH` MUST use an even address; `LB`,
`LBU` and `SB` MUST use any address. An access that violates this MUST halt the
core ([[EXEC-HALT-001]]) with the load or store fault code
([[EXEC-HALT-003]]), and MUST NOT be performed, not even in part
([[EXEC-HALT-002]]).

The base ISA gives an implementation two choices here: perform the misaligned
access, or raise a misaligned-address exception on it. This core does neither,
and the third option is a **deviation** rather than a reading of the
specification — with no trap mechanism ([[CHR-SCOPE-002]]) there is no exception
to raise, and performing the access would cost a second memory cycle or a second
port, either of which breaks [[EXEC-CPI-001]]. Halting is the only remaining
honest behavior: it is detectable, it is not silently wrong, and it does not
pretend the condition did not happen. [[ISA-DEV-001]] declares it and [[D-0003]]
records it.

## Memory model {#MEM-MODEL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 origin=riscv-unpriv-v20260120#rvwmo origin-status=interpretation -->

Every memory access MUST become visible in program order, and MUST be complete
before the instruction that follows it begins. A load MUST return the value
written by the most recent preceding store to the same address.

This is not an ordering guarantee the core enforces; it is a property it cannot
violate. One instruction is in flight at a time ([[EXEC-CPI-002]]), each
performs at most one data access, and that access completes within the cycle
([[MEM-TIME-001]]). There is no store buffer to drain, no cache to write back,
and no second agent whose accesses could interleave ([[DEF-HART-001]]).

There is therefore no ordering mechanism to specify and no clause beneath this
one: the memory model is a consequence of the execution contract, not an
addition to it. `FENCE` is a no-operation for exactly this reason
([[EXEC-FENCE-001]]). A future pipelined variant ([[PRM-PIPE-001]]) would have
to re-derive this clause rather than inherit it.
