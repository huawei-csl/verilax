# Architecture — one round per clock

The mechanism: a 128-bit state register, a 128-bit round-key register, one
round of combinational logic between them, and a counter. [[D-0002]] is why it
is this and not ten rounds unrolled or one S-box shared.

## Block structure {#ARCH-BLOCK-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=AES-CIPHER-001,KEY-EXP-001 -->

The block MUST consist of exactly these parts:

```text ndf:normative
state     register  128   the cipher state, one value per round  (ARCH-ROUND-001)
rkey      register  128   the round key last used                (ARCH-KEY-001)
round     register    4   the round the next clock edge computes (ARCH-CTRL-001)
out_valid register    1   a result is on `ct` and not yet taken   (ARCH-CTRL-001)
round function        1   SubBytes, ShiftRows, MixColumns, AddRoundKey, combinational
key step              1   one step of the key schedule, combinational
```

261 register bits and no other state. The round function and the key step are
each instantiated once ([[CHR-GOAL-001]], [[CON-RES-001]]).

## The round datapath {#ARCH-ROUND-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=AES-CIPHER-001 depends-on=ARCH-CTRL-001,ARCH-KEY-001 -->

`state` MUST be loaded at exactly these clock edges, with exactly these values:

```text ndf:normative
edge that accepts a request      state <= pt XOR key                     initial AddRoundKey
edge with round = j, j = 1..9    state <= MixColumns(ShiftRows(SubBytes(state))) XOR next_rkey
edge with round = 10             state <=            ShiftRows(SubBytes(state))  XOR next_rkey
any other edge                   state unchanged
```

`next_rkey` is round key `j`, computed in the same cycle from `rkey`
([[ARCH-KEY-001]]). After the edge with `round = j` the register holds the
standard's state at the end of round `j`, so after the edge with `round = 10` it
holds the ciphertext ([[AES-CIPHER-001]]). The initial key addition costs no
cycle of its own: it is the load.

The 16 S-boxes of SubBytes are 16 instances of one combinational function of 8
bits ([[AES-SBOX-001]]). How that function is built from gates is not specified
here: a table, a composite-field circuit and anything between them conform
alike, and the choice is left to the implementation and its synthesis.

## The key datapath {#ARCH-KEY-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=KEY-EXP-001 depends-on=ARCH-CTRL-001 -->

Round keys MUST be computed one per cycle, as they are used, and never stored as
a schedule:

```text ndf:normative
edge that accepts a request      rkey <= key                    round key 0
edge with round = j, j = 1..10   rkey <= next_rkey              round key j
any other edge                   rkey unchanged

next_rkey = KeyStep(rkey, j)     the four words w[4j] .. w[4j+3] from w[4j-4] .. w[4j-1]
```

`KeyStep` is [[KEY-EXP-001]]'s recurrence applied four times with `rkey` as the
previous four words: one RotWord, one SubWord (four S-boxes), one XOR with
`Rcon[j]` ([[KEY-RCON-001]]), and four word XORs in a chain. With the sixteen of
[[ARCH-ROUND-001]] the block has twenty S-boxes.

The key is read once, at acceptance. A change on the `key` port while the block
is busy has no effect on the block in progress ([[IO-IN-001]]).

## Control {#ARCH-CTRL-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=AES-LAT-001 -->

One 4-bit register, `round`, MUST be the whole of the control state:

```text ndf:normative
round = 0           idle; in_ready = NOT out_valid OR out_ready
round = 1 .. 10     busy; the next edge computes round `round`; in_ready low

edge that accepts a request      round <= 1
edge with round = 1 .. 9         round <= round + 1
edge with round = 10             round <= 0

edge with round = 10                       out_valid <= 1
edge with out_valid and out_ready high     out_valid <= 0
any other edge                             out_valid unchanged
```

`out_valid` is a register, set by the edge that computes the last round and
cleared by the edge at which the result is taken ([[IO-OUT-001]]). The two
never coincide: `out_valid` is high only with `round = 0`. While it is high and
`out_ready` is low nothing is accepted, so `state` is not loaded and `ct` holds
the result ([[IO-BP-001]]). In the cycle the result is taken `round = 0` and
`in_ready` is high, so the block accepts the next request while it hands over
the previous result: eleven cycles from one acceptance to the next when the
consumer does not stall ([[CON-RATE-001]]). `round` is this clause's own name
and is not a port.

## Reset {#ARCH-RESET-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 -->

While `rst` is high at a rising clock edge the block MUST enter its one reset
state: idle, `out_valid` low, and `state` and `rkey` all zero. A block in
progress is abandoned and produces no result. One cycle of `rst` is sufficient,
and nothing computed before the reset is observable after it.

Clearing `state` and `rkey` is not needed for the function — both are loaded
before they are read. It is required so that no key or plaintext material
outlives a reset ([[CHR-SCOPE-003]]).
