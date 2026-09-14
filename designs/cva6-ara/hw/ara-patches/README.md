# ara-patches — build-time fixups for the vendored Ara (+ its CVA6)

Per the rule in [`../README.md`](../README.md), vendored IP is never edited by hand. Everything
here is applied at build time by [`apply.sh`](apply.sh) (stamped in
`designs/cva6-ara/build/.patched`, each entry guarded by a marker grep so it is
idempotent).

## Contents

| File | Applies to | Why |
|------|------------|-----|
| `apply-verilator-compat.sh` | Ara's bender-checked-out CVA6 (`hardware/deps/cva6`) | Verilator 5.044 parse fixups (HPDcache type-parameter idiom). Not bugs; drop when Verilator catches up. |
| `0001-ara-masku-valu-fixes-ianfield-fork.patch` | Ara submodule (`hardware/src/{lane/valu.sv, lane/vmfpu.sv, masku/masku.sv, masku/masku_operands.sv}`) | Four unmerged bugfixes from the fuzzing campaign behind upstream issues [ara#446](https://github.com/pulp-platform/ara/issues/446)–[#448](https://github.com/pulp-platform/ara/issues/448)/[#451](https://github.com/pulp-platform/ara/issues/451). Net diff of the [ianfield/ara](https://github.com/ianfield/ara) fork vs our pin (`ab4158ae` == upstream main 2026-06-12). See below. |
| `0002-ara-masku-vfirst-fixes.patch` | Ara submodule (`hardware/src/masku/masku.sv`) — **applies on top of 0001** | **Ours** (#H87). Two independent `vfirst.m` defects at the pin, both surviving 0001: stranded MASKU operand words after `vfirst.m`'s early exit (corrupts the *next* mask instruction; escalates to a deadlock), and an `lzc` off-by-one in the index accumulator (under-reports by `floor(idx/16)`). See below. **Upstream submission** (issue + PR, drafted not posted): the SoC workspace's `docs/upstream/ara-vfirst/`, #H104. |
| `apply-divsqrt-thmulti.sh` | Ara `hardware/src/lane/vmfpu.sv` (vector FPU) **and** CVA6 `hardware/deps/cva6/core/fpu_wrap.sv` (scalar FPU) | Swap the FP div/sqrt unit `DivSqrtSel = PULP` → `THMULTI` (loop-free T-Head C910) in **both** fpnew instances. Also applied by the synth `gen-slang.sh`, so sim and synth agree. See below. |
| `apply-dispatcher-np2-loopbreak.sh` | Ara `hardware/src/ara_dispatcher.sv` (SLDU NP2 stride detect) | Break the *residual* false comb-loops on `is_stride_np2`/`sldu_popc` that survive the divsqrt swap. **Step A** feeds the NP2 popcount from a `slide_stride` shadow net (driven by the decode sources, not the muxed `ara_req.stride`), so the input no longer traces back through the struct; **step B** gives `slide_stride` a top-level default so it is assigned in every state (else it self-holds → new false loop). Behaviour-identical. Also applied by the synth `gen-sources.sh`. Tracked as #H33. See below. |

## Why the divsqrt swap (`apply-divsqrt-thmulti.sh`, #H17)

The SoC has **two** independent fpnew instances that both hardcode the PULP/Lei
**"MVP"** iterative div/sqrt: Ara's per-lane **vector** FPU
(`vmfpu.sv: DivSqrtSel = fpnew_pkg::PULP`) and CVA6's **scalar** FPU
(`fpu_wrap.sv: .DivSqrtSel(fpnew_pkg::PULP)`). Both must be swapped — fixing only
one leaves the other's loops in the netlist (verified: patching just Ara dropped
the loopy-net count ~9×, with the residual all under
`i_ariane.ex_stage_i…gen_pulp_divsqrt`). The MVP unit's unrolled radix-2
iteration network contains **structural (false) combinational loops**: Verilator
flags `UNOPTFLAT`, yosys `CHECK` prints "found logic loop" (35 in our SoC), and —
the real problem — **OpenSTA cannot trace a timing arc through them, so
synth-level timing is meaningless**. (Mechanism:
the SoC workspace's `hw/syn/designs/cva6ara_soc/TIMING-RESULTS.md`
Appendix A.)

fpnew already ships a **loop-free** alternative — the **T-Head C910 multi-format**
unit, selected by `DivSqrtSel = fpnew_pkg::THMULTI` (fpnew's *own* default; Ara
overrides it to PULP). Its only format gap is **FP8 / FP8alt**, and our SoC is
`FPUSupportHalfSingleDouble` (FP16/FP32/FP64, **no FP8**) — so THMULTI covers
every format we use. The T-Head RTL is already checked out
(`hardware/deps/fpnew/vendor/opene906/…`) and in fpnew's `Bender.yml`, so this is
a pure unit swap, not new sources.

> ⚠️ **Verification gap.** `fw/hello_world` exercises only vector *add*, not FP
> div/sqrt — so a sim "PASS" confirms the SoC still elaborates and boots with the
> new unit, **not** that div/sqrt results are correct. A directed rv64gcv
> `vfdiv`/`vfsqrt` test is needed before trusting numerics. THMULTI is widely used
> (it is fpnew's default), so the risk is integration, not the unit itself.

## The residual NP2-stride loops (`apply-dispatcher-np2-loopbreak.sh`, #H33)

Swapping div/sqrt to THMULTI drove the **divsqrt** loop-nets
(`divsqrt_lei`/`nrbd_nrsc`/`iteration_div_sqrt`/`control_mvp`) to **0**, but the
synth `yosys CHECK` still reports false combinational self-loops — now inside
`i_system.i_ara.i_dispatcher`, on the nets **`is_stride_np2`** and **`sldu_popc`**.

Mechanism (`ara_dispatcher.sv:269-280`): the popcount `i_np2_stride` reads the
*muxed* decoder output `ara_req.stride`, and its result `is_stride_np2` is written
straight back as `ara_req.is_stride_np2` in the **same** decoder `always_comb`
(e.g. lines 960/1209/1929/2613). At net granularity the tool collapses the giant
decoder `$pmux` and sees a cycle through `ara_req`:
`ara_req.stride → popcount → is_stride_np2 → ara_req.is_stride_np2 → ara_req`.
It is **false** — `stride` and `is_stride_np2` are different struct fields that
never truly feed each other; this is the same whole-struct aliasing class as the
divsqrt loops (the SoC workspace's `hw/syn/designs/cva6ara_soc/TIMING-RESULTS.md`
Appendix A). Verilator waives it (`-Wno-UNOPTFLAT`) and yosys proceeds, but OpenSTA
cannot trace an arc through it.

**The fix (two steps).**

**Step A — repoint the popcount at a source-driven shadow.** Feed
`i_np2_stride.data_i` from the stride *source* instead of the muxed
`ara_req.stride`. Every `ara_req.stride = X` assignment in the `p_decoder`
`always_comb` takes `X` from inputs/constants only (`acc_req_i.rs1`, the
sign-extended immediate, `acc_req_i.rs2`, `1`, `'0`) — never from `ara_req`. The
script introduces a shadow net `logic [$bits(ara_req.stride)-1:0] slide_stride`
and mirrors **every** one of those assignments onto it (same RHS, same branch,
same blocking order), then points the popcount at `slide_stride`. The shadow
carries the bit-identical value `ara_req.stride` would, so
`sldu_popc`/`is_stride_np2` are unchanged — but it is not a field of `ara_req`, so
`stride` and `is_stride_np2` become independent nodes and the whole-struct SCC
through `ara_req` breaks.

**Step B — give the shadow a top-level default.** Step A alone merely *moved* the
false loop: `ara_req.stride` gets a value in **every** state because the whole
struct is defaulted at the top of `p_decoder` (`ara_req = '{... default:'0}`,
before `case (state_q)`), but step A's mirrors live only inside the
`NORMAL_OPERATION` decode branch. In the other states (`RESHUFFLE`, `WAIT_IDLE`,
`WAIT_IDLE_FLUSH`, …) `slide_stride` is then *unassigned*, so yosys models it as
holding its previous value — a state-hold feedback mux
(`$procmux … → slide_stride → $procmux`) that is a **new** false self-loop, now
on `slide_stride` itself. Step B inserts a top-level `slide_stride = '0;`
immediately after the top-level `ara_req_valid = 1'b0;` default (before the state
case), mirroring `ara_req`'s own top-level default. `slide_stride` then becomes a
full combinational function of the decode with no hold path, and the SCC
disappears. Behaviour is unchanged: in the non-`NORMAL_OPERATION` states
`slide_stride` was never consumed anyway (the popcount feeds
`ara_req.is_stride_np2`, written only inside `NORMAL_OPERATION`).

The transform is idempotent — each step is independently marker-guarded (step A on
`np2-loopbreak applied`, step B on `np2-loopbreak top-level default`, so step B
also lands on trees that already have step A) — and self-checks that the
declaration, the repointed popcount, the shadow assignments, and the top-level
default all landed. Upstream-report the SLDU NP2 path too.

> **Verification status — DONE (2026-07-02, #H33).** Wired into both flows
> (sim `patches` target + synth `gen-sources.sh`) and behaviour-identical.
> **A/B-controlled ORFS slang `yosys check`** on the full `cva6ara_soc`
> (`SYNTH_HDL_FRONTEND=slang`, the same front-end ORFS runs): with step A only the
> `ara_dispatcher` module has **640** false loop warnings (the `slide_stride`
> state-hold); **with step B they are 0** (nothing on `slide_stride`,
> `is_stride_np2`, or `sldu_popc`). `the SoC workspace's `make sim-cva6ara`` still **PASSES**
> (`*** SUCCESS ***`, vector add + fp div/sqrt PASS) with the completed fixup.
> Residual loops in *other* modules (`vmfpu`, `cva6_fifo_v3`, `masku`,
> `lane_sequencer`, …) are pre-existing, unrelated benign classes — out of #33
> scope — and did not block the #17 P&R, which closes clean → GDS (WNS/TNS 0,
> 0 DRC).

## What the 0001 patch fixes (#H12)

**Our bug — `valu.sv` hunk (upstream #451 family).** GCC auto-vectorizes scalar
loops into mask-compare code ending in a `vredsum.vs` reduction. CVA6 dispatches
ahead, so the `vredsum` enters the VALU's instruction queue while earlier loop
instructions still have results in the VALU result queue. At the pristine pin,
the VALU re-initializes its reduction sequencing state (`first_op_d`,
`reduction_rx_cnt_d`, …) as soon as the *next-to-issue* instruction is a
reduction — even with results still in flight — corrupting the inter-lane
reduction handshake and deadlocking the core (CVA6 commits stop at a loop
`vle32.v`; the sim spins forever). The hunk gates the re-init on
`result_queue_cnt_d == '0`.

Verified both ways on `ara_tb_verilator` (2 lanes, VLEN=2048): auto-vectorized
`fw/hello_world` and the directed reproducer `fw/ara_deadlock_test` T11
(mask-compare loop + `vredsum` epilogue) hang the pristine pin and pass with the
patch. Regression: the SoC workspace's `make -C hw/sim test-masku` (11 variants; T1–T10 probe the
surrounding mask/compare/load space and pass either way).

**Adjacent fixes carried along (not triggered by our workloads):**
`vmfpu.sv` — FP mask-compare latency mismatch (#447); `masku.sv` — vcpop/vfirst
VL tail trim (#446); `masku_operands.sv` — drain stale ALU operands during
`vid.v` (#448).

**Debug-history caveat:** the fork's *intermediate* commits (`d2ff2249`,
`e46facc9` — per-FU spill registers in `masku_operands`) were superseded by the
author and are **not** what this patch carries; the net fork diff is minimal.
If you regenerate it: `https://github.com/pulp-platform/ara/compare/main...ianfield:ara:main.diff`.

When bumping the Ara submodule: check whether upstream merged these (watch
ara#446–448, #451); if so, drop the patch. Consider reporting our integer
reproducer (T11) to upstream #451 — it is a clean, minimal trigger.

## What the 0002 patch fixes (#H87)

**Ours, not a fork import.** Two independent defects in `masku.sv`'s `vfirst.m`,
both present at the pin *with 0001 applied*. Found by root-causing the wrong
string lengths the SoC workspace's `fw/attention/RESULTS.md` §5.2
saw from GCC 15's inline RVV `strlen` expansion for `rv64gcv` (`vle8ff.v` +
`vmseq.vi` + `csrr vl` + `vfirst.m`). **`vle8ff.v` turned out to be innocent** —
the full evidence chain, and the reproducer that produced it, are in
the SoC workspace's `fw/ara_vle8ff_test/README.md`.

**(A) Stranded MASKU operands after `vfirst.m`'s early exit.** `vfirst.m` ended
the instruction the moment it found its first set bit — three
`|| (!vfirst_empty && op == VFIRST)` terms, at the two operand-ack sites and at
the `out_scalar_valid` site. The source-mask operand words the lanes were still
delivering for the rest of that `vl` were then never acknowledged: they stayed in
the per-lane MASKU operand queue and the **next mask instruction consumed them as
its own input**. Symptom: the first mask sequence a program runs is correct and
every later one is wrong (usually `0`); with enough accumulated residue the mask
unit deadlocks outright. Same class as **ara#448**, which 0001 fixes only for
`vid.v` — which is exactly why inserting one `vid.v` after the `vfirst.m` makes
the failing loop pass (probe P33).

*Fix:* drop the three early-termination terms, so `vfirst.m` runs to completion
like `vcpop.m` — which has always consumed every slice and has never shown this
failure. Consuming every slice **is** the drain, so no new drain FSM is needed. A
new `vfirst_found_q` flag carries "the answer is already latched" so the extra
slices cannot disturb the result, and the "no set bit anywhere in `vl`" test
becomes `!vfirst_found_d` instead of "the slice we happened to stop on was empty"
(with the early exit gone, the last slice of a *successful* `vfirst.m` is normally
empty, so the old test would have returned −1).

*Cost:* `vfirst.m` now always takes `ceil(vl / VfirstParallelism)` MASKU cycles
instead of stopping early — the same cost `vcpop.m` already pays. Keeping the
early exit would need a real drain counter, a bigger change to third-party RTL
than this warrants.

**(B) `lzc` off-by-one in the index accumulator.** `vfirst_count_d =
vfirst_count_q + vfirst_count` added `lzc.cnt_o` unconditionally, but
`common_cells/src/lzc.sv`'s own header states that for an all-zero input `empty_o`
is asserted and *"`cnt_o` contains the maximum number of zeros - 1"* — 15, not 16,
for `VfirstParallelism = 16`. So `vfirst.m` under-reported by exactly
`floor(idx/16)`. Measured at the pin: 16→15, 17→16, 31→30, 32→30, 33→31, 100→94,
255→240. Deterministic and independent of (A); invisible to the `strlen` workload
only because those strings are shorter than 16 bytes.

*Fix:* an all-zero slice advances the index by `VfirstParallelism`.

**Verified** on `ara_tb_verilator` (2 lanes, VLEN=2048): every phase of
`fw/ara_vle8ff_test` goes FAIL/HANG → PASS, including the GCC-compiled idiom
itself (probe P9) and the 10-point index sweep (0, 1, 15, 16, 17, 31, 32, 33, 100,
255 — all exact). No regressions: the SoC workspace's `make -C hw/sim test-masku` (the #12 suite, 11
variants) all PASS, and `fw/hello_world` is **bit-identical** at 7625 cycles /
3751 instret. Regression target: the SoC workspace's `make -C hw/sim test-vle8ff`.

> **Scope note.** Like 0001, this patch is applied by the SoC workspace's `hw/sim` `patches` target
> (all three flavors: `ara_soc`, `cva6ara`, `systolic`), **not** by the synth
> `gen-sources.sh` — which applies only the two idempotent *scripts* and otherwise
> reads whatever the shared Ara working tree holds. So a netlist built after a sim
> build contains 0002 and one built from a pristine checkout does not. It adds one
> flop (`vfirst_found_q`) and changes MASKU control, so **existing #43/#68 P&R
> results predate it**; nothing was re-synthesized for #87.

Upstream-report both: probe P32 is a two-instruction trigger for (A), and the P31
sweep a single-instruction trigger for (B).
