# VER-OUT-001 — the closed-loop campaign on the RTL

**The question.** [`VER-OUT-001`](../../ndf/50-verification/acceptance.md): on the
reference instance, with every requester keeping exactly `Kout = 5` requests
outstanding ([`IO-OUT-001`](../../ndf/30-interfaces/node.md)), every responder
answering each request and every agent draining within `Tdrain`, does a random
campaign of at least 8 runs of 10⁷ cycles, at `Tdrain = 0` and `Tdrain = 16`,
run with no deadlock under VER-MODEL-001's scoreboard? And does the control — 12
outstanding at `Tdrain = 0` — find the cycle, which shows the campaign can?

**The method.** [`campaign.py`](campaign.py) drives the Verilator model of the
generated Verilog (`designs/ringnoc/tests/ringnoc_sim.py`, its `campaign` mode)
once per run, in parallel. A run stops as a stall when an accepted flit is older
than 50 000 cycles; one that reaches 10⁷ cycles stops issuing requests and runs
until the network is empty, so its scoreboard must end empty. Each run's seed
picks the responders and the payloads.

```sh
hdl/scripts/gen-rtl.sh --design ringnoc
scripts/experiment.py run ringnoc/ver-out-001            # 24 runs, 8 at a time
scripts/experiment.py run ringnoc/ver-out-001 -- --quick # 10⁵ cycles each
```

**The result** (2026-12-15, at `567fa89a`, the command above with `--jobs 8`; the
RTL, the driver and this script are byte-identical to those of the branch commit
that ran it). Read from `designs/ringnoc/build/experiments/ver-out-001/summary.tsv`:

| group | runs × cycles | stalled | scoreboard errors | flits delivered | longest acceptance-to-delivery |
| --- | --- | --: | --: | --: | --: |
| `Kout = 5`, `Tdrain = 0` | 8 × 10⁷ | 0 | 0 | 596 284 450 | 64 cycles |
| `Kout = 5`, `Tdrain = 16` | 8 × 10⁷ | 0 | 0 | 67 959 186 | 966 cycles |
| control: 12 outstanding, `Tdrain = 0` | 8 × up to 10⁷ | 8 | 0 | 292 122 | 186 cycles |

Every `Kout = 5` run reached 10⁷ cycles and then drained to an empty scoreboard.
Every control run stalled: the watchdog fired between cycle 50 135 and 66 224,
so the oldest flit stopped moving between about cycle 135 and 16 224. The
criterion is met on the RTL. It is evidence, not a proof (VER-FORMAL-001): the
counting argument of DLK-L1-001 is what says `Kout = 5` cannot deadlock here.
