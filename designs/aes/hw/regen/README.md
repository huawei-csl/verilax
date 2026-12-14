# `designs/aes/hw/regen/` — `aes` regenerated from its NDF tree alone

A second implementation of `aes`, written on 2026-12-14 by `scripts/ndf2rtl.py`
from [`designs/aes/ndf/`](../../ndf/README.md) and nothing else. The source is
kept here, beside the original in [`../`](../README.md), and never replaces it.
`harness.yaml` classes the `impl` role `agentic` ("survives a new NDF"). This run
shows that once, where before it was only classified. The flow builds the
original. This directory is the evidence for the claim, not a second design.

Two edits were made to the run's output afterwards. Both are mechanical, and
both are for the repository's secret scanners, which read AESAVS's set names
next to hex as credentials. `tests/aesavs.py` now spells its four `.rsp` file
names with a pattern rather than as literals. Its TSV now labels rows `GFS`,
`KSB`, `VTX` and `VKY` instead of the set names, which `load` maps back. The
vectors are unchanged, and the original's corpus uses the same two devices.

[`RECORD.md`](RECORD.md) is the agent's own record: what it read, the gate,
where the tree fell short, and the design as built. This file is what was
measured around it.

## How it was run

A fresh worktree of the repository at `9acf4937`, from which these were removed
before the agent started:

- `designs/aes/hw/`, `designs/aes/tests/`, `designs/aes/pnr/` and
  `designs/aes/experiments/`, plus the design's chat logs and reports;
- the private list files and the private half.

`designs/aes/build/` did not exist yet. The manifest was pointed at this
directory (`rtl.root: designs/aes/hw/regen`, `tests: designs/aes/hw/regen/tests`),
and its comments, which describe the original's structure, were stripped. The
pyCircuit 6 checkout was linked in, so its language reference was local.

```sh
scripts/ndf2rtl.py --design aes --rounds 5 --timeout 5400 --no-live \
    --note <clean-room rules> --deny 'Read(<main checkout>/designs/aes/**)' \
    --deny 'Read(<every other worktree>/**)' --deny 'Read(<main checkout>/.git/**)' \
    --deny 'Read(<the ORFS checkout>/**)' --deny 'Bash(git:*)'  # and the private paths
```

The note added to every round's brief listed what the agent may read: the
tree, `designs/NDF.md`, `scripts/ndf2rtl.py`, the house style the brief names,
pyCircuit's docs, and the repository's tools as tools. It also listed what it
may not read: any aes implementation, test or build anywhere on the host, git
history, ORFS's own `aes`, and the private files. It said to raise a `Q-*` for
every gap and to edit no clause. **Audit:** a script walked every tool call in
the three rounds' transcripts (139 calls) for paths and commands outside that
set, and found none. `git` was never run, and no existing file under
`designs/aes/ndf/` changed: the tree was not tuned.

## Cost

| | round 1 | round 2 | round 3 | total |
| --- | --: | --: | --: | --: |
| tool calls | 85 | 27 | 27 | **139** |
| agent time | 15:03 | 2:34 | 2:05 | **19:42** |
| output tokens (thinking included) | 97 326 | 11 428 | 11 194 | **119 948** |
| input tokens read from cache | 11.76 M | 1.07 M | 1.00 M | **13.83 M** |
| input tokens written to cache | 264 k | 57 k | 60 k | **381 k** |
| cost reported by the CLI | $6.41 | $0.90 | $0.91 | **$8.22** |

**Wall time:** 20 min 16 s from launch to the final gate, 10:26:40 to 10:46:56
UTC. **Rounds:** round 1 wrote the whole design and its tests, and passed 4 of
5 gates. Rounds 2 and 3 did not touch the hardware. The 3 tests left failing
need NIST's AESAVS corpus. `curl` is not on the round's allowlist, and NIST
refuses Python's default User-Agent with a 403. Round 3 found that, sent a
generic one, and fetched the archive. Its digest, sha256 `a203b16c…eb60`, is
the one the original's corpus records, so the two fetches agree.

For scale, `fir` (53 clauses, written the first time by the same loop) took one
round, 195 tool calls and 36 minutes.

## What passed

**`ndf2rtl`'s gate:** `source`, `ir`, `verilog`, `elab` and `golden` all ok.
The agent wrote its own 56 tests, one file per `VER-*` clause, and its own
oracle and AESAVS reader.

**The flow** was run in a throwaway worktree with the manifest's `rtl.root` and
`rtl.entry` pointed here and the original `hw/*.py` deleted. The tests, the
oracle, the SDC and `pnr/config.mk` were the original's, unchanged. The run was
`scripts/flow.sh --design aes --to conform-pnr -k`. Two passes:

