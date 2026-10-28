"""6-Tap Fixed-Point Systolic FIR — top level, ARCH-BLOCK-001.

    y[n] = SUM over k = 0..5 of c[k] * x[n-k],   x[m] = 0 for m < 0

in exact integer arithmetic over signed 8-bit samples and coefficients
(CHR-INTENT-001, FIR-TF-001, FIR-EXACT-001), one sample accepted per clock
cycle indefinitely (FIR-RATE-001), result available `LATENCY` = 6 cycles later
(FIR-LAT-001, D-0015, D-0017, D-0021: the sample is registered at the boundary,
in every cell, and its valid bit here).

ARCH-BLOCK-001 says the block MUST consist of exactly five things, and this
file is those five:

  1. a chain of six identical `mac_cell`s (ARCH-CHAIN-001, MAC-CELL-001), each
     holding its partial sum as a carry-save (sum, carry) pair (D-0014) and
     cutting its tree twice with stage registers (D-0015, D-0017);
  2. the net that presents `x_data` to all six of them in the same cycle — the
     one non-local wire in the block, and the price of the transposed form
     (DEF-TRANSPOSED-001, D-0001);
  3. the valid pipeline, five 1-bit registers `v1 -> v2 -> v3 -> v4 ->
     y_valid` delaying `x_valid` by five cycles; `v1` goes to every cell,
     which registers its own copy of `v2` as its accumulator enable (D-0019);
  4. the one carry-propagate adder in the block, `s[0] + k[0]`, which resolves
     cell 0's pair in two stages (D-0017): the low half and its carry out in
     one cycle, registered with the pair's high halves, and the high half with
     that carry in the next — the only place a carry runs further than a bit;
  5. the `W`-bit output register behind it, which is `y_data`, sign-extended.

Cycle by cycle, a sample accepted in cycle `t`: its product is formed and
reduced to four rows in every cell's first stage register in `t`, to two rows
in the second in `t+1`; added into the pairs in `t+2` under `v2`; the low half
of cell 0's pair resolved in `t+3`, the high half into the output register in
`t+4`; and on `y_data`, with `y_valid` high, in `t+5`.

There is no state machine, no counter, no arbiter and no queue, which is what
makes FIR-RATE-001 unconditional: a block with nothing to arbitrate has no
condition under which it could stall, so it carries no flow control at all
(IO-NOBP-001, D-0002).

Partial sums travel from cell 5 towards cell 0 and cell 0's accumulator is the
result, so the loop below runs `k = 5 … 0` and threads three signals down it:
the pair `(s[k+1], k[k+1])` and the coefficient `c[k+1]`. Cell 5's upstream
operands are the port `c_in` and a pair of constant zeros (MAC-REC-001 line 1).

Written by `scripts/ndf2rtl.py` from `designs/fir10ghz/ndf/`, in one round against
that script's five-gate acceptance test (TODO #63). Committed source, not a
build artifact: nothing in the flow regenerates this file, `designs/fir10ghz/build/`
is where generated files go, and it is read, reviewed and edited exactly as if a
person had typed it — which for its purposes is what happened. Re-running the
generator does not reproduce it byte for byte; what reproduces is the verdict,
and `scripts/flow.sh --design fir10ghz impl-gate` is the stage that re-measures it.
"""

from __future__ import annotations

import sys

from pycircuit import (
    CycleAwareCircuit,
    CycleAwareDomain,
    cas,
    cat,
    compile_cycle_aware,
    wire_of,
)

from fir_params import (
    LATENCY,
    ACC_MINIMUM,
    ACC_MODE_DEFAULT,
    ACC_TAPERED,
    ACC_UNIFORM,
    COEF_W,
    N_TAPS,
    RESULT_W,
    SAMPLE_W,
    acc_widths,
    ADDER_CHUNKS,
    ADDER_STAGES,
    PRODUCT_STAGES,
    adder_chunks,
    adder_cuts,
)
from mac_cell import bit_reg, booth_encode, mac_cell
from widths import sext_to


