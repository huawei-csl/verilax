# ringnoc — a cycle-level model of the tree

A model of the network [`../ndf/`](../ndf/README.md) specifies, written from its
clauses as they stand and from nothing else. It exists to bring the evidence
[`Q-004`](../ndf/open/Q-004.md) and [`Q-010`](../ndf/open/Q-010.md) ask for:
[`VER-DLK-001`](../ndf/50-verification/acceptance.md)'s one-die test on the
reference instance ([`ARCH-REF-001`](../ndf/10-architecture/topology.md)), with
no SWAP at RBRG-L1, and `VER-LAP-001`'s and `VER-STARVE-001`'s measurements on
the same model. It is not an implementation and not a golden model of one.

| File | What it is |
| --- | --- |
| `ringnoc_model.py` | rings, cross stations, RBRG-L1 bridges, the I-tag and E-tag, the scoreboard (`VER-MODEL-001`), and `Network.permanent_deadlock`, a proof of deadlock from the state alone |
| `ringnoc_traffic.py` | traffic patterns: the Fig. 9 pattern on one die, uniform, closed-loop request/response, hot spots, one-ring adversaries |
| `campaign.py` | every run behind the reported figures, deterministic per seed; writes `runs.tsv`, `summary.json` and the deadlock traces |
| [`../tests/`](../tests/test_model.py) | directed tests of the model against the clauses (`pytest designs/ringnoc/tests`) |

```sh
python3 designs/ringnoc/model/campaign.py --out <dir> --jobs 8          # every experiment
python3 designs/ringnoc/model/campaign.py --out <dir> --quick           # budgets / 10
python3 designs/ringnoc/model/campaign.py --out <dir> --only dlk,closed # some of them
```

## What is modelled

Everything on one die: `Rh × Rv` full (or half) rings of `Nh` and `Nv` stations,
`H` register stages per hop, one node interface per station, an RBRG-L1 at every
crossing with a transfer buffer of `Bb` per turn, requesters on the vertical rings
and responders on the horizontal ones (`ARCH-PLACE-001`, `D-0005`). Agents drain
their eject queue a fixed `Tdrain` cycles after a flit reaches its head
(`IO-NI-001`'s bound, taken at its slowest). No RBRG-L2, die link or SWAP: Q-004
asks about a die without them.

A cycle is: agents and bridges drain; agents offer one flit each; every station,
for each direction, ejects the slot's flit if it has an entry for it (clockwise
first) or deflects it, then injects its inject-queue head if the slot is empty and
not I-tagged for another station, or counts a failure toward its I-tag; the rings
advance. The module's docstring cites the clause behind each rule.

**The deadlock proof.** `Network.permanent_deadlock` returns a set of ring
directions in which every slot holds a flit bound for a bridge whose eject queue
is full (with no entry held for an E-tagged flit), whose turn's transfer buffer
and inject queue on the other ring are full, and whose inject-queue head wants a
direction in the set. From such a state no flit in the set can ever move: the
check is sufficient, and `tests/test_model.py` also runs 5000 cycles past one to
confirm nothing moves. The resources are directions, not rings, because
`RTE-DIR-001` fixes a flit's direction at injection, so an inject-queue head waits
for one direction and blocks the queue behind it.

## Readings: what the tree leaves open and the model chooses

Each is a choice the clauses permit and do not make. None is a clause, and none
changes whether the Fig. 9 cycle can form (see the results).

1. **Bridge placement.** `ARCH-REF-001` fixes how many stations of each ring are
   bridges, not which ones. Bridges are spread evenly (`k·N/nb`): on a horizontal
   ring every second station, on a vertical ring stations 0 and 3. `placement=clustered`
   (bridges on stations `0 … nb−1`) is run as a variation.
2. **One injection per node interface per cycle.** The inject queue is one FIFO; only
   its head injects, in the direction `RTE-DIR-001` gave it.
