# NDF — AES-128 Encryption Accelerator

This folder is the **complete normative description** of a block-cipher
accelerator: one 128-bit plaintext block and one 128-bit key in, the AES
ciphertext block out eleven cycles later, one round per clock.

```text
ct = Cipher(pt, KeyExpansion(key))        FIPS-197, Nk = 4, Nb = 4, Nr = 10
```

There is no processor here, no bus, no mode of operation and no decryption. It
is the encryption half of AES at one key size, which is also the function the
most widely used open benchmark of this kind computes ([[D-0001]]).

## Authority — this tree *is* the design

As with [`../../rv32i/`](../../rv32i/ndf/README.md), there is no source design
document and no RTL behind this tree, and there is an external authority in
front of it:

1. **FIPS 197** — external and normative. It owns the cipher: the field, the
   S-box, the four transformations, the key expansion and the order they are
   applied in. A clause here MUST NOT redefine any of it. The tree restates what
   it uses in full, so an implementation can be built with the standard closed,
   and each restating clause carries `origin=fips-197#<section>`; a clause that
   drifts from the standard is a defect in the clause. The standard is cited,
   not copied into this repository ([[Q-003]]).
2. **This tree**, for everything the standard leaves to an implementation — the
   ports, the handshake, the latency, how many rounds a clock cycle holds, the
   clock.

Conformance is an equality, as it is for [`../../fir/`](../../fir/ndf/README.md):
for every key and every plaintext the observed ciphertext equals the one the
standard defines ([[CHR-SCOPE-002]]). The standard publishes worked examples,
which makes the oracle itself checkable against something this repository did
not write ([[VER-KAT-001]]).

## Layout

```text
ndf/
  ndf.yaml              manifest: ID prefixes, layers, sources, lint config
  NDF_changes.md        change log: one entry per landed change to this tree
  00-charter/           scope, goals, non-goals (CHR-*), glossary (DEF-*)
  10-architecture/
    datapath.md         ARCH-*   the round datapath, the key datapath, control
  20-behavior/
    cipher.md           AES-*, KEY-*   the cipher, restated from FIPS-197
  30-interfaces/
    block.md            IO-*     the block interface and its handshake
  40-constraints/       CON-*
  50-verification/
    acceptance.md       VER-*    what MUST be checked, one criterion per contract
    model.md            VER-*    the golden model that does the checking
  decisions/            D-* decision records (the "why")
  open/                 Q-* open questions and tracked holes
```

## Conventions

Identical to [`../../NDF.md`](../../NDF.md). `origin=fips-197#<section>` names a
section of the standard by its 2001 numbering; `derived-from=` is unused, because
the standard is not a file in this repository. **No groups.**

Lint this tree with:

```sh
scripts/ndf.py --design aes check
```

## Status

Baseline `spec-v0.1`, `status=draft` throughout. The golden model reproduces
the standard's worked examples and NIST's AESAVS known-answer vectors, and an
implementation written from the tree in pyCircuit 6
([`../hw/`](../hw/README.md)) equals it, port for port and cycle for cycle, on
every acceptance criterion's stimulus.

The user reviewed the tree's decisions on 2026-12-08: [[D-0001]] and [[D-0002]]
were confirmed, and [[D-0003]] was replaced by [[D-0004]], which adds a
handshake on the result. One thing is not settled, and it is an open question
rather than a number written with more confidence than it has:

- **the clock period** is `level=tbd` ([[CON-TIME-001]], [[Q-001]]). The
  implementation meets 660 ps in RVT, inside its noise floor ([`noise.yaml`](../noise.yaml)),
  and not the reference's 380 ps,
  and the flow builds against 660 ps ([[D-0005]]); the requirement waits for
  the reference measured the same way, and a choice of threshold flavour.

A second question arose while writing the verification harness: what a
request offered, or a result taken, in a reset cycle means ([[Q-004]]). No
stimulus asks it.

Three more came from regenerating the implementation from this tree alone
(2026-12-14, `../hw/regen/`): where the oracle and the AESAVS corpus live when a
regeneration's tests sit under the source root ([[Q-005]]), the corpus's digests,
which the tree says pin it and does not state ([[Q-006]]), and which eleven
cycles the reset criterion means ([[Q-007]]).

Two questions were closed in the same review. The ciphertext port is not gated
between results and shows the round states ([[IO-OUT-001]], [[Q-002]]); the
standard is cited, not copied ([[Q-003]]).

The tree makes **no security claim** beyond computing the cipher: no resistance
to timing, power or fault attacks is specified ([[CHR-SCOPE-003]]).
