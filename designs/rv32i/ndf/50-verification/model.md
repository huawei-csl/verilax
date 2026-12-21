# The Verification Model

[`acceptance.md`](acceptance.md) says what MUST be checked. This file says what
does the checking: the golden model [[VER-CONF-001]]'s differential test runs
beside the core, the event stream the two sides are compared over, and the
corpus of programs that drives them both. Without it the criteria name "an
independent golden RV32I model" and leave the most consequential object in the
verification flow unspecified — and a model that quietly agreed with the
implementation would make every `VER-*` clause in this tree report green over
nothing.

Three objects, and the differential test is made of exactly these:

| | What it is | What it is for |
| --- | --- | --- |
| **golden model** | this tree's 40 instructions, executable ([[VER-MODEL-001]]) | the authority's side of [[VER-CONF-001]]'s comparison |
| **event stream** | one record per retired instruction ([[VER-STREAM-001]]) | what "compare after every retired instruction" compares |
| **program corpus** | generated programs with the expected stream attached ([[VER-CORPUS-001]]) | driving both sides from the same stated state |

The ladder starts at [[CHR-GOAL-001]]'s first goal — correct execution of any
RV32I program that stays inside this core's execution environment — and
[[ISA-CONF-001]] is the contract that goal implies. The three L1 clauses here
put contracts about the test bench in the same denominator as contracts about
the core, deliberately: conformance is a differential test, and a tree that
specified the core and left the second stream to the test author's discretion
would have an unspecified term in its central comparison. [[VER-SELF-001]] is
the L3 criterion over the lot.

[[VER-MODEL-001]] names its artifact
(`model=`[`designs/rv32i/tests/rv32i_model.py`](../../tests/rv32i_model.py)),
which is what makes the `arch-model` role of
[`harness.yaml`](../../../../harness.yaml) resolvable from this tree alone.

## The golden model is this tree, executable {#VER-MODEL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 depends-on=ISA-CONF-001,ISA-DEV-001 model=designs/rv32i/tests/rv32i_model.py -->

The model [[VER-CONF-001]] compares the core against MUST be an executable
transcription of this tree and nothing else: the 40 instructions of
[[ISA-SET-001]] with the semantics of [[EXEC-U-001]], [[EXEC-INT-001]],
[[EXEC-BR-001]], [[MEM-LS-001]] and [[EXEC-FENCE-001]]; the exhaustive decode
of [[EXEC-DEC-001]] over [[ENC-MAP-001]]'s rows, with every other 32-bit word
illegal ([[EXEC-ILL-001]]); and the five halt conditions of [[EXEC-HALT-001]]
with the codes of [[EXEC-HALT-003]]. The tree restates the pinned ISA in full
and is checked against the copy ([[D-0007]]), so a transcription of the tree is
a transcription of the architecture; a defect both share is [[Q-008]]'s to
catch, and never a licence for the model to depart from a clause silently.

Four properties MUST hold of it, and each is a way a model stops being an
authority:

1. **Independence.** It MUST NOT read any implementation: no import that
   resolves under an `rtl/` tree, no constant taken from generated Verilog, and
   no value derived from a simulation of the core. A number the model takes
   from the thing under test is a number it cannot disagree about.
2. **Architecture, not mechanism.** Its state MUST be exactly
   [[ARCH-STATE-001]]'s — 32 general registers, `pc`, and the byte-addressed
   memory of the execution environment — and nothing else: no port, no
   byte-lane table, no decoder wiring. [[MEM-LS-002]]'s lanes are the data
   port's mechanism; the model reads and writes bytes, which is
   [[MEM-LS-001]]'s architecture. A model that carried the core's structures
   would agree with the core about them by construction.
3. **The deviations, exactly.** Where the ISA prescribes a trap, the model MUST
   halt with the code this tree assigns ([[ISA-DEV-001]], [[EXEC-HALT-003]])
   and MUST NOT implement any trap mechanism: `pc` holds the offending
   instruction, nothing architectural changes in that step ([[EXEC-HALT-002]]),
   and nothing follows the halt until reset. The model answers for this design,
   not for a privileged implementation of the ISA.
