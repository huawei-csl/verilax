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

`scripts/harness.py` MUST be a single Python file that reads `harness.yaml`
through `scripts/manifest.py`, the one reader of both manifests
([[CLI-API-006]], [[D-0046]]); it needs PyYAML, as `manifest.py` does. It MUST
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
todo-archive  [-n]                                         governance, out of scope (CHR-SCOPE-001)
todo-cap    <old> <new>                                    governance, out of scope (CHR-SCOPE-001)
problems-file  [<path>] [-n]                              governance, out of scope (CHR-SCOPE-001)
worktrees   -                                              governance, out of scope (CHR-SCOPE-001)
inflight    [--local] [--json]                             governance, out of scope (CHR-SCOPE-001)
```

A refusal that `check` prints MUST name the entry and the field it is about, in
the form `<kind> <name>: <what is wrong>`.

## `scripts/design.py` {#CLI-DES-001}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=STG-MAP-002
     derived-from=scripts/design.py -->

`scripts/design.py` MUST be a single Python file that reads both manifests
through `scripts/manifest.py` ([[CLI-API-006]], [[D-0046]]) and imports nothing
else from this repository; there is one reader, so there is no second reading
of the stage list for `harness.py check` to compare. `harness.py` imports
`design.py` to resolve a design, never the reverse. It MUST offer exactly these
subcommands:

```text ndf:normative
subcommand  arguments    prints; exit status
list        -            every design, its class and what it can run; specification-only trees named apart
show        <design>     the design resolved: paths, class, each stage's verdict and reason, gaps
env         <design>     one eval-able KEY=value line per variable of CLI-ENV-001, shell-quoted
stages      <design>     one line per stage: name, verdict and reason, then a count (CLI-OUT-008)
check       [<design>]   each problem on its own line; exit 1 on any (DES-MAN-001, DES-FLOW-001)
```

## A list of designs is the designs git tracks {#CLI-DES-002}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=STG-MAP-002
     derived-from=scripts/design.py -->

Every list of designs MUST come from `tracked_paths(root, pattern)`
([[CLI-API-002]]): the `designs/*/<pattern>` files `git ls-files` lists at
`root`, `*` one path component, a tracked file missing from the working tree
dropped; outside any repository, the directory is the list. That covers
`design.py list` and `check` with no design, `harness.py report`, `check` and
`classes` with no design, `ndf.py designs`, the `build:` uniqueness check of
[[DES-MAN-001]], and every generator or checker that loops over the designs.
So the user's checkout and every worktree see one set, whatever untracked trees
lie on disk ([[D-0048]]). A design on disk but untracked MUST still be accepted
by name (`--design`, `load`), and MUST NOT be listed.

## The design's shell variables {#CLI-ENV-001}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=DES-MAN-001
     derived-from=scripts/design.py -->

`design.py env <design>` MUST print exactly these variables, in this order,
followed by the two families. When `FLOW_HDL` is set, they describe the design
as its `rtl-<FLOW_HDL>:` block writes it ([[DES-SYN-001]]), and `env` MUST
refuse a design that declares no such block rather than print its pyCircuit
view:

```text ndf:normative
variable              value
DESIGN_NAME           design:, or the directory name
DESIGN_TITLE          title:
DESIGN_DIR            designs/<name>
DESIGN_NDF            ndf:
DESIGN_RTL_ROOT       rtl: root:
DESIGN_TOP            rtl: top:
DESIGN_ENTRY          rtl: entry:
DESIGN_MODULE         rtl: module:
DESIGN_IN_RESET       rtl: in-reset:, whitespace-folded
DESIGN_HDL            the view's front end: the rtl-<hdl>: block FLOW_HDL selected, else pycircuit when rtl: root: is set, else empty
DESIGN_RESET          the selected rtl-<hdl>: block's reset:, else empty
DESIGN_BUILD          $FLOW_BUILD_ROOT when set (flow.sh --build), else build:, or <build>/<hdl> under FLOW_HDL
DESIGN_CLASS          class:
DESIGN_TESTS          tests:
DESIGN_ORACLE         differential, golden, firmware or none: the conform oracle's kind (STG-ART-001)
DESIGN_SURFACE        surface:
DESIGN_SURFACE_TEST   <tests>/test_ndf_surface.py when surface: is set, else empty
DESIGN_BUDGET         designs/<name>/ndf-lint-budget.tsv
DESIGN_EXPERIMENTS    designs/<name>/experiments
DESIGN_CLOCK_NS       clock-ns:
DESIGN_VT             vt:
DESIGN_LEC_TIMEOUT_S  lec-timeout-s:
DESIGN_SIGNOFF_DRC    signoff-drc:
DESIGN_IR_LIMIT       ir-limit: (the NDF clause stating the IR-drop limit; no number)
DESIGN_MACRO_VIEWS    macro-views: (the directory of the design's memory macros' lef/, lib/, verilog/)
DESIGN_NA             every stage the flow skips, space-separated, in stage order: rows saying n/a or
                      unserved, params or unit when surface: or tests: is empty, and under FLOW_HDL
                      the pyCircuit-only stages (DES-SYN-001)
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
FLOW_MISSING_42     the stages with on-exit-42: missing
FLOW_BODY_SHELL     the stages with body: shell
FLOW_CMD_<s>        owner:, one command per line, run:'s runner prefixed, each <key> written as its shell variable
FLOW_GAP_<s>        gap:, else the command
FLOW_REQUIRES_<s>   requires:
FLOW_MISSING_<s>    missing:
FLOW_IMPL_<s>       needs-impl:
FLOW_NEEDS_<s>      needs:, as tool and reason pairs
FLOW_AFTER_<s>      needs-stage:
FLOW_ADMITS_<s>     admits-partial:
FLOW_TALLY_<s>      the path of the stage's records: stimulus artifact
FLOW_COLLECT_KEEP   stage<TAB>path for every artifact with collect: keep and a by:
FLOW_COLLECT_STAMP  likewise for collect: stamp
FLOW_SDC            with a <design>: the path the constraints role resolves to
```

`FLOW_MISSING_42` is one variable, not `FLOW_MISSING_<s>` for a stage named
`42`. Every value MUST be single-quoted, so that a `${...}` inside it expands where
the stage uses it, not where `flow.sh` assigns it (STG-STAGE-003). With a
`<design>` argument, the collect lists MUST leave out an artifact whose `when:`
excludes that design, or whose `hdl:` names another front end than the design's
view ([[STG-ART-001]]).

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
--dry-run          print each stage's command; run nothing but deps's probe (STG-BODY-001)
-k, --keep-going   do not stop at a FAIL
--allow-missing    exit 0 although stages are MISSING or unserved
--clock-ns <ns>    route at this period instead of the SDC's, as the variant clk<ps>ps; excludes --relax-clock
--relax-clock      retry pnr slower until it closes; excludes --clock-ns
--no-report        do not rebuild the status board
--build <dir>      the run's whole root: stages, lock, record, report; one design only, never containing the repository
--hdl <name>       build the design from its rtl-<name>: block, exported as FLOW_HDL; one design only; the root is <build>/<name> unless --build names one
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

`--hdl` selects a front end; it does not make a second design. The run MUST
refuse a name that is not lower-case letters and digits, `pycircuit` (what no
`--hdl` means), a comma-listed `--design`, and a design that declares no
`rtl-<name>:` block ([[DES-SYN-001]]). Without `--build`, the run's root is the
view's `DESIGN_BUILD`, `<build>/<name>`, and it is handled as `--build` handles
its root: the stages, lock, record and report live there, and the design's own
status board is not touched. The run's name carries `_<name>` after the design
([[CLI-RUN-001]]).

The run MUST export its root as `FLOW_BUILD_ROOT`, relative to the repository
root (`..`-led when it lies outside), and every stage MUST read and write under
it: a shell stage through `DESIGN_BUILD` ([[CLI-ENV-001]]), a Python stage that
loads the design itself through `design.run_build()`, which is
`FLOW_BUILD_ROOT`, else the manifest's `build:` ([[CLI-API-002]]). `check` and
`load` keep the manifest's `build:`, what the design declares.

`flow.sh` MUST `eval` only the standard output of `design.py env`, `harness.py
stage-env` and `harness.py freshness --shell`, and each of the three MUST print
nothing but assignments there; their diagnostics go to standard error, which
reaches the terminal unevaluated.

`--clock-ns` measures a clock; it does not retarget the design. The value MUST
be a plain decimal number of nanoseconds, and it MUST round to at least 1 ps.
Nanoseconds become picoseconds as `ns × 1000` rounded to the nearest whole ps,
half away from zero, never truncated, by one function
(`hdl/scripts/clock.sh`'s `ns_to_ps`) that `flow.sh`, `pnr.sh --clock-ns` and
`synth.sh`'s fallback to the manifest's `clock-ns:` all use, so `--clock-ns
2.01` is 2010 ps everywhere.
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
PYCIRCUIT_ROOT  PYCIRCUIT6_ROOT, else toolchains/pycircuit6, or the main checkout's when this worktree's is empty
PYCIRCUIT_BIN   PYCIRCUIT6_BIN, else ${PYCIRCUIT_ROOT}/.pycircuit_out/toolchain/install/bin
OPENROAD_ROOT   toolchains/openroad, with the same main-checkout fallback
ORFS_DIR        ${OPENROAD_ROOT}/flow
GEN_DIR         <build>/backends
MLIR_PREFIX     none; building pyCircuit reads LLVM/MLIR from it
PNR_CORES       --cores, else every core
SPIRE_ROOT      toolchains/spire, with the same main-checkout fallback
SPIRE_VENV      ${XDG_DATA_HOME:-$HOME/.local/share}/verilax/spire-venv
SPIRE_PYTHON    ${SPIRE_VENV}/bin/python, run with PYTHONPATH=${SPIRE_ROOT}/src
```

A run MUST exit with the first code that applies, in this order:

```text ndf:normative
130 129 143   the run was stopped by SIGINT, SIGHUP or another signal
1             a stage FAILed
2             a stage is MISSING or unserved and --allow-missing was not given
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
- **read a frozen copy of the tree** for every stage, as [[CLI-RUN-001]] states;
- **write each stage's log** under `<build>/flow-logs/<run>/`, together with
  `meta.tsv`, `key<TAB>value` rows appended so that the last row for a key
  wins. The keys are those of the table below. Beside it, for every run,
  `tools.tsv`: every tool the stages run, as `hdl/scripts/tool-versions.sh`
  resolves it, one row per binary. It has no header; each row is
  `tool<TAB>version<TAB>path<TAB>rev<TAB>pin<TAB>stages`, `-` for an empty
  cell. A tool MUST be resolved as the stage script that runs it resolves it
  (`${YOSYS_EXE:-yosys}`, `OPENROAD_EXE`, `klayout-capped.sh --resolve`), so a
  binary two stages resolve differently is two rows; a tool the host lacks is a
  row whose version is `not found`, never a failure of the run. `stages` is
  space-separated, `*` for every stage and `report` for the board's renderer,
  and agrees with each stage's `needs:`. The file is copied into the run's
  record (`logs/runs/<run>/`, [[CLI-REP-001]]);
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

Everything it writes MUST be under the build root, the status directory or
`.flow-src/` (the frozen copies, [[CLI-RUN-001]]), and all three are gitignored.

`meta.tsv` is truncated when the run starts, and its keys MUST be exactly these.
`meta <key> <value>` appends one row:

```text ndf:normative
key               value
name              the run's name (CLI-RUN-001)
design            the design
design_title      its title:
design_ndf        its ndf:
design_rtl        its rtl.root
design_hdl        its front end: DESIGN_HDL
design_reset      under --hdl spire: the rtl-spire: block's reset:
design_top        its rtl.top
design_oracle     its conform oracle's kind: DESIGN_ORACLE
design_build      --build's root, absolute when it lies outside the repository and repository-relative inside it; else the manifest's build:
pnr_variant       base, or the variant pnr measures; --relax-clock rewrites it to the winner
clock_target_ps   the SDC's period, when one was read
clock_ns          --clock-ns, or the period the relax search settled on
clock_ps          the same, in ps
repo              the checkout's absolute path
src               the frozen copy's absolute path, which every stage reads (CLI-RUN-001)
branch            git branch
commit            short HEAD
dirty             yes or no
patchid           with dirty=yes: the start snapshot's patch id
patch             with dirty=yes: where the patch is kept under the status board
date              YYYY-MM-DD HH:MM UTC
invocation        scripts/flow.sh <the arguments as given>
item              the work item the run serves: FLOW_ITEM, else the id of MERIDIAN_AGENT_ID=<project>-<id>; absent when neither is set
flow_copy         yes when the run reads its own copy of flow.sh
stages_selected   the selected stages, space-separated
reuse             yes or no
pycircuit_root    unless --hdl spire: PYCIRCUIT_ROOT
pycircuit_rev     its short HEAD, or ?
pycircuit_pin     the pin of toolchains/pycircuit6: short sha, or not pinned
pycc              the compiler: PYCIRCUIT_BIN/pycircuit
spire_root        under --hdl spire, in their place: SPIRE_ROOT
spire_rev         its short HEAD, or ?
spire_pin         the pin of toolchains/spire: short sha, or not pinned
spire_python      SPIRE_PYTHON, the interpreter of Spire's venv
orfs              OPENROAD_ROOT's 8-digit HEAD, then its repository-relative path
orfs_pin          the toolchains/openroad pin, or not pinned
python            python --version
yosys             the Yosys on PATH, which impl-gate and rtl run: yosys -V without its git sha, or not on PATH
yosys_flow        the Yosys synth, lec, pnr and signoff run (YOSYS_EXE, D-0031): tools.tsv's Yosys row, "<version> (<path>)", or not recorded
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
src_written_n     how many paths of the frozen copy a stage wrote, when any did
src_written       those paths, ", "-joined
```

`yosys` and `yosys_flow` are two keys because a run uses two Yosys builds when
PATH's is not `YOSYS_EXE`, and `yosys_flow` is the one every measured number
went through ([[D-0031]]).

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

It reads the run's `meta.tsv`, `run.tsv`, `tools.tsv`, each `<stage>.log`, and the stage
artifacts the figure names, and writes:

```text ndf:normative
path                                       what
status<tag>.md, status<tag>.html           the board; <tag> is "" for base, -<variant> otherwise
logs/stages<tag>.tsv                       the state: stage verdict secs why ran_at run commit patchid host cpu_s rss_kib
logs/<stage><tag>.log                      the latest log of the row that won
logs/runs/<run>/                           each run's meta.tsv, run.tsv, tools.tsv, the flow.sh it ran, its stage logs and manifest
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

Each stage row of the board MUST show the cost its state row carries: wall
seconds, CPU seconds and peak RSS, and `—` where the row has no cost. The
bottom line MUST total this run's CPU in core-hours with its largest peak RSS
and the stage that reached it, and MUST say how many of the stages it ran
recorded no cost, so that a partial total is not read as the run's
([[D-0035]]).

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

**The frozen copy.** Before its first stage, once it knows its build root and
status directory, a run MUST take a copy of the checkout with
`scripts/src_copy.sh <checkout>` and from then on read every source from it: it
MUST `cd` into the copy, set `REPO_DIR` to it, and read the design's manifest
and `harness.yaml` again from it ([[D-0020]]). The copy:

- holds every file `git add -A` sees in the checkout — tracked, and untracked
  but not ignored — as a real copy, never a hardlink, taken under the land lock
  `<git-common-dir>/wt-land.lock`;
- is a git repository of its own, borrowing the checkout's objects, with `HEAD`
  at the checkout's commit and branch, so that `git` run inside it answers for
  the copy and never for the checkout;
- holds every ignored path of the checkout and every submodule as a link into
  the checkout, and so do the run's build root, its status directory and the
  top-level `build/`, created in the checkout first when they are missing;
- lives at `.flow-src/<commit12>-<tree12>/` and is shared by every run of the
  same commit and tree. `scripts/src_copy.sh --prune` removes one unused for
  30 days and never one that a live run reads.

A run that is already inside a copy (`FLOW_SRC_ROOT`, set for its children)
MUST NOT take another.

**The snapshot.** A run MUST snapshot its copy before its first stage and again
after its last, with `snapshot_tree <patch-file>`. A snapshot is `git add -A`
into a temporary index started from `HEAD`, with every gitlink marked
skip-worktree. It excludes `designs/*/reports/status/*`, and also the `--build`
root when that lies inside the tree and the checkout does not ignore it. An
ignored root MUST NOT be excluded by pathspec: `git add -A` skips it already,
and in the copy a design's `build/` is a symlink, beyond which git refuses an
exclude and stages nothing — a dirty tree recorded as clean. It prints `<tree-sha> <patch-id>`:

- the tree is that index's `git write-tree`;
- the patch is `git diff --cached --binary HEAD`;
- the patch id is the first 12 hex digits of `git patch-id --stable`, or of the
  patch's sha1 if that is empty, and it is `""` for a clean tree.

**The name.** A clean run is named `status_<design><tag>_<commit>`, and a dirty
one `status_<design><tag>_<commit>_dirty<patch-id>`. `<tag>` is `_<hdl>` for a
run under `--hdl`, then `_<variant>` for an exploration and `""` for `base`. The name MUST NOT change during the
run: nothing done to the checkout reaches the copy. A record named
`status_<…>_moved_<start>_<end>` was written before [[D-0020]] and MUST still
render.

**When the copy moved.** If the two snapshots' trees differ, a stage wrote into
its own sources. The run MUST warn, naming the paths, and record them in
`meta.tsv` as `src_written_n` and `src_written`; its name and its numbers stand.

**Under `--dry-run`** no second snapshot is taken.

## The agent an `agentic` generator runs {#CLI-GEN-001}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=HAR-PROV-003
     derived-from=scripts/ndf2rtl.py -->

A generator marked `agentic` ([[MAN-GEN-001]], [[MAN-GEN-002]]) runs each round
as one headless turn of an agent command-line tool, through
`ndf2rtl.run_round`, which `ndf2harness` and `ndf2perfsim` call too
([[D-0027]]). The tool is named by the environment, never by the script:

```text ndf:normative
variable     default    used for
AGENT_CMD    agent      the executable each round runs
```

A round MUST run it from the main checkout's root with these arguments, in
this order, and read its standard output as a stream of JSON lines:

```text ndf:normative
-p <brief>
--output-format stream-json --verbose
--permission-mode <mode>
--allowedTools <entry>...
--disallowedTools <entry>...   only when the round has deny rules
--model <model>                only when one was given
```

`scripts/ndf2rtl.py` MUST take `--deny <rule>`, repeatable, passed as the
round's `--disallowedTools` entries, which win over the allowlist; and `--note
<file>`, whose stripped text is appended to every round's brief, the one
`--dry-run` prints included. Together they let one run carry a clean room's
rules without editing the script.

Which tool answers to `AGENT_CMD` does not change a gate's verdict: the gate
decides an `agentic` role ([[HAR-PROV-003]]), not the agent's report.

## What `ndf2constraints` reads, and how it exits {#CLI-GEN-002}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=MAN-GEN-004
     derived-from=scripts/ndf2constraints.py -->

`scripts/ndf2constraints.py` MUST read only rows of `text ndf:normative`
blocks, never prose ([[D-0043]]):

```text ndf:normative
area              row
40-constraints    clock period <p> ps — the one clause whose block has it
40-constraints    input delay <d> ps <n> % of the period, on every non-clock input
40-constraints    output delay <d> ps <n> % of the period, on every output
40-constraints    reference clock ... source latency <e> ps (early) to <l> ps (late)
30-interfaces     <port> in 1 rising-edge clock — the clock port
30-interfaces     timing ... the <port> port is an N-cycle path, paired with a row N <k> cycles
design.yaml       the top module, for current_design
```

A delay whose picoseconds and percentage disagree is an error. It MUST exit 3
when the tree states no SDC (no `clock period` row, or its clause at
`level=tbd`), saying which clause, and MUST NOT fall back to a period found in
prose, `clock-ns:` or the bound SDC; 2 on a row it cannot read, or under
`--gate` with neither Python's Tcl nor a `tclsh` to evaluate an SDC; under
`--gate`, 1 when any design is `stale` or `error` ([[MAN-GEN-004]]); else 0.
