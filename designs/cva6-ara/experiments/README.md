# `designs/cva6-ara/experiments/`

Runs this design is **not for**. Empty, and for a different reason than
[`rv32i`'s](../../rv32i/experiments/README.md).

This tree **projects RTL another repository owns**
([`D-0004`](../ndf/decisions/D-0004.md)): the SystemVerilog is vendored under
[`hw/`](../hw/README.md), the SoC workspace owns the SoC top that sets the
configuration, and 18 of the 23 flow stages are `n/a` because generating
pyCircuit for this design would fork upstream Ara. An experiment here therefore
measures **somebody else's design**, and the two things that follow are what
this file exists to say.

**It must be reproducible against a pin, or it measures nothing.**
[`hw/`](../hw/README.md) pins Ara at `ab4158ae` (the SoC workspace's own pin) and carries
the patch set that turns it into the simulation RTL the clauses describe. An
experiment that does not record which pin and which patches it ran against
cannot be re-run, and a number nobody can re-run is not evidence — it is a
memory. Every `README.md` here states the pin in its result.

**A finding about upstream is not a finding about this tree.** If a measurement
says something is slow, wrong or surprising, the clause it contradicts is
usually `origin-status=interpretation` and the fix is upstream or in the SoC workspace,
not here. The place for that is
[`ndf/open/`](../ndf/open/) — a `Q-*` with the measurement attached — and
[`TODO.md`](../../../TODO.md) under upstream contributions.

Experiments this tree would want, when it wants one:

- **2 lanes against 4**, at fixed VLEN — the configuration axis the SoC workspace
  actually turns, and the one every area number here is quoted against;
- **VLEN 2048 against 1024**, which moves the vector register file and little
  else, and is therefore the cheapest read on how much of the area is storage;
- **the synthesis-compat rewrites measured**, since
  [`designs/README.md`](../../README.md) calls them "the measured delta" and
  nothing here has measured them.

```sh
scripts/experiment.py list --design cva6-ara        # nothing yet
```

The shape, when the first one lands: `experiments/<slug>/` carrying `README.md`
and an executable `run.sh`, writing to
`designs/cva6-ara/build/experiments/<slug>/`.
[`../../fir/experiments/`](../../fir/experiments/README.md) is the worked
example.