4. **Legible.** Each instruction and each halt condition MUST be implemented
   from the clause that owns it, citing the clause ID at the point of use, and
   MUST stay short enough to be checked against its clause by reading it. A
   model elaborate enough to need a model of its own has become a second
   design.

One property of a dataflow oracle deliberately does not transpose: the model
MUST compute each result as the low 32 bits of the mathematical result, because
that wrap **is** the semantics ([[EXEC-INT-001]]) rather than an implementation
width chosen for convenience.

## The comparable event stream {#VER-STREAM-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 depends-on=VER-MODEL-001,EXEC-CPI-001,EXEC-HALT-002 -->

The model's output — and the unit of [[VER-CONF-001]]'s comparison — MUST be an
ordered stream of exactly two event shapes:

```text ndf:normative
retire  (pc, x0..x31 after write-back, next pc)   one per retired instruction,
                                                  in program order  VER-CONF-001
halt    (pc of the offending instruction,         terminal: nothing follows it
         fault code of EXEC-HALT-003)             until reset       EXEC-HALT-001
```

The two streams MUST be compared event for event and MUST fail at the first
differing event. A comparator MUST NOT re-align, window, or resynchronise after
a mismatch: agreement resumed after a hidden divergence is how a second defect
goes unreported, and it is why a final-state-only comparison does not satisfy
[[VER-CONF-001]].

Two joins make the design's side of the comparison well defined. In program
order, event `n` is instruction `n`; and on this core, in time, event `n` is
also clock cycle `n` after the release of reset, because [[EXEC-CPI-001]]
retires exactly one instruction per cycle. A comparator MAY use either index
and MUST get the same answer — [[VER-CPI-001]] is the criterion that the two
indices agree.

A step bound on a run is a property of the harness, not of the architecture. A
run that reaches its bound without a halt MUST be reported as still running and
MUST NOT be counted as a pass over the missing tail of the stream.

`x0` MUST read zero in every event ([[CORE-RF-001]]).

## What the ports carry of the stream {#VER-OBS-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=VER-STREAM-001 depends-on=ARCH-PORT-001,EXEC-CPI-001,EXEC-HALT-002,MEM-IPORT-001 -->

[[VER-STREAM-001]] obliges five fields across its two event shapes, and the
core has no port that presents an event: [[ARCH-PORT-001]] carries a fetch
address, a data access and the halt flag with its code. A comparator of the
core's stream against the model's MUST read the core's events from those
ports as this table states, field by field, and MUST report a field the table
marks out of reach as not established, never as passing:

```text ndf:normative
join     ordered     event n of the core against event n of the model, every field the ports carry, from the first; the first difference ends it  VER-STREAM-001
retire   pc          model pc        imem_addr_o in the running cycle that retires the event, which is running cycle n (EXEC-CPI-001)
retire   x0..x31     model regs      out of reach: no port of ARCH-PORT-001 carries a register; a value reaches the data port only when an instruction stores it
retire   next pc     model next_pc   imem_addr_o in the running cycle after it
halt     pc          model pc        imem_addr_o in the last running cycle, the one that detects the halt; while halt_o is high it is a don't-care (EXEC-HALT-002)
halt     fault code  model fault     fault_o in the first cycle halt_o is high (EXEC-HALT-003)
```

A running cycle is one sampled with `rst_ni` high and `halt_o` low. Three
readings of the table:

- **The index is the cycle.** Event `n` is running cycle `n` because
  [[EXEC-CPI-001]] retires one instruction per clock; a core that stalled or
  retired twice would shift every later `pc` and fail the join at the first
  event it displaced, which is the outcome [[VER-CPI-001]] asks for.
