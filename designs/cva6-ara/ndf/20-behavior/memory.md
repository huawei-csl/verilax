# Caches, Coherence, Memory Ordering

L1 contracts and L2 mechanisms for what the two engines may assume about each
other's view of memory. Projected from `acc_dispatcher.sv`,
`axi_inval_filter.sv`, `cva6ara_system.sv` and `vlsu.sv` in the SoC workspace. The
interlocks themselves are specified in [`coupling.md`](coupling.md); the address
generator's side of them in [`vlsu.md`](vlsu.md).

## There is no hardware coherence {#MEM-COH-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-NG-001 origin=soc-workspace:hw/vendor/ara/hardware/src/vlsu/vlsu.sv#L7,soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/acc_dispatcher.sv#L444 origin-status=interpretation -->

**The complex MUST NOT be relied upon to keep CVA6's data cache coherent with
Ara's view of memory.** There is no coherence protocol between them: no snoop
filter, no directory, no ownership state, no shared cache level. Ara's own
load/store unit says so in the file that implements it — "There are no
guarantees regarding concurrency and coherence with Ariane's own load/store
unit" — and this clause states that as the contract rather than softening it.

Two partial mechanisms exist, one per direction, and one gate that disables both.
Each MUST be understood for what it covers, and they do not, alone or together,
amount to coherence:

```text ndf:normative
CVA6 store -> Ara load
  D$ is write-through, so a committed scalar store is in memory, not in a
  dirty line only CVA6 can see                        [[CVA6-CACHE-002]]
  but the write buffer is 8 deep with up to 7 stores outstanding, so
  "committed" is not yet "visible"; Ara's address generator waits on
  core_st_pending to close that window               [[VLSU-ADDR-001]]
Ara store -> CVA6 load
  Ara's writes are snooped on the AXI AW channel and turned into D$ line
  invalidations                                       [[MEM-INVAL-001]]
  but the invalidation is issued when the write is accepted, not when its
  data lands, so only the issue interlocks keep a scalar load out of that
  window                                              [[ACC-ORDER-001]]
either direction
  every one of the above is gated by acc_cons_en, which software can clear
                                                      [[ACC-CONS-001]]
```

The software obligation this creates MUST be stated wherever this design is
programmed. Software MUST leave consistency mode enabled while any memory region
is shared between the scalar and the vector engine; MUST order a handoff from
Ara to CVA6 with a `fence` at commit ([[ACC-BARRIER-001]]) rather than by
assuming the invalidation has landed; and MUST NOT assume that a region written
by one engine is visible to the other on the strength of the cache hierarchy
alone. Where those obligations are not met, the failure is silent stale data,
not a fault.

Absence of coherence is a declared non-goal of this complex, not an oversight
([[CHR-NG-001]], [[D-0008]]), and the invalidation filter is what was built
instead ([[VER-COH-001]]).

## AXI write-channel invalidation filter {#MEM-INVAL-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=MEM-COH-001 origin=soc-workspace:hw/vendor/ara/hardware/src/axi_inval_filter.sv#L7,soc-workspace:hw/rtl/soc/cva6ara_system.sv#L195 origin-status=paraphrase -->

An `axi_inval_filter` ([[DEF-INVAL-001]]) MUST sit in Ara's AXI master path,
between the vector unit and the mux that joins it to CVA6's traffic
([[ARCH-AXI-001]]). It MUST snoop the write-address channel only and MUST pass
all five channels through otherwise unmodified.

```text ndf:normative
L1LineWidth   CVA6Cfg.DCACHE_LINE_WIDTH/8 = 32 B      cva6ara_system.sv:198
MaxTxns       4 buffered AW beats, fall-through FIFO  cva6ara_system.sv:196
en_i          acc_cons_en                             cva6ara_system.sv:205
snooped       AW only (still passed through); AR, R, W, B untouched
emitted       one invalidation per 32 B line the burst covers,
              addr + 32 B per step until the burst length is covered
back-pressure aw_ready is withheld from Ara when the FIFO is full
```

