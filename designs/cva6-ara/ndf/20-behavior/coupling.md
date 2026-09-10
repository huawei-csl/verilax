# CVA6 ↔ Ara Coupling

L1 contracts and L2 mechanisms for the interface between the scalar host and the
vector unit: issue, response, exceptions, memory-ordering interlocks, MMU
sharing, and vector CSR ownership. Projected from `acc_dispatcher.sv`,
`cva6.sv`, `ara_dispatcher.sv` and `cva6ara_system.sv` in the SoC workspace. See
[`../README.md`](../README.md) for the authority order and for why the source is
cited with `origin=`.

## Accelerator role {#ACC-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/build_config_pkg.sv#L23,soc-workspace:hw/vendor/ara/hardware/src/ara_dispatcher.sv#L6 origin-status=interpretation -->

Ara ([[DEF-ARA-001]]) MUST execute every instruction that CVA6 ([[DEF-CVA6-001]])
decodes onto the `ACCEL` functional unit, and no others. CVA6 MUST retain all
architectural sequencing: fetch, decode, scoreboard allocation, in-order commit,
trap delivery, and the scalar architectural state. Ara MUST NOT fetch, MUST NOT
commit, and MUST NOT observe scalar architectural state beyond what one request
carries — the 32-bit instruction word, `rs1`, `rs2`, the FP rounding mode, and
the transaction ID ([[ACC-PORT-002]]). The coupling exists only because
`EnableAccelerator` is derived as `CVA6Cfg.RVV`, which this configuration sets to
1 ([[CVA6-CFG-001]], [[ARA-CFG-001]]).

Ara is not an autonomous engine: it has no program counter, no privilege level,
and no interrupt input. Everything it does is a consequence of one accelerator
request that CVA6 has already ordered against the scalar stream
([[ACC-ISSUE-001]], [[CVA6-ISSUE-001]]).

## The accelerator port is not CVXIF {#ACC-PORT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/cva6.sv#L857,soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/cva6.sv#L1644,soc-workspace:hw/rtl/soc/cva6ara_system.sv#L131 origin-status=paraphrase -->

The coupling MUST be specified, implemented, and verified as CVA6's
**accelerator port** — the `acc_dispatcher` instance inside `cva6` — and MUST
NOT be specified as CVXIF. The two are mutually exclusive in this core:
`CVA6ConfigCvxifEn` is 0, `EnableAccelerator` is 1, and CVA6 elaborates an
`$error` if both are asserted at once.

The port **names** are a false friend and MUST NOT be read as a protocol claim.
`cva6`'s `cvxif_req_o` / `cvxif_resp_i` ports are reused, in this build, to carry
the accelerator structs: `cva6ara_system` binds the port types `cvxif_req_t` and
`cvxif_resp_t` to `cva6_to_acc_t` and `acc_to_cva6_t` ([[ACC-PORT-002]]), and
`cva6.sv` wires those same ports to `acc_dispatcher`'s `.acc_req_o` and
`.acc_resp_i`. Nothing on the wire is CVXIF: there is no CVXIF issue interface,
no CVXIF register interface, and no CVXIF commit interface.

```text ndf:normative
CVA6ConfigCvxifEn        0                 cv64a6_imafdcv_sv39_config_pkg.sv:24
EnableAccelerator        CVA6Cfg.RVV = 1   build_config_pkg.sv:23
both asserted            $error            cva6.sv:857-858
cvxif_req_t   bound to   cva6_to_acc_t     cva6ara_system.sv:131
cvxif_resp_t  bound to   acc_to_cva6_t     cva6ara_system.sv:132
cvxif_req_o   driven by  acc_dispatcher .acc_req_o    cva6.sv:1644
cvxif_resp_i  consumed by acc_dispatcher .acc_resp_i  cva6.sv:1645
```

The SoC workspace's own documentation states the opposite — `docs/report/report.tex:437`
and `hw/syn/blocks/ara.hjson:1` both call the coupling CVXIF. Those statements
are wrong about the RTL they describe, and this tree follows the RTL
([[D-0001]], [[D-0002]]). Anyone specifying against the prose would build the
wrong interface. `CvxifEn` is also a declared non-goal of this complex
([[CHR-NG-001]]).

## The four interface structs {#ACC-PORT-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ACC-PORT-001 origin=soc-workspace:hw/vendor/ara/hardware/include/ara/intf_typedef.svh#L10,soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L364 origin-status=verbatim -->

