# `designs/fir10ghz/tests/` — conformance against the NDF

One test file per `VER-*` clause of
[`../ndf/50-verification/acceptance.md`](../ndf/50-verification/acceptance.md),
plus one for the structural MUSTs that carry no acceptance criterion of their
own and one for the verification model itself. These clauses are normative: a
test that checks less than its clause asks for is worse than no test, because
the gate then reports green over a hole.

The model these tests compare against is not theirs to choose either. It is
specified in [`../ndf/50-verification/model.md`](../ndf/50-verification/model.md)
— the oracle, the cycle reference beside it, and the stimulus vocabulary — and
`test_model.py` is `VER-SELF-001`, the criterion over that file.

```sh
python3 -m pytest designs/fir10ghz/tests -q        # ~6 s cold, ~2 s warm
scripts/ndf2rtl.py --design fir10ghz --gate-only   # this, behind the four gates before it
```

| File | Clause | What it establishes |
| --- | --- | --- |
| [`test_golden.py`](test_golden.py) | `VER-GOLD-001` | 10⁶ random streams, every length 1–12, the corner coefficient sets, single-tap delay-and-gain |
| [`test_range.py`](test_range.py) | `VER-RANGE-001` | `+98304` and `-97536` exactly; every `r[k]` inside `[-m*16256, m*16384]` and attaining both ends |
| [`test_stream.py`](test_stream.py) | `VER-STREAM-001` | 10⁶ consecutive accepted samples; `y_valid` is `x_valid` delayed by one; no sequence, set or state stalls |
| [`test_idle.py`](test_idle.py) | `VER-IDLE-001` | gapped and back-to-back runs agree; a long mid-stream gap neither drains nor leaks |
| [`test_reset.py`](test_reset.py) | `VER-RESET-001` | IO-RST-001's reset (`rst` 2 cycles, 2 quiet) clears everything from any reachable state; the first six results are already exact; 24 layouts of a two-cycle reset tree (`sim/rst-skew/`) match the reference |
| [`test_coef.py`](test_coef.py) | `VER-COEF-001` | the impulse response reads the cells back in order; partial loads rotate; `c_shift` with `x_valid` is flagged |
| [`test_coef_window.py`](test_coef_window.py) | `VER-COEF-002` | the five-result mixed window term for term, its edges, the drain, and that idling is not a drain |
| [`test_params.py`](test_params.py) | `IO-SIG-001`, `ARCH-BLOCK-001`, `CON-RES-001`, `PRM-ACCW-001` | the port list, six cells, the valid pipeline, the output register and one adder, 717 flip-flops, no multiplier or adder in a cell, the per-cell width table |
| [`test_model.py`](test_model.py) | `VER-SELF-001` | the verification model against its own clauses — the oracle imports nothing from `../rtl/` and computes past 2³¹, the mixed oracle reduces to it, the cycle reference agrees with it from `n = 0`, every stimulus pattern matches its clause, the generator is `splitmix64`, and a count below a clause's floor raises |
| [`test_ndf_surface.py`](test_ndf_surface.py) | all 78, bucketed | the clause-to-code surface map — 27 facts read out of their clauses at run time, every constant owned, 153 predicted against 153 synthesised |

[`data/ndf_rtl_surface.yaml`](data/README.md) is the map the last row asserts.
It is the only file here that reads the *pyCircuit parameters* rather than the
emitted Verilog, and deliberately so: it compares what the generator was told
against what the clauses say, which is a different question from what the
hardware then does.

## What is under test — three artifacts, one suite

Not the pyCircuit source, and not a Python re-description of it: a golden-model
comparison against a second model of the same source would prove the two agree
and nothing about the hardware. `VER-DUT-001` requires the same oracle and the
same stimulus against each of the three descriptions the flow produces, and
`scripts/flow.sh` runs them as three stages through
[`hdl/scripts/conform.sh`](../../../hdl/scripts/conform.sh):

| Stage | Artifact | Selected |
| --- | --- | --- |
| `conform-rtl` | `hdl/build/fir10ghz/fir6_top.v` | `-m "needs_sim or needs_rtl"` |
| `conform-synth` | `hdl/build/fir10ghz/synth/fir6_top.mapped.v` + ASAP7 cells | `-m needs_sim` |
| `conform-pnr` | `…/pnr/results/asap7/fir6_top/base/6_final.v` + ASAP7 cells | `-m needs_sim` |

