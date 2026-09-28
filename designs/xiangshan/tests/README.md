# `designs/xiangshan/tests/`

Two gates, and between them they are everything about this design that this
repository can check for itself.

| File | What it holds | Flow stage |
| --- | --- | --- |
| `test_ndf_surface.py` + [`data/`](data/README.md) | every parameter clause against the vendored Chisel it was read out of — `VER-PARAM-001` | `params` |
| `test_fw_stream.py` | the benchmark `CON-IPC-001` measures, built here, against the instruction count `CON-SAME-001` states — `VER-SAME-001`'s static half | `unit`, after `fw` |

```sh
.venv/bin/python -m pytest designs/xiangshan/tests -q
scripts/flow.sh --design xiangshan --to fw
```

## What makes these gates rather than comparisons

**Nothing is written down twice.** The surface map holds extractions, not
numbers: a clause value is read out of the clause when the test runs, and the
source value is parsed out of the Chisel when
[`../hw/xs_params.py`](../hw/xs_params.py) imports. `test_fw_stream.py` reads its
expected instruction count out of `CON-SAME-001` and counts the rest from the
objects the `fw` stage built.

That matters because the obvious shortcut — tabulate the parameters once, compare
the table — produces a suite that agrees forever, including after a pin move that
changed the design. `test_the_reader_transcribes_no_parameter_value` enforces the
rule structurally: assigning a literal to any compared constant fails.

## What they do not establish

They check **configuration**, not elaboration. A green row says a clause states
what the pinned Chisel configures; nothing here elaborates that Chisel, so
nothing here knows what it would build
([`Q-003`](../ndf/open/Q-003.md)). Where the two could differ, the tree says so
rather than guessing — [`MEM-DC-002`](../ndf/20-behavior/memory.md) is
`level=tbd` and [`Q-001`](../ndf/open/Q-001.md) holds why.

And they are not conformance. The conformance evidence for this design exists —
663,689 instructions co-simulated against a golden model — and was produced in
another repository on a toolchain this one does not carry
([`ISA-CONF-002`](../ndf/30-interfaces/isa.md),
[`Q-006`](../ndf/open/Q-006.md)).

## Skips are meaningful here

Both files skip rather than fail when their input is absent, and the skip reason
names the command that fixes it: the surface gate needs
`designs/xiangshan/hw/xiangshan` initialised, and the firmware gate needs `fw` to
have run. A fresh clone should see two skips and no failures — not a red suite
about a design nobody has fetched yet.
