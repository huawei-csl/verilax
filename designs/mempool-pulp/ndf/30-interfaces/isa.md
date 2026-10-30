# Interfaces — the instruction set (deltas)

Replaces one clause of the mempool tree's `30-interfaces/isa.md`.

## RV32IMAXpulpimg — inherited {#ISA-SET-001}
<!-- ndf: kind=info layer=L1 status=draft since=0.1 tracks=ndf://mempool/ISA-SET-001 -->

Inherited unchanged: this tree states it as `mempool:ISA-SET-001` does. It stands
here only so that the clauses replaced under it have a parent to refine.

## Xpulpimg {#ISA-XPULP-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=cv32e40p#custom-extensions origin-status=interpretation refines=ISA-SET-001 tracks=ndf://mempool/ISA-XPULP-001 -->

The cores MUST implement these CORE-V custom instructions on the IPU, with the
manual's encodings and semantics, and no others ([[D-0003]], interim on
[[Q-001]]). `rD`/`rs1`/`rs2`/`rs3` and the immediates sit where the manual
places them.

```text ndf:normative
group      mnemonics                                   opcode     funct3   funct7 / f2
loads      cv.l{b,bu,h,hu,w} rD, (rs1), Imm   rs1+=Imm  custom-0   000 100 001 101 010   —
           cv.l{b,bu,h,hu,w} rD, (rs1), rs2   rs1+=rs2  custom-1   011    000_0000 000_1000 000_0001 000_1001 000_0010
           cv.l{b,bu,h,hu,w} rD, rs2(rs1)               custom-1   011    000_0100 000_1100 000_0101 000_1101 000_0110
stores     cv.s{b,h,w} rs2, (rs1), Imm        rs1+=Imm  custom-1   000 001 010           —
           cv.s{b,h,w} rs2, (rs1), rs3        rs1+=rs3  custom-1   011    001_0000 001_0001 001_0010
           cv.s{b,h,w} rs2, rs3(rs1)                    custom-1   011    001_0100 001_0101 001_0110
MAC        cv.mac  rD += rs1*rs2                        custom-1   011    100_1000
           cv.msu  rD -= rs1*rs2                        custom-1   011    100_1001
16x16      cv.mul{s,hhs}[R]N, cv.mul{u,hhu}[R]N         custom-2   100 / 101      f2 00 01 10 11
           cv.mac{s,hhs}[R]N, cv.mac{u,hhu}[R]N         custom-2   110 / 111      f2 00 01 10 11
ALU        cv.abs cv.sle cv.sleu cv.min cv.minu         custom-1   011    010_1000 … 010_1100
           cv.max cv.maxu                               custom-1   011    010_1101 010_1110
           cv.exths cv.exthz cv.extbs cv.extbz          custom-1   011    011_0000 … 011_0011
           cv.clip cv.clipu cv.clipr cv.clipur          custom-1   011    011_1000 … 011_1011
```

A post-increment load whose `rD` is its `rs1` writes the loaded value, not the
incremented address — the manual's rule. A MAC counts as two operations
(`mempool:DEF-OP-001`). The 16 × 16 forms sum product, `rD` and the rounding
term exactly before the shift, signed or unsigned with the form; an encoding
in these opcodes the table does not list is illegal ([[D-0006]]).
