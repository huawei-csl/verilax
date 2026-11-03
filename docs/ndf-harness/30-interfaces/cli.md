# The command lines — what each harness script answers to

The catalogue says what the harness is made of. These clauses say how the rest of
the repository talks to it: every subcommand of `scripts/harness.py` and
`scripts/design.py`, the shell variables they hand to `scripts/flow.sh`, and
`flow.sh`'s own flags and exit codes. A rebuilt script that answers to these
tables can stand in for the one it replaces. `scripts/tests` are the gate that
says whether it does ([[VER-CLI-001]]).

Each table is read by `scripts/tests/test_harness_ndf_cli.py` and compared with
the live interface: argparse's subcommands, `env`'s and `stage-env`'s variable
names, and the flags `flow.sh --help` prints.

## `scripts/harness.py` {#CLI-HAR-001}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=STG-MAP-001
     derived-from=scripts/harness.py -->

`scripts/harness.py` MUST be a single stdlib-only Python file that reads
`harness.yaml` with its own reader and never imports a YAML library. It MUST
offer exactly these subcommands:

```text ndf:normative
subcommand  arguments                                      prints; exit status
classes     -                                              each class, what it is and how it conforms
roles       -                                              each role: classes, scope, first binding, generator, provenance
show        <design>                                       the design's class, manifests, and each role resolved with its verdict
stages      -                                              the stage map: (i)/(-) mark, name, title, map column; verification stages indented
stage-env   [<design>]                                     the stage map as shell assignments (CLI-STG-001)
freshness   <design> [--build B] [--variant V] [--artifacts] [--shell]   per stage: current, stale, absent or unknown (STG-ART-002)
stamp       <design> <stage> [--build B] [--variant V] [--run R] [--commit C] [-v]   fingerprints what the stage read and wrote
report      [<design>]                                     per design the role verdicts, then the two numbers of HAR-VRD-003
check       [<design>]                                     each refusal on its own line, then ok or FAIL; exit 1 on any refusal
todo        -                                              governance, out of scope (CHR-SCOPE-001)
worktrees   -                                              governance, out of scope (CHR-SCOPE-001)
```

A refusal that `check` prints MUST name the entry and the field it is about, in
the form `<kind> <name>: <what is wrong>`.

## `scripts/design.py` {#CLI-DES-001}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=STG-MAP-002
     derived-from=scripts/design.py -->

`scripts/design.py` MUST be a single stdlib-only Python file that imports
nothing from this repository. It reads the stage list out of `harness.yaml`'s
`stages:` block itself, and `harness.py check` MUST confirm that its reading and
`harness.py`'s agree. The dependency runs the other way: `harness.py` imports
`design.py` to resolve a design. It MUST offer exactly these subcommands:

```text ndf:normative
subcommand  arguments    prints; exit status
list        -            every design, its class and what it can run; specification-only trees named apart
show        <design>     the design resolved: paths, class, each stage's verdict and reason, gaps
env         <design>     one eval-able KEY=value line per variable of CLI-ENV-001, shell-quoted
stages      <design>     one line per stage: name, verdict and reason, then a count (CLI-OUT-008)
check       [<design>]   each problem on its own line; exit 1 on any (DES-MAN-001, DES-FLOW-001)
```

## The design's shell variables {#CLI-ENV-001}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=DES-MAN-001
     derived-from=scripts/design.py -->

`design.py env <design>` MUST print exactly these variables, in this order,
followed by the two families:

