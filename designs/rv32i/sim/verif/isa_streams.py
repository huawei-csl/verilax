#!/usr/bin/env python3
"""The two streams the `isa` stage joins: the core's, read off its ports, and the model's.

    designs/rv32i/sim/verif/isa_streams.py --out DIR [--max-cycles N] [--programs N]

Writes DIR/design.jsonl and DIR/model.jsonl in the shape
`scripts/stream_join.py` reads, one stream per corpus program
(VER-CORPUS-001), and prints one summary line.

THE CORE'S SIDE is the `program-runner` of this design: the Verilator harness
`tests/rv32i_sim.py` builds over the emitted Verilog, booting each program
with `tests/rv32i_boot.composite` as the `conform-*` legs do (the core cannot
be handed its 32 initial registers any other way). Every port every cycle
comes back, and the projection below reads the stream's events out of those
ports exactly as VER-OBS-001 states, field by field and nothing more:

  retire n   pc       imem_addr_o in running cycle n
             next_pc  imem_addr_o in running cycle n + 1
  halt       pc       imem_addr_o in the last running cycle, the one that detects it
             fault    fault_o in the first cycle halt_o is high

A running cycle is one with rst_ni high and halt_o low. The registers are not
here because no port carries them (VER-OBS-001), and the comparator says so.

THE MODEL'S SIDE is `tests/rv32i_model.py` (VER-MODEL-001) run over the same
composite image from reset, every field of its Retire and Halt.

THE BOUND is the stage's `--max-cycles`, read on both sides as the same number
of instructions: the model takes at most N steps, the core at most N running
cycles plus the one that shows the halt. A stream that reaches it without a
halt ends `bound`, and the comparator reports it as still running. On the
core's side the last running cycle of such a stream is dropped: whether it
retired or detected a halt is told by the cycle the bound cut off.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parents[2] / "tests"
sys.path.insert(0, str(TESTS))

import rv32i_boot  # noqa: E402
import rv32i_model as arch  # noqa: E402
import rv32i_sim  # noqa: E402
from rv32i_corpus import corpus  # noqa: E402

RESET_CYCLES = 2


def project(name: str, cycles: list[dict]) -> list[dict]:
    """VER-OBS-001: the core's events, read off one per-cycle port trace."""
    i = 0
    while i < len(cycles) and not cycles[i]["rst_n"]:
        i += 1
    running: list[dict] = []
    halted = None
    for c in cycles[i:]:
        if not c["rst_n"]:
            raise SystemExit(f"isa_streams: {name}: reset asserted mid-run, which this "
                             "stage never drives")
        if c["halt"]:
            halted = c
            break
        running.append(c)
    out = [{"stream": name, "event": "retire", "pc": a["imem_addr"],
            "next_pc": b["imem_addr"]} for a, b in zip(running, running[1:])]
    if halted is not None and running:
        out.append({"stream": name, "event": "halt", "pc": running[-1]["imem_addr"],
                    "fault": halted["fault"]})
        out.append({"stream": name, "end": "halt"})
    else:
        out.append({"stream": name, "end": "bound"})
    return out


def model_stream(name: str, image: dict, max_steps: int) -> list[dict]:
    model = arch.RV32I(dict(image), regs=[0] * 32)
    events = arch.run(model, max_steps)
    out = []
    for e in events:
        if isinstance(e, arch.Halt):
            out.append({"stream": name, "event": "halt", "pc": e.pc, "fault": e.fault})
        else:
            out.append({"stream": name, "event": "retire", "pc": e.pc,
                        "regs": list(e.regs), "next_pc": e.next_pc})
    ended = bool(events) and isinstance(events[-1], arch.Halt)
    out.append({"stream": name, "end": "halt" if ended else "bound"})
    return out


def write(path: Path, records: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--max-cycles", type=int, default=60000)
    ap.add_argument("--programs", type=int, default=0, help="the first N programs only (0: all)")
    args = ap.parse_args(argv)

    programs = corpus()
    if args.programs:
        programs = programs[:args.programs]
    images = [rv32i_boot.composite(p) for p in programs]
    sched = [0] * RESET_CYCLES
    try:
        traces = rv32i_sim.sim().run(rv32i_sim.Job(sched, args.max_cycles + 1, m) for m in images)
    except rv32i_sim.HarnessError as e:
        print(f"isa_streams: {e}", file=sys.stderr)
        return 2
    design, model = [], []
    for p, image, trace in zip(programs, images, traces):
        design += project(p.name, trace)
        model += model_stream(p.name, image, args.max_cycles)
    args.out.mkdir(parents=True, exist_ok=True)
    write(args.out / "design.jsonl", design)
    write(args.out / "model.jsonl", model)
    print(f"isa_streams: {len(programs)} programs, {rv32i_sim.TALLY['cycles']} cycles driven on "
          f"{rv32i_sim.VERILOG.name}, bound {args.max_cycles}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
