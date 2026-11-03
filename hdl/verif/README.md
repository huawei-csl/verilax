# `hdl/verif/` — does the generated RTL implement the design?

`gen-rtl.sh` produces a netlist. That the netlist *elaborates* says almost
nothing about whether it means the same thing as the Python it came from. This
directory holds the checks that ask the harder question, at unit level: link
one design once, emit both pyCircuit backends from it (C++, and Verilog by the
`gen-rtl.sh` route) and compare **both against a Python reference model** — not
against each other.

| File | What it is |
|------|------------|
| [`reference_model.py`](reference_model.py) | The oracle: the language's own semantics, written as plain Python |
| [`repro_multiwrite.py`](repro_multiwrite.py) | pyCircuit 6 source: one register, three guarded writes in one Rule |
| [`verify_rtl.py`](verify_rtl.py) | Compiles+links once, emits C++ and Verilog from that `.ac`, drives all three, diffs every cycle |
| [`pyc4/`](pyc4/) | The same three for pyCircuit 4 and `pycc`, kept whole while designs still use it (TODO #152) |

`verify_rtl.py` checks the compiler the run's design trusts: under
`scripts/flow.sh`, which exports `DESIGN`, a design whose `rtl.pycircuit:` is
not 6 is handed to `pyc4/verify_rtl.py`. Run by hand it checks pyCircuit 6.

This is a check of the TOOLCHAIN, not of any design in `designs/`. It is
exhaustive over a tiny design whose only job is to exercise the emitter, which
is what makes a disagreement here a finding about the compiler rather than about
whatever was being generated when it surfaced. `scripts/flow.sh` runs it as the
`check-pycc` stage (named `verify-rtl` until 2026-10-19), for that reason: a run whose backends disagree has nothing
to say about the design it was measuring. The stage keeps its name although
pyCircuit 6 has no `pycc`: it checks the `pycircuit` compiler that replaced it.

A third question neither of these answers: did a *rewrite* change what a module
does? `lec.sh` compares combinational cones between the same registers, so a
change that moves logic ACROSS a register — retiming a multiply into the stage
after it — is precisely what it cannot referee. Answering it needs sequential
equivalence: elaborate the module from a git ref and from the working tree,
lower both through `pycircuit`, verilate both and diff every cycle under identical
stimulus. No script here does that yet.

```sh
# what it would look like
hdl/verif/equiv_rtl.py --module mac_cell --before HEAD           # working tree vs HEAD
```

It would be a check, not a proof — N random cycles, not all inputs — so it
would have to print the N, and refuse outright when the port list changes,
because a rewrite that moves the interface is not the kind of change a diff can
referee.

## The defect this was built for

A free list issuing one **guarded write** per enqueue port to the same signal —
the pattern `repro_multiwrite.py` reduces (old-frontend spelling; the repro is now
three `if we_i: slot = data_i` in one pyCircuit 6 Rule):

```python
for i in range(enq_width):
    fifo[s].assign(free_tag[i], when=hit & free_valid[i])
```

The DSL contract for that is a priority chain — later writes override earlier
ones, and with no guard true the register holds. Pre-`2d66cf1` pyCircuit instead
emitted one `pyc.assign` per call, each defaulting to the register's *current*
value rather than to the running next-state value. Two consequences from one
root cause:

- **Semantic.** The last assign decides unconditionally (`cN ? vN : q`), so
  guards `c0…cN-1` are dead. In the scalar free list — six enqueue ports — only
  port 5's enqueue could ever take effect. This is wrong in the **C++ backend
  too**, so "the netlist disagrees with the C++ model" understates it: neither
  backend matched the design.
- **Structural.** N assigns to one wire is N continuous drivers in Verilog,
  which is undefined. On the design this was found in: **322 nets / 1 476
  drivers**, 1 154 of them redundant.

Both fixes went into the old frontend at `2d66cf1`. pyCircuit 6 (PTO-ISA)
replaced that compiler outright — the JIT frontend, `CycleAwareDomain` and
`pycc` are gone — so the old fix proves nothing about it; the repro was ported
to the new source language (`if we_i: slot = data_i`, three times, in one Rule)
and the check asks the question again. The pre-fix frontend can no longer be
pointed at with `--pycircuit`: this script speaks only the pyCircuit 6 tools.

## Why Python is the oracle and not the C++ backend

Because for this pattern both generated backends implement the same wrong thing,
so neither can referee the other: C++ is deterministically wrong (last write
wins unconditionally), Verilog is undefined.
[`reference_model.py`](reference_model.py) states the DSL's contract directly as
a later-wins priority chain and is deliberately not derived from either emitter,
which keeps it a valid oracle even when both backends agree with each other and
are both wrong.

Once the frontend fix is in, the two backends *do* become comparable — one
`pyc.assign` per net means the C++ statement and the Verilog continuous assign
denote the same function — and that is what `sim/verif/` tests at scale.

Under pyCircuit 6 the argument for an outside oracle is stronger, not weaker:
both targets are emitted from ONE verified linked design, so anything that goes
wrong in capture, Rule lowering or link reaches C++ and Verilog identically, and
the two would agree with each other on the wrong answer. `verify_rtl.py` says so
when it sees exactly that signature (both wrong, no C++/Verilog disagreement).

## Running it

```sh
git submodule update --init toolchains/pycircuit    # and build it — see toolchains/README.md
hdl/verif/verify_rtl.py                             # exit 0 iff both backends match Python
hdl/verif/verify_rtl.py -v                          # ... and print every cycle
hdl/verif/verify_rtl.py --keep                      # keep the build dir and print its path
hdl/verif/verify_rtl.py --pycircuit /other/checkout # measure a different pyCircuit 6
hdl/verif/verify_rtl.py --tally out/stimulus.tsv    # what flow.sh's check-pycc stage runs
```

The route, per run, in a fresh temporary directory:

1. `pycircuit compile` the repro (captured, never run) and `pycircuit link` it
   once, rooted at `repro_multiwrite.Multiwrite` → `repro_multiwrite.ac`;
2. `pycircuit emit --target cpp` from that `.ac`, compiled with a generated
   driver against the installed runtime (`pyc_dut` typed `drive`/`sample`,
   stepped through `gfsim::SimExecutor`);
3. `pycircuit emit --target verilog --rtl-mode physical` from the same `.ac`,
   then `hdl/scripts/pyc_export.py wrapper` and `sv2v -DSYNTHESIS` into one
   Verilog file — the `gen-rtl.sh` route, so the netlist checked is the kind
   synthesis reads — verilated with a matching driver;
4. both run the same exhaustive stimulus and are diffed against Python.

**One stimulus row is one clock cycle.** The C++ model is clocked explicitly:
one `Step` is one Work/Xfer *sampling epoch*, not a clock period, and outputs
are that Work's old-Q snapshot. So each row costs two epochs — clock low, read
the output; clock high, the rising edge commits — and the Verilator driver
spends it the same way. Both start from power-on state plus one cycle with
`rst` high (the primitives reset synchronously).

Needs `g++`, `verilator`, `sv2v` and a built `pycircuit` (its tools under
`<root>/.pycircuit_out/toolchain/install/bin`, runtime headers and
`libpyc6_runtime.a` under that install prefix). The script itself is stdlib
only. `--pycircuit`, then `PYCIRCUIT_ROOT`, override the pinned submodule; an
empty submodule in a worktree falls back to the main checkout's, as
`hdl/scripts/toolchains.sh` does. `PYCIRCUIT_BIN` and `SV2V` override the tools.
Exit 0: both match Python on every cycle; 1: a mismatch; 2: a build or tool
failure, or nothing compared.

Measured on pyCircuit 6 (`96428d1`, branch `pto-port`), 2026-10-26: **0
mismatches / 16 cycles** for C++ and Verilog alike (32 comparisons). With the
oracle's priority deliberately inverted (earlier writes win), it reports 7
mismatched cycles for each backend, 0 between them, and exits 1 — so the check
can fail.

Historical, at the old frontend's `2d66cf1` and against a pre-fix frontend on the
same stimulus:

| frontend | python vs C++ | python vs Verilog | C++ vs Verilog |
|----------|--------------:|------------------:|---------------:|
| fixed | 0 mismatches / 16 cycles | 0 | 0 |
| pre-fix | 6 mismatched cycles | 11 | 13 |

## What no tool told us

Worth recording, because it is why these checks exist rather than a CI
one-liner:

- **verilator 5.044 does not warn.** On a pre-fix netlist it lints with
  **exit 0 and no `MULTIDRIVEN` diagnostic at all** — even under `-Wall`, where
  it reports only 69 `UNUSEDSIGNAL` and one `DECLFILENAME` — and then produces a
  model that disagrees with the reference on 3 099 of 20 000 cycles.
- **Clean elaboration does not distinguish them.** yosys `hierarchy -check` plus
  `stat -top` reports **23 984 cells and 1 718 processes for the pre-fix and the
  fixed netlist alike**, identical to the digit, though one of them has 322 nets
  with six drivers each and 1 154 more `assign`s. The ~29 % ASAP7 area
  difference (9 430.72 → 12 184.97 µm², +2 556 flops) only appears after
  `synth`/`abc`, where the broken netlist becomes prunable — it was letting
  synthesis delete five of every six mux cones and the flops behind them, and
  retain only **9 957 of 17 504 declared state bits**.

So the cheapest structural check a CI job would plausibly add cannot tell the two
apart. The per-module driver count — what `gen-rtl.sh` gates on and what the
hardened emitter refuses to write — is the one that can.