```text ndf:normative
variable              value
DESIGN_NAME           design:, or the directory name
DESIGN_TITLE          title:
DESIGN_DIR            designs/<name>
DESIGN_NDF            ndf:
DESIGN_RTL_ROOT       rtl: root:
DESIGN_TOP            rtl: top:
DESIGN_ENTRY          rtl: entry:
DESIGN_BUILD          $FLOW_BUILD_ROOT when set (flow.sh --build), else build:
DESIGN_CLASS          class:
DESIGN_TESTS          tests:
DESIGN_SURFACE        surface:
DESIGN_SURFACE_TEST   <tests>/test_ndf_surface.py when surface: is set, else empty
DESIGN_BUDGET         designs/<name>/ndf-lint-budget.tsv
DESIGN_EXPERIMENTS    designs/<name>/experiments
DESIGN_CLOCK_NS       clock-ns:
DESIGN_VT             vt:
DESIGN_LEC_TIMEOUT_S  lec-timeout-s:
DESIGN_SIGNOFF_DRC    signoff-drc:
DESIGN_NA             every stage the flow skips, space-separated, in stage order: rows saying n/a or
                      unserved, and params or unit when surface: or tests: is empty
DESIGN_UNSERVED       the stages whose flow: row is unserved, likewise
DESIGN_HAS_IMPL       1 when rtl: entry: exists on disk, else 0
DESIGN_HAS_RTL        1 when DESIGN_HAS_IMPL is 1, or designs/<name>/pnr/config.mk has a line starting export VERILOG_FILES
DESIGN_HARNESS_<ROLE>  one per harness: entry, sorted by role, upper-cased, - as _
DESIGN_NA_<STAGE>      one per stage in DESIGN_NA, in stage order: its reason
```

## The stage map's shell variables {#CLI-STG-001}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=STG-STAGE-001
     derived-from=scripts/harness.py -->

`harness.py stage-env` MUST print the stage map as `eval`-able assignments.
Every variable MUST belong to one of these families. `<s>` is the stage name
with each `-` written as `_`, and a variable is printed only for a stage whose
entry has the field it comes from:

```text ndf:normative
variable            from
FLOW_STAGES         every stage, in order, space-separated
FLOW_SOFT_FAIL      the stages with on-fail: soft
FLOW_PARTIAL        the stages with on-exit-2: partial
FLOW_BODY_SHELL     the stages with body: shell
FLOW_CMD_<s>        owner:, one command per line, run:'s runner prefixed, each <key> written as its shell variable
FLOW_GAP_<s>        gap:, else the command
FLOW_REQUIRES_<s>   requires:
FLOW_MISSING_<s>    missing:
FLOW_IMPL_<s>       needs-impl:
FLOW_NEEDS_<s>      needs:, as tool and reason pairs
FLOW_AFTER_<s>      needs-stage:
FLOW_TALLY_<s>      the path of the stage's records: stimulus artifact
FLOW_COLLECT_KEEP   stage<TAB>path for every artifact with collect: keep and a by:
FLOW_COLLECT_STAMP  likewise for collect: stamp
FLOW_SDC            with a <design>: the path the constraints role resolves to
```

Every value MUST be single-quoted, so that a `${...}` inside it expands where
the stage uses it, not where `flow.sh` assigns it (STG-STAGE-003). With a
`<design>` argument, the collect lists MUST leave out an artifact whose `when:`
excludes that design.

## `scripts/flow.sh` {#CLI-FLOW-001}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=STG-STAGE-004
     derived-from=scripts/flow.sh -->

`scripts/flow.sh` MUST accept stage names as positional arguments, to run only
those stages in manifest order. It MUST also accept exactly these options:

```text ndf:normative
option             effect
--design <name>    the design (default fir); repeats and takes a comma list: one whole run per design, in order
--designs          list the designs and what each can run, then exit
--list             print harness.py stages and exit
--from <stage>     start at this stage
--to <stage>       stop after this stage
--exclude <stage>  drop it from the selection; repeats and takes a comma list
--freshness        print harness.py freshness for the design and exit
--artifacts        with --freshness: one row per file
--reuse            skip the stages freshness calls current; record them reused
--dry-run          print each stage's command, run nothing
-k, --keep-going   do not stop at a FAIL
--allow-missing    exit 0 although stages are MISSING
--clock-ns <ns>    route at this period instead of the SDC's, as the variant clk<ps>ps; excludes --relax-clock
--relax-clock      retry pnr slower until it closes; excludes --clock-ns
--no-report        do not rebuild the status board
--build <dir>      the run's whole root: stages, lock, record, report; one design only, never containing the repository
--mem-floor <GiB>  stop the run when available memory falls below this (default 4; 0 disarms; off under SLURM)
--no-mem-floor     do not watch memory
--cores <n>        cap OpenROAD and yosys threads, exported as PNR_CORES
-h, --help         the usage text
```

