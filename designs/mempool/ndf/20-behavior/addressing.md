# Behavior — the L1 address map

Word-level interleaving across all banks, and the hybrid scheme that carves one
sequential region per tile out of the bottom of it. The paper gives the
construction exactly; it does not give the size of the sequential regions
or where the SPM sits in the system's address space. This tree's answers are
`s = 6` ([[PRM-SEQ-001]], [[D-0012]]) and base `0x0000_0000`
([[SYS-BOOT-001]], [[D-0013]]).

Throughout, addresses are byte offsets from the SPM's base, and:

```text
b = log2(B)          bank-select bits per tile       4   (B = 16)
t = log2(G·T)        tile-select bits in the cluster 6   (64 tiles)
r = log2(bank words) row bits                        8   (1 KiB / 4 B)
s                    sequential-region row bits      PRM-SEQ-001
```

## One contiguous view for every core {#ADDR-VIEW-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#III-B origin-status=paraphrase refines=ICN-REACH-001 -->

The SPM MUST occupy one contiguous range of `2^(2+b+t+r)` bytes (1 MiB), and
every core MUST map every address in it to the same bank and row. The hybrid
scheme changes which bank an address names, never whether all cores agree on
it.

## Word-level interleaving {#ADDR-INT-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#III-B origin-status=paraphrase refines=ADDR-VIEW-001 -->

Outside the sequential regions an SPM offset `a` MUST decode as:

```text ndf:normative
a[1:0]                    byte within the 32-bit word
a[b+1:2]                  bank within the tile          (a[5:2])
a[b+t+1:b+2]              tile in the cluster           (a[11:6])
a[b+t+r+1:b+t+2]          row within the bank           (a[19:12])
```

so consecutive words fall in consecutive banks of one tile, then in the next
tile, across all 1024 banks before the row advances. One row across all banks
is one L1 line ([[DEF-LINE-001]]).

The tile field's split into group and tile-in-group is not stated. This tree
takes the upper `log2(G)` = 2 bits of it as the group, `a[11:10]`, and the lower
4 as the tile within the group, `a[9:6]` — an interpretation, recorded because
[[ICN-REM-001]]'s routing depends on it.

## The hybrid scheme {#ADDR-HYB-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#III-B origin-status=paraphrase refines=ADDR-VIEW-001 depends-on=PRM-SEQ-001 -->

The hybrid addressing scheme MUST always be enabled ([[D-0003]]). The first
`2^(t+s+b+2)` bytes of the SPM MUST form `2^t` **sequential regions**, one per
tile, each `2^(s+b+2)` contiguous bytes long, in tile order. An offset `a` below
that bound MUST be scrambled before the interleaved decode of
[[ADDR-INT-001]], as follows:

```text ndf:normative
unchanged    a[b+1:0]                      byte offset and bank within the tile
tile field   := a[b+1+s+t : b+2+s]         the t bits above the s bits
row[s-1:0]   := a[b+1+s : b+2]             the s bits move t places up
unchanged    a[top : b+2+s+t]              the rest of the row
```

Offsets at or above `2^(t+s+b+2)` MUST NOT be scrambled — they stay
interleaved. The paper describes the permutation in prose; the bit indices
above are this tree's transcription of it. It implements the scrambler as "a
wire crossing and a multiplexer"; that it MUST add no cycle to an access is
this tree's requirement, implied by [[ICN-LAT-001]]'s one-cycle local access.

Its effect: within a sequential region consecutive words still walk the tile's
16 banks, then the tile's next row, never leaving the tile.

## The scrambler is a bijection {#ADDR-BIJ-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ADDR-HYB-001 -->

The composed map from SPM offset to (tile, bank, row, byte) MUST be a bijection
over the whole 1 MiB for every legal `s` (`0 ≤ s < r`), so that no two offsets
alias and no word is unreachable. This follows from the construction; it is
stated because it is the property [[VER-ADDR-001]] checks.

## Private data lives in the local sequential region {#ADDR-USE-001}
<!-- ndf: kind=req level=should layer=L1 status=draft since=0.1 origin=tc23#III-B origin-status=paraphrase refines=ADDR-HYB-001 -->

The runtime SHOULD place each core's stack in its own tile's sequential region
and SHOULD provide allocator calls that return memory in a chosen tile's
sequential region ([[RT-BM-001]]). The paper's reason is measured: an
application with 25 % of its accesses to the stack gains up to 27 %
performance, unchanged, from the hybrid scheme ([[VER-HYB-001]]).