The port MUST carry exactly two packed structs, built from the four primitives
below. `cva6_to_acc_t` travels CVA6 → Ara; `acc_to_cva6_t` travels
Ara → CVA6. Widths follow `CVA6Cfg`: `XLEN` 64, `TRANS_ID_BITS` = 3 for 8
scoreboard entries, `PLEN` 56 and `PPNW` 44 for Sv39 physical addresses, and
`CVA6Cfg.VLEN` 64 for virtual ones.

`CVA6Cfg.VLEN` is a second false friend on this port and MUST NOT be confused
with the vector length. It is CVA6's **virtual address** width, fixed at 64 in
this configuration; Ara's `VLEN` ([[DEF-VLEN-001]]) is 2048 and never appears in
these structs.

```text ndf:normative
accelerator_req_t   (CVA6 -> Ara)                       intf_typedef.svh:10-22
  req_valid resp_ready  insn[31:0]  rs1[XLEN] rs2[XLEN]
  frm  trans_id[TRANS_ID_BITS]  store_pending  acc_cons_en  inval_ready
accelerator_resp_t  (Ara -> CVA6)                       intf_typedef.svh:24-38
  req_ready resp_valid  result[XLEN]  trans_id  exception
  store_pending  store_complete  load_complete
  fflags[4:0] fflags_valid  inval_valid  inval_addr[63:0]
acc_mmu_req_t       (Ara -> CVA6's MMU)                 intf_typedef.svh:40-46
  acc_mmu_misaligned_ex  acc_mmu_req  acc_mmu_vaddr[CVA6Cfg.VLEN]  acc_mmu_is_store
acc_mmu_resp_t      (CVA6's MMU -> Ara)                 intf_typedef.svh:48-55
  acc_mmu_dtlb_hit  acc_mmu_dtlb_ppn[PPNW]
  acc_mmu_valid  acc_mmu_paddr[PLEN]  acc_mmu_exception
cva6_to_acc_t = {acc_req, acc_mmu_en, acc_mmu_resp}     intf_typedef.svh:57-62
acc_to_cva6_t = {acc_resp, acc_mmu_req}                 intf_typedef.svh:64-68
```

Three fields do not belong to the instruction stream and MUST be read as
side-band state: `store_pending` in the request is CVA6 telling Ara that scalar
stores are outstanding ([[MEM-ORD-001]]); `acc_cons_en` is the consistency-mode
gate ([[ACC-CONS-001]]); and `inval_valid` / `inval_addr` in the response do
**not** originate in Ara at all — `cva6ara_system` overwrites them with the
invalidation filter's output before the struct reaches CVA6
([[MEM-INVAL-001]]).

## Non-speculative issue {#ACC-ISSUE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000 origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/acc_dispatcher.sv#L176,soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/acc_dispatcher.sv#L305 origin-status=interpretation -->

**An instruction MUST NOT be released to Ara until it has reached the top of
CVA6's scoreboard** — that is, until every older instruction has committed, or
is committing on the same cycle through the other commit port. This is the
governing behavioral property of the coupling, and everything else about Ara's
control structure follows from it.

Three consequences MUST hold, and MUST be relied upon rather than re-derived:

- Ara never observes a speculative instruction, so Ara MUST NOT implement
  branch-misprediction rollback, register-state checkpointing, or a squash
  input. It has none.
- CVA6 MUST NOT flush an instruction it has already released. `flush_ex_i`
  clears only the instructions still waiting in the dispatcher's queue
  ([[ACC-QUEUE-001]]).
- An instruction released to Ara is non-speculative but **not yet committed**.
  CVA6 holds it at the commit head until Ara answers on the response channel
  ([[ACC-RESP-001]]), so a vector instruction that traps still traps precisely
  ([[ACC-EXC-001]]).

The cost is equally direct: no vector instruction can begin until the scalar
stream ahead of it has retired, so the scalar core's commit rate bounds vector
issue ([[CVA6-ISSUE-001]], [[CON-VPERF-001]]).

## Dispatcher queue and the non-speculative bitmaps {#ACC-QUEUE-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ACC-ISSUE-001 origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/acc_dispatcher.sv#L137,soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/acc_dispatcher.sv#L176 origin-status=paraphrase -->