- **The halt is read across two cycles.** The cycle that detects a halt
  retires nothing and still shows the offending `pc` on `imem_addr_o`; the
  code appears on `fault_o` at the edge that ends it ([[EXEC-HALT-002]]).
- **Registers are out of reach per event.** A program that stores its
  registers makes their values visible on `dmem_wdata_o`, and the
  `conform-*` legs compare every port in every cycle, stores included; that
  is a comparison of ports, not of [[VER-STREAM-001]]'s register field after
  every instruction, and this table does not count it as one. Reaching the
  field means a port that carries the write-back, which is a change to
  [[ARCH-PORT-001]] with clauses of its own.

`scripts/ndf2comparator.py` writes the comparator from this table, the
stream clause and the event types of [[VER-MODEL-001]]'s model.

## Programs arrive with their expected stream attached {#VER-CORPUS-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 depends-on=VER-MODEL-001,VER-STREAM-001,CORE-RF-003 -->

A corpus entry MUST be the triple (program, initial architectural state,
expected stream), with the expected stream produced by running
[[VER-MODEL-001]] over the program from that state. A program without its
expected stream is stimulus, not a test: it can drive the core, and nothing
referees what the core did with it.

The directed floor is [[VER-CONF-001]]'s coverage, restated as the generator's
obligation. For each of the 40 instructions: the boundary operands its
semantics turn on — zero, `0x7fffffff`, `0x80000000`, `0xffffffff`, shift
amounts 0 and 31, and operand pairs that differ between the signed and unsigned
interpretations for the compares — and `x0` as source and as destination of
every instruction that can name it. The corpus MUST also be able to place an
arbitrary 32-bit word in instruction memory: the encodings [[VER-ENC-001]]'s
field sweeps and [[VER-HALT-001]]'s illegal cases need are exactly the words an
assembler refuses to produce.

The floor, as the rows a corpus is measured against ([[D-0010]]). Each `floor`
row holds for every instruction of its groups and every value it lists: at
least one event of the corpus's expected streams, retired or halted, executes
that instruction with that operand. An operand is read off the event's
instruction word by [[VER-MODEL-001]]'s own decode — `rs1`, `rs2` and `rd` are
register numbers, `x[rs1]` and `x[rs2]` the register's value before the
instruction, `imm` the immediate [[ENC-IMM-001]] assembles, `[h:l]` a bit
slice — and `a~b` is a pair, `sign-split` where the signed and unsigned
readings of `a < b` disagree:

```text ndf:normative
corpus  (program, initial state, expected stream)        model VER-MODEL-001         VER-CORPUS-001
group   r-alu       ADD SUB SLL SLT SLTU XOR SRL SRA OR AND
group   i-alu       ADDI SLTI SLTIU XORI ORI ANDI
group   i-shift     SLLI SRLI SRAI
group   r-shift     SLL SRL SRA
group   r-compare   SLT SLTU
group   i-compare   SLTI SLTIU
group   branch      BEQ BNE BLT BGE BLTU BGEU
group   load        LB LH LW LBU LHU
group   store       SB SH SW
group   upper       LUI AUIPC
group   jal         JAL
group   jalr        JALR
group   system      FENCE ECALL EBREAK
floor   every                                    executed      any                                      ISA-SET-001
floor   r-alu                                    x[rs1]        0 0x7fffffff 0x80000000 0xffffffff       VER-CONF-001
floor   r-alu                                    x[rs2]        0 0x7fffffff 0x80000000 0xffffffff       VER-CONF-001
floor   i-alu                                    x[rs1]        0 0x7fffffff 0x80000000 0xffffffff       VER-CONF-001
floor   i-alu                                    imm           0 2047 -2048 -1                          VER-CONF-001
floor   r-shift                                  x[rs2][4:0]   0 31                                     VER-CONF-001
floor   i-shift                                  imm[4:0]      0 31                                     VER-CONF-001
floor   i-shift                                  x[rs1][31]    0 1                                      VER-CONF-001
floor   r-compare branch                         x[rs1]~x[rs2]  sign-split equal                        VER-CONF-001
floor   i-compare                                x[rs1]~imm    sign-split equal                         VER-CONF-001
floor   upper                                    imm           0 0x7ffff000 0x80000000 0xfffff000       VER-CONF-001
floor   r-alu i-alu i-shift load store branch jalr  rs1        0                                        VER-CONF-001
floor   r-alu store branch                       rs2           0                                        VER-CONF-001
floor   r-alu i-alu i-shift load upper jal jalr  rd            0                                        VER-CONF-001
floor   undecoded                                executed      any                                      VER-CORPUS-001
```

