# Behavior — SPM banks and their controllers

1024 banks of 1 KiB. Each bank's controller also executes the RISC-V atomics,
so a read-modify-write never crosses the interconnect twice.

## The bank {#BANK-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#III origin-status=paraphrase refines=ADDR-VIEW-001 -->

Each bank MUST be a single-port SRAM of 256 words × 32 bits (1 KiB) with byte
write enables, accepting one read or write per cycle and returning read data in
time for the one-cycle local access of [[ICN-LAT-001]]. There MUST be `B` = 16
per tile and 1024 in the cluster ([[ARCH-HIER-001]]).

Byte enables are this tree's: the paper does not mention them, and RV32I's
`sb` and `sh` need them ([[ISA-SET-001]]).

## Atomic memory operations {#BANK-AMO-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#VII-B origin-status=paraphrase refines=SYNC-MM-001 depends-on=ISA-SET-001 -->

Each bank controller MUST contain a small ALU that executes the `A`
extension's word AMOs — `amoswap`, `amoadd`, `amoand`, `amoor`, `amoxor`,
`amomax[u]`, `amomin[u]` on 32-bit words — as one indivisible read-modify-write
at the bank, returning the old value to the requester. Because every access to
a word goes through its one bank, this makes each AMO atomic with respect to
every core with no further mechanism.

The `aq` and `rl` bits' ordering is the core's to honor, not the bank's
([[SYNC-MM-001]]).

## Load-reserved / store-conditional {#BANK-LRSC-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#VII-B origin-status=paraphrase refines=SYNC-MM-001 -->

Each bank controller MUST contain a **reservation register**. An `lr.w` MUST
place a reservation for its address there; the reservation MUST stay valid
until the reserved location changes; an `sc.w` MUST succeed — write, and return
0 — only if a valid reservation for its address is held for it, and MUST
otherwise fail without writing.

How many reservations a controller holds, and whether a reservation records
which core placed it, the paper does not state: "a reservation register where
an LR can place a reservation for an address" reads as one. With one register
and no owner, a second core's `lr.w` to the same bank would replace the first's
and a first `sc.w` could succeed on the second's reservation. This tree's
register therefore records its owner ([[D-0016]], closing [[Q-009]]):

```text ndf:normative
register   one per bank: {valid, address, owner = the placing core's global ID}
lr.w       replaces it with its own address and ID
write      a store, an AMO or a successful sc.w to the reserved word clears it
sc.w       succeeds only if valid, for its address, and owned by it;
           the owner's sc.w clears it, success or not
```

The cost is the `A` extension's forward-progress guarantee under contention,
a declared deviation ([[ISA-DEV-001]] item 5).