`--help` MUST print a usage text with a line `Options:`. After it, each option
in the table starts a line indented by two to six spaces, written `-k,
--keep-going` when it has a short form and `--flag` otherwise, followed by its
argument, if any, and a description. A description that wraps continues on
lines indented further. No other line after `Options:` may start with a
`--flag` at that indent, so the options it lists are exactly the table's.

`--clock-ns` measures a clock; it does not retarget the design. The value MUST
be a plain decimal number of nanoseconds, and it MUST round to at least 1 ps.
The run MUST refuse to start unless the design's SDC exists and states
`set clk_period`. The SDC is `FLOW_SDC`, else `designs/<name>/pnr/constraint.sdc`.
`PNR_VARIANT` becomes `clk<ps>ps`, so `pnr.sh` writes under that variant and
`pnr-clk<ps>ps.txt`, and the `base` evidence is never overwritten. The SDC on
disk MUST NOT change.

The environment, read after `hdl/scripts/local.env` is sourced when it exists.
A variable already set wins, and every one is exported to the stage scripts:

```text ndf:normative
variable        default
PYTHON          python3
PYCIRCUIT_ROOT  toolchains/pycircuit, or the main checkout's when this worktree's is empty
PYCC            ${PYCIRCUIT_ROOT}/.pycircuit_out/toolchain/install/bin/pycc
OPENROAD_ROOT   toolchains/openroad, with the same main-checkout fallback
ORFS_DIR        ${OPENROAD_ROOT}/flow
GEN_DIR         <build>/backends
MLIR_PREFIX     none; pycc links LLVM/MLIR 19.1.7 from it
PNR_CORES       --cores, else every core
```

A run MUST exit with the first code that applies, in this order:

```text ndf:normative
130 129 143   the run was stopped by SIGINT, SIGHUP or another signal
1             a stage FAILed
2             a stage is MISSING and --allow-missing was not given
3             a stage is PARTIAL
0             otherwise
```

A run over several designs MUST exit with the worst of its runs' codes, ranked
1 over 2 over 3 over 0. A design that fails MUST NOT stop the sequence, but a
signalled one MUST.

## What a run leaves behind {#CLI-FLOW-002}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CHR-GOAL-002
     derived-from=scripts/flow.sh -->

A run of `scripts/flow.sh --design <name>` MUST:

- **take a pid lock** at `<build>/.flow.pid`, and refuse to start while a live
  process holds it, meaning one whose command line contains `flow.sh`. A lock
  whose pid is gone is taken over with a warning;
- **respect an experiment's lock** at `<build>/.experiment.pid`. While it names
  a live process whose command line contains `experiment.py`, the run MUST
  refuse to start, before taking its own lock, unless that process is one of
  its ancestors. An experiment whose script calls `flow.sh` is the writer, not
  a rival. A stale experiment lock is removed with a warning;
- **run a copy of itself**, kept as `<build>/flow-logs/<run>/flow.sh`, so that an
  edit to the script during the run never splices into it;
- **write each stage's log** under `<build>/flow-logs/<run>/`, together with
  `meta.tsv`, `key<TAB>value` rows appended so that the last row for a key
  wins. The keys are those of the table below;
- **record every stage's verdict**: `ok`, `FAIL`, `KILLED`, `MISSING`,
  `PARTIAL`, `n/a`, `unserved`, `reused` or `not-run`. A stage that the
  design's `flow:` row skips MUST be recorded with that row's verdict, `n/a` or
  `unserved`, and its reason. It MUST NOT record an `unserved` stage as `n/a`,
  which would file a gap under "does not apply" ([[HAR-VRD-002]], [[D-0018]]).
  The run MUST print a summary naming each stage that is not `ok`, with its
  reason, and MUST count the `n/a` and the `unserved` stages apart;
