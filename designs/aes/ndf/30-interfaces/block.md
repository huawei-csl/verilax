# The Block Interface

The complete signal surface: a request in, a result out. [[D-0003]] is why the
request side has a handshake and the result side does not.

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
ct         out  128   the ciphertext block, valid when out_valid is high
```

Eight signals, 388 bits. Byte order on the three 128-bit ports is
[[DEF-BLOCK-001]]'s.

## The request {#IO-IN-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 depends-on=DEF-REQ-001 -->

A request is accepted in exactly the cycles in which `in_valid` and `in_ready`
are both high, and `key` and `pt` MUST be read in that cycle and in no other.

`in_ready` MUST be high exactly when the block is idle, and MUST NOT depend on
`in_valid`, `key` or `pt`: it is a function of the block's own state alone. In
the cycle after a reset edge the block is idle and `in_ready` is high
([[ARCH-RESET-001]]).

The requester MAY raise and lower `in_valid` in any cycle and in any pattern. A
request offered while `in_ready` is low is not accepted, is not remembered, and
has no effect on the block in progress; `key` and `pt` MAY hold any value in any
cycle in which no request is accepted.

## The result {#IO-OUT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 depends-on=AES-LAT-001 -->

`out_valid` MUST be high in exactly the cycles that come `L` cycles after an
accepted request ([[AES-LAT-001]]), and `ct` MUST then carry that request's
ciphertext. The correspondence is one-to-one and order-preserving.

`ct` MAY hold any value in a cycle with `out_valid` low ([[Q-002]]).

## No back-pressure on the result {#IO-NOBP-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 -->

There is no `ready` for the result. The consumer MUST take `ct` in the cycle
`out_valid` is high; a result not taken in that cycle is lost, because the block
is idle in that cycle and a request accepted in it overwrites the state at its
end ([[ARCH-CTRL-001]], [[D-0003]]).

A consumer that needs to stall MUST do it on the request side, by withholding
`in_valid`: the block never produces a result that was not requested eleven
cycles earlier.