3. **When the I-tag goes on.** After `Ti` failed cycles, on the first slot from the next
   cycle on that carries no I-tag and that the station cannot use (Q-002's "the next
   untagged one").
4. **A tag that is no longer needed.** If the head injects into another slot first, the
   tag stays on its slot until that slot comes back empty, and is then released.
5. **A marked flit before its entry frees** is deflected again and keeps its mark and
   its reservation. If it finds a free unreserved entry it takes it and its reservation
   is dropped (a case the rules leave unreachable in practice).
6. **Bridge turns** move one flit per stage per cycle; the transfer-to-inject move
   comes before the eject-to-transfer move, so a chain advances one stage per cycle.
7. **Agents** take at most one flit per cycle from their eject queue, and offer at most
   one per cycle to their inject queue, from a source FIFO of their own. At "full
   rate" an agent always has a flit ready. In closed-loop traffic a responder queues
   its responses in that FIFO, unbounded, so it always drains (`IO-NI-001`).

## Results

Every figure below was measured at commit `c1b411a9` by

```sh
python3 designs/ringnoc/model/campaign.py --out designs/ringnoc/model/results --jobs 10
```

and is read from [`results/summary.json`](results/summary.json) (one group per
row) and [`results/runs.tsv`](results/runs.tsv) (one row per run). The model is
deterministic per seed: the same command at `408c495f` gave every group
identically. "Deadlock" always means `Network.permanent_deadlock` proved one;
no run ended in an unproven stall (an accepted flit older than 50 000 cycles).
Defaults are [`ARCH-REF-001`](../ndf/10-architecture/topology.md)'s, `Tdrain = 0`
unless a row says otherwise.

### VER-DLK-001 on one die: the Fig. 9 traffic deadlocks (Q-004)

Every agent sends only across the turn at full rate — requesters to responders,
responders to requesters — from an idle network, with no SWAP anywhere (`c1b411a9`):

| configuration | runs | deadlocked | cycle of the proof (min / median / max) |
| --- | --: | --: | --- |
| reference instance | 100 | 100 | 64 / 96 / 192 |
| one crossing: only the agents of H0 and V0 send | 100 | 100 | 32 / 32 / 32 |
| bridges clustered on stations `0 … nb−1` | 100 | 100 | 96 / 128 / 224 |
| agents drain at `Tdrain = 16` | 100 | 100 | 320 / 640 / 1088 |
| `Qi = Qe = Bb = 8` | 20 | 20 | 128 / 160 / 192 |
| `Qi = Qe = Bb = 1` | 20 | 20 | 64 / 64 / 96 |
| `Bb = 8` | 20 | 20 | 96 / 128 / 192 |
| `Er = 4` | 20 | 20 | 96 / 96 / 160 |
| `Ti = 8` | 20 | 20 | 64 / 128 / 192 |
| `H = 2` | 20 | 20 | 128 / 192 / 256 |
| `H = 3` | 20 | 20 | 192 / 256 / 384 |
| half rings | 20 | 20 | 160 / 224 / 288 |
| one horizontal and one vertical ring, one bridge | 20 | 20 | 32 / 32 / 32 |
| `4 × 8` mesh, `Nh = 16`, `Nv = 8` | 10 | 10 | 256 / 352 / 480 |

The cycle is the paper's Fig. 9 at one RBRG-L1. In the one-crossing trace
([`results/trace_one_crossing.txt`](results/trace_one_crossing.txt), seed 1) the
proof holds at cycle 20, seven cycles after the last bridge move: all 16 slots of
H0 hold flits for bridge (0,0)'s horizontal-to-vertical turn, all 12 of V0 flits
for its vertical-to-horizontal turn, and both turns' eject queue, transfer buffer
and inject queue are full. In the reference-instance trace
([`results/trace_ref_fig9.txt`](results/trace_ref_fig9.txt), seed 1, proved at
cycle 79) the set is four directions, 26 slots — H1 clockwise and V0
counter-clockwise, with V2 and V3 clockwise feeding into H1 — and the cycle runs
through bridge (1,0)'s two turns.
No parameter in the tree's `explore=` ranges, and neither placement, prevents it;
larger buffers only delay it.

### Below full rate

The same traffic, and VER-DELIV-001's uniform traffic (a quarter of responder
traffic to a responder of its own ring), at offered loads per agent; 10 runs of
10⁶ cycles each (`c1b411a9`):

| offered load | Fig. 9 traffic: deadlocked | cycle (min / median / max) | uniform: deadlocked | cycle (min / median / max) |
| --: | --: | --- | --: | --- |
| 0.01 – 0.2 | 0 of 10 at each load | — | 0 of 10 at each load | — |
| 0.3 | 10 of 10 | 320 / 640 / 928 | 10 of 10 | 384 / 896 / 1568 |
| 0.5 | 10 of 10 | 96 / 128 / 160 | 10 of 10 | 96 / 160 / 192 |

At 0.2 the network delivers what is offered (4.80 flits per cycle). At 0.3 the
offer, 7.2 flits per cycle, is above what it carries, and every run deadlocks
within 1568 cycles. Open-loop traffic below saturation did not deadlock in 10
runs of 10⁶ cycles at any load; above it, every run did.

### Closed-loop request/response: Q-004's first reading

A requester keeps at most `k` requests outstanding; a responder answers every
request; both always drain (`IO-NI-001`). 10 runs of 10⁶ cycles, and 8 runs of
10⁷ cycles where marked (`c1b411a9`):

| k | Tdrain | runs × cycles | deadlocked | cycle (min / median / max) |
| --: | --: | --- | --: | --- |
| 1, 2, 4, 6, 7, 8 | 0 | 10 × 10⁶ | 0 at each | — |
| 6, 8 | 0 | 8 × 10⁷ | 0 at each | — |
| 10 | 0 | 10 × 10⁶ | 0 | — |
| 10 | 0 | 8 × 10⁷ | 2 | 4 331 040 / 5 804 576 / 5 804 576 |
| 11 | 0 | 8 × 10⁷ | 8 | 416 / 41 536 / 163 776 |
| 12 | 0 | 10 × 10⁶ | 10 | 480 / 4 128 / 13 632 |
| 16 | 0 | 10 × 10⁶ | 10 | 96 / 160 / 320 |
| 32 | 0 | 10 × 10⁶ | 10 | 96 / 160 / 192 |
| 4 | 16 | 10 × 10⁶ | 0 | — |
| 6, 8, 10, 11 | 16 | 8 × 10⁷ | 0 at each | — |
| 16 | 16 | 10 × 10⁶ | 5 | 217 536 / 526 688 / 565 728 |

