# `designs/rv32i/experiments/`

Runs this design is **not for**. Empty so far.

`rv32i` has an implementation now — a pyCircuit 6 core written from the clauses
(`hw/`), held to the golden model on the RTL and both netlists and placed and
routed through `signoff` by the flow — so an experiment here would have a
subject. None has been written yet. The ones worth running first:

- **the same clock-period sweep [`fir` carries](../../fir/experiments/clock-sweep/README.md)**,
  which is the one this tree wants first — a single-cycle Harvard core has its
  whole critical path through the ALU and the register file, and where that path
  lands in ASAP7 is not something the clauses can state in advance
  ([`CON-FMAX-001`](../ndf/40-constraints/constraints.md) states no frequency);
- **what the missing CSRs, traps and privilege modes would cost**, which is the
  scope restriction [`ndf/README.md`](../ndf/README.md) declares and the one
  number that would make it an engineering decision rather than a simplification.

```sh
scripts/experiment.py list --design rv32i           # nothing yet
scripts/design-consistency.py rules                 # the shape one would take
```

The shape, when the first one lands: `experiments/<slug>/` carrying `README.md`
(the question, the method, the recorded result) and an executable `run.sh`, with
everything it generates going to `designs/rv32i/build/experiments/<slug>/`.
[`../../fir/experiments/`](../../fir/experiments/README.md) is the worked
example.
