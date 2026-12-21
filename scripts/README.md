# scripts/

The flow and the tools that read the specification trees under
[`../designs/`](../designs/README.md). Everything here is stdlib-only Python or
plain bash: the shell stages call these before anything has been installed. The
one exception is [`ndf_surface.py`](ndf_surface.py), the `params` stage, which
reads a design's surface map with `pyyaml`.

| Script | What it does |
|--------|--------------|
| [`flow.sh`](flow.sh) | Run the whole flow for one design, NDF specification → GDS: every stage calls the script that owns it, verification stages included, and unimplemented stages are reported rather than skipped. `--design` picks the design; each one owns its own build tree. The stage list, each stage's command and its fail policy come from [`../harness.yaml`](../harness.yaml) — this file is the driver, and four stages whose logic is real are the only ones with a body in it. |
| [`design.py`](design.py) | The **implementation** manifest for a design — top module, pyCircuit source root, build root, test root, per-stage applicability. `list`, `show`, `env`, `stages`, `check`. Stdlib-only, and what makes `--design` possible everywhere else. |
| [`ndf.py`](ndf.py) | The NDF linter and query CLI — `check`, `coverage`, `trace`, `status`, `options`, `new-id`, `diff`, `designs`. Any tree under `designs/` via `--design`. Stdlib-only, real exit codes. |
| [`ndf-check.sh`](ndf-check.sh) | The `spec` stage: `ndf.py check` against a per-design budget, plus the coverage report `VER-COV-001` asks for. `--strict` (what the flow runs) refuses any error at all. The budget is the tree's own `designs/<name>/ndf-lint-budget.tsv` — one per tree, gating regression rather than demanding cleanliness, so standing debt stays visible and countable. |
| [`fw.sh`](fw.sh) | The `fw` stage: build every program under `designs/<name>/fw/<program>/` into that design's build root. One directory per program, read off the tree rather than declared. Compiling is all it claims — running them is `rtlsim`'s and `conform-rtl`'s question. |
| [`ndf_surface.py`](ndf_surface.py) | Compare every mapped NDF clause fact against the code that implements it — the `params` stage's measurement. Per design: `--map` names the map and the map names the code root. |
| [`flow_report.py`](flow_report.py) | Fold one run's rows into its design's status state (`reports/status/logs/stages.tsv`) and render the board, `reports/status/status.{md,html}`: every stage's latest verdict and date, out-of-sync stages, the figure, and the evidence each verdict rests on. What every report has in common — what a verdict claims, the columns, the figure's boxes — is [`../docs/reading-status-reports.md`](../docs/reading-status-reports.md), which each report links once. |
| [`results_ledger.py`](results_ledger.py) | Every design's headline figures with the commit and command that measured them: `collect` writes a run's candidate ledger beside the board (`flow.sh` calls it), `record` maps each run's commit to one `main` has and merges into the tracked `designs/<d>/RESULTS.tsv`, `tables` regenerates the README result tables from the ledgers, `check` and `gate` are `wt.sh verify`'s, `audit` lists every figure a report states and whether it is cited. |
| [`build_report.py`](build_report.py) | Markdown → one self-contained HTML file through pandoc, with [`report_theme.css`](report_theme.css) inlined. Used by `flow_report.py`; usable on any Markdown. |
| [`status_archive.py`](status_archive.py) | Legacy: tidies the per-run reports written before the single status board (`archive/`). `flow.sh` no longer calls it. |
| [`chat_sync.py`](chat_sync.py) | Back up the Agent session logs a design lists in `designs/<name>/chat/chats.json` into that `chat/`, which ignores itself. A log is copied only while the backup is a byte prefix of it; a vanished source is marked `missing` and its backup left alone, and a shrunk or rewritten one keeps the old copy as `.superseded-<stamp>`. `sync`, `add`, `list`; run daily by TODO #R6. A chat is listed for a design without anyone asking: `hook` runs on SessionStart and after every turn (`.agents/settings.json`), so every session here — a human's or a meridian agent's — lands in each design it wrote in, ran `--design` on, was started in, or read in three times; `discover` sweeps recent logs by the same rules. |
| [`commit_share.py`](commit_share.py) | Where a span of `main`'s commits went, by design, and the share a named set of designs got: `--designs fir,aes,xiangshan [A..B \| --since D]`. A commit goes to each design whose `designs/<name>/` it changes, a k-design sweep giving each 1/k, so the weighted rows and the commits under no design add up to the total. The weekly project review quotes the flagships' share from it. |
| [`harness.py`](harness.py) | The reader for [`../harness.yaml`](../harness.yaml) — which artifacts a design of each class is owed, which of them a script here produces, and what each one is a function of, plus the flow's own shape: the stage order, each stage's command and every file it writes. `classes`, `roles`, `show`, `report`, `stages`, `stage-env`, `check`, `todo`, `worktrees`, `inflight`. `design.py` says where a design's things live; this says which of them anything here can write, and what the flow does with them. `report` is the project's status page: the coverage table, then `TODO.md`'s burn-down (done, in progress and whose, open and what blocks it) and every worktree under `.agents/worktrees` judged against `main` and listed in the order of a task's life — empty, claimed, in progress (or live run, in use), unlanded, landed — with the `wt.sh` step each verdict implies; `todo` and `worktrees` print each alone. `inflight` lists the work running now — flow runs here and in worktrees, cluster jobs, tmux sessions on the big-memory hosts, meridian's agents — each with the item and goal it serves and its latest result, through [`inflight.py`](inflight.py), whose probes run on the remote hosts as well; `todo` opens with its short form. |
| [`experiment.py`](experiment.py) | The experiments a design has been put through — `list`, `show`, `run`. An experiment is `designs/<name>/experiments/<slug>/` carrying its question (`README.md`) and its script (`run.sh`); this finds them by that shape, resolves the design into the child's environment the way a stage script does, and writes the log and a `run.tsv` under the design's build root. It refuses to start while a `flow.sh` run holds that root's lock. |
| [`design-consistency.py`](design-consistency.py) | Every design against **one** canonical shape, every path derived from the design's name. `check`, `report`, `rules`, `scaffold <name>`. `design.py` reads one manifest; this asks whether the manifests agree with each other, and greps the reader itself for a per-design `if`. Also holds the threshold flavour to one value per design: `vt:` in the manifest and `ASAP7_USE_VT` in every `pnr/config.mk`. |
| [`ndf2rtl.py`](ndf2rtl.py) | The `impl` stage's generator: drive a design's NDF to a pyCircuit implementation, agentically, until a gate says it is done — source → mlir → verilog → elab → golden, re-run by this script after each round rather than reported by the agent. `--gate-only` measures and spawns nothing; `--dry-run` prints the brief. |
| [`ndf2harness.py`](ndf2harness.py) | The same loop for a `dataflow` design's verification harness — the oracle, its satellites and its self-check, from `50-verification/` alone. Its gate is bound → model → independent → selfcheck → dut, and `independent` is measured on the model module's own AST: an oracle that reads the implementation cannot disagree with it. |
| [`ndf2constraints.py`](ndf2constraints.py) | The `constraints` role's generator: a design's SDC from the rows of its constraint clauses. `--gate` evaluates the generated and the bound SDC in a recording Tcl interpreter and compares constraints, not text. |
| [`ndf2comparator.py`](ndf2comparator.py) | The `stream-comparator` role's generator: a compute design's `sim/verif/verify_isa.py` from the observation table its tree states, the stream clause that table names and the event types of the model the tree names. `--gate` says per design whether the bound comparator is current, unwritten, hand-written or unstated. |
| [`stream_join.py`](stream_join.py) | The join a generated comparator calls: a design's event stream against its model's, event for event, with every obligation its interface cannot reach reported as not established and the verdict capped at PARTIAL. |
| [`wt.sh`](wt.sh) | How a change reaches `main` when several agents work at once: each gets its own worktree under `.agents/worktrees/` on a `wt/<slug>` branch (`new`), commits and runs the gates there (`verify`), and `land` rebases onto `main`, re-verifies if `main` moved, and fast-forwards it under a lock, carrying the main checkout's uncommitted edits across. Also `adopt`, `sub`, `ls`, `rm`, and the agent's worktree hooks. The root [README](../README.md#making-a-change-one-worktree-each) says how to use it. |
| [`doctor.sh`](doctor.sh) | What this host has that the hooks, `wt.sh verify`, the tests and the flow need: every tool [`doctor.tsv`](doctor.tsv) declares — the hooks' secret scanners, the gates' Python packages, each binary a test skips without, the flow's Yosys, OpenROAD, KLayout and toolchains — found or not, its version against the expected one, and what is skipped or refused without it. Tools the tests need are probed as pytest sees the host (no `local.env`), the flow's as `flow.sh` does; `--slurm-job` as a cluster job does. Exit 1 when this host cannot commit or verify. A suite that is green where doctor.sh lists a test prerequisite as not ok claims less than one green on the reference host. `hdl/scripts/tool-versions.sh` records what a run used; this says what a host lacks before anything runs. |
| [`problem-issue.sh`](problem-issue.sh) | Open a GitHub issue, labelled `blocker`, for a major blocker recorded in `PROBLEMS.md` (kept in the private half). `P-NNNN [--dry-run]`. Scans the title and body for forbidden terms first, since issue text never passes the commit hooks; refuses unless run on `main` with the entry landed, and refuses a second issue for the same id. Prints `GH-<n>`. |
| [`slurm/`](slurm/README.md) | Run the flow on a SLURM cluster instead of this host — sync the checkout, queue the job, bring the results back. `flow.sh` runs there **unchanged**, which is what makes a cluster number comparable with a local one; the wrapper's whole contribution is an environment, a provenance header and a tree hash that refuses to submit against a checkout that is not yours. The cluster's identity lives in one untracked file. |

## The flow

```sh
scripts/flow.sh --design fir          # every stage in order, gaps reported
scripts/flow.sh --designs             # what --design accepts, and what each can run
scripts/flow.sh --list                # the stage map
scripts/flow.sh --design fir --to rtl # stop early
scripts/flow.sh --design fir --dry-run
```

One design per run, and **one build root per design**: everything a run
generates lands under `designs/<name>/build/`; the design's one status board is
`designs/<name>/reports/status/status.{md,html}`, rewritten after each stage, and
each stage's latest log, the state behind it and every run's record are under
`reports/status/logs/`. Both are gitignored — a run's record is an
artifact of the tree, not a change to it.

A stage a design does not have is `n/a` with the reason its manifest gives; a
stage this repository has not implemented is `MISSING` and says what it would
take. The two are different claims and the flow never collapses them: `n/a`
means the design does not need the stage, `MISSING` means the repository owes
it. See [`../harness.yaml`](../harness.yaml) for which artifacts a design of
each class is owed, and which of them anything here can generate.

[`.agents/skills/flow/SKILL.md`](../.agents/skills/flow/SKILL.md) is the
operating manual for all of this — how to run one design and what each verdict
claims; [`flow-stage`](../.agents/skills/flow-stage/SKILL.md) is the order to
change things in when a stage is added.

**The flow's shape is data, and there is one copy of it.**
[`../harness.yaml`](../harness.yaml)'s `stages:` block is the order, each
stage's command, the tools it needs, its fail policy and — for a stage nobody
implemented — the MISSING body it reports; its `artifacts:` block is every file
the flow writes, what it was made `from` and the stage that wrote it `by`.
`flow.sh` reads all of it through one `harness.py stage-env` eval, the way it
already reads a design's paths through `design.py env`, and
[`flow_report.py`](flow_report.py) draws the report's figure from the same
`artifacts:` block. `flow.sh --list` is `harness.py stages`.

What that buys a design that does not exist yet: its `design.yaml` decides which
stages it runs, and its report draws the stages it ran rather than another
design's. A stage nobody has written yet needs a `stages:` entry and nothing
else — a body in `flow.sh` only when its logic is not a command, which is true
of four of the twenty-eight today (`deps`, `impl`, `pnr`, `signoff`).

## Tests

The repository-level tools have tests of their own, in
[`tests/`](tests/) beside them: `test_harness_manifest.py`,
`test_stage_manifest.py`, `test_design_consistency.py` and
`test_ndf2harness.py`. They are not any one
design's — a design's tree is the wrong home for a test of `harness.py` — so
`pyproject.toml`'s `testpaths` names `scripts` alongside `designs`, and a bare
`pytest` collects them.

`test_readme_flow.py` is the newest and the odd one out: it checks the root
[`../README.md`](../README.md)'s stage table and both files' per-design counts
against `harness.yaml` and `design.py`, so a stage added to the flow fails a gate
until the front page describes it. The counts said *23 stages* through five
additions before it existed.

What each one is for is stated at the head of the file. The two that carry the
most weight: the hand-rolled `harness.yaml` reader is checked against a real
YAML parser over the real manifest, because a subset reader that silently drops
a key makes every verdict under it a fiction; and `ndf2harness.py`'s
`independent` gate is calibrated against `fir`'s hand-written harness, because a
gate the worked example fails is measuring something other than what
`50-verification/model.md` specifies.

## Not here yet

Named by [`../harness.yaml`](../harness.yaml)'s `generators:` block and not in
this repository:

| Script | What it would be |
|--------|------------------|
| `ndf2programs.py` | The `compute` counterpart of `ndf2harness.py`: emit the programs a conformance criterion names, run them on the architecture model, keep the ordered event stream as the expected response. `rv32i`'s corpus already has this shape and is hand-written against that one tree. |

It carries `script: none` in the manifest rather than a path: that is the
finding, not an oversight, and it is the difference between it and the
generators above, which have a gate and an evidence file as well as a
script. `harness.py report` prints the count and which design is owed what.

`flow.sh` reaches none of the four generators — it names `ndf2rtl.py` in the
`impl` and `unit` MISSING messages and in `needs_impl`, which every
impl-dependent stage from `rtl` to `pnr` calls, as the command that would write
what the stage is missing. `hdl/scripts/conform.sh` names it the same way, and
`designs/fir/ndf/open/Q-006.md` records `author=ndf2rtl` on a question the loop
raised rather than guessing past.
