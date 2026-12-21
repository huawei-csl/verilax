# Verification — acceptance criteria

What MUST be checked before an implementation is called conformant, one
criterion per contract. [[VER-MODEL-001]] is the oracle all of them rest on.

## The oracle against the standard's own examples {#VER-KAT-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=AES-CIPHER-001,KEY-EXP-001,KEY-RCON-001,AES-STATE-001,VER-MODEL-001 -->

Before it judges anything, the oracle MUST itself reproduce:

1. both worked examples of [[AES-CIPHER-001]], ciphertext for ciphertext;
2. the round states of the standard's Appendix C.1, all eleven
   ([[VER-MODEL-002]]);
3. `w[43]` of [[KEY-EXP-001]];
4. the NIST AESAVS known-answer vectors for a 128-bit key in encryption — the
   GFSbox, KeySbox, VarTxt and VarKey sets.

The corpus of item 4 is a transcription of the four sets' encryption vectors,
pinned by the digest of the archive NIST publishes and of each file read from
it (`designs/aes/tests/data/aesavs_ecb128.tsv`).

## The S-box {#VER-SBOX-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=AES-SBOX-001,AES-GF-001 -->

The S-box computed from its definition MUST be checked exhaustively, all 256
inputs: it is a permutation, it has no fixed point and no opposite fixed point
(`S(a) != a` and `S(a) != NOT a` for every `a`), and it takes the three values
[[AES-SBOX-001]] states.

## Golden-model equivalence {#VER-GOLD-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=AES-CIPHER-001,AES-SUB-001,AES-SHIFT-001,AES-MIX-001,AES-ARK-001,CHR-SCOPE-002 depends-on=VER-MODEL-001 -->

For every request in the stimulus set, the implementation's `ct` in its
`out_valid` cycle MUST equal `golden(key, pt)`. The set MUST contain at least:

```text ndf:normative
the vectors of VER-KAT-001                       every one
all-zero and all-one key and plaintext           the four combinations
one-hot plaintext under a fixed key              128 requests
one-hot key under a fixed plaintext              128 requests
pseudo-random key and plaintext                  at least 10 000 requests, seed fixed in the source
```

The one-hot sets exercise every input bit alone; the random set is what finds an
error in a single S-box output bit, which changes about half of all ciphertexts.

## Latency, order and rate {#VER-STREAM-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=AES-LAT-001,IO-OUT-001,IO-IN-001,IO-BP-001,CON-RATE-001 depends-on=ARCH-CTRL-001 -->

Over a run of at least 1 000 requests the check MUST observe every port every
cycle and establish that:

1. with `out_ready` held high, `out_valid` is high in exactly the cycles 11
   after an acceptance, and in no other;
2. `in_ready` is low in the ten cycles after an acceptance, and equals
   `NOT out_valid OR out_ready` in every other cycle;
3. with `in_valid` and `out_ready` held high, acceptances are exactly 11 cycles
   apart;
4. with `in_valid` raised in a pseudo-random pattern, including during busy
   cycles with `key` and `pt` changing, every result is the golden result of the
   request that was accepted, and requests offered while busy leave no trace;
5. with `out_ready` driven in a pseudo-random pattern, independently of
   `out_valid`, and separately held low for at least 100 cycles over a result:
   `out_valid` rises 11 cycles after the acceptance and stays high, with `ct`
   unchanged, up to and including the first cycle with `out_ready` high; no
   request is accepted while a result waits; and the results taken are the
   golden results of the accepted requests, each exactly once, in order.

## Reset {#VER-RESET-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=ARCH-RESET-001,IO-SIG-001 -->

Reset MUST be applied in each of the eleven cycles of a block in progress, in
separate runs. In every run: `out_valid` is low in the cycle after the reset edge, whatever `out_ready` was,
and stays low until a request accepted after the reset completes, `in_ready` is high in the cycle after the reset edge,
and the first result after reset is the golden result of the first request
accepted after it. The port list MUST be compared with [[IO-SIG-001]] name for
name and width for width.

## Structure {#VER-RES-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=CON-RES-001,ARCH-ROUND-001 depends-on=ARCH-BLOCK-001,ARCH-KEY-001,VER-MODEL-002 -->

The register count of the elaborated design MUST be compared with
[[CON-RES-001]], and the round states observed at the `state` register in the
eleven cycles after an acceptance MUST equal [[VER-MODEL-002]]'s for at least
the vectors of [[VER-KAT-001]]. The second half is what distinguishes one round
per clock from any other mechanism with the same ports and latency.

## Coverage note {#VER-COV-001}
<!-- ndf: kind=info level=may layer=L3 status=draft since=0.1 -->

No criterion here checks [[CON-TIME-001]], which states no number yet
([[Q-001]]), [[CON-TECH-001]] or [[CON-REF-001]], which are met by a flow run
and a report and not by a test. No criterion checks [[CHR-SCOPE-003]]: it
disclaims a property and there is nothing to observe.
