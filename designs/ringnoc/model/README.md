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