The dispatcher MUST buffer accepted accelerator instructions in a 3-entry
fall-through FIFO of `fu_data_t`, pushed on the cycle after issue and flushed by
`flush_ex_i`. It MUST report itself ready only while `usage < 2`, so the issue
stage stalls one entry before the queue is physically full.

Non-speculation MUST be tracked by two bitmaps, each `NR_SB_ENTRIES` = 8 bits
wide and indexed by `trans_id` ([[DEF-TRANSID-001]]):

```text ndf:normative
insn_pending_q[id]  set when the dispatcher accepts the instruction
                    cleared on flush_ex_i, and on commit of that id
insn_ready_q[id]    set when acc_commit fires for a pending id
                    cleared when the request for that id is issued to Ara
release condition   insn_ready_q[queue_head.trans_id]
                    OR (acc_commit && insn_pending_q[acc_commit_trans_id]
                        && !flush_unissued_instr_i)
```

The second disjunct is the same-cycle bypass: an instruction reaching the commit
head is released without a round trip through `insn_ready_q`. The request itself
MUST pass through a `spill_register` before leaving the core, which adds one
cycle and cuts the timing path into Ara ([[CON-SLEW-001]]).

## Response and result return {#ACC-RESP-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000 origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/acc_dispatcher.sv#L282,soc-workspace:hw/vendor/ara/hardware/src/ara_dispatcher.sv#L429 origin-status=interpretation -->

Ara MUST return every result on the response channel tagged with the `trans_id`
it received, and MUST NOT invent, reorder, or reuse a transaction ID. Ara's
dispatcher echoes `acc_req_i.trans_id` into every response it drives, so the tag
is the request's tag by construction.

CVA6 MUST accept the response into its scoreboard through the `ACC_WB`
writeback port — one of the 5 writeback ports of this configuration — by
assigning `trans_id`, `result`, `resp_valid` and `exception` straight to the
scoreboard's writeback inputs. `resp_ready` is tied high: CVA6 MUST always be
able to accept a response on the cycle it is offered.

Four classes of value travel on `result`, and no others: the `vl` written by a
`vsetvl`-family instruction, a scalar extracted from a vector (`vmv.x.s`,
`vfmv.f.s`), a vector CSR read ([[ACC-CSR-001]]), and — for every other vector
instruction — a don't-care that CVA6 discards. FP exception flags MUST return
separately on `fflags` / `fflags_valid`, OR-reduced across all lanes inside Ara's
dispatcher and accumulated by CVA6 into `fcsr` ([[CVA6-FPU-001]]).

## Exception reporting {#ACC-EXC-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000 origin=soc-workspace:hw/vendor/ara/hardware/src/ara_dispatcher.sv#L3637,soc-workspace:hw/vendor/ara/hardware/src/vlsu/addrgen.sv#L376 origin-status=interpretation -->

A vector instruction that faults MUST report the fault to CVA6 in the response's
`exception` field, tagged with the instruction's `trans_id`, and CVA6 MUST take
the trap exactly as it would for a scalar instruction at the same commit slot.
Because an instruction reaches Ara only at the top of the scoreboard
([[ACC-ISSUE-001]]), the trap is precise without any extra machinery.

Three sources MUST be distinguished:

```text ndf:normative
illegal RVV encoding   ara_dispatcher raises ILLEGAL_INSTR, tval = insn word,
                       and suppresses the request to the backend
EEW-misaligned base    addrgen raises ILLEGAL_INSTR, tval = 0, before any AXI
                       transaction leaves Ara
translation fault      CVA6's own MMU returns acc_mmu_exception, which the
                       addrgen forwards unchanged
```

On a memory fault Ara MUST also report the faulting element index so that
`vstart` names it, and MUST set `vl` from `exception_vstart` for a
fault-only-first load ([[VLSU-EXC-001]]).

One departure from RVV 1.0 is present and MUST NOT be papered over: masked-off
elements do not raise EEW-misalignment faults or page faults, which the addrgen
records as a known limitation rather than a decision. This tree states it here
because no clause may diverge silently; establishing its true scope needs the
differential testing [[VER-RVV-001]] asks for, which [[Q-006]] records as absent.

## Scalar/vector memory-ordering interlocks {#ACC-ORDER-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000 origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/acc_dispatcher.sv#L118 origin-status=paraphrase -->

