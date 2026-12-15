# `designs/ringnoc/tests/` — the model's tests, and the implementation's

Two suites share this directory. `test_model.py` holds the cycle-level model
([`../model/`](../model/README.md)) to the clauses with directed tests. The rest
holds the implementation ([`../hw/`](../hw/README.md)) to the model and to the
clauses, through a Verilator harness over the generated Verilog — or, under
`hdl/scripts/conform.sh`, over the mapped or routed netlist.

| File | What it is |
| --- | --- |
| [`test_model.py`](test_model.py) | the model's directed tests (VER-PRI-001's cases, routes, the deadlock proof) |
| [`ringnoc_trace.py`](ringnoc_trace.py) | runs the model under one of its traffic patterns and records what every agent offered and took, every cycle |
| [`ringnoc_sim.py`](ringnoc_sim.py) | builds the Verilator model with [`sim/ringnoc_sim.cpp`](sim/ringnoc_sim.cpp) as its driver; `replay` and `campaign` |
| [`test_rtl_lockstep.py`](test_rtl_lockstep.py) | the network against the model, cycle for cycle, every node interface, every bit |
| [`test_ver_out.py`](test_ver_out.py) | VER-OUT-001's closed-loop runs at `Kout`, and its control at 12 |
| [`test_ringnoc_structure.py`](test_ringnoc_structure.py) | the source's constants and topology against `ringnoc_params.py`; the emitted top's ports |
| [`test_ndf_surface.py`](test_ndf_surface.py), [`data/ndf_rtl_surface.yaml`](data/ndf_rtl_surface.yaml) | the surface map: every number of `ringnoc_params.py` against its clause |

```sh
hdl/scripts/gen-rtl.sh --design ringnoc     # the Verilog the harness drives
python3 -m pytest designs/ringnoc/tests     # everything
```

## The oracle

The model is the oracle ([`D-0007`](../ndf/decisions/D-0007.md)): written from
the clauses before any RTL and importing nothing from it. A replay is stricter
than [`VER-MODEL-001`](../ndf/50-verification/acceptance.md)'s multiset: the
network must take, in the cycle the model took it, every flit the model's agents
offered, and hand over, in the cycle and bit for bit, every flit the model
delivered. A campaign is VER-MODEL-001 itself: a multiset of accepted flits per
destination, each delivery found and removed, the board empty at the end.

## The acceptance criteria, and what discharges each

| Criterion | On the implementation |
| --- | --- |
| VER-MODEL-001 | every replay and every campaign |
| VER-DELIV-001 | every pair one flit at a time, and the four payload patterns over every pair (`test_rtl_lockstep.py`); uniform traffic below and above saturation, and a hot spot, as replays of a few thousand cycles. Not run: 10⁶ flits per load on the implementation |
| VER-NOSTALL-001 | not run as an assertion on the implementation's register stages; the model checks its own conservation, and the replays hold the implementation to the model's deliveries |
| VER-PRI-001 | by the model's directed tests and the replays; no directed test drives the implementation's station alone |
| VER-STARVE-001 | the model's measurements ([`../model/README.md`](../model/README.md)); the hot-spot replays hold the implementation to the same traffic |
| VER-LAP-001 | the model's histogram; the implementation exposes no lap count, and the replays make its deliveries the model's |
| VER-ROUTE-001 | every pair one at a time: each latency is the model's, so each ring change, crossing and direction is |
| VER-DLK-001 | the one-die half: the full-rate Fig. 9 replays, which deadlock in the model, deadlock identically in the implementation. The two-die half: not implemented (D-0007) |
| VER-OUT-001 | `test_ver_out.py`'s short runs; the clause's full campaign, met on the RTL at `567fa89a`, is [`../experiments/ver-out-001/`](../experiments/ver-out-001/README.md) |
| VER-FORMAL-001 | not done |
