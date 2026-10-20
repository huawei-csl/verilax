"""Width helper for signed arithmetic that must never lose a bit.

`pyc.add`, `pyc.sub` and `pyc.mul` return one operand's width and never widen,
so every widening in this design is written out. FIR-EXACT-001 forbids a
discarded bit anywhere between `x_data` and `y_data`, which makes "widen, then
operate" the only legal order here — there is no wrapping arithmetic in this block at all,
and therefore no `wrap()`.

`.sext(w)` on a signal that is already `w` bits wide emits a degenerate
`pyc.sext iN -> iN`; equal width is the common case (a 32-bit accumulator fed by
a 32-bit neighbour under PRM-ACCW-001's uniform default), so `sext_to` returns
it untouched rather than claiming an extension that is not there.

Written by `scripts/ndf2rtl.py` from `designs/fir10ghz/ndf/`, in one round against
that script's five-gate acceptance test (TODO #63). Committed source, not a
build artifact: nothing in the flow regenerates this file, `designs/fir10ghz/build/`
is where generated files go, and it is read, reviewed and edited exactly as if a
person had typed it — which for its purposes is what happened. Re-running the
generator does not reproduce it byte for byte; what reproduces is the verdict,
and `scripts/flow.sh --design fir10ghz impl-gate` is the stage that re-measures it.
"""

from __future__ import annotations

from pycircuit import wire_of


def sext_to(sig, width: int):
    """Return `sig` sign-extended to `width` bits.

    Narrower than the value raises: a truncation in this design would be a lost
    bit, which FIR-EXACT-001 forbids, so this surfaces the caller's bug rather
    than quietly changing what the hardware computes.
    """
    have = wire_of(sig).width
    if have < width:
        return sig.sext(width)
    if have > width:
        raise ValueError(
            f"sext_to() cannot narrow: value is {have} bits but {width} was asked for; "
            "FIR-EXACT-001 forbids discarding a bit anywhere in this block"
        )
    return sig