CVA6's issue stage MUST stall in exactly three cases, and in no others. Two of
the three are conditional on consistency mode ([[ACC-CONS-001]]); the first is
unconditional back-pressure and has nothing to do with ordering.

```text ndf:normative
instruction being issued   stall condition                    gated by
ACCEL                      dispatcher not ready (usage >= 2)  --
scalar LOAD                an accelerator STORE is in flight  acc_cons_en
scalar STORE               an accelerator LOAD or STORE       acc_cons_en
                           is in flight
```

"In flight" MUST be evaluated over both speculative and dispatched accelerator
memory operations. The dispatcher maintains four 3-bit up/down counters —
speculative loads, dispatched loads, speculative stores, dispatched stores.
Speculative counters are cleared by `flush_ex_i`; dispatched counters decrement
only on Ara's `load_complete` / `store_complete`. An overflow of any counter is
a design error, asserted in simulation.

These interlocks are the only ordering CVA6 enforces between the two engines.
They are one-directional — they hold the scalar stream back — and the
complementary direction, holding Ara back for CVA6's stores, is Ara's own
([[MEM-ORD-001]], [[VLSU-ADDR-001]]). Neither is coherence ([[MEM-COH-001]]).

## Consistency mode and the `acc_cons` CSR {#ACC-CONS-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ACC-ORDER-001 origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/csr_regfile.sv#L2731,soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/include/riscv_pkg.sv#L653 origin-status=interpretation -->

Consistency mode MUST be a single architecturally visible bit: bit 0 of the
custom CSR `acc_cons` at address `0x7C2`. It MUST reset to `EnableAccelerator`,
which in this configuration is 1 — **consistency mode is on out of reset, and
software has to act to turn it off**.

That one bit gates four separate mechanisms, and clearing it disables all four
at once:

```text ndf:normative
acc_cons_en = 1   scalar LOAD  stalls behind in-flight accelerator stores
                  scalar STORE stalls behind in-flight accelerator loads/stores
                  acc_req.store_pending is driven to Ara, stalling its addrgen
                  axi_inval_filter.en_i is asserted, so Ara's writes invalidate
                    the matching CVA6 D$ lines
acc_cons_en = 0   none of the above; CVA6's D$ may hold lines Ara has
                  overwritten, indefinitely
```

Software MUST NOT clear this bit while any memory region is shared between the
scalar and vector engines ([[MEM-COH-001]], [[MEM-INVAL-001]], [[MEM-ORD-001]]).

## Store barrier at commit {#ACC-BARRIER-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ACC-ORDER-001 origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/acc_dispatcher.sv#L336,soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/cva6.sv#L1625 origin-status=paraphrase -->

A `fence` or `fence.i` reaching commit MUST halt CVA6 for as long as Ara reports
`store_pending`. The dispatcher latches the barrier and drives `ctrl_halt_o`,
which the controller turns into a pipeline halt; the halt clears on the first
cycle Ara's response shows no store outstanding.

This barrier MUST NOT be confused with the issue interlocks: it is **not** gated
by `acc_cons_en` ([[ACC-CONS-001]]), it acts at commit rather than at issue, and
it drains only stores. It is the one ordering primitive software can invoke
explicitly, and it is what a release-style handoff from Ara to the scalar core
has to use.

## Shared Sv39 MMU {#ACC-MMU-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 origin=soc-workspace:hw/vendor/ara/hardware/src/ara.sv#L467,soc-workspace:hw/rtl/soc/cva6ara_soc.sv#L28 origin-status=interpretation -->

Ara MUST translate its own vector memory addresses by driving CVA6's Sv39 MMU
([[DEF-SV39-001]], [[CVA6-MMU-001]]) over the `acc_mmu_*` channel of the
accelerator port. Ara MUST NOT contain a TLB or a page-table walker of its own,
and MUST NOT translate an address any other way. Vector and scalar accesses
therefore share one translation regime, one dTLB, and one set of translation
faults, with no possibility of divergence.

Address *attributes* MUST NOT be assumed to be shared in the same way. This
configuration has no PMP entries at all ([[CVA6-PRIV-001]]), and CVA6's
cacheability, executability and non-idempotency region rules
([[CVA6-REGION-001]]) govern CVA6's own accesses only — Ara's traffic never
enters the path that applies them ([[MEM-BYPASS-001]]).