_CELL_MODULES: dict = {}


def _cell_module(acc_w: int, coef_w: int, sample_w: int):
    """The one `mac_cell` specialisation a build asks for.

    pyCircuit keys its hierarchical module cache on the callable and its kwargs
    but names the emitted module from `__pycircuit_name__` alone. Every cell
    takes the same width since D-0014, so a build has exactly one shape and the
    module is `mac_cell`, instantiated six times — identical down to the width,
    which the tapered option (2026-09-18 to 2026-10-05) had given up.
    """
    key = (acc_w, coef_w, sample_w)
    if key not in _CELL_MODULES:
        def cell(m, domain, *, inputs=None, prefix="mac_cell"):
            return mac_cell(m, domain, inputs=inputs, acc_w=acc_w,
                            coef_w=coef_w, sample_w=sample_w, prefix=prefix)
        cell.__pycircuit_name__ = "mac_cell"
        _CELL_MODULES[key] = cell
    return _CELL_MODULES[key]


def _in(io, key, m, domain, prefix, width):
    """Top-level port, or the parent's signal when this module is composed.

    `prefix` is empty at the top so the ports are the eight names IO-SIG-001
    lists verbatim — `x_valid`, `x_data`, `y_valid`, `y_data`, `c_shift`,
    `c_in`, plus the `clk`/`rst` pair pyCircuit adds for the clock domain. That
    clause says the block MUST present exactly these signals and no others, so
    a `dv_`-style prefix would put it out of conformance.
    """
    if io is not None and key in io:
        return io[key]
    name = f"{prefix}_{key}" if prefix else key
    return cas(domain, m.input(name, width=width), cycle=0)