- **rebuild the design's status board** under `designs/<name>/reports/status/`,
  or under `<build>/reports/status/` with `--build`, unless `--no-report` is
  given.

Everything it writes MUST be under the build root or the status directory, and
both are gitignored.

`meta.tsv` is truncated when the run starts, and its keys MUST be exactly these.
`meta <key> <value>` appends one row:

```text ndf:normative
key               value
name              the run's name (CLI-RUN-001); rewritten when the tree moved
design            the design
design_title      its title:
design_ndf        its ndf:
design_rtl        its rtl.root
design_top        its rtl.top
design_build      --build's root, absolute when it lies outside the repository and repository-relative inside it; else the manifest's build:
pnr_variant       base, or the variant pnr measures; --relax-clock rewrites it to the winner
clock_target_ps   the SDC's period, when one was read
clock_ns          --clock-ns, or the period the relax search settled on
clock_ps          the same, in ps
repo              the checkout's absolute path
branch            git branch
commit            short HEAD
dirty             yes or no
patchid           with dirty=yes: the start snapshot's patch id
patch             with dirty=yes: where the patch is kept under the status board
date              YYYY-MM-DD HH:MM UTC
invocation        scripts/flow.sh <the arguments as given>
flow_copy         yes when the run reads its own copy of flow.sh
stages_selected   the selected stages, space-separated
reuse             yes or no
pycircuit_root    PYCIRCUIT_ROOT
pycircuit_rev     its short HEAD, or ?
pycircuit_pin     the submodule pin's short sha, or not pinned
pycc              PYCC
orfs              OPENROAD_ROOT's 8-digit HEAD, then its repository-relative path
orfs_pin          the toolchains/openroad pin, or not pinned
python            python --version
yosys             yosys -V without its git sha, or not on PATH
verilator         verilator --version, or not on PATH
gpp               g++ --version's first line, or not on PATH
cmake             cmake --version's first line, or not on PATH
pandoc            pandoc --version's first line, or not on PATH
host              uname -n
kernel            uname -sr
cores             PNR_CORES, else "<nproc> (every core; no --cores)"
running           the stage the board is waiting on, or empty once nothing runs
relax_verdict     the relax search's verdict
relax_file        the relax search's relax.tsv
mem_floor         the floor in GiB, or why it is off
mem_floor_fired   what the floor saw when it stopped the run
stopped           the signal or cause that stopped the run
stopped_stage     the stage it stopped
commit_end        HEAD after the last stage, when only non-inputs moved
moved_elsewhere_n how many non-input paths moved
moved_elsewhere   those paths, ", "-joined
moved_paths_n     how many input paths moved
moved_paths       those paths, ", "-joined
tree_moved        yes when an input moved
dirty_end         the end snapshot's dirty
patchid_end       the end snapshot's patch id
patch_end         where the end patch is kept
```

`scripts/tests/test_harness_ndf_cli.py` holds this table to the `meta` calls in
`flow.sh` ([[VER-CLI-001]]).

## The status board {#CLI-REP-001}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-FLOW-002
     derived-from=scripts/flow_report.py -->

`scripts/flow_report.py --run-dir <run> [--out-dir <dir>] [--no-html] [--repo <checkout>]`
MUST render one design's board from a run record. Without `--out-dir`, the
directory is `designs/<design>/reports/status/`, with the design taken from the
run's `meta.tsv`. `flow.sh` MUST call it before each stage, with `meta.tsv`'s
`running` row naming the stage the run is waiting on. It MUST call it again
after each stage, and once more at the end. A board is therefore up to date
while a run is in progress. A failure to render
MUST NOT fail the run.

It reads the run's `meta.tsv`, `run.tsv`, each `<stage>.log`, and the stage
artifacts the figure names, and writes:

