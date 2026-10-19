# `designs/rv32i/experiments/`

Runs this design is **not for**. Empty, and the reason is worth stating rather
than leaving as an absence.

`rv32i` is a specification: [`design.yaml`](../design.yaml) declares no `rtl:`
block, its `impl` stage reports the gap, and `rtlsim`, `check-backends`, `sweep`,
`coverage` and `isa` are `unserved` — owed, and not servable by anything in this
repository yet. There is no netlist to place, no model to run a program on, and
therefore nothing a measurement could be *of*. An experiment here would be a
script with no subject.

What it gets first is an implementation (TODO #87 standing behind the gate a
future `ndf2rtl` run needs), and the experiments worth running arrive with it:

- **the same clock-period sweep [`fir` carries](../../fir/experiments/clock-sweep/README.md)**,
  which is the one this tree would want on day one — a single-cycle Harvard core
  has its whole critical path through the ALU and the register file, and where
  that path lands in ASAP7 is not something the clauses can state in advance;
- **a comparison against the golden model's own cycle count**, once there is a
  cycle model to disagree with;
- **what the missing CSRs, traps and privilege modes would cost**, which is the
  scope restriction [`ndf/README.md`](../ndf/README.md) declares and the one
  number that would make it an engineering decision rather than a simplification.

Until then this directory holds this file, which is the honest state: the
convention is here, the subject is not.

```sh
scripts/experiment.py list --design rv32i           # nothing yet
scripts/design-consistency.py rules                 # the shape one would take
```

The shape, when the first one lands: `experiments/<slug>/` carrying `README.md`
(the question, the method, the recorded result) and an executable `run.sh`, with
everything it generates going to `designs/rv32i/build/experiments/<slug>/`.
[`../../fir/experiments/`](../../fir/experiments/README.md) is the worked
example.