def fir6_top(
    m: CycleAwareCircuit,
    domain: CycleAwareDomain,
    *,
    inputs: dict | None = None,
    taps: int = N_TAPS,               # PRM-TAPS-001: N, default=6
    sample_w: int = SAMPLE_W,         # PRM-WIDTH-001: Wx, default=8
    coef_w: int = COEF_W,             # PRM-WIDTH-001: Wc, default=8
    result_w: int = RESULT_W,         # IO-SIG-001: y_data is 32 bits (D-0004)
    acc_mode: str = ACC_MODE_DEFAULT,  # PRM-ACCW-001: W, default=18 (minimum)
    prefix: str = "",
) -> dict:
    if acc_mode == ACC_TAPERED:
        raise ValueError(
            "PRM-ACCW-001: tapered accumulators are not buildable since D-0014 — "
            "a carry-save pair cannot be sign-extended half by half")
    acc_w = acc_widths(acc_mode, taps=taps, sample_w=sample_w, coef_w=coef_w)[0]

    # ── The signal surface, IO-SIG-001 ───────────────────────────────
    x_valid = _in(inputs, "x_valid", m, domain, prefix, 1)
    x_data  = _in(inputs, "x_data",  m, domain, prefix, sample_w)
    c_shift = _in(inputs, "c_shift", m, domain, prefix, 1)
    c_in    = _in(inputs, "c_in",    m, domain, prefix, coef_w)

    # ── 3, first stages. v2: x_valid two cycles late, the accumulator enable ──
    # Since D-0019 each cell registers its own copy of `v2` from `v1`: one `v2`
    # driving all six pairs' 199 enable muxes was what bound I2 below 182 ps.
    # FIR-ADV-001: the chain's state moves once per accepted sample, two
    # cycles after it is accepted — when its rows sit in the second stage
    # registers (D-0017). Reset-low, so a sample in flight at a reset is never
    # accumulated (FIR-RESET-001).
    def _valid(name):
        return domain.signal(width=1, reset_value=0,
                             name=f"{prefix}_{name}" if prefix else name)

    # ── 0. The sample input, registered (D-0021) ──────────────────────
    # Since D-0020 the input delay is measured from the clock as this block's
    # registers see it, so `x_data` has no insertion credit left to spend on the
    # broadcast and two 3:2 layers behind the port (I4a, -15.39 ps at 181.8 ps).
    # The sample is registered at the boundary, one cycle: in every cell, which
    # holds its own `sample_reg` (MAC-CELL-001), so the broadcast net now ends
    # at six registers rather than at 48 partial-product gates; and its valid
    # bit here, `x_valid_q`. The block is the one before it, one cycle later.
    # `c_in` and `c_shift` stay direct: the coefficient register is read by the
    # product in the cycle after a sample is accepted, and the one shift that
    # cycle could see is the one IO-COEF-003 forbids. Reset-low like every valid
    # bit (FIR-RESET-001).
    x_valid_q = _valid("x_valid_q")
    x_valid_q <<= x_valid

    # D-0031: one valid bit per product stage behind `x_valid_q`; the last is
    # cell 5's `acc_v`, so cell 5's enable is high in the cycle its stage B loads.
    v_prev = x_valid_q
    for i in range(1, PRODUCT_STAGES + 1):
        v = _valid(f"v{i}")
        v <<= v_prev
        v_prev = v

    # ── 1 + 2. The chain, and the broadcast net that feeds it ────────
    # `x_data` and `v1` go to every cell unchanged and in the same cycle —
    # that is the broadcast of ARCH-CHAIN-001, fan-out `taps`, written here as
    # the same two signals appearing in every call rather than as a wire this
    # file has to name.
    #
    # Cell 5 has no upstream cell, so its pair is two constant zeros
    # (MAC-REC-001 line 1). Feeding literal zeros keeps the six cells one
    # module, and synthesis folds the two dead rows out of cell 5's tree for
    # free.
    zero = cas(domain, m.const(0, width=acc_w), cycle=0)
    s_up, k_up = zero, zero
    # D-0031: the sample and the enable enter at cell 5 and travel down the
    # chain one cell a cycle, through each cell's own registers of them.
    x_up, en_up = x_data, v_prev
    # D-0023: a coefficient is Booth-encoded once, where it enters the chain,
    # and travels encoded; cell 5's c_in is the encoded c_in port.
    c_up = booth_encode(m, domain, c_in, coef_w)
    cell_module = _cell_module(acc_w, coef_w, sample_w)

    for k in reversed(range(taps)):
        cell = domain.call(
            cell_module,
            inputs={
                "x_data":  x_up,
                "acc_v":   en_up,
                "c_in":    c_up,
                "c_shift": c_shift,
                "s_up":    s_up,
                "k_up":    k_up,
            },
            prefix=f"{prefix}_cell{k}" if prefix else f"cell{k}",
        )
        # DEF-CELL-001: cell k reads the partial sum of cell k+1, and
        # IO-COEF-001 shifts c[k] <- c[k+1]. Both edges run cell k+1 -> cell k,
        # so one loop carries both.
        s_up, k_up, c_up = cell["s"], cell["k"], cell["c"]
        x_up, en_up = cell["x"], cell["en"]

    # ── 3, the rest. y_valid: x_valid delayed by five cycles, nothing more ──
    # FIR-LAT-001. No enable and no condition: `y_valid` is high in exactly the
    # cycles that come LATENCY after an accepted sample (IO-RES-001), with no
    # variation and no warm-up. The pipeline free-runs, so a result in flight
    # arrives whatever the input does meanwhile; reset-low, so reset discards
    # the samples in flight (FIR-RESET-001, D-0015).
    # Since D-0031 the count runs through the chain: cell 0's enable is high in
    # the cycle before its pair loads, edge 4 + taps; then the output adder's two
    # stages and the output register.
    # Cell 0's enable is high in the cycle before its pair loads; one bit for
    # that load, then one for each adder stage.
    v_prev = en_up
    for i in range(ADDER_STAGES + 1):
        v = _valid("y_valid_q" if i == ADDER_STAGES else f"v_o{i}")
        v <<= v_prev
        v_prev = v
    y_valid = v_prev
    assert LATENCY == 1 + PRODUCT_STAGES + 1 + taps + ADDER_STAGES, (
        "FIR-LAT-001: x_valid_q, one valid bit a product stage, one enable a cell "
        "(cell 0's one stage after its stage A), one valid bit an adder stage")

    # ── 4 + 5. The result ────────────────────────────────────────────
    # Cell 0's partial sum r[0] = s[0] + k[0], resolved by the one
    # carry-propagate adder in the block into the output register, which
    # loads every cycle — a pipeline stage, not a buffer (IO-NOBP-001). At
    # 250 ps the adder cannot reach the port with the output delay on it, so
    # the port is driven from a register (D-0015). At 100 ps the 18-bit carry
    # chain was 156 ps by itself (I1), so the adder runs in two stages
    # (D-0017): the low `lo = W // 2` bits and their carry out into `oa_*`
    # registers, then the high bits with that carry into the output register.
    # Since D-0019 it is a conditional-sum adder cut between its two levels:
    # the first stage adds three chunks side by side -- the low one, and both
    # possible sums of the mid and high ones, without and with a carry in --
    # and the second stage is only the carries choosing among them. Every `oa_*` register loads every cycle
    # and is read only through the output register, whose value is read only
    # under `y_valid`. The add is modulo 2^W and exact, because r[0] fits W
    # signed bits (FIR-RANGE-001, PRM-ACCW-001); `y_data` is the register
    # sign-extended to 32 bits, combinationally — D-0004's reading of the
    # surplus. Under the 32-bit explore point the extension is a no-op. None
    # of these registers has a reset since D-0028: each is read only under
    # `y_valid`, which reset clears (ARCH-RESET-001).
    def _reg(name, width):
        return domain.signal(width=width, no_reset=True,
                             name=f"{prefix}_{name}" if prefix else name)

    # Four chunks since D-0022, low first: 5 / 4 / 4 / 5 at W = 18; since
    # D-0031 `ADDER_CHUNKS` of them (3 bits each at W = 18), and the carries'
    # select chain cut into `ADDER_STAGES - 1` stages (`adder_cuts`).
    widths = adder_chunks(acc_w, ADDER_CHUNKS)
    lsbs = [sum(widths[:i]) for i in range(len(widths))]
    one = cas(domain, m.const(1, width=1), cycle=0)

    def _chunk(lsb, width):
        return s_up.slice(lsb=lsb, width=width), k_up.slice(lsb=lsb, width=width)

    def _plus_one(a, b, width):
        # a + b + 1 as ONE two-operand add, the 1 as carry-in: {a, 1} + {b, 1}
        # = 2 (a + b + 1), bits [width:1] -- not a 3:2 layer in front of one.
        return (cat(a, one) + cat(b, one)).slice(lsb=1, width=width)

    # Stage 1: the low chunk's sum and carry out, and every other chunk's two
    # candidate sums -- without and with a carry in -- the middle ones with
    # their carry outs, the high one modulo its width (r[0]'s carry out is
    # dropped). Every add is a chunk wide, side by side.
    w0 = widths[0]
    sl, kl = _chunk(0, w0)
    low = sl.zext(w0 + 1) + kl.zext(w0 + 1)
    oa_lo, oa_c = _reg("oa_lo", w0), _reg("oa_c", 1)
    oa_lo <<= low.slice(lsb=0, width=w0)
    oa_c <<= low.slice(lsb=w0, width=1)
    cands = []
    last = len(widths) - 1
    for i in range(1, len(widths)):
        w, lsb = widths[i], lsbs[i]
        sx, kx = _chunk(lsb, w)
        ww = w if i == last else w + 1            # the middle chunks keep their carry out
        tag = "h" if i == last else f"m{i}"
        r0, r1 = _reg(f"oa_{tag}0", ww), _reg(f"oa_{tag}1", ww)
        if i == last:
            r0 <<= sx + kx
            r1 <<= _plus_one(sx, kx, w)
        else:
            r0 <<= sx.zext(ww) + kx.zext(ww)
            r1 <<= _plus_one(sx.zext(ww), kx.zext(ww), ww)
        cands.append((w, ww, r0, r1))

    # Then the selects: the low carry picks the first middle chunk and its carry
    # out, that carry the next, and the last the high chunk -- one 2:1 mux level
    # a chunk, no carry chain. Since D-0031 the chain is cut into stages of
    # `adder_cuts` levels each: at a cut, the carry, the bits resolved so far
    # and the candidates not yet chosen are registered.
    cuts = adder_cuts(len(cands), ADDER_STAGES - 1)
    carry, resolved, rw = oa_c, oa_lo, w0
    for stage, levels in enumerate(cuts):
        for _ in range(levels):
            w, ww, r0, r1 = cands.pop(0)
            sel = carry.select(r1, r0)
            if not cands:
                resolved = cat(sel, resolved)
            else:
                resolved = cat(sel.slice(lsb=0, width=w), resolved)
                carry = sel.slice(lsb=w, width=1)
            rw += w
        if stage == len(cuts) - 1:
            break
        rr = _reg(f"oc{stage}_lo", rw)
        rr <<= resolved
        rc = _reg(f"oc{stage}_c", 1)
        rc <<= carry
        nxt = []
        for j, (w, ww, r0, r1) in enumerate(cands):
            q0, q1 = _reg(f"oc{stage}_{j}0", ww), _reg(f"oc{stage}_{j}1", ww)
            q0 <<= r0
            q1 <<= r1
            nxt.append((w, ww, q0, q1))
        cands, carry, resolved = nxt, rc, rr
    total = resolved
    y_q = _reg("y_q", acc_w)
    y_q <<= total
    # D-0031: the sign extension from copies of the sign bit, five ports each at
    # most. One flip-flop's sign driving 15 ports through one inverter missed the
    # output delay at 115 ps.
    ext = result_w - acc_w
    if ext <= 0:
        y_data = sext_to(y_q, result_w)
    else:
        sign_d = total.slice(lsb=acc_w - 1, width=1)
        bits = []
        for g in range((ext + 4) // 5):
            copy = domain.call(bit_reg, inputs={"d": sign_d},
                               prefix=f"{prefix}_ysign{g}" if prefix else f"ysign{g}")["q"]
            bits += [copy] * min(5, ext - 5 * g)
        y_data = cat(*reversed(bits), y_q)

    outs = {"y_valid": y_valid, "y_data": y_data}

    if inputs is None:
        for key, value in outs.items():
            m.output(f"{prefix}_{key}" if prefix else key, wire_of(value))

    return outs


fir6_top.__pycircuit_name__ = "fir6_top"


if __name__ == "__main__":
    hier = "--hierarchical" in sys.argv or "-H" in sys.argv

    # `--acc-mode uniform` builds PRM-ACCW-001's explore point rather than its
    # default. It is here so the clause's other column stays buildable without
    # editing this file: Q-005 was closed by measuring both, CON-RES-001 states
    # both, and a column nobody can rebuild is a number that rots.
    acc_mode = ACC_MODE_DEFAULT
    if "--acc-mode" in sys.argv:
        acc_mode = sys.argv[sys.argv.index("--acc-mode") + 1]
        if acc_mode not in (ACC_MINIMUM, ACC_UNIFORM):
            raise SystemExit(
                f"--acc-mode takes {ACC_MINIMUM!r} or {ACC_UNIFORM!r} "
                f"(PRM-ACCW-001), got {acc_mode!r}")

    circ = compile_cycle_aware(
        fir6_top, eager=True, name="fir6_top", hierarchical=hier,
        acc_mode=acc_mode,
    )
    mlir = circ.emit_mlir()
    print(f"fir6_top: {len(mlir):,} chars MLIR"
          f" ({'hierarchical' if hier else 'flat'}, acc_mode={acc_mode})")
    out_file = "fir6_top.mlir"
    with open(out_file, "w") as f:
        f.write(mlir)
    print(f"Written to {out_file}")
