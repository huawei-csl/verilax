# The Block Interface

The complete signal surface: a request in, a result out. [[D-0004]] is why both
sides have a handshake.

## Signal list {#IO-SIG-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 -->

The block MUST present exactly these signals, and no others:

```text ndf:normative
clk        in     1   rising-edge clock; every signal below is synchronous to it
rst        in     1   synchronous reset, active high; one cycle is sufficient

in_valid   in     1   a request is offered in this cycle
in_ready   out    1   the block accepts a request offered in this cycle
key        in   128   the cipher key, read when the request is accepted
pt         in   128   the plaintext block, read when the request is accepted

out_valid  out    1   a result is presented in this cycle
out_ready  in     1   the consumer takes a result presented in this cycle
ct         out  128   the ciphertext block, valid when out_valid is high
```

Nine signals, 389 bits. Byte order on the three 128-bit ports is
[[DEF-BLOCK-001]]'s.

## The request {#IO-IN-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 depends-on=DEF-REQ-001 -->

A request is accepted in exactly the cycles in which `in_valid` and `in_ready`
are both high, and `key` and `pt` MUST be read in that cycle and in no other.

`in_ready` MUST be high exactly when the block is idle and holds no result that
is not being taken in this cycle:

```text ndf:normative
in_ready = idle AND (NOT out_valid OR out_ready)
```

It MUST NOT depend on `in_valid`, `key` or `pt`. It does depend on `out_ready`,
combinationally, and on nothing else outside the block's own state
([[IO-BP-001]]). In the cycle after a reset edge the block is idle with no
result and `in_ready` is high ([[ARCH-RESET-001]]).

The requester MAY raise and lower `in_valid` in any cycle and in any pattern. A
request offered while `in_ready` is low is not accepted, is not remembered, and
has no effect on the block in progress; `key` and `pt` MAY hold any value in any
cycle in which no request is accepted.

## The result {#IO-OUT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 depends-on=AES-LAT-001 -->

`out_valid` MUST rise in the cycle that comes `L` cycles after an accepted
request ([[AES-LAT-001]]) and MUST stay high up to and including the first cycle
in which `out_ready` is high; the result is taken in that cycle and `out_valid`
is low in the next. `ct` MUST carry that request's ciphertext, unchanged, in
every cycle of that span. The correspondence between accepted requests and taken
results is one-to-one and order-preserving.

`out_valid` MUST NOT depend on `out_ready`. `ct` MAY hold any value in a cycle
with `out_valid` low, and with the mechanism of [[ARCH-ROUND-001]] it shows the
round states ([[Q-002]], closed on that reading).

## Back-pressure on the result {#IO-BP-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 depends-on=IO-OUT-001,IO-IN-001 -->

The consumer MAY hold `out_ready` low for any number of cycles, in any pattern,
and MUST NOT be required to look at `out_valid` to drive it. While a result is
presented and not taken the block MUST hold it and MUST NOT accept a request:
no result is ever lost or overwritten.

A result taken in a cycle frees the block in that same cycle, so a request
offered in it is accepted. With `out_ready` held high the block therefore
behaves exactly as one with no `out_ready` at all, and [[CON-RATE-001]] is
unchanged; every cycle a result waits is a cycle added to the distance to the
next acceptance. Holding the result costs no register: `ct` is the state
register, which is loaded only by an acceptance ([[ARCH-CTRL-001]], [[D-0004]]).

## No back-pressure on the result {#IO-NOBP-001}
<!-- ndf: kind=req level=must layer=L1 status=superseded-by=IO-BP-001 since=0.1 refines=CHR-SCOPE-001 -->

> Superseded by [[IO-BP-001]] on 2026-12-08 ([[D-0004]]). The text below is the
> clause as it stood and is kept for the record; [[IO-BP-001]] is what binds.

There is no `ready` for the result. The consumer MUST take `ct` in the cycle
`out_valid` is high; a result not taken in that cycle is lost, because the block
is idle in that cycle and a request accepted in it overwrites the state at its
end ([[ARCH-CTRL-001]], [[D-0003]]).

A consumer that needs to stall MUST do it on the request side, by withholding
`in_valid`: the block never produces a result that was not requested eleven
cycles earlier.
