# Behavior — memory ordering and synchronization

RVWMO, fences, the atomics the bank controllers execute, and a sleep/wake-up
mechanism that lets a barrier cost almost no energy.

## Memory model {#SYNC-MM-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#II-A origin-status=paraphrase refines=CHR-000 -->

The cluster MUST obey RVWMO ([[DEF-RVWMO-001]]): each core observes its own
loads and stores in program order; other cores MAY observe them reordered; the
`fence` instruction MUST order a core's memory operations as the ISA defines,
across every path they can take — SPM, AXI, and the DMA frontend's registers.

What `fence` has to wait for in this design follows from [[ICN-ORD-001]]: a
store has taken effect when its bank has written it, and the core MUST NOT
retire a `fence` until every earlier memory operation it ordered has. Whether
stores are acknowledged, so that the core can know this, the paper does not
state; in this tree every request is answered, stores included, and `fence`
waits for all of them ([[CORE-OPEN-001]], [[D-0010]]).

## Sleep and wake-up {#SYNC-WAKE-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#VII-B origin-status=paraphrase refines=SYNC-MM-001 depends-on=SYS-CTRL-001 -->

A core MUST be able to put itself to sleep, consuming no dynamic power in its
pipeline while asleep. Any core MUST be able to wake **arbitrary cores** — at
least any single core — and **every core in the cluster**, each with a single
store to a control register ([[SYS-CTRL-001]]). A wake-up pulse sent to a core that is not
asleep MUST NOT be lost — that core's next sleep returns at once — or a barrier
could hang. That last sentence is this tree's; the paper does not say.

The sleep instruction, the register layout, and whether wake-ups can target a
group or a tile are not stated. In this tree the sleep instruction is `wfi`
([[D-0010]]), and one register wakes one core by index or every core with
`0xFFFF_FFFF`; there is no group or tile wake-up ([[SYS-CTRL-001]],
[[D-0013]]).

## Barriers {#SYNC-BAR-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#VII-B origin-status=interpretation refines=SYNC-WAKE-001 depends-on=BANK-AMO-001 -->

The runtime MUST provide a barrier across all cores built from an AMO on a
shared counter and the sleep/wake mechanism: each arriving core atomically
increments the counter and sleeps; the last to arrive resets it and wakes the
cluster. Sleeping, not spinning, is what makes the barrier cheap: time "spent
sleeping at barriers" is the *synchronization* category of [[VER-BRK-001]].