```text ndf:normative
path                                       what
status<tag>.md, status<tag>.html           the board; <tag> is "" for base, -<variant> otherwise
logs/stages<tag>.tsv                       the state: stage verdict secs why ran_at run commit patchid host
logs/<stage><tag>.log                      the latest log of the row that won
logs/runs/<run>/                           each run's meta.tsv, run.tsv and manifest
logs/patches/<id>.patch                    the diff a dirty run measured
```

The board is a state, not a page per run. Each row of this run's `run.tsv`
MUST replace the stage's state row when both of these hold:

- its verdict is one of `ok`, `FAIL`, `PARTIAL`, `MISSING`, `KILLED`, `n/a` or
  `unserved`. `reused` and `not-run` replace nothing, because the files are
  still the ones an earlier run wrote;
- it is not older than the row already there, by `ran_at` in UTC. A record
  folded late, for example one pulled from the cluster, MUST NOT take a row
  back in time.

A record written before `flow.sh` told the two skips apart holds `n/a` for an
`unserved` stage. The board MUST render such a row as `unserved` when, and only
when, the stage is `unserved` in the design's manifest and the row's reason,
whitespace collapsed, is that manifest's reason. Any other `n/a` row stays
`n/a`. An old board is therefore not left filing a gap under "does not apply"
until a rerun ([[D-0018]]).

A variant's board shows its own rows on top of the base board's, so an
exploration never overwrites the target's `pnr` row.

The board's figure is the artifact graph. A box is an artifact with a `kind:`,
and an edge runs from each `from:` artifact, labelled with `by:`. A box sits at
its `at:` when one is given. Otherwise its column is its depth in the `from`
graph and its row is its order within that column. A stage the design skips is
dropped from the figure, along with its boxes and edges.

The rest of the rendering is presentation and outside what this tree fixes
([[D-0012]]): which headline each stage's cell quotes from its log, the log
formats it parses to find it, the theme, and the HTML.
`scripts/build_report.py` owns the theme.

## A run's identity, and a tree that moves under it {#CLI-RUN-001}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-FLOW-002
     derived-from=scripts/flow.sh -->

**The snapshot.** A run MUST snapshot the working tree before its first stage
and again after its last, with `snapshot_tree <patch-file>`. A snapshot is
`git add -A` into a temporary index started from `HEAD`. It excludes
`designs/*/reports/status/*`, and also the `--build` root when that lies inside
the tree. It prints `<tree-sha> <patch-id>`:

- the tree is that index's `git write-tree`;
- the patch is `git diff --cached --binary HEAD`;
- the patch id is the first 12 hex digits of `git patch-id --stable`, or of the
  patch's sha1 if that is empty, and it is `""` for a clean tree.

**The name.** A clean run is named `status_<design><tag>_<commit>`, and a dirty
one `status_<design><tag>_<commit>_dirty<patch-id>`. `<tag>` is `_<variant>`
for an exploration and `""` for `base`.

**The run's inputs.** `scripts/run_inputs.sh` defines `run_inputs <design>`,
which prints one git pathspec per line:

```text ndf:normative
designs/<design>
harness.yaml
hdl
toolchains
scripts
:(exclude)scripts/tests
:(exclude)scripts/wt.sh
:(exclude)scripts/slurm
```

`flow.sh` and `wt.sh land` MUST both read this one list.

**When the tree moved.** After the last stage, the run compares its two
snapshots:

- **An input moved:** `git diff-tree -r --name-only <start> <end> -- <inputs>`
  is non-empty. The same applies when a tree sha is missing and the patch ids
  differ. The run MUST be renamed
  `status_<design><tag>_<commit>_moved_<start-id|clean>_<end-id|clean>`, both
  patches are kept, and `meta.tsv` gets `moved_paths_n` and `moved_paths`, which
  is every path that moved, `, `-joined.
- **Only non-inputs moved:** the trees differ but no input did. The numbers
  stand and the name is kept. `meta.tsv` gets `commit_end`,
  `moved_elsewhere_n` and `moved_elsewhere`.

**Under `--dry-run`** no second snapshot is taken.
