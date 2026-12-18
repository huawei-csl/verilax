# scripts/slurm/

Run this repository's flow on the SLURM cluster `cluster.env` names, without ever wondering
whether it is running the code you think it is.

| Script | What it does |
|--------|--------------|
| [`submit.sh`](submit.sh) | Sync, then queue a job. The entry point — everything else is called by it. |
| [`sync.sh`](sync.sh) | Make the cluster checkout identical to this working tree, and prove it with a tree hash. Pushes only. |
| [`pull.sh`](pull.sh) | Bring results back: job logs, run records and the files their MANIFEST created, optionally the whole build tree; then rebuild each design's status board, and each variant's (`--hdl spire`), locally from those records. Pulls only. |
| [`pushback.sh`](pushback.sh) | Runs **on the cluster**, at the end of a job: delivers what the run wrote back to the developer host, so nobody has to remember to fetch it. |
| [`setup.sh`](setup.sh) | Build the cluster side from nothing: repo, submodules, conda env, pyCircuit, `local.env`. Idempotent, so it is also the repair tool. |
| [`batch.sh`](batch.sh) | The job script itself. Runs on the compute node; activates the environment and records provenance in the log. |
| [`chroot.sh`](chroot.sh) | What `submit.sh --chroot` puts in front of a command: runs it inside the minted Ubuntu 24.04 userland, so `pnr`, whose OpenROAD/yosys need a newer glibc than the nodes have, is an ordinary `flow.sh` stage there (#140). With `--longrun` too, every OpenROAD step runs under DMTCP and can be stopped with an image and resumed by a later job (`--nodelist` the same node; #157e). |
| [`cluster.env`](cluster.env) | Host, paths, partitions, defaults. Tracked, unlike `hdl/scripts/local.env`, because it describes the cluster rather than a developer's box. |

```sh
scripts/slurm/setup.sh                 # once, or to repair
scripts/slurm/submit.sh sim/verif/sweep_traces.sh
scripts/slurm/submit.sh --time 3-00:00:00 --cpus 16 scripts/flow.sh --to sweep
scripts/slurm/sync.sh --check          # is the cluster running my tree?
scripts/slurm/pull.sh                  # when the job is done, bring it back
```

**The job delivers its own results.** `submit.sh` returns as soon as the job is
queued, but `batch.sh` calls [`pushback.sh`](pushback.sh) when the command
returns, and that copies the run's reports and its job log back over the reverse
SSH alias named in `cluster.env`. Set `SLURM_PUSHBACK_HOST` and
`SLURM_PUSHBACK_DIR`; leave either empty and nothing is pushed.

Two things it deliberately does not do, and one it cannot:

- **build trees stay opt-in** — gigabytes, so `pull.sh --build --design <name>`;
- **it never deletes and never overwrites a newer local file** (`--update`, no
  `--delete`): a job that finished at 16:05 must not clobber a report you
  regenerated at 16:10, which is `pull.sh`'s own rule pointed the other way;
- **the job log arrives short by its own tail.** SLURM is still writing the
  `.out` while the push runs, so the copy cannot contain the lines describing
  the copy — measured at 65 delivered against 67. It says so as it sends, and
  `pull.sh --job <id>` fetches the complete one.

`pull.sh` is not replaced: it is the answer for build trees, for a job whose push
failed, and for anything retrospective. Push-back is the convenience; `pull.sh`
is the guarantee.

## The versioning contract

The cluster is a **separate checkout**, and a checkout one commit behind does not
fail — it succeeds, and writes a plausible number produced by old code. So
"is it up to date" is answered by a value, not by a habit:

```text
<HEAD commit> <tree hash of the whole working tree>
```

`sync.sh --id` prints it. The tree hash is `git write-tree` over a throwaway
index holding HEAD plus every uncommitted and untracked change — the same
construction [`scripts/flow.sh`](../flow.sh) uses for its report ids, so the two
agree by construction. It is a real Git tree object covering names, contents and
modes: two hosts produce the same hash if and only if their trees are the same.
That is strictly stronger than comparing `HEAD`, which is exactly the check that
lets a dirty tree run stale code.

Ignored files are outside the identity on purpose — build outputs, `.venv`,
`hdl/scripts/local.env` and `toolchains/pycircuit6/.pycircuit_out` are per-host by
definition and the cluster's copies must be allowed to differ.

`submit.sh` runs the sync and refuses to call `sbatch` until the two identities
match. `--no-sync` skips the push, not the check.

## How the code gets there: git over SSH, not rsync, not a clone

This repository's remote is not reachable from the cluster, and **it holds no git credential,
deliberately.** The cluster's `/home` is a NAS whose permission management does
not work — any cluster user can read inside another user's home — so a token placed there to
let it `git clone` would be a token handed out. Pushing over the SSH alias that
already exists needs no credential on the cluster at all. The five submodules
are all public, so those the cluster does fetch for itself.

Git also carries the version identity; a tree that arrived by rsync cannot answer
`git rev-parse`. But the uncommitted work still has to travel — most of what gets
tested here is not committed yet — so the transfer is in two parts:

1. commits go as `git push` to `refs/sync/<branch>` (never `refs/heads/<branch>`,
   which is what trips `receive.denyCurrentBranch`), and the cluster moves its
   own branch onto it;
2. the working tree goes as one `git diff --binary` patch, applied on the far
   side and kept at `.git/slurm-sync/worktree.patch` as provenance.

rsync is used for exactly one thing: the built pyCircuit (`--toolchain`), which is
gitignored, ~350 MB, and not something the cluster can rebuild without an MLIR
prefix it does not have.

### What sync deletes there

`git clean -fd`, so a file deleted locally goes away there too and the trees can
actually match. **Without `-x` and without `-X`**: it touches only untracked
files Git does not ignore. Build outputs, the SLURM logs under `build/slurm/`,
`local.env` and the `pycc` install are all ignored and all survive. Removed paths
are printed every run. Nothing outside the repository directory is ever touched.

The flow's reports had to be handled explicitly. `reports/status/` is
gitignored now, so `git clean -fd` spares it on its own — but it was not always,
and a plain `git clean -fd` silently ate the reports from two flow jobs on
2026-08-28. `sync.sh` still carries one `RESULT_GLOBS` list, excluded from the
identity, from the transferred patch and from the clean, so the three can never
disagree and a `git clean -x` — which honours `-e` and nothing else — would still
leave the reports alone.

## Which work item a job serves

`submit.sh --item <id>` puts `item=#<id>` in the job's SLURM comment and
`FLOW_ITEM=#<id>` in its environment (`chroot.sh` carries it in), which a flow run
records in its `meta.tsv`. `scripts/harness.py inflight` reads both: it lists every
job of yours in the queue beside the item and goal it serves, with its log's last
line and, for a flow run, the stage running and the verdicts so far.

## Getting results back

Nothing returns automatically. `submit.sh` returns when the job is *queued*, so
the run ends with:

```sh
scripts/slurm/pull.sh                  # job logs + run records + the files they created; boards rebuilt here
scripts/slurm/pull.sh --build --design fir   # + designs/fir/build/ (MLIR, Verilog, netlist)
scripts/slurm/pull.sh --job <jobid>    # one job's log
scripts/slurm/pull.sh --list           # what is over there
scripts/slurm/pull.sh -n               # dry run, itemised
```

Two properties worth knowing:

- **It compares by content** (`rsync --checksum --no-perms`), not by size and
  mtime. Most of `reports/` is tracked content already identical on both sides,
  differing only in the mtime a sync gave it; without this a pull "transfers" 120
  unchanged files and churns every one of them in `git status`.
- **It never clobbers.** `--update` leaves a newer local file alone, and nothing
  is ever deleted locally. Anything skipped that genuinely differs is named in
  the summary rather than passed over in silence.

Job logs land in `build/slurm/`, which `.gitignore` covers, so a pulled log
shows up as repository drift on neither side.

## The environment on the cluster

`setup.sh` builds the conda env `cluster.env` names (`SLURM_CONDA`) on shared
storage, not in a home directory. Every compute node mounts the former; the
latter is only *known* to be visible from one node, read out of a job log, and
"true for one node in one partition" is not "true for the node this lands on".
The checkout sits beside it for the same reason.

| | cluster | this host |
|---|---|---|
| python | 3.13 | 3.13, in `.venv` |
| **verilator** | **5.044 — pinned to match** | **5.044** |
| **yosys** | **0.69 (conda-forge)** | **0.63 (source build)** |
| reggen's 9 modules | pip, into the env | in `.venv` |
| bender / riscv-none-elf-gcc | on `SLURM_PATH_EXTRA` | local installs |
| openroad / sta / klayout | **absent** | a sibling project's build |

**Numbers from the two hosts are not automatically the same number.** Three
cases are known, and each one names the invariant to quote instead:

- **Cell counts and areas.** yosys cannot be made to match: conda-forge does not
  carry the local 0.63, which is a source build, and `setup.sh` therefore pins
  `verilator` and deliberately leaves `yosys` unpinned rather than pin a version
  that only looks like agreement. Areas from the cluster are **not comparable
  cell-for-cell** with local ones. Every job log records the resolved version in
  its header; read it before comparing.
- **Cycle counts.** The same `hello_world` reported 11 236 cycles locally and
  10 961 on the cluster, with `instret` identical at 4 297. That difference is
  the testbench's UART timing, not the hardware — so **`instret` is the
  invariant and a cycle figure needs its machine named.**
- **Memory.** `sacct`'s `MaxRSS` is the only honest source, and it is a property
  of a batch job. `rtlsim`'s model build measured **3.5 GiB peak, 15 min** there
  — against a ~9 GiB figure carried over from another project's configuration.
  This is the concrete reason `submit.sh` defaults to `sbatch`: an interactive
  allocation produces no such record.

**`pnr` and `signoff` cannot run there.** Both stages are implemented in this
repository and work locally; what is missing is on the cluster. `OPENROAD_EXE`,
`OPENSTA_EXE` and `KLAYOUT_CMD` point into a sibling project's build on the
developer host, and those binaries are glibc-2.39 against the cluster's 2.35.
This is the gap worth closing — `pnr` peaks around 70 GiB and is the stage that
most wants a big node — and closing it is an OpenROAD **build** on shared
storage, not an install. `setup.sh` does not attempt it, and reports it:
`tool openroad absent — the pnr stage stops here`.

Everything the repository implements and that is not one of those three runs
there, and `cva6-ara` has been taken through it: `deps`, `spec`, `params`,
`unit`, `impl`, `impl-gate`, `rtl`, `conform-rtl`, `backends`, `check-pycc`,
`soc`, `fw`, `rtlsim`, `synth`, `lec`, `conform-synth` (under the stage names of
2026-10-19; the run predates them, and `fwsim`, now part of `conform-rtl`, ran too).

`check-backends`, `sweep`, `coverage`, `isa`, `esl` and `model` are **not
on that list and are not a cluster gap** — they are `n/a` or `unserved` for
`cva6-ara`, whose manifest says why for each. A cluster that cannot run a stage nobody has written is not a fact about
the cluster, and the two must not be read as the same kind of absence.

## Wall clock

On the cluster this was written for, some partitions have no time limit and
others cap at **2 days**. Asking for more than `2-00:00:00` silently makes the
capped ones ineligible, so a long job must keep an infinite-limit partition in
`--partition`. Default is `-t 1-00:00:00 -p $SLURM_PARTITION` from `cluster.env`.

Diagnose a suspected timeout with the limit that actually applied:

```sh
ssh "$SLURM_HOST" 'sacct -j <jobid> --format=JobID,Partition,Elapsed,Timelimit,State -P'
```