The invalidation MUST NOT be understood as originating in Ara. `cva6ara_system`
overwrites the `inval_valid` and `inval_addr` fields of the accelerator response
with the filter's outputs and takes `inval_ready` from the request
([[ACC-PORT-002]]); CVA6's dispatcher then forwards them into its own data cache.
Ara itself drives neither field.

Three limits MUST travel with this mechanism. It is one-directional — nothing
tells Ara anything about CVA6's cache. It is issued at write *acceptance*, ahead
of the data, so it does not by itself order a CVA6 refill against Ara's write
beats. And it is inert whenever `acc_cons_en` is clear ([[ACC-CONS-001]]).

## Scalar/vector memory ordering {#MEM-ORD-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-000 origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/acc_dispatcher.sv#L118,soc-workspace:hw/vendor/ara/hardware/src/vlsu/addrgen.sv#L760 origin-status=interpretation -->

Ordering between a scalar access and a vector access MUST be taken from the four
mechanisms below and from nothing else. There is no memory-ordering hardware in
this complex beyond them.

```text ndf:normative
scalar LOAD  after vector STORE   issue interlock, if acc_cons_en   [[ACC-ORDER-001]]
scalar STORE after vector LOAD/ST issue interlock, if acc_cons_en   [[ACC-ORDER-001]]
vector LOAD/ST after scalar STORE addrgen waits on core_st_pending  [[VLSU-ADDR-001]]
fence at commit                   CVA6 halts until Ara's stores
                                  drain; NOT gated by acc_cons_en   [[ACC-BARRIER-001]]
```

Two consequences MUST be relied upon. Vector accesses are ordered with respect to
one another by construction — one address generator emits their AXI transactions
in program order and never mixes directions in the queue it hands to the load and
store units ([[VLSU-ADDR-001]]) — so no fence is needed between two vector memory
instructions. And the interlocks act at *issue*, which means they stall the
scalar pipeline rather than reordering anything: their cost is throughput, and
their benefit is that no software barrier is needed for the common
producer/consumer handoff while consistency mode is on.

Three things MUST NOT be assumed. That clearing `acc_cons_en` leaves ordering
intact — it removes three of the four mechanisms ([[ACC-CONS-001]]). That the
AXI fabric adds ordering: Ara and CVA6 meet at a two-slave mux with a fixed
slave order and no inter-master ordering guarantee ([[ARCH-AXI-001]],
[[SOC-XBAR-001]]). And that this clause substitutes for the RVV memory model,
which remains the ISA's ([[ISA-RVV-001]], [[CHR-SCOPE-002]]).

This contract has no mechanism clause beneath it: what implements it lives under
[[ACC-ORDER-001]] and [[VLSU-ADDR-001]], on the two sides of the port. Whether
that placement should change is [[Q-009]]; whether the resulting ordering is the
one RVV requires is [[VER-ORD-001]].

## Ara bypasses CVA6's data cache {#MEM-BYPASS-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=MEM-COH-001 origin=soc-workspace:hw/vendor/ara/hardware/deps/cva6/core/acc_dispatcher.sv#L444,soc-workspace:hw/rtl/soc/cva6ara_system.sv#L277 origin-status=interpretation -->

The accelerator dispatcher MUST tie its data-cache request ports to zero. CVA6
gives the dispatcher a full set of D$ ports and this design uses none of them:
`acc_dcache_req_ports_o = '0`. Every vector access therefore MUST reach memory
through Ara's own AXI master ([[VLSU-001]]), joining CVA6's traffic only at the
mux downstream of the invalidation filter ([[MEM-INVAL-001]], [[ARCH-AXI-001]]).

Four consequences MUST be carried into any performance or correctness analysis:

- A vector load MUST NOT be modelled as hitting in the 8 KiB data cache
  ([[CVA6-CACHE-001]]). It always pays memory latency, whatever CVA6 holds.
- A vector store MUST NOT allocate, invalidate by itself, or update a cache
  line. The only effect Ara's writes have on CVA6's cache is the external
  invalidation ([[MEM-INVAL-001]]).
- The vector working set MUST NOT be counted against the data cache: Ara cannot
  evict a scalar line, and a scalar line cannot serve a vector element.
- This bypass is precisely why the cache can go stale, and so why the
  invalidation filter exists at all ([[MEM-COH-001]]).