Trace of the first `k = 12` deadlock:
[`results/trace_closed_k12.txt`](results/trace_closed_k12.txt). A response does
wait on a request: the requests filling a vertical direction hold up the bridge
turn whose inject queue holds the responses.

**A bound from counting.** A deadlock of the proven kind fills every slot of a
set of directions, `a` of them vertical and `b ≥ 1` horizontal, and the three
queues of at least `a + b` bridge turns. All of those flits are requests from, or
responses to, the requesters of the vertical rings involved (at most `min(a, 4)`
rings, 4 requesters each). At the defaults that is at least `18a + 20b` flits
against at most `4·k·min(a, 4)` outstanding, which no `a` satisfies for `k ≤ 5`.
So at the defaults, closed-loop traffic with at most 5 requests outstanding per
requester cannot form this deadlock. From `k = 6` the counting allows it; the
model saw it from `k = 10`, after millions of cycles. A run that does not deadlock
in 10⁷ cycles is evidence, not a proof.

### VER-LAP-001: extra laps at the defaults

Delivered flits by extra laps (deflections), summed over the runs (`c1b411a9`):

| traffic | runs × cycles | delivered | 0 | 1 | 2 | 3 | more |
| --- | --- | --: | --: | --: | --: | --: | --: |
| uniform, 0.05 | 5 × 10⁶ | 6 003 548 | 6 003 548 | 0 | 0 | 0 | 0 |
| uniform, 0.2 | 10 × 10⁶ | 48 002 073 | 47 978 856 | 23 100 | 107 | 10 | 0 |
| Fig. 9 traffic, 0.2 | 10 × 10⁶ | 48 004 859 | 47 993 925 | 10 901 | 32 | 1 | 0 |
| closed loop, k = 1 | 5 × 10⁶ | 11 998 189 | 11 998 188 | 1 | 0 | 0 | 0 |
| closed loop, k = 4 | 5 × 10⁶ | 35 271 720 | 35 265 833 | 5 880 | 7 | 0 | 0 |
| closed loop, k = 8 | 10 × 10⁶ | 77 766 006 | 75 778 362 | 1 434 454 | 391 517 | 117 999 | 43 674 (max 10) |
| one ring of 8, uniform 0.2 | 5 × 10⁶ | 8 000 872 | 8 000 868 | 4 | 0 | 0 | 0 |

With `Tdrain = 0` a second lap is rare below saturation (117 of 48 million flits
at uniform 0.2). It becomes common close to saturation: at `k = 8`, 2.6 % of flits
took at least one and 0.7 % two or more, nearly all of them at a bridge (0.03 %
at their destination), whose eject queue drains only as
fast as the other ring admits it.

### VER-STARVE-001: maxima under adversarial traffic (Q-010)

The longest wait of an agent's inject-queue head, the longest injection-to-
ejection time and the most extra laps of any delivered flit, read after 10⁴, 10⁵,
10⁶ and 4·10⁶ cycles; 3 runs each (`c1b411a9`). Destinations drain at the slowest
permitted rate, `Tdrain`:

| pattern | Tdrain | head wait | latency | laps | still growing after 10⁴? |
| --- | --: | --: | --: | --: | --- |
| one ring of 8, injection victim | 0 / 4 / 16 | 9 / 49 / 138 | 5 / 63 / 197 | 0 / 5 / 16 | no |
| one ring of 16, injection victim | 0 / 4 / 16 | 17 / 113 / 276 | 9 / 152 / 328 | 0 / 8 / 16 | head wait at Tdrain 4 until 10⁶ (99 → 113), then no |
| one ring of 8, hot spot | 1 / 4 / 16 | 27 / 43 / 139 | 59 / 95 / 335 | 6 / 9 / 33 | no |
| one ring of 16, hot spot | 1 / 4 / 16 | 103 / 120 / 279 | 207 / 251 / 603 | 12 / 14 / 33 | no |
| mesh, every requester to one responder | 0 / 4 / 16 | 43 / 85 / 277 | 274 / 569 / 1960 | 24 / 49 / 169 | no |

Every maximum stopped growing, and no flit in flight at a checkpoint had more
laps than the delivered maximum. That is all VER-STARVE-001 can show until Q-002
and Q-010 give bounds to compare with. It is no counterexample to Q-010 either:
these patterns are adversarial in the criterion's sense, not built to starve one
unmarked flit, and the extra laps grow with `Tdrain` as a slow drain forces them
to.
