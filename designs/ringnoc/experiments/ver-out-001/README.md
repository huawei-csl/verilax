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

**The result.** Not yet recorded.
