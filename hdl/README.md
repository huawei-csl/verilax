# `hdl/` — RTL generation and the hardware flows

A design here is written in Python (the pyCircuit cycle-aware DSL, under
`designs/<name>/rtl/`). **There is no `.v` or `.sv` file committed anywhere in
this repository**: Verilog is a build product two tool-hops away.

```text
designs/fir/rtl/fir6_top.py  --hierarchical-->  fir6_top.mlir
                        pycc --emit=verilog -->  fir6_top.v  --> yosys / ORFS
```

This directory holds the scripts that walk that path and the checks that ask
whether the result still means what the Python did. What they *write* is not
here: every generated file lands under the design that produced it, in
`designs/<name>/build/` (see [`../scripts/README.md`](../scripts/README.md)).

| Path | What it is |
| --- | --- |
| [`scripts/gen-rtl.sh`](scripts/gen-rtl.sh) | Python DSL → MLIR → synthesisable Verilog, plus the single-driver gate and an optional yosys elaboration check |
| [`scripts/gen-backends.sh`](scripts/gen-backends.sh) | Emits the MLIR **once** and lowers that one file to both C++ and Verilog |
| [`scripts/conform.sh`](scripts/conform.sh) | One acceptance suite pointed at three artifacts: the emitted Verilog, the mapped netlist, the routed netlist |
| [`scripts/synth.sh`](scripts/synth.sh) | yosys → ASAP7 cells, area and a pre-layout timing bound |
| [`scripts/lec.sh`](scripts/lec.sh) | Is the mapped netlist still the RTL? Module by module, under a per-module SAT budget |
| [`scripts/pnr.sh`](scripts/pnr.sh) | ORFS to a routed GDS, one clock per run; `--clock-ns` explores beside the target without touching it |
| [`scripts/signoff.sh`](scripts/signoff.sh) | DRC, LVS and a gate-level simulation of what was routed |
| [`scripts/depth.sh`](scripts/depth.sh) | How many gates deep is each module? Longest register-to-register chain |
| [`scripts/drc-control.sh`](scripts/drc-control.sh) | ORFS's own `gcd` through the same DRC deck, so a platform violation can be told from ours |
| [`verif/`](verif/README.md) | Does the toolchain emit what the DSL meant? A tiny design, both backends, one Python oracle |
| `scripts/local.env` | Optional, git-ignored. Your host's interpreter and tool paths (see below) |

Nothing here is run directly in normal use —
[`../scripts/flow.sh`](../scripts/README.md) drives all of it, in order, and
records what each stage produced. Each script also stands alone with
`--design <name>`, which is what makes a single stage re-runnable.

## `scripts/local.env`

Git-ignored, per-clone, sourced first by `flow.sh` and by the scripts above;
real environment variables still win. It is where a host's paths go:

```sh
# a venv with click, pyyaml and pytest — the frontend and the unit stage need them
PYTHON="${PYTHON:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/.venv/bin/python}"

# ORFS carries the flow scripts and the ASAP7 PDK, but no binaries
export OPENROAD_EXE=/path/to/openroad
export YOSYS_EXE=/path/to/yosys
export KLAYOUT_CMD=/path/to/klayout
```

`pycc` is the one tool this repository builds rather than finds. It comes from
the pinned pyCircuit checkout and needs an LLVM/MLIR 19.1.7 prefix to build
against — see [`../toolchains/README.md`](../toolchains/README.md).
