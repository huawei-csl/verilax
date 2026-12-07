# Charter — AES-128 Encryption Accelerator

Intent, boundary, authority and goals. The cipher is FIPS-197's; everything else
is this tree's ([`../README.md`](../README.md), Authority).

## Cipher intent {#CHR-INTENT-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 origin=fips-197#5.1 origin-status=paraphrase -->

The block MUST compute, for one 128-bit key and one 128-bit plaintext block, the
ciphertext block the Advanced Encryption Standard defines for that pair:

```text ndf:normative
ct = Cipher(pt, KeyExpansion(key))      Nk = 4   key length, 32-bit words
                                        Nb = 4   block size, 32-bit words
                                        Nr = 10  rounds
```

([[AES-CIPHER-001]], [[KEY-EXP-001]]). It computes nothing else: one block, one
key, one direction ([[CHR-SCOPE-001]]).

## Block boundary {#CHR-SCOPE-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The block is one synchronous unit in one clock domain with one reset. Its whole
surface is one request (a key and a plaintext block) and one result (a
ciphertext block) ([[IO-SIG-001]]).

It MUST contain none of the following ([[D-0001]]):

- the inverse cipher — it does not decrypt;
- a key length other than 128 bits;
- a mode of operation — no chaining, no counter, no initialisation vector, no
  padding; each block is encrypted independently of every other;
- a stored key — the key arrives with every block and is not held between
  blocks ([[IO-IN-001]]);
- memory of any kind, a bus interface, or a configuration register;
- any state that persists across reset ([[ARCH-RESET-001]]).

## What conformance is measured against {#CHR-SCOPE-002}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The block has no programmer-visible architecture: no instructions, no
architectural registers, no memory model. What it conforms to is a function.

An implementation conforms when, for every request it accepts, the result it
presents equals `Cipher(pt, KeyExpansion(key))` for that request's key and
plaintext, results appear in the order requests were accepted, and each appears
exactly once, at the cycle [[AES-LAT-001]] names. That is a complete conformance
definition, and it is checkable by a golden model that transcribes the cipher
clauses ([[VER-MODEL-001]]).

FIPS 197 is the authority for the function and a clause here MUST NOT contradict
it. Where the design needs a fact neither the standard nor this tree states, the
fact is recorded as a question under `open/`, never assumed.

## No security claim beyond the function {#CHR-SCOPE-003}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

This tree specifies what the block computes and when. It MUST NOT be read as
specifying resistance to any attack on an implementation: no clause bounds what
timing, power consumption, electromagnetic emission, a fault or a port value
between results reveals about the key ([[Q-002]]).

Two properties that such resistance usually starts from do hold, as consequences
of other clauses and not as security requirements: the latency is the same for
every key and plaintext ([[AES-LAT-001]]), and no state survives reset
([[ARCH-RESET-001]]). Neither is evidence of the rest.

## Goals {#CHR-GOAL-001}
<!-- ndf: kind=arch level=should layer=L0 status=draft since=0.1 -->

The design SHOULD achieve:

1. Exactness with no exception: every one of the 2^256 requests yields the
   standard's ciphertext ([[AES-CIPHER-001]]).
2. A fixed latency and a fixed rate, both independent of the data: one result
   eleven cycles after its request, one request every eleven cycles
   ([[AES-LAT-001]], [[CON-RATE-001]]).
3. One round of hardware, used every cycle of a block: no round logic is
   instantiated twice and none idles while a block is in progress
   ([[ARCH-ROUND-001]], [[D-0002]]).
4. A result that can be compared, figure for figure, with the reference
   benchmark computing the same function in the same technology
   ([[CON-REF-001]]).
5. A defined state at every instant, including immediately after reset and when
   a request is offered while a block is in progress ([[ARCH-RESET-001]],
   [[IO-IN-001]]).