The channel MUST be present only when `OSSupport` is set; this configuration
sets it to 1. With `OSSupport` cleared, Ara's `acc_mmu_req` outputs are tied to
zero and the vector unit addresses physical memory directly — a different
contract, and not this design's.

Translation MUST be enabled per access by `acc_mmu_en`, which CVA6 drives from
`enable_translation_csr_ex`. Ara registers it once on entry for timing, so it
lags CVA6 by one cycle; that latency is harmless because a vector memory
operation takes several cycles to reach the address generator, and the RTL says
so where it does it.

## dTLB two-cycle protocol {#ACC-MMU-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ACC-MMU-001 origin=soc-workspace:hw/vendor/ara/hardware/src/vlsu/vlsu.sv#L77,soc-workspace:hw/vendor/ara/hardware/src/vlsu/addrgen.sv#L90 origin-status=paraphrase -->

The address generator MUST present one virtual address at a time and MUST
observe the reply across two cycles:

```text ndf:normative
cycle 0   mmu_dtlb_hit_i, mmu_dtlb_ppn_i[PPNW]     dTLB hit, same cycle
cycle 1   mmu_valid_i, mmu_paddr_i[PLEN],          translation complete
          mmu_exception_i                          or faulted
```

A dTLB miss MUST NOT be granted in cycle 0; the address generator waits in its
`WAIT_TRANSLATION` state until `mmu_valid_i` arrives, however long the page-table
walk takes ([[VLSU-ADDR-001]]).

Ara MUST tie `mmu_misaligned_ex_o` low. Misalignment is not the MMU's business
here: Ara checks element alignment itself and raises `ILLEGAL_INSTR` before any
address reaches the MMU ([[ACC-EXC-001]], [[VLSU-EXC-001]]).

## Vector CSR ownership {#ACC-CSR-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 origin=soc-workspace:hw/vendor/ara/hardware/src/ara_dispatcher.sv#L72,soc-workspace:hw/vendor/ara/hardware/src/ara_dispatcher.sv#L3387 origin-status=interpretation -->

The vector CSRs MUST live in Ara's dispatcher, not in CVA6's `csr_regfile`:
`vstart`, `vl`, `vtype`, `vlenb`, `vxrm`, `vxsat` and `vcsr`. CVA6 MUST route
every access to them to Ara as an ordinary accelerator instruction, and MUST take
the read value from the response's `result` field ([[ACC-RESP-001]]). CVA6 keeps
only the `mstatus.VS` dirty bit, which its commit stage sets whenever an
accelerator instruction commits ([[ACC-COMMIT-001]], [[ISA-STATE-001]]).

`vtype` MUST reset to `vill = 1`, `vsew = EW8`, `vlmul = LMUL_1`: no vector
arithmetic is legal until software executes a `vsetvl`-family instruction
([[ARA-VL-001]]).

A vector CSR access MUST drain Ara before it is answered. The dispatcher moves
to its `WAIT_IDLE` state on any such access and stalls the accelerator interface
until no vector instruction is in flight ([[ARA-INFLIGHT-001]]). The RTL records
this as deliberately over-constraining — reading `vlenb`, a design constant, is
always safe, and so is reading `vl` outside a fault-only-first load — so a
vector CSR read costs a full pipeline drain that the architecture does not
require.

## Commit-driven release {#ACC-COMMIT-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ACC-ISSUE-001 origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/acc_dispatcher.sv#L305 origin-status=paraphrase -->

`acc_commit` MUST be derived from CVA6's two commit ports ([[CVA6-ISSUE-001]]),
and MUST assert in exactly two situations: commit port 0 holds an incomplete
`ACCEL` instruction, or port 0 holds a completing instruction while port 1 holds
an incomplete `ACCEL` instruction. `acc_commit_trans_id` MUST select the
`trans_id` of whichever of the two ports supplied the assertion.

An `ACCEL` scoreboard entry is by construction not "valid" — CVA6 marks an entry
valid only once its result is written back, and a vector instruction's result
cannot arrive before Ara has been asked. `acc_commit` therefore means *this
vector instruction has reached the commit head*, not *this vector instruction has
committed*, and [[ACC-ISSUE-001]] MUST be read with that distinction intact.

The same commit ports MUST drive `dirty_v_state_o` for every acknowledged
`ACCEL` commit, which is how `mstatus.VS` becomes dirty ([[ACC-CSR-001]]).