`every` is the union of the groups, and `undecoded` the words the model's
decode refuses, which only a corpus that places arbitrary words can reach.
`FENCE`, `ECALL` and `EBREAK` name no register: [[ENC-FENCE-001]]'s `rs1` and
`rd` are ignored, and the two `SYSTEM` words are fixed whole. Loads, stores,
branches and jumps take their boundary cases from [[VER-MEM-001]],
[[VER-ALIGN-001]] and [[VER-HALT-001]], which this floor does not restate.

Two disciplines follow from clauses elsewhere in this tree:

- **No read before write.** [[CORE-RF-003]] leaves `x1`–`x31` undefined at
  reset, so every register a program reads MUST be either written earlier in
  the program or stated in the entry's initial state — and the initial state
  MUST state all 32 registers explicitly, so that [[VER-RESET-001]]'s two-runs
  rule has something to vary.
- **Reproducible, with floors.** Regenerating the corpus from an unchanged tree
  MUST reproduce it exactly. Randomly generated programs MAY extend the
  directed floor; where they do, the generator MUST be named in the corpus
  source with its seed fixed there and its draw order stated, a failure MUST
  replay from the entry alone, and a run configured below a stated count MUST
  fail rather than report a reduced pass.

## The model checks itself {#VER-SELF-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=VER-MODEL-001,VER-STREAM-001,VER-CORPUS-001 -->

A test MUST establish the three contracts above without the core, because every
other criterion in this tree compares the core against the model: a model
derived from the core would make all of them pass, no test of the core can
catch that, and only a test of the model can.

1. **Independence** ([[VER-MODEL-001]]). Nothing the model imports resolves
   under an `rtl/` tree or a compiler frontend, and no constant in it was read
   from generated Verilog. Checked structurally, on the module itself.
2. **Totality** ([[VER-MODEL-001]]). Over the reserved encodings
   [[EXEC-ILL-001]] names, the neighbouring-extension encodings
   [[EXEC-DEC-001]] lists, and a large random sample of 32-bit words, every
   word either retires or halts with a code [[EXEC-HALT-003]] defines — the
   model itself never fails to answer.
3. **Encoding fidelity** ([[VER-MODEL-001]]). For each row of [[ENC-MAP-001]],
   a word assembled from the row's own fields decodes to that row; and for each
   immediate form, words with one instruction bit set at a time produce exactly
   the immediate bit [[ENC-IMM-001]] maps it to. The model's decode is checked
   against the tree's tables, never against its own output.
4. **Stream shape** ([[VER-STREAM-001]]). Every event carries `x0` = 0; a halt
   is terminal; and the same entry run twice gives identical streams.
5. **The undefined-register rule** ([[VER-CORPUS-001]], [[CORE-RF-003]]).
   Every corpus program, run through the model from two different initial
   register states that agree on the registers the entry's initial state names
   as live, gives streams identical in their `pc` sequence and in every
   register the program writes — a difference means the program depends on a
   value this specification does not define.
6. **Reproduction and floors** ([[VER-CORPUS-001]]). The corpus regenerates
   identically from an unchanged tree, and a run configured below a stated
   count raises rather than runs.

Criterion 1 is why this clause exists: it is the one property no comparison
against the core can establish, because it is a property of where the model
came from rather than of what it computes.