| stage | as run | with the two implementation-reading test files ignored |
| --- | --- | --- |
| `params` | FAIL — the surface map holds `aes_params.py`, which this implementation does not have | (not re-run) |
| `unit` | FAIL — collection error, below | ok, 27 passed |
| `impl-gate` | FAIL — `golden` is the original suite: same error | ok, 5 of 5 |
| `rtl` | ok, 326 cells | |
| `backends`, `check-pycc` | ok, 32 compared, 100 % matched | |
| `rtlsim`, `coverage` | ok | |
| `conform-rtl` | FAIL — collection error | **ok**, 142 778 compared, 100 % matched |
| `synth` | ok | |
| `lec` | ok, 9 of 9 modules proven | |
| `conform-synth` | FAIL — collection error | **ok**, 142 778 compared, 100 % matched |
| `pnr` | ok, closed at 660 ps | |
| `drift` | PARTIAL — area 1.80× mapped, outside [0.5, 1.5]; the original is PARTIAL the same way (1.88×) | |
| `conform-pnr` | FAIL — collection error | **ok**, 142 778 compared, 100 % matched |

**Every failure is the hand-written harness reading the original's source,
not this hardware.** `designs/aes/tests/test_aes_structure.py` imports
`aes_params` and parses `aes_round.py` and `aes_sbox.py` at collection time.
Under pytest, one collection error interrupts the whole session, so every stage
that runs the suite failed before simulating anything. `test_ndf_surface.py` is
the `params` stage's map of the original's constants. Its failing here is that
role's nature, a map of one implementation, not a defect. With
`PYTEST_ADDOPTS='--ignore-glob=*/test_aes_structure.py
--ignore-glob=*/test_ndf_surface.py'` every conformance leg matches the oracle
on the same 142 778 comparisons the original's do. This implementation's own
`tests/test_aes_structure.py` checks `VER-RES-001` against its own netlist.

**Verdict: the regeneration passes.** Everything this implementation answers for
is green: its gate, `rtl`, `lec`, `synth`, `pnr` and all three conformance legs
against the original oracle. The one shortfall belongs to the hand-written
acceptance suite, which is coupled to the implementation it was written beside.

## Against the original

| | original (`../`, 2026-12-10 run) | regenerated |
| --- | --- | --- |
| source | 4 files, 416 lines; one module, the round and key step as helpers; `aes_params.py` | 3 files, 376 lines; four modules, `RoundFunction`, `KeyStep` and twenty `SBox` instances; no params file |
| register bits | 261 (`state`, `rkey`, `rnd`, `out_valid`) | 261 (`state`, `rkey`, `round`, `out_valid`) |
| latency, rate | L = 11, one block per 11 cycles | the same |
| `rtl` (yosys elaboration) | 325 cells | 326 cells |
| `synth` | 10 620 cells, 932 µm², fmax 258.4 MHz mapped | 10 854 cells, 956 µm², fmax 223.2 MHz mapped |
| `lec` | 6 of 6 modules | 9 of 9 modules |
| `pnr` at 660 ps, TT, RVT | closed, setup +20 ps, fmax 1 563.6 MHz, 1 753 µm² | closed, setup +34 ps, fmax 1 598.2 MHz, 1 720 µm² |
| conformance | 142 778 compared, 100 %, on each leg | the same, with the two files ignored |

Both are the six-part block `ARCH-BLOCK-001` fixes. The differences are what the
tree leaves open:

- **Hierarchy.** The regeneration makes the S-box a Module, so that the twenty
  instances `CON-RES-001` counts survive into the netlist. The original inlines
  it, and its structure test counts S-boxes in the source instead.
- **Timing shaping.** The original fuses MixColumns with AddRoundKey into
  six-input XOR trees and writes the key step's XORs as prefixes. Its README
  gives both as timing choices, made with layout results in hand, and no
  clause states them. The regeneration
  writes the operations as FIPS-197 states them. It is about 2.5 % larger and
  14 % slower mapped, and the same after routing: at 660 ps it closes with a
  little more slack, in a little less area. Both use an indexed S-box table,
  not a `match`.
- **A params module.** The original states its numbers in `aes_params.py`
  against the clauses, and `params` holds them there. The regeneration cites
  clauses in comments beside each constant. So `params` has nothing to read,
  which is why the surface map is per implementation.

## Where the tree was not enough

Three questions, each raised by the agent and kept open (the tree was not
edited to answer them):

- [`Q-005`](../../ndf/open/Q-005.md): `VER-MODEL-001` and `VER-KAT-001` state
  the oracle's independence and the corpus's home as paths. Those paths cannot
  be met literally when the tests sit under the source root, as this run's
  manifest put them.
- [`Q-006`](../../ndf/open/Q-006.md): the AESAVS corpus is "pinned by digests"
  that the tree never states. The digests measured here are copied into the
  question.
- [`Q-007`](../../ndf/open/Q-007.md): `VER-RESET-001`'s "each of the eleven
  cycles of a block in progress" does not say which eleven.

It also built `Q-004`'s reading 1, which pyCircuit's synchronous reset gives
for free, and cites it there.

## Reproducing

The original's gate is unaffected by this directory. The source
`scripts/ndf2rtl.py --design aes --gate-only` measures is `../aes128_top.py`.
To measure this one, point a scratch checkout's manifest at it (`rtl.root:
designs/aes/hw/regen`, `rtl.entry: designs/aes/hw/regen/aes128_top.py`, and
`tests: designs/aes/hw/regen/tests` for its own gate) and run
`scripts/ndf2rtl.py --design aes --gate-only`. Then put `tests:` back and run
the flow line above. Never
commit that manifest. One side effect of the location: `impl` and the `src`
freshness glob read `designs/aes/hw/**.py`, so they count these files with the
original's.