The markers are [`conftest.py`](conftest.py)'s: `needs_sim` is added to any test
that requests the `sim` fixture, so a conformance test cannot forget it, and
`needs_rtl` marks the structural tests that read the emitted Verilog — those
belong to the RTL leg alone, because a netlist of ASAP7 cells has no `dff`
storage child to count. What carries neither marker needs no artifact at all and runs in
`unit`, before anything is built: the model's own self-check and the surface map.

Verilator is required in every leg, and its absence is a failure rather than a
skip. The gate legs additionally pass `--x-assign 0 --x-initial 0`: ASAP7
flip-flops have no reset pin, so a gate netlist's registers come out of the
simulator undefined. What makes the legs run anyway is that every pattern starts
with `reset` — the flags are there so the verdict does not depend on a
simulator's X policy, which was measured and is not what makes the difference
(`D-0008`).

| Module | Role |
| --- | --- |
| [`fir6_model.py`](fir6_model.py) | the verification model of [`model.md`](../ndf/50-verification/model.md), transcribed: the oracle (`VER-MODEL-001`), the mixed oracle (`VER-MODEL-002`), the stimulus vocabulary (`VER-STIM-001`), the cycle reference (`VER-REF-001`) and the generator (`VER-PRNG-001`) |
| [`fir6_sim.py`](fir6_sim.py) | builds the harness once into `hdl/build/fir10ghz/sim/`, drives cycle vectors, and holds the `IO-COEF-003` interface assertion; its reset-skew rewrite (`skewed_verilog`) takes either front end's Verilog |
| [`fir6_build.py`](fir6_build.py) | where this run's artifacts are: `designs/fir10ghz/build/`, or the root the flow moved it to (`--build`, or `--hdl spire`'s `designs/fir10ghz/build/spire/`) |
| [`fir6_netlist.py`](fir6_netlist.py) | the structural reader the `needs_rtl` tests use, for either front end's Verilog: pyCircuit's module hierarchy, or Spire's flat module read by register name, reset arm, `(* keep *)` and next-state cone (`../hw-spire/`) |
| [`fir6_drive.py`](fir6_drive.py) | reset / load / stream / drain patterns the clause tests share |
| [`sim/fir6_sim.cpp`](sim/fir6_sim.cpp) | the Verilator harness, and the bulk engine `VER-GOLD-001`'s 10⁶ streams run inside |

## What a leg drove, recorded rather than inferred

"96 passed" says how many clauses a leg was asked. It says nothing about how much
of the artifact was exercised, and for this suite the two differ by five orders of
magnitude — 96 tests, **6 499 015 compared results**. So the session records both,
into `stimulus.tsv` in the leg's own output directory, and
[`hdl/scripts/conform.sh`](../../../hdl/scripts/conform.sh) puts them in the
verdict row and the flow report beside the pass count:

```text
compared   comparisons made against an INDEPENDENT oracle    required
matched    of those, the ones that agreed                    required
oracle     independent | co-generated  (default independent) optional
subject    what was compared, if not this design             optional
traces  streams  cycles  samples       this suite's own context
```

The tally comes from [`fir6_sim.py`](fir6_sim.py), which counts what it actually
drove: a session cannot state a floor it did not run. A run that drove nothing —
`--collect-only`, or `unit`'s `-m "not needs_sim and not needs_rtl"` — writes **no
file at all** rather than a row of zeros, because "this leg recorded nothing" and
"this leg drove nothing" are different claims and only the second would be a lie.

## Why part of the golden model is in C++

`VER-GOLD-001` asks for 10⁶ random streams, which is ~6.5 million results.
`D-0006` records that decision and `VER-PIN-001` its terms. The interpreter
these flows use is the repository venv (see `hdl/scripts/local.env`), which has
no numpy, and building that much stimulus in pure Python is minutes rather than
seconds. So the bulk comparison runs inside the harness — and
`test_golden.py::test_bulk_engine_agrees_with_the_python_model` runs first,
re-deriving the harness's own streams from a Python transcription of the same
PRNG and checking them against `fir6`. Without that, the bulk verdict would be
the C++ golden checking the C++ golden. `VER-PIN-001` sets the sizes that pin
costs — 2000 streams for the generator, 400 for the oracle — and `test_model.py`
asserts they have not drifted below it.
