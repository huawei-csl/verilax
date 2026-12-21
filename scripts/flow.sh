#!/usr/bin/env bash
#
# The whole flow for one design, from its NDF specification to GDS.
#
#   scripts/flow.sh                      # every stage in order, gaps reported
#   scripts/flow.sh --design fir         # a sibling design (default: fir)
#   scripts/flow.sh --design fir,rv32i   # each of them, one whole run after another
#   scripts/flow.sh --designs            # what --design accepts, and what each can run
#   scripts/flow.sh --list               # the stage map and what exists today
#   scripts/flow.sh --to sweep           # stop where the repository stops
#   scripts/flow.sh rtl backends         # only these stages
#   scripts/flow.sh --from check-pycc    # resume from a stage
#   scripts/flow.sh --exclude pnr        # every stage BUT these
#   scripts/flow.sh --dry-run            # print the commands, run nothing
#   scripts/flow.sh --clock-ns 10        # measure at an EXPLORATORY clock
#   scripts/flow.sh --relax-clock        # relax the clock until it CLOSES
#   scripts/flow.sh --no-report           # skip the HTML status report
#   scripts/flow.sh --build /tmp/try7     # write this whole run somewhere else
#   scripts/flow.sh --freshness           # what each stage last wrote, and when
#   scripts/flow.sh --reuse               # do not re-run what is still current
#
# ONE DESIGN PER RUN, AND ONE BUILD ROOT PER DESIGN. Every artifact path below
# is derived from designs/<name>/design.yaml (scripts/design.py) rather than
# written out, because the names under a build root are named for their STAGE and
# not for the design: ndf-lint.txt, synth/, lec/, backends/, flow-logs/. Two
# designs sharing one build root would overwrite each other's evidence and the
# reports would not say so. So each design owns designs/<name>/build/
# exclusively: every file a run generates lands under the design that produced
# it, beside the ndf/, rtl/ and tests/ it was produced from (TODO #60).
#
# --build MOVES THAT ROOT; IT NEVER ADDS A SECOND ONE. The rule above is that one
# design's evidence lives at one fixed set of paths, and the reason is that two
# runs sharing them garble each other. Neither claim says the root has to be the
# one the manifest declares, and a run that must not disturb the design's own
# evidence -- an experiment, a branch measured beside main, a run somebody wants
# to keep while the next one happens -- has nowhere else to put itself today:
#
#   scripts/flow.sh --design fir --build build/try7
#   scripts/flow.sh --design fir --build /tmp/try7
#
# Everything follows the root, because everything already derives it from one
# place. `scripts/design.py env` is where this file and all nine stage scripts
# ask where a design builds, and --build is that question's answer for this run
# (FLOW_BUILD_ROOT, substituted for the manifest's `build:` in the block they
# all eval). So the stages write there, the pid lock is taken there, and the
# run's record and its HTML report go to <build>/reports/status/ rather than to
# designs/<name>/reports/status/. designs/<name>/build/ is not opened at all:
# the design's own evidence and its own report directory are exactly as the run
# found them. The lock moving with the root is what lets such a run go on
# beside the design's own -- they share no path, which is the whole of what the
# lock was defending.
#
# It is ONE root, so it is one run: --build with a comma-separated --design is
# refused rather than quietly pointing several designs at one directory, which
# is the collision the paragraph above exists to prevent. And a root that
# CONTAINS this repository is refused too -- a build root holds what a run
# generates, and one that holds the sources as well cannot be told apart from
# them.
#
# A COMMA-SEPARATED --design IS N RUNS, NOT ONE RUN OVER N DESIGNS. `--design
# cva6-ara,fir` invokes this script once per design, in the order given, waits
# for each, and exits with the worst code any of them returned. Nothing else
# changes: each design still takes its own lock, writes its own record under its
# own build root and gets its own report. The alternative -- a loop around the
# body below -- would hold several designs' state in one process at once, which
# is the arrangement the paragraph above exists to refuse.
#
# A FAILING DESIGN DOES NOT STOP THE SEQUENCE; A SIGNALLED ONE DOES. The stages
# inside a run are ordered -- a failed check-backends makes every number after it
# meaningless, which is why FAIL halts a run -- and designs are not: nothing
# cva6-ara does changes what fir measures, so stopping at the first red design
# would throw away the rest of a matrix somebody asked for and waited for. ^C is
# the other claim entirely -- it asks for this to stop -- so a run that ends
# 129/130/143 ends the sequence where it stands, with the designs after it
# reported as not run rather than as anything about themselves.
#
# --freshness ANSWERS A QUESTION WITHOUT RUNNING ANYTHING, AND --reuse ACTS ON
# THE ANSWER. `harness.yaml` already names the file each stage WRITES and the
# files it was MADE FROM -- that is the `artifacts:` block, and it is what the
# report's figure is drawn from. Walked with the clock instead of a pen, the same
# graph says whether what a stage last wrote is still worth the disk it is on:
#
#   scripts/flow.sh --design fir --freshness              # a row per stage
#   scripts/flow.sh --design fir --freshness --artifacts  # a row per file
#
#   stage   verdict  written           newest input      why
#   rtl     current  2026-09-18 16:28  2026-09-18 13:06  4 output(s) newer than 1 input(s)
#   synth   current  2026-09-18 16:28  2026-09-18 16:28  3 output(s) newer than 1 input(s)
#   pnr     stale    2026-09-18 16:43  2026-09-21 09:14  fir6_top.v changed since 6_final.gds
#
# `current` means every output is there and none of them is older than anything
# it was made from; `stale` means one input moved, or a stage above it is going
# to rewrite one; `absent` means an output was never written; `unknown` means
# the manifest names nothing on disk that could answer, which is how every
# verification stage reports -- a tally with no `from:` cannot say whether it
# still holds, so it runs. `--reuse` skips exactly the `current` ones, records
# them `reused` with the dates they rest on, and runs everything else.
#
# THIS IS WHERE `make` WENT WRONG ON 2026-09-01 AND THE DESIGN IS SHAPED AROUND
# IT. That afternoon ORFS's own `make` found the routed artifacts up to date over
# a netlist carrying 142 ports against the RTL's 96, and pnr.txt -- written three
# minutes before the RTL changed -- said so. Every number in it described a design
# that no longer existed and nothing in the report said so. So: staleness
# PROPAGATES, so `synth` is not current merely because its netlist is newer than
# the `<top>.v` that `rtl` is about to rewrite; a stage whose inputs the manifest
# does not name is never `current`; the skip is OPT-IN, so an unadorned run is
# still a run; and every `reused` row carries both dates and the file that
# carries the newer one, so a reader can disagree with it.
#
# AN MTIME IS NOT THE WHOLE TEST. `git checkout`, `git stash` and
# `scripts/slurm/pull.sh` all move mtimes over bytes that did not change, and a
# relaxation search is three quarters of an hour per attempt. So each stage that
# returns ok leaves <build>/.flow-stamps/<stage>.tsv -- what it read, with a
# sha256 where one is affordable -- and an input that merely LOOKS newer is
# compared against it. Identical bytes leave the stage current and the row says
# which of the two tests answered. The stamp is also the record that the stage's
# last run was ok: it is removed when the stage starts, so one that FAILed, was
# PARTIAL or was stopped has none, and a stage with no stamp is never current
# (Q-005, D-0021) -- otherwise a failure would come back as `reused`.
#
# WHAT --reuse DOES NOT DO. It does not combine with --relax-clock, which
# rewrites the pnr variant underneath the snapshot. It never reuses a stage the
# `needs-stage:` gate has already refused -- a `signoff` whose `pnr` FAILED in
# this run is not reused on the strength of a snapshot taken before that failure.
# And it changes no verdict's meaning: `reused` is its own word in run.tsv, in
# the summary and in the report, and a board of six green stages four of which
# this run did not measure says so on its face.
#
# A stage a design does not have is `n/a` with the reason its manifest gives —
# `fir` has no ISA to conform to, `cva6-ara` has no pyCircuit source because its
# implementation is the SoC workspace's vendored SystemVerilog. That is a third verdict,
# not a quiet skip and not a MISSING: MISSING means the repository owes this
# design that stage, and n/a means it does not.
#
# Every run updates the design's one status file in its own reports/status/ --
# gitignored, because a run's own record is an artifact of the tree and not a
# change to it. It is rewritten before and after each stage, and each stage's
# row keeps its latest verdict and the date and run that produced it:
#
#   designs/<name>/reports/status/status.{md,html}             the board
#   designs/<name>/reports/status/logs/stages.tsv              the state behind it
#   designs/<name>/reports/status/logs/<stage>.log             each stage's latest log
#   designs/<name>/reports/status/logs/runs/<run>/             each run's record
#   designs/<name>/reports/status/logs/patches/<patchid>.patch the exact diff measured
#
# Tool output and intermediates stay under the build root (<build>/flow-logs/<run>/
# is the run's working directory). An exploratory clock writes status-<variant>.*
# and stages-<variant>.tsv beside them. The run id, status_<design>_<sha> or
# status_<design>_<sha>_dirty<patchid>, names the record:
#
# <patchid> is `git patch-id --stable` over the whole working tree against HEAD
# (untracked files included, previous status artifacts excluded), so an
# unchanged set of edits keeps its id and a re-run overwrites its own record and
# patch instead of accumulating near-duplicates.
#
# --clock-ns MEASURES A CLOCK; it does not retarget the design. The clock a
# design is FOR lives in designs/<name>/pnr/constraint.sdc and is owned by an
# NDF clause (CON-TIME-001 for fir6_top), and moving it means moving the clause
# first and the file second. But "does it close at 10 ns?" is a question the
# whole flow should be able to answer without editing either, which is what
# hdl/scripts/pnr.sh --clock-ns already does one stage down: a period-swapped
# SDC, artifacts under results/asap7/<top>/clk<ps>ps/, and its numbers in
# pnr-clk<ps>ps.txt so `base` cannot be clobbered by an exploration.
#
# This flag carries that variant through the rest of the run, so the exploration
# gets a status report of its own rather than a manual reading of a TSV:
#
#   pnr       runs at the exploratory clock, into its own variant directory
#   signoff   signs off THAT GDS, into <build>/signoff/clk<ps>ps/
#   report    reads pnr-clk<ps>ps.txt, and is named status_<design>_clk<ps>ps_<sha>
#
# THREE THINGS IT DELIBERATELY DOES NOT DO. It does not touch the committed SDC
# or the manifest's clock-ns — the target is still the target, and every table
# in the report says which clock produced it. It does not move `synth`: that
# stage writes ONE synth/area.txt with no variant of its own, so re-targeting it
# here would overwrite the design's own synthesis numbers to measure something
# else, and its abc target is a pre-layout bound in any case. And it does not
# make a non-closing exploration green: pnr.sh gates every run on the six
# constraint axes ORFS measured, so `--clock-ns 8` that misses still records
# PARTIAL — a non-zero exit is that question's answer, not a broken script.
#
# --relax-clock ASKS A DIFFERENT QUESTION. --clock-ns says "measure it at this
# clock"; --relax-clock says "find a clock this design closes at, and give me a
# GDS". Attempt 1 is the design's own target. Every attempt after it starts from
# what the previous one MEASURED -- a run that missed 1 ns by -6.639 ns achieved
# 7.639 ns, so the next asks for that plus a 5 % margin instead of doubling
# blindly -- and the LAST attempt asks for 100 ns, a period nothing in this
# design can miss. That last one is deliberate: the deliverable of a relaxation
# run is a layout, and "closes, but only at a hundredth of its target" is a
# number a reader can act on where "did not converge in four attempts" is not.
#
# It never retargets the design and it cannot make a slow design green:
#
#   designs/<name>/pnr/constraint.sdc unchanged -- its own NDF clause owns it
#   base/                             still the target's own evidence, untouched
#   pnr closing at a relaxed clock    PARTIAL, never ok, and the GDS box is amber
#   conform-pnr                       measures the variant that HAS a GDS
#   signoff, power                    not-run: `needs-stage: pnr` admits only ok,
#                                     so only a layout closing at the TARGET is
#                                     signed off (Q-004, D-0022)
#
# `base` closing is the only green `pnr` there is. The attempt history is
# <build>/pnr/relax.tsv and the report quotes it.
#
# A run reads a FROZEN COPY of the tree, taken before stage 1
# (scripts/src_copy.sh, TODO #156): a run takes hours, the tree is editable and
# landed into the whole time, and nothing done to the checkout reaches the copy.
# So the commit and patch taken at the start own the run's numbers, and its
# name never changes. Until #156 the live tree was snapshotted again after the
# last stage and a run whose inputs had moved was renamed
# status_<design>_<sha>_moved_<start>_<end> (TODO #58, #98); those records still
# render. The second snapshot is still taken, over the copy: a difference there
# means a stage wrote into its own sources, and is recorded as `src_written`.
#
# One live run per design: every artifact path under a design's build root is
# fixed, so a second concurrent run would garble the first's evidence while
# both still write it. The build root holds a pid lock (.flow.pid) while a run
# is live; a lock left behind by a dead run is detected and taken over. A live
# experiment's lock (.experiment.pid, scripts/experiment.py) refuses a run too.
#
# Stopping a run: ^C, or TERM/HUP to this driver, stops the stage that is
# running WITH the driver — each stage runs in a process group of its own, the
# driver forwards the signal to the whole group and records the stage as
# KILLED in run.tsv. A second signal escalates to SIGKILL. Only `kill -9` of
# the driver itself still orphans the running stage: nothing forwards a KILL.
#
# A run also stops ITSELF when the host runs out of memory (TODO #100). `pnr`'s
# detailed route was measured climbing 6.3 -> 66.9 GiB in thirteen minutes on a
# 91 GiB machine; it was killed 86 minutes in and took three background shells
# belonging to another project on the same host with it. Those shells were not
# the memory hog and nothing chose them for their size: `systemd-oomd` watches
# memory PRESSURE on the whole user slice and kills within it, so a run that
# exhausts the host picks off its own neighbours. --mem-floor stops the run
# while there is still room to stop cleanly: a background watcher polls
# MemAvailable every 5 s and, below the floor, sends the driver the same TERM a
# human would, so the stage is recorded KILLED, run.tsv keeps the reason and the
# run ends on its own terms rather than being chosen by something else. Like any
# stopped run it still writes a report, and that report leads with the stop: what
# the run measured before the floor fired is exactly what the floor exists to save.
# It fires EARLIER than pressure does, which is the whole point -- once oomd is
# choosing victims, a victim is what the run has already become. The floor is
# armed by default because this finding's lesson is that a guard only binds the
# side that agreed to it, and a default-off floor agrees to nothing. It is off
# under SLURM: /proc/meminfo there reports the compute node and not the job's
# own cgroup, so another job's memory would stop ours for it.
#
# The floor stops a run that is running out; --cores <n> is how the next run
# avoids it. It caps the threads OpenROAD and ORFS's yosys/abc use (ORFS's
# NUM_CORES, `openroad -threads <n>`) in synth, pnr and signoff alike, by
# exporting PNR_CORES, which those scripts read. Unset, each takes every core
# the host has (32 here), and several agents' runs at 32 threads each are what
# exhausts the host. It lowers the peak of the thread-parallel phases (route
# workers, repair, abc), not of the serial ones: the large design's
# detailed-route ramp is serial and was measured thread-insensitive
# (designs/cva6-ara/pnr/config.mk). So it is the cheap first lever after an
# OOM, not a guarantee. The value goes into meta.tsv as `cores`.
#
# This is a driver, not an implementation: each stage calls the script that
# already owns that step, in the directory that owns it. Stages the repository
# has not implemented are present as a commented-out call plus the reason they
# are missing, so this file doubles as the work list for reaching GDS. They are
# reported as MISSING and, unless --allow-missing, make the run exit non-zero:
# a flow that cannot reach its target must not exit 0. So does an `unserved`
# stage, owed to the design and not runnable here; an `n/a` one does not. Each one names the item in
# TODO.md that owns it, so the gap list and the plan cannot drift apart.
#
# Stage map: `scripts/flow.sh --list`, which is `scripts/harness.py stages`.
# It used to be an ASCII table in this comment block, with a marker and an owner
# per stage, and `--list` awked it back out of this file's own source. It is
# `harness.yaml`'s `stages:` block now — the order, each stage's command, its
# fail policy and, for a stage nobody implemented, the MISSING body it reports —
# so the map, the array this file looped over and the list `scripts/design.py`
# kept are one declaration instead of three (TODO #91).
#
# Environment (hdl/scripts/local.env is sourced first if present; real
# environment variables win, and are exported to every sub-script):
#   PYTHON          interpreter with click + pyyaml   (default: python3)
#   PYCIRCUIT_ROOT  pyCircuit checkout               (default: toolchains/pycircuit6;
#                   PYCIRCUIT6_ROOT, its older name, is honoured when this is unset)
#   PYCIRCUIT_BIN   its installed tools              (default: under PYCIRCUIT_ROOT)
#   MLIR_PREFIX     LLVM/MLIR prefix                 (building pyCircuit)
#   SV2V            sv2v binary                      (default: sv2v on PATH)
#   DESIGN          design under designs/            (default: fir)
#   GEN_DIR         gen-backends.sh output           (default: <build>/backends)
#   FLOW_ITEM       the work item this run serves, e.g. `#192`: recorded in
#                   meta.tsv as `item`, which `harness.py inflight` reads
#                   (default: the id of MERIDIAN_AGENT_ID=<project>-<id>, which
#                   meridian sets for the agent it dispatches on an item)

set -uo pipefail

# ----------------------------------------------------------- the file a run runs
# A run executes a COPY of this script, never the script. Bash reads a script
# incrementally, from a byte offset it carries between commands, so a second
# session saving `scripts/flow.sh` while a run is in progress does not hand that
# run the new script -- it splices the new file's bytes in at the old file's
# offset. On 2026-09-15 a run reached its `pnr` failure handler 46 minutes after
# such a save, parsed the middle of a word (`line 1140: es: command not found`,
# then a syntax error four lines on) and died before writing its report.
# `bash -n scripts/flow.sh` was clean the whole time: the file was never broken,
# only the interpreter's view of it. And what is lost is exactly what a run
# exists to produce -- run.tsv survived because the stages append to it as they
# go, the report did not, because it is written at the end (TODO #101).
#
# The copy is taken here, before anything else in this file has been read,
# because the window it closes is the whole rest of the file. It is kept in the
# run's own record as well (${RUN_DIR}/flow.sh, collected beside run.tsv), so a
# later reader has the bytes that produced the numbers and not just the path
# they came from.
#
# The test is "am I the copy?", not "is FLOW_SELF set": a stage that invoked
# flow.sh again would inherit the variable, skip its own copy and run the tree's
# file unprotected, which is this bug one level down.
FLOW_SELF="${FLOW_SELF:-}"
if [ "${BASH_SOURCE[0]}" != "${FLOW_SELF}" ]; then
    FLOW_ORIGIN="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/$(basename "${BASH_SOURCE[0]}")"
    # `bash <copy>` rather than execute the copy: the point is to survive an
    # edit, and a /tmp mounted noexec would make the cure the new failure.
    if FLOW_SELF="$(mktemp "${TMPDIR:-/tmp}/flow.sh.$$.XXXXXX" 2>/dev/null)" \
       && cat "${FLOW_ORIGIN}" > "${FLOW_SELF}" 2>/dev/null; then
        export FLOW_SELF FLOW_ORIGIN
        exec "${BASH:-bash}" "${FLOW_SELF}" "$@"
    fi
    # A host with nowhere to put the copy still gets its run, and is told what
    # it is not getting rather than finding out at minute 46.
    [ -n "${FLOW_SELF}" ] && rm -f "${FLOW_SELF}"
    FLOW_SELF=""
    printf '\033[33m[flow] warn:\033[0m no copy of this script could be made in %s\n' "${TMPDIR:-/tmp}" >&2
    printf '       -- editing scripts/flow.sh during this run can still corrupt it (TODO #101)\n' >&2
fi
# The copy belongs to this process and goes with it. Declared here rather than
# left to cleanup() below, which is not installed until four hundred lines on:
# everything that can exit before then -- an unknown option, a design with no
# manifest -- would otherwise leave the copy behind.
flow_self_rm() { [ -n "${FLOW_SELF}" ] && rm -f "${FLOW_SELF}"; return 0; }
trap flow_self_rm EXIT

# Where this file came from, which after the exec above is no longer where it
# is. Everything below resolves against the repository and not against $0.
HERE="$(dirname "${FLOW_ORIGIN:-${BASH_SOURCE[0]}}")"
REPO_DIR="$(cd "${HERE}/.." && pwd)"
# Where the invocation was typed, taken before the cd below eats it: a relative
# --build is relative to the terminal it was typed in and not to the repository
# root this script spends the rest of its life in. `cd designs/fir && flow.sh
# --build scratch` means designs/fir/scratch, which is what it looks like.
INVOKED_FROM="${PWD}"
cd "${REPO_DIR}"

# The flow's own host configuration. The hdl/ scripts source this themselves;
# doing it here too is what lets the sim/ and python stages — which do not —
# see the same PYTHON, MLIR_PREFIX and pyCircuit as the RTL stages.
[ -f hdl/scripts/local.env ] && . hdl/scripts/local.env
# pyCircuit and ORFS: this checkout's submodules when populated, else the main
# checkout's (a worktree's are empty). Exported, so every stage and every
# hdl/ script it calls resolves the same two directories.
. hdl/scripts/toolchains.sh
. hdl/scripts/clock.sh        # ns_to_ps, the one ns-to-ps conversion
. hdl/scripts/verdict.sh      # what a stage's exit code says: 0 ok, 2 PARTIAL, 42 MISSING

PYTHON="${PYTHON:-python3}"
PYCIRCUIT_BIN="${PYCIRCUIT_BIN:-${PYCIRCUIT6_BIN:-${PYCIRCUIT_ROOT}/.pycircuit_out/toolchain/install/bin}}"
DESIGN="${DESIGN:-fir}"
export PYTHON PYCIRCUIT_ROOT PYCIRCUIT_BIN
[ -n "${MLIR_PREFIX:-}" ] && export MLIR_PREFIX

# STAGES, SOFT_FAIL and PARTIAL_STAGES all arrive from `harness.py stage-env`
# below, with FLOW_ prefixes. What the two policies MEAN is still this file's,
# and the next two comments are it; which stages have them is the manifest's.

# Stages whose failure is recorded but does not stop the run. A failing `spec` says
# the *specification* has lint errors; it says nothing about whether the generator
# still elaborates, both backends still agree, or the traces still replay. Halting
# there would throw away the whole board to report one thing, and the one thing is
# already reported -- FAIL in the summary, red in the figure, and a non-zero exit at
# the end. Everything else still halts: a failing `check-backends` means the numbers
# after it are meaningless, which is the opposite case.
#
# `isa` is soft-fail for the same reason as `spec`: a commit stream that does not
# conform to the pinned ASL is a finding about the design, already reported as
# FAIL in the summary and the figure — it says nothing about whether the same
# netlist still synthesises, proves equivalent, or places. Halting there would
# discard the physical tail to repeat something verify_isa.py just printed.
#
# The list is `harness.yaml`'s `on-fail: soft`, read into FLOW_SOFT_FAIL.

# Stages that tell "could not finish" apart from "failed" by exit code, and whose
# exit 2 therefore becomes PARTIAL rather than FAIL. `lec` exits 1 when a module is
# UNPROVEN or ERRORED -- the mapped netlist may not implement the RTL, which is a
# finding -- and 2 when a module simply did not converge inside its budget. Those
# are different claims, hdl/scripts/lec.sh goes to some length to keep them apart,
# and collapsing both into FAIL is how an unanswered question turns into "the
# netlist is unproven": `fir`'s 2026-08-31 run recorded `lec FAIL` for a run whose
# own summary line said one module had not converged and none was disproven.
#
# A PARTIAL stage never stops the run, whatever SOFT_FAIL says about it: halting on
# something that is not a failure is the definition getting lost. The run still
# exits non-zero (3), because a question nobody answered is not a green run either.
# `isa` makes the same distinction with the same codes: verify_isa.sh exits 1
# when the commit stream does not conform — a finding — and 2 when it could not
# run at all (no simulator built, no trace). Recording the second as FAIL would
# be the conflation this block exists to prevent.
#
# `pnr` is the same defect one stage later (TODO #71). ORFS reaching `finish` means
# the design ROUTED; `make` exits 0 for a GDS with 1 691 setup violations exactly
# as for one with none, so this row once read `ok` for a top module whose own
# pnr.txt led with WNS -6.755 ns against a 1 ns target. pnr.sh now exits 2 when any of the
# six constraint axes ORFS measured -- setup, hold, DRC, slew, fanout, cap -- is
# violated with the GDS on disk. A design that routes and does not close produced
# part of its deliverable, which is what PARTIAL means; it is not a FAIL, because
# FAIL would stop the run to report one thing, and it is emphatically not `ok`.
# `signoff` joins them for the reason its own stage comment gives: three legs,
# one of which ASAP7 cannot answer at all, so "not signed off" is the normal
# honest outcome of a run that worked. Exit 1 -- the routed netlist disagreeing
# with the model -- stays a FAIL and stops the run.
# `spec` joins them for the reason its own stage comment gives: the NDF lint
# separates a finding about what the tree SAYS from one about what it has not
# said yet, and only the first is a failure. exit 2 is ndf-check.sh --strict
# reporting a tree with zero errors that still owes clauses.
#
# The list is `harness.yaml`'s `on-exit-2: partial`, read into FLOW_PARTIAL.

DRY_RUN=0
KEEP_GOING=0
ALLOW_MISSING=0
WRITE_REPORT=1
LIST_DESIGNS=0
# The host-memory floor, in GiB, and how often the watcher looks (TODO #100).
# 4 GiB is chosen to be a stopping budget and not a working one: it is what the
# driver needs to kill a stage, collect run.tsv and write the report, on a host
# whose remaining memory is already being fought over. 0 disarms.
MEM_FLOOR_GIB=4
MEM_FLOOR_POLL_S=5
MEM_FLOOR_PID=""
FROM=""
TO=""
EXCLUDE=()
# Empty means "the clock the design states". Anything else is an exploration and
# every stage below that consumes a clock says so — see the --clock-ns note above.
CLOCK_NS=""
PNR_VARIANT=base
# --relax-clock's search. Slack-guided rather than a ladder, because a pnr
# attempt on a large top module is three quarters of an hour and attempt 1
# already measured how far off it is. RELAX_FLOOR_NS is the last attempt's period and
# is meant to be absurd: it exists so the run ends with a GDS.
RELAX_CLOCK=0
RELAX_ATTEMPTS=4
RELAX_FLOOR_NS=100
RELAX_MARGIN=1.05
# Where this run writes, when that is not where the design's manifest says (see
# --build in the header). Empty is designs/<name>/build/ and everything under it.
# BUILD_SHOWN is the same directory written the way a reader would type it --
# see the resolution below for why the two are not always the same string.
BUILD_ROOT=""
HDL=""
BUILD_SHOWN=""
WANT=()
# Reuse what an earlier run already wrote, where the artifact graph says it is
# still current (TODO #104). Opt-in, and deliberately so: an unadorned run is a
# run, and a report that measured nothing must not be able to look like one.
# SHOW_FRESHNESS is the same question asked without running anything.
REUSE=0
SHOW_FRESHNESS=0
FRESH_ARTIFACTS=0

die()   { printf '\033[31m[flow] error:\033[0m %s\n' "$*" >&2; exit 1; }
head1() { printf '\n\033[1;36m[flow] ── %s ──\033[0m %s\n' "$1" "${2:-}"; }
step()  { printf '\033[36m[flow]\033[0m %s\n' "$*"; }
warn()  { printf '\033[33m[flow] warn:\033[0m %s\n' "$*" >&2; }

usage() {
    awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"
    cat <<'EOF'
Options:
      --design <name>   which design under designs/ (default: fir). Repeats, and
                        takes a comma-separated list: each design is run in full,
                        one after another
      --designs         list the designs and what each can run, then exit
      --list            print the stage map and exit
      --from <stage>    start here
      --to <stage>      stop here (inclusive)
      --exclude <stage> drop it from whatever else was selected; repeatable,
                        and takes a comma-separated list
      --freshness       print what each stage last wrote, when, and whether it
                        is still current against what it was made from; exit
      --artifacts       with --freshness: a row per file instead of per stage
      --reuse           skip the stages the line above calls `current`, and
                        record them `reused` with the dates they rest on
      --dry-run         print each command instead of running it
  -k, --keep-going      do not stop at the first failing stage
      --allow-missing   exit 0 even though stages are unimplemented or unserved
      --clock-ns <ns>   measure at this EXPLORATORY clock, beside the target
      --relax-clock     if it does not close, retry slower until it does
      --no-report       do not update designs/<name>/reports/status/status.html
      --build <dir>     write this whole run under <dir> -- stages, lock,
                        record and report -- instead of the design's own build
                        root, which is then not touched at all. One root is one
                        run, so it does not combine with a multi-design --design
      --hdl <name>      build the design from its rtl-<name>: block (e.g. spire)
                        instead of its pyCircuit source, into <build>/<name>/
                        unless --build says where; record and report go there
      --mem-floor <GiB> stop the run when the host's available memory falls
                        below this (default 4; 0 disarms). Off under SLURM
      --no-mem-floor    do not watch host memory at all
      --cores <n>       cap OpenROAD/yosys threads at n (default: $PNR_CORES,
                        else every core); the first thing to lower after an OOM
  -h, --help            this text
EOF
}

# ---------------------------------------------------------------- bookkeeping
declare -A STATUS SECS
run() {
    printf '\033[35m  $\033[0m %s\n' "$*"
    [ "${DRY_RUN}" = 1 ] && return 0
    "$@"
}

# A stage the repository does not have yet. Prints the call that belongs here
# and why it cannot be made, and never pretends to have verified anything.
missing() {
    local what="$1"; shift
    printf '\033[33m  # %s\033[0m\n' "$what"
    for reason in "$@"; do printf '    \033[33m↳\033[0m %s\n' "${reason}"; done
    return "${VERDICT_MISSING}"
}

# A missing host tool is not a repository defect: say which tool and why this
# stage needs it, instead of letting the sub-script fail with a traceback.
need() {
    command -v "$1" >/dev/null 2>&1 && return 0
    warn "$1 is not on PATH — $2"
    return 1
}

# What a stage just read and wrote, fingerprinted so the next run's freshness
# check can tell a file that CHANGED from one a checkout merely touched. Written
# only after the stage returned ok: a stamp is the claim that these bytes
# produced those bytes, and a stage that died halfway has not earned one.
#
# Never fails the run, for the reason a failed report render does not: a stage
# with no stamp is merely never `current`, so the cost of a lost stamp is one
# re-run under the next --reuse (Q-005, D-0021). `harness.py` does the hashing because `harness.py` is what will read it
# back -- two implementations of one fingerprint is how a check comes to
# disagree with the thing it checks.
stamp_stage() {
    [ "${DRY_RUN}" = 1 ] && return 0
    "${PYTHON}" "${REPO_DIR}/scripts/harness.py" stamp "${DESIGN}" "$1" \
        --build "${DESIGN_BUILD}" --variant "${PNR_VARIANT}" \
        --run "${NAME}" --commit "${COMMIT}" >/dev/null 2>&1 \
        || warn "could not fingerprint ${1}'s inputs — the next --reuse runs it again"
    return 0
}

# The other half of the stamp's claim: removed before the stage runs, so a stage
# that then FAILs, is PARTIAL or is stopped is left with none, and the next
# --reuse runs it instead of reporting its leftovers `reused` (Q-005, D-0021).
# The path is harness.py's stamp_path(): <build>/.flow-stamps/<stage>.tsv.
unstamp_stage() {
    [ "${DRY_RUN}" = 1 ] && return 0
    local root="${DESIGN_BUILD}"
    case "${root}" in /*) ;; *) root="${REPO_DIR}/${root}" ;; esac
    rm -f "${root}/.flow-stamps/$1.tsv"
    return 0
}

# ---------------------------------------------------------------- the stages
stage_deps() {
    # A dry run prints every stage's command and runs none, and the README offers it to a
    # reader who has installed nothing. `deps` is a probe, not a command, so it still looks --
    # what is absent is worth knowing before a real run -- but in a subshell, so that a `die`
    # in it ends the probe and not the listing.
    if [ "${DRY_RUN}" = 1 ]; then
        ( deps_probe ) || warn "deps: a real run stops here until the above is in place; the dry run goes on"
        return 0
    fi
    deps_probe
}

deps_probe() {
    # A design generated from pyCircuit names its root Module (rtl.module); a
    # SystemVerilog design (cva6-ara, xiangshan) needs no pyCircuit at all, and
    # a design built from its rtl-spire: block (--hdl spire) needs Spire instead.
    if [ "${DESIGN_HDL:-}" = spire ]; then
        deps_spire || return 1
    elif [ -n "${DESIGN_MODULE:-}" ]; then
        deps_pycircuit || return 1
    else
        step "pyCircuit    not needed: ${DESIGN} names no rtl.module"
    fi
    deps_common
}

# pyCircuit (toolchains/pycircuit6, PTO-ISA's pyCircuit 6): the checkout, its
# built tools, and sv2v, which flattens its SystemVerilog for every downstream
# reader. pyCircuit 4 is retired; its last pin is the tag legacy/pyc4-pnr on
# huawei-csl/pyCircuit.
deps_pycircuit() {
    [ -d "${PYCIRCUIT_ROOT}/include/verilog" ] || die \
        "no pyCircuit checkout at ${PYCIRCUIT_ROOT}. Populate the pin with
       git submodule update --init toolchains/pycircuit6
     or set PYCIRCUIT_ROOT to another checkout."
    step "pyCircuit    ${PYCIRCUIT_ROOT} @ $(git -C "${PYCIRCUIT_ROOT}" rev-parse --short HEAD 2>/dev/null || echo '?')"
    if [ -x "${PYCIRCUIT_BIN}/pycircuit" ]; then
        step "pycircuit    ${PYCIRCUIT_BIN}/pycircuit"
    else
        warn "pycircuit not built at ${PYCIRCUIT_BIN} — build it from this checkout (toolchains/README.md):"
        warn "  LLVM_CONFIG=\$MLIR_PREFIX/bin/llvm-config PYC_BUILD_TESTING=OFF bash ${PYCIRCUIT_ROOT}/tools/pyc build"
        return 1
    fi
    if command -v "${SV2V:-sv2v}" >/dev/null 2>&1; then
        step "sv2v         $(command -v "${SV2V:-sv2v}")"
    else
        warn "sv2v not on PATH — rtl cannot flatten pyCircuit's SystemVerilog (toolchains/README.md)"
        return 1
    fi
}

# Spire (toolchains/spire): the checkout on its gitlink, the venv's pinned
# wheels, the import origin and a counter smoke test -- spire-toolchain.sh
# check is all of that, and gen-rtl.sh runs it again before it emits.
deps_spire() {
    local log
    log="$(mktemp)"
    if "${REPO_DIR}/hdl/scripts/spire-toolchain.sh" check >"${log}" 2>&1; then
        step "spire        ${SPIRE_ROOT} @ $(git -C "${SPIRE_ROOT}" rev-parse --short HEAD 2>/dev/null || echo '?')"
        step "spire venv   $(sed -n 's/^python *//p' "${log}" | head -1)"
        step "reset        ${DESIGN_RESET}"
        rm -f "${log}"
    else
        sed 's/^/  /' "${log}" >&2
        rm -f "${log}"
        warn "the Spire toolchain is not usable — hdl/scripts/spire-toolchain.sh install (toolchains/README.md § Spire)"
        return 1
    fi
}

deps_common() {
    # ORFS carries the ASAP7 platform `pnr` and `signoff` run against, and it is
    # uninitialised in a fresh clone. A warning and not a die: every stage above
    # `synth` runs perfectly well without a PDK, and saying so here is cheaper
    # than a make failure seventeen stages down.
    if [ -d "${ORFS_DIR}/platforms/asap7" ]; then
        step "orfs         ${OPENROAD_ROOT} @ $(git -C "${OPENROAD_ROOT}" rev-parse --short HEAD 2>/dev/null || echo '?')"
    else
        warn "toolchains/openroad is not initialised here or in the main checkout (pnr and signoff cannot run)"
    fi
    step "python       $(${PYTHON} --version 2>&1)"
    step "design       ${DESIGN} — ${DESIGN_TITLE}"
    step "  ndf        ${DESIGN_NDF}"
    step "  rtl        ${DESIGN_RTL_ROOT:-— none declared}${DESIGN_TOP:+ → }${DESIGN_TOP}${DESIGN_HDL:+ (${DESIGN_HDL})}"
    step "  build      ${BUILD_SHOWN}"
    deps_tools
    "${PYTHON}" scripts/design.py check "${DESIGN}" || return 1
}

# The run's tool table (tools.tsv, written with the run's provenance), one line a
# tool: what each stage script will run, its version and where it is. A tool
# this host lacks is listed `not found` and is not an error here -- the stage
# that needs it says so when it runs, and `deps` already stopped above for the
# ones every design needs.
deps_tools() {
    local f="${RUN_DIR}/tools.tsv" tool ver path rev pin stages
    [ -s "${f}" ] || { step "tools        none recorded for this run"; return 0; }
    step "tools        (version · path · used by)"
    while IFS=$'\t' read -r tool ver path rev pin stages; do
        [ "${rev}" != - ] && [ "${pin}" != - ] && [ "${rev}" != "${pin}" ] \
            && ver="${ver} — NOT the pinned ${pin}"
        step "$(printf '  %-20s %s · %s · %s' "${tool}" "${ver}" "${path}" "${stages}")"
    done < "${f}"
}

# Does this design have a pyCircuit implementation of its NDF at all? Two of the
# three designs under designs/ do not, and before this stage existed that fact
# surfaced as a file-not-found from inside gen-rtl.sh, carrying whichever design's
# top module was hard-coded there. Asking it here, by name, is what makes the gap
# countable (TODO #60).
stage_impl() {
    if [ "${DESIGN_HAS_IMPL}" != 1 ]; then
        missing "${DESIGN_ENTRY:-designs/${DESIGN}/rtl/<top>.py}" \
            "the NDF specifies ${DESIGN} completely; no ${DESIGN_HDL:-pyCircuit} source implements it" \
            "write it, or have it written:  scripts/ndf2rtl.py --design ${DESIGN}" \
            "planned as TODO.md #62/#63"
        return "${VERDICT_MISSING}"
    fi
    local n loc
    n=$(find "${REPO_DIR}/${DESIGN_RTL_ROOT}" -name '*.py' | wc -l)
    loc=$(find "${REPO_DIR}/${DESIGN_RTL_ROOT}" -name '*.py' -exec cat {} + | wc -l)
    step "source      ${DESIGN_RTL_ROOT}/ — ${n} file(s), ${loc} lines"
    step "top         ${DESIGN_ENTRY} → ${DESIGN_TOP}"
}

# Every stage below `impl` needs an implementation to act on. Without this they
# each fail with their own file-not-found four scripts deep, and FAIL is the
# wrong word for it: a design nobody has implemented is a gap the repository owes,
# which is MISSING. The distinction is the same one `n/a` draws at the other end.
needs_impl() {
    [ "${DESIGN_HAS_IMPL}" = 1 ] && return 0
    missing "$1" \
        "${DESIGN} has no ${DESIGN_HDL:-pyCircuit} implementation — see the impl stage above" \
        "scripts/ndf2rtl.py --design ${DESIGN}"
    return "${VERDICT_MISSING}"
}

# The wider gate, for the stages that map RTL to cells (TODO #97). They need RTL
# and not a particular provenance of it: a design that vendors SystemVerilog and
# names its own sources has as much to synthesise as one this repository emits,
# and `synth.sh` and `pnr.sh` each branch on exactly that. Asking `needs_impl`
# here is what reported MISSING over a design carrying hundreds of source files.
needs_rtl() {
    [ "${DESIGN_HAS_RTL}" = 1 ] && return 0
    missing "$1" \
        "${DESIGN} has no RTL to map — no pyCircuit source (see the impl stage above), and no SystemVerilog of its own" \
        "either implement it:  scripts/ndf2rtl.py --design ${DESIGN}" \
        "or have the design name its own sources in designs/${DESIGN}/pnr/config.mk (export VERILOG_FILES)"
    return "${VERDICT_MISSING}"
}

# Which of the two a stage's manifest asked for. An absent or unrecognised value
# takes the STRICT gate on purpose: a gate that guesses wide is the one that
# turns an honest MISSING into a file-not-found four scripts deep.
needs_source() {
    case "$1" in
        rtl) needs_rtl "$2" ;;
        *)   needs_impl "$2" ;;
    esac
}

# ---------------------------------------------------------------- dispatch

# One stage, out of `harness.yaml`. Four stages have `body: shell` there because
# their logic is real and lives in this file; every other stage in the flow IS
# its declaration, and this is the whole of what running one means (TODO #91).
#
# Every FLOW_* value arrives with its `${...}` intact and is expanded HERE, by
# eval, for two reasons that are not style: `${PNR_VARIANT}` is rewritten
# mid-run by the relax-clock search, and the command's words were quoted one per
# argument by the emitter, so `unit`'s `-m "not needs_sim and not needs_rtl"`
# reaches pytest as one argument rather than as five.
run_stage() {
    local s="$1" var="${1//-/_}" v cmd gap miss requires needs line rc _m
    case " ${FLOW_BODY_SHELL} " in
        *" ${s} "*) "stage_${var}"; return $? ;;
    esac

    v="FLOW_CMD_${var}";      cmd="${!v:-}"
    v="FLOW_GAP_${var}";      gap="${!v:-}"
    v="FLOW_MISSING_${var}";  miss="${!v:-}"
    v="FLOW_REQUIRES_${var}"; requires="${!v:-}"
    v="FLOW_NEEDS_${var}";    needs="${!v:-}"
    v="FLOW_IMPL_${var}";     local impl="${!v:-}"

    # A stage this repository does not implement. Its manifest headline and its
    # reasons, and exit 42 — never a call into a path no script here writes,
    # which is the difference between a gap and a file-not-found.
    if [ -z "${cmd}" ]; then
        [ -n "${miss}" ] || die "stage ${s}: harness.yaml gives it no command and no missing body"
        eval "missing ${miss}"
        return "${VERDICT_MISSING}"
    fi

    # Every stage below `impl` needs a source to act on, and a design that has
    # none is a gap the repository owes rather than a failure. Which source —
    # pyCircuit's, or RTL of any provenance — is the manifest's `needs-impl`.
    [ -n "${impl}" ] && { eval "needs_source ${impl} ${gap}" || return "${VERDICT_MISSING}"; }

    # A tool the stage cannot run without. A warning and rc 1, never a skip: a
    # verification stage that skips reports green over a hole.
    if [ -n "${needs}" ]; then
        while IFS= read -r line; do
            [ -z "${line}" ] && continue
            eval "need ${line}" || return 1
        done <<< "${needs}"
    fi

    # An input the design declares and has not written. MISSING with the
    # manifest's own reasons, for `needs_impl`'s reason.
    if [ -n "${requires}" ]; then
        eval "local want=${requires}"
        [ -e "${want}" ] || { eval "missing ${miss}"; return "${VERDICT_MISSING}"; }
    fi

    # The commands, in order, each one only if the one before it succeeded —
    # which is what a second `owner:` line means.
    #
    # Exit 42 from the command is MISSING only for a stage whose manifest says
    # its command speaks that protocol (`on-exit-42: missing`). Anywhere else it
    # is a tool's own exit status that happens to be 42, and a FAIL.
    while IFS= read -r line; do
        [ -z "${line}" ] && continue
        eval "run ${line}" || {
            rc=$?
            speaks_42=0
            # A loop, not `printf | grep -q`: under pipefail that pipe can fail
            # on a match (SIGPIPE, P-0036).
            for _m in ${FLOW_MISSING_42:-}; do [ "${_m}" = "${s}" ] && speaks_42=1; done
            if [ "${rc}" = "${VERDICT_MISSING}" ] && [ "$(verdict_of_rc "${rc}" 1 "${speaks_42}")" = FAIL ]; then
                printf '\033[31m[flow] %s: its command exited 42, which this stage does not use for MISSING — a failure\033[0m\n' "${s}"
                return "${VERDICT_FAIL}"
            fi
            return "${rc}"
        }
    done <<< "${cmd}"
    return 0
}

# ---- the relaxation search (--relax-clock) ---------------------------------
# The loop is HERE rather than in pnr.sh on that script's own advice: its gate
# comment says a sweep that walks several clocks should read the exit code
# rather than run under `set -e`, because 2 -- ROUTED but did not CLOSE -- is
# the interesting result and not an accident. So pnr.sh stays a one-clock
# primitive and this walks it. See the --relax-clock note in the header for
# what the search does and does not claim.
#
# The record is <build>/pnr/relax.tsv, and it is a FILE for a reason that is not
# only the report: every stage runs in a subshell, so a variable this function
# sets cannot reach the driver that has to point `signoff` at the right variant.
# One `winner` row carries that decision, in the `attempt` column so neither
# side can mistake it for an attempt.
pnr_relax() {
    local tsv="${OUT_DIR}/pnr/relax.tsv"
    mkdir -p "${OUT_DIR}/pnr"
    {
        printf '# hdl/scripts/pnr.sh attempts — scripts/flow.sh --relax-clock.\n'
        printf '# The last row is `winner`: the variant whose GDS this run stands behind.\n'
        printf '# attempt\tperiod_ps\tvariant\trc\tsetup_slack_ns\tverdict\n'
    } > "${tsv}"

    [ -n "${CLOCK_TARGET_PS}" ] || { warn "--relax-clock has no target to start from: no \`set clk_period\` in ${DESIGN_SDC}"; return 1; }

    local n=1 period_ps="${CLOCK_TARGET_PS}" winner="" winner_ps="" rc slack verdict next_ps
    while [ "${n}" -le "${RELAX_ATTEMPTS}" ]; do
        local variant=base txt="${OUT_DIR}/pnr/pnr.txt"
        local -a args=(--design "${DESIGN}")
        if [ "${n}" -gt 1 ]; then
            variant="clk${period_ps}ps"
            txt="${OUT_DIR}/pnr/pnr-${variant}.txt"
            args+=(--clock-ns "$(awk -v ps="${period_ps}" 'BEGIN{printf "%.3f", ps/1000}')")
        fi
        step "relax    attempt ${n} of ${RELAX_ATTEMPTS} — ${period_ps} ps (variant ${variant})"

        # `|| rc=$?`, not a bare call: this function runs under `set -e` and a
        # non-zero pnr.sh is the input to the search, not the end of it.
        rc=0
        run bash hdl/scripts/pnr.sh "${args[@]}" || rc=$?

        slack="$(sed -nE 's/^setup_slack_ns\t(-?[0-9.]+).*/\1/p' "${txt}" 2>/dev/null | head -1)"
        # pnr.sh speaks PARTIAL (`on-exit-2: partial`): routed and not closed.
        case "$(verdict_of_rc "${rc}" 1)" in
            ok)      verdict=closed ;;
            PARTIAL) verdict=not-closed ;;
            *)       verdict=error ;;
        esac
        printf '%s\t%s\t%s\t%s\t%s\t%s\n' \
            "${n}" "${period_ps}" "${variant}" "${rc}" "${slack:-}" "${verdict}" >> "${tsv}"

        # A make failure is not an unmet constraint. There are no numbers to
        # judge and no slower clock that would fix it, so its own code is the
        # finding -- exactly the split pnr.sh keeps between exit 1 and exit 2.
        case "${verdict}" in
            closed)     winner="${variant}"; winner_ps="${period_ps}"; break ;;
            not-closed) ;;
            *) printf 'winner\t%s\t%s\t%s\t\terror\n' "${period_ps}" "${variant}" "${rc}" >> "${tsv}"
               warn "attempt ${n} did not produce a judgeable run (pnr.sh exit ${rc}) — the search stops here"
               return "${rc}" ;;
        esac

        n=$((n + 1))
        if [ "${n}" -ge "${RELAX_ATTEMPTS}" ]; then
            # The last attempt abandons the search — see the header. A period
            # nothing can miss is what makes the deliverable a GDS.
            period_ps=$(ns_to_ps "${RELAX_FLOOR_NS}")
        else
            # What the run just MEASURED, plus a margin: period minus a negative
            # slack is the period this attempt would have met. The guard is for
            # the case where setup is fine and some OTHER axis is unmet, where
            # that arithmetic would ask for a FASTER clock.
            next_ps=$(awk -v p="${period_ps}" -v sl="${slack:-}" -v m="${RELAX_MARGIN}" \
                'BEGIN{ n = (sl == "" ? p*1.5 : (p - sl*1000) * m); if (n <= p) n = p*1.5; printf "%d", n }')
            period_ps="${next_ps}"
        fi
    done

    if [ "${winner}" = base ]; then
        step "relax    closed at the design's own ${winner_ps} ps target — nothing was relaxed"
        printf 'winner\t%s\tbase\t0\t\tat-target\n' "${winner_ps}" >> "${tsv}"
        return 0
    fi
    if [ -n "${winner}" ]; then
        warn "${DESIGN_TOP} does NOT meet its ${CLOCK_TARGET_PS} ps target — it closes at ${winner_ps} ps"
        warn "  the layout this run stands behind is variant ${winner};"
        warn "  conform-pnr measures IT; signoff and power wait for a layout that closes at the target,"
        warn "  so they are not-run, and base keeps the target's own evidence."
        warn "  ${DESIGN_SDC} is unchanged: moving the target means moving its NDF clause first."
        printf 'winner\t%s\t%s\t0\t\trelaxed\n' "${winner_ps}" "${winner}" >> "${tsv}"
        return 2
    fi

    # Nothing closed, RELAX_FLOOR_NS included. The last attempt still ROUTED, so
    # there is a GDS and it is the one to carry forward; what there is not is any
    # clock in this search that this design met.
    local last_variant="" last_ps=""
    IFS=$'\t' read -r _ last_ps last_variant _ _ _ \
        < <(grep -vE '^#|^winner' "${tsv}" | tail -1) || true
    warn "${DESIGN_TOP} closed at NONE of the ${RELAX_ATTEMPTS} clocks tried, ${RELAX_FLOOR_NS} ns included"
    warn "  that is a finding about the design, not a failed search — relax.tsv lists every attempt"
    printf 'winner\t%s\t%s\t2\t\tnone\n' "${last_ps}" "${last_variant}" >> "${tsv}"
    return 2
}

# The winner travels back through the file, because stage_pnr ran in a subshell
# and its variables are gone. Called from the stage loop the moment `pnr` ends,
# so `conform-pnr` and `signoff` measure the variant that HAS a layout —
# otherwise they would look in base/, where an unclosed run's artifacts are.
# meta.tsv is append-and-last-wins, so the corrected rows reach the report the
# same way every other provenance row does.
adopt_relax_variant() {
    local tsv="${OUT_DIR}/pnr/relax.tsv" w_ps="" w_variant="" w_verdict=""
    [ -f "${tsv}" ] || return 0
    IFS=$'\t' read -r _ w_ps w_variant _ _ w_verdict < <(grep -E '^winner' "${tsv}" | head -1)
    [ -n "${w_variant}" ] || return 0
    PNR_VARIANT="${w_variant}"
    meta pnr_variant   "${PNR_VARIANT}"
    meta relax_verdict "${w_verdict}"
    meta relax_file    "${DESIGN_BUILD}/pnr/relax.tsv"
    if [ "${w_variant}" != base ]; then
        CLOCK_PS="${w_ps}"
        CLOCK_NS="$(awk -v ps="${w_ps}" 'BEGIN{printf "%g", ps/1000}')"
        meta clock_ns "${CLOCK_NS}"
        meta clock_ps "${CLOCK_PS}"
        step "relax    ${PNR_VARIANT} carries this run's GDS — signoff and conform-pnr follow it"
    fi
}

stage_pnr() {
    # The driver exists now (TODO #26, `fir` first). It still reports MISSING for
    # a design that has no ORFS config, because the gap is per design and the
    # list below says which files it is.
    if [ -f hdl/scripts/pnr.sh ] && [ -f "${DESIGN_DIR}/pnr/config.mk" ] \
       && [ -f "${DESIGN_DIR}/pnr/constraint.sdc" ]; then
        needs_source "${FLOW_IMPL_pnr:-}" "hdl/scripts/pnr.sh --design ${DESIGN}" || return "${VERDICT_MISSING}"
        # A design hardened BY BLOCK (xiangshan, D-0011) is never placed and routed
        # flat: its blocks run on the cluster and its top over their abstracts, and
        # this stage reports what those runs left in the build root rather than
        # starting a flat ORFS run the host cannot hold (TODO #120q).
        if [ -x "${DESIGN_DIR}/hw/pnr/blocks-status.sh" ]; then
            run bash "${DESIGN_DIR}/hw/pnr/blocks-status.sh"
            return $?
        fi
        need make "ORFS is a Makefile flow" || return 1
        # --clock-ns is passed through, not re-derived: pnr.sh owns the SDC swap
        # and the variant name, and this driver only has to agree with it about
        # which directory the run lands in (see the --clock-ns note at the top).
        [ "${RELAX_CLOCK}" = 1 ] && { pnr_relax; return $?; }
        local -a pnr_args=(--design "${DESIGN}")
        [ -n "${CLOCK_NS}" ] && pnr_args+=(--clock-ns "${CLOCK_NS}")
        run bash hdl/scripts/pnr.sh "${pnr_args[@]}"
        return $?
    fi

    local top="${DESIGN_TOP:-<top>}"
    local dir="${DESIGN_DIR}/pnr"
    local -a why=() have=()

    [ -f hdl/scripts/pnr.sh ] \
        && have+=("hdl/scripts/pnr.sh") \
        || why+=("hdl/scripts/pnr.sh does not exist — no design has a P&R driver yet (TODO #26)")
    [ -f "${dir}/config.mk" ] \
        && have+=("${dir}/config.mk") \
        || why+=("${dir}/config.mk — ORFS needs PLATFORM, DESIGN_NAME, VERILOG_FILES, SDC_FILE and a floorplan (CORE_UTILIZATION, or DIE_AREA/CORE_AREA)")
    if [ -f "${dir}/constraint.sdc" ]; then
        have+=("${dir}/constraint.sdc")
    elif [ -n "${DESIGN_CLOCK_NS:-}" ]; then
        why+=("${dir}/constraint.sdc — synthesis fell back to the manifest's ${DESIGN_CLOCK_NS} ns clock, which P&R will not do")
    else
        why+=("${dir}/constraint.sdc, and designs/${DESIGN}/design.yaml names no clock-ns — nothing states a target at all")
    fi

    # ORFS runs its OWN yosys, from the emitted RTL: the design's pnr/config.mk
    # sets VERILOG_FILES to <build>/<top>.v, not to synth.sh's mapped netlist
    # (hdl/scripts/pnr.sh's header says why the measurement and implementation paths
    # stay separate). So `synth` is NOT a prerequisite for `pnr`, and this used to
    # claim it was -- naming the mapped netlist here sent a reader to run a stage
    # P&R does not read, and withheld the one file it does.
    # `${top}`, not `${DESIGN_TOP}`: a design with no top module in its manifest
    # would otherwise be told about "<build>/.v", a path nothing can own.
    [ -f "${OUT_DIR}/${top}.v" ] \
        && have+=("${DESIGN_BUILD}/${top}.v — the RTL ORFS synthesises and places") \
        || why+=("${DESIGN_BUILD}/${top}.v — run the rtl stage first")
    [ -d "${ORFS_DIR}/platforms/asap7" ] \
        && have+=("ORFS + ASAP7, vendored and verified on ORFS's own gcd reference") \
        || why+=("toolchains/openroad is not initialised")

    # `|| true`: missing() returns 42 and this stage runs under `set -e`, so
    # without it the subshell exits before the list of what IS ready is printed —
    # which is half the answer to "what stops P&R for this design".
    missing "hdl/scripts/pnr.sh --design ${DESIGN}   # → ${DESIGN_BUILD}/pnr/6_final.gds" "${why[@]}" || true
    for h in "${have[@]:-}"; do
        [ -n "${h}" ] && printf '    \033[32m✓\033[0m %s\n' "${h}"
    done
    printf '    \033[33m↳\033[0m no GDS has ever been produced for %s (report F25) — planned as TODO.md #26\n' "${DESIGN}"
    return "${VERDICT_MISSING}"
}

# Three checks over the GDS `pnr` produced (TODO #28): KLayout DRC with ASAP7's
# own deck, LVS, and the ROUTED netlist simulated against this design's own
# oracle. The last of those is the only check in the repository that compares the
# design AFTER placement to something other than another description of itself --
# everything upstream of it, lec included, relates two pre-layout descriptions.
#
# Soft-fail (PARTIAL) rather than halting, on the same grounds as `pnr`: the
# three legs are independent, one of them is permanently unavailable on ASAP7
# (no LVS deck ships with the platform), and a design cannot be signed off with
# two of three answers -- which is a fact worth recording, not a reason to
# discard `esl` and `model`. signoff.sh reserves exit 1 for the one
# outcome that does void everything after it: a routed netlist that computes
# something other than what the model says.
#
# It reports MISSING for a design that has never been routed, because the gap is
# per design and the missing thing is a GDS, not this script.
stage_signoff() {
    # The GDS this run is about, which under --clock-ns is the exploration's and
    # not the target's. Signing off `base` while `pnr` routed clk10000ps would put
    # two different layouts in one report and label them one design.
    local gds="${OUT_DIR}/pnr/results/asap7/${DESIGN_TOP:-x}/${PNR_VARIANT}/6_final.gds"
    local call="hdl/scripts/signoff.sh --design ${DESIGN}"
    [ "${PNR_VARIANT}" = base ] || call="${call} --variant ${PNR_VARIANT}"
    if [ -f hdl/scripts/signoff.sh ] && [ -f "${gds}" ]; then
        needs_rtl "${call}" || return "${VERDICT_MISSING}"
        need make "the DRC leg runs through ORFS's own make target" || return 1
        run bash hdl/scripts/signoff.sh --design "${DESIGN}" --variant "${PNR_VARIANT}"
        return $?
    fi
    missing "${call}" \
        "${DESIGN_BUILD}/pnr/results/asap7/${DESIGN_TOP:-<top>}/${PNR_VARIANT}/6_final.gds does not exist — there is no layout to sign off" \
        "run the pnr stage first; DRC, LVS and gate-level simulation are all checks ON a GDS" \
        "planned as TODO.md #28"
}

# ------------------------------------------- several designs, one at a time
# `--design a,b,c` runs a, then b, then c. Each is a separate invocation of this
# script and a separate run in every sense the rest of this file means the word:
# its own lock, its own build root, its own record, its own report and its own
# exit code. Everything here is the sequencer around them and nothing else.
#
# It re-invokes ${FLOW_ORIGIN}, the file in the tree, and never ${FLOW_SELF},
# this process's copy of it: the copy belongs to the process that made it and is
# removed when that process exits, so a run reading it would be a run whose bytes
# can be deleted out from under it. Each design therefore takes a copy of its own
# as it starts, exactly as a hand-typed invocation would (TODO #101) -- which
# also means a flow.sh edited mid-sequence reaches the designs after it. That is
# recorded rather than prevented: every run keeps the bytes it executed in
# <build>/flow-logs/<run>/flow.sh, so two designs of one sequence that disagree
# can be asked whether they ran the same driver.

# A run's exit code, in the words the summary already uses. `1` is both "a stage
# FAILED" and "the run died before it reached one" -- die() exits 1 as well --
# so the word is FAIL and the run's own error is on the terminal above it, where
# it was printed as it happened.
rc_word() {
    case "$1" in
        0)           printf 'ok'      ;;
        1)           printf 'FAIL'    ;;
        2)           printf 'MISSING' ;;   # or unserved: both are gaps the design is owed
        3)           printf 'PARTIAL' ;;
        129|130|143) printf 'KILLED'  ;;
        *)           printf 'exit %s' "$1" ;;
    esac
}
rc_colour() {
    case "$1" in
        0) printf 32 ;; 1|129|130|143) printf 31 ;; 2|3) printf 33 ;; *) printf 31 ;;
    esac
}

# How the sequence ranks its runs' codes, to pick the one it exits with. A
# single run ranks its own stages 1 FAIL > 2 MISSING > 3 PARTIAL > 0, and the
# sequence inherits that ranking rather than inventing a second one. A code this
# file does not issue -- 126/127 from a bash that could not start the script at
# all -- outranks every one of them and is passed through unchanged: giving it a
# meaning here would be a guess, and the flow states what it measured.
rc_severity() {
    case "$1" in
        0) printf 0 ;; 3) printf 1 ;; 2) printf 2 ;; 1) printf 3 ;; *) printf 4 ;;
    esac
}

# The sequence, from DESIGNS and the arguments every run in it shares (REST).
# Never returns: it exits with the sequence's own code.
run_sequence() {
    local n="${#DESIGNS[@]}" i=0 rc=0 worst=0 worst_sev=0 sev t0 t_all d seen=" " err
    local -a code=() secs=()

    # Every name first, before the first stage of the first design. A typo in
    # the third name is otherwise found after two complete runs -- an hour of
    # somebody's evening spent to be told there is no manifest for `fr`.
    for d in "${DESIGNS[@]}"; do
        [ -n "${d}" ] || die "--design was given an empty name — a stray comma in '${DESIGNS[*]}'"
        case "${seen}" in
            *" ${d} "*) die "--design names '${d}' twice, and the second run would overwrite the
       first's evidence under designs/${d}/build/. One run per design; a
       sequence is not an exception to that, it is several of them." ;;
        esac
        seen+="${d} "
        err="$("${PYTHON}" "${REPO_DIR}/scripts/design.py" env "${d}" 2>&1 >/dev/null)" || {
            printf '%s\n' "${err}" >&2
            die "no design manifest for '${d}' — scripts/flow.sh --designs"
        }
    done

    # A stop aimed at the sequencer rather than at the terminal. Bash holds a
    # trapped signal until the foreground child returns, so this never cuts a
    # run in half: the design that is running finishes, and the sequence ends
    # there instead of starting the next one. ^C needs none of this -- it goes
    # to the whole foreground group, the run traps it itself, and it comes back
    # here as the 130 below.
    SEQ_STOPPED=""
    trap 'SEQ_STOPPED=INT'  INT
    trap 'SEQ_STOPPED=TERM' TERM
    trap 'SEQ_STOPPED=HUP'  HUP

    printf '\n\033[1;36m[flow] ── sequence ──\033[0m %s designs, one whole run each: %s\n' \
        "${n}" "${DESIGNS[*]}"
    t_all=${SECONDS}
    for d in "${DESIGNS[@]}"; do
        i=$((i + 1))
        head1 "design ${i}/${n}" "${d}"
        t0=${SECONDS}
        "${BASH:-bash}" "${FLOW_ORIGIN}" --design "${d}" ${REST[@]+"${REST[@]}"}
        rc=$?
        code+=("${rc}")
        secs+=("$((SECONDS - t0))")
        sev="$(rc_severity "${rc}")"
        [ "${sev}" -gt "${worst_sev}" ] && { worst_sev="${sev}"; worst="${rc}"; }
        if [ "${rc}" -ge 128 ]; then
            warn "${d} was signalled (exit ${rc}) — stopping the sequence here"
            break
        fi
        if [ -n "${SEQ_STOPPED}" ]; then
            warn "stopped by SIG${SEQ_STOPPED} after ${d} — the sequence ends here; ${d}'s own run finished"
            [ "${worst_sev}" -lt 4 ] && case "${SEQ_STOPPED}" in
                INT) worst=130 ;; HUP) worst=129 ;; *) worst=143 ;;
            esac
            worst_sev=4
            break
        fi
    done

    printf '\n\033[1;36m[flow] ── sequence summary ──\033[0m %s of %s design(s), %ss\n' \
        "${#code[@]}" "${n}" "$((SECONDS - t_all))"
    i=0
    for d in "${DESIGNS[@]}"; do
        if [ "${i}" -lt "${#code[@]}" ]; then
            printf '  \033[%sm%-12s %-8s\033[0m %ss\n' \
                "$(rc_colour "${code[$i]}")" "${d}" "$(rc_word "${code[$i]}")" "${secs[$i]}"
        else
            # Not a verdict about this design: nothing measured it. Saying so is
            # the point — a design missing from the table reads as one that passed.
            printf '  \033[90m%-12s %-8s %s\033[0m\n' "${d}" "not-run" "the sequence stopped before it"
        fi
        i=$((i + 1))
    done
    printf '  each run'"'"'s report: designs/<name>/reports/status/\n'
    exit "${worst}"
}

# ---------------------------------------------------------------- arguments
FLOW_ARGS="$*"

# --design is read first and on its own, because it is the one option that can
# name more than one run. What it leaves behind is what every design in a
# sequence is given verbatim — taking that list from the arguments themselves is
# what stops an option added below from silently not reaching the second design.
DESIGNS=()
REST=()
while [ $# -gt 0 ]; do
    case "$1" in
        --design) IFS=, read -ra _names <<< "${2:?--design needs a name}"
                  DESIGNS+=("${_names[@]}"); shift 2 ;;
        *)        REST+=("$1"); shift ;;
    esac
done
set -- ${REST[@]+"${REST[@]}"}
# No flag at all leaves the environment's DESIGN, or fir. It splits on the same
# comma: an exported DESIGN=a,b asks for the sequence the flag would have.
if [ "${#DESIGNS[@]}" -eq 0 ]; then
    IFS=, read -ra _names <<< "${DESIGN}"
    DESIGNS=("${_names[@]}")
fi
DESIGN="${DESIGNS[0]}"

while [ $# -gt 0 ]; do
    case "$1" in
        --designs)       LIST_DESIGNS=1; shift ;;
        --list)          "${PYTHON}" "${REPO_DIR}/scripts/harness.py" stages; exit $? ;;
        --from)          FROM=${2:?}; shift 2 ;;
        --to)            TO=${2:?};   shift 2 ;;
        --exclude)       IFS=, read -ra ex <<< "${2:?--exclude needs a stage name}"
                         EXCLUDE+=("${ex[@]}"); shift 2 ;;
        --freshness)     SHOW_FRESHNESS=1; shift ;;
        --artifacts)     FRESH_ARTIFACTS=1; shift ;;
        --reuse)         REUSE=1; shift ;;
        --clock-ns)      CLOCK_NS=${2:?--clock-ns needs a period in nanoseconds}; shift 2 ;;
        --relax-clock)   RELAX_CLOCK=1; shift ;;
        --dry-run)       DRY_RUN=1;   shift ;;
        -k|--keep-going) KEEP_GOING=1; shift ;;
        --allow-missing) ALLOW_MISSING=1; shift ;;
        --no-report)     WRITE_REPORT=0; shift ;;
        --build)         BUILD_ROOT=${2:?--build needs a directory}; shift 2 ;;
        --hdl)           HDL=${2:?--hdl needs a front end, e.g. spire}; shift 2 ;;
        --mem-floor)     MEM_FLOOR_GIB=${2:?--mem-floor needs a size in GiB}; shift 2 ;;
        --no-mem-floor)  MEM_FLOOR_GIB=0; shift ;;
        --cores)         PNR_CORES=${2:?--cores needs a thread count}; shift 2 ;;
        -h|--help)       usage; exit 0 ;;
        -*)              usage >&2; die "unknown option: $1" ;;
        *)               WANT+=("$1"); shift ;;
    esac
done

# Exported, not passed: synth.sh hands off to pnr.sh and signoff.sh drives ORFS
# too, so the environment is the one route that reaches all three.
if [ -n "${PNR_CORES:-}" ]; then
    [[ "${PNR_CORES}" =~ ^[1-9][0-9]*$ ]] \
        || die "--cores / PNR_CORES was given '${PNR_CORES}', which is not a positive thread count"
    export PNR_CORES
fi

if [ "${LIST_DESIGNS}" = 1 ]; then
    "${PYTHON}" "${REPO_DIR}/scripts/design.py" list
    exit $?
fi

# One root is one run. `--design a,b --build x` would point two designs at one
# directory -- the collision the build-root rule exists to prevent -- and it
# would be a quiet one, because the second run would find the first's artifacts
# already at every path it was about to write and collect them as its own.
[ -n "${BUILD_ROOT}" ] && [ "${#DESIGNS[@]}" -gt 1 ] && die \
    "--build names ONE root and --design names ${#DESIGNS[@]} runs.
       Two designs under one root overwrite each other's evidence, and the
       second would report the first's artifacts as its own. Give each run
       its own:  scripts/flow.sh --design <name> --build <dir>"

# --hdl is one design's variant (TODO #168b): `rtl-<hdl>:` in ITS manifest. A
# sequence would need every design to declare the same front end, and a design
# that does not would quietly build its pyCircuit source under the other's name.
[ -n "${HDL}" ] && [ "${#DESIGNS[@]}" -gt 1 ] && die \
    "--hdl selects one design's rtl-${HDL}: block and --design names ${#DESIGNS[@]} runs.
       Run each design that declares it on its own:  scripts/flow.sh --design <name> --hdl ${HDL}"

# More than one design named, so this process sequences runs instead of being
# one. Below this line the file is about a single design again, and only ever
# reached with exactly one name in DESIGNS.
[ "${#DESIGNS[@]}" -gt 1 ] && run_sequence

# --------------------------------------------------------- the root this writes
# --build, resolved once and exported, so that this file and the nine stage
# scripts below it get the same answer from the same place. `design.py env` is
# where each of them asks where the design builds; FLOW_BUILD_ROOT is that
# question's answer for this run, and design.py hands it back in place of the
# manifest's `build:` in the block they all eval. Resolving it here and not in
# each of them is the same rule the rest of this file follows: one derivation of
# a directory name, because two are two chances to write a run's evidence in
# halves.
#
# What they are given is relative to the repository root, because that is what
# every consumer composes -- `BUILD="${REPO_DIR}/${DESIGN_BUILD}"`, in nine
# scripts -- so a root outside the tree reaches them as a ../-walk back out of
# it. That string is correct and unreadable, which is what BUILD_SHOWN is for:
# the same directory as a reader would type it, and what the terminal and the
# report say. Nothing composes BUILD_SHOWN with anything.
# --hdl moves the root as well, to the variant's own `<build>/<hdl>`, which
# design.py derives (select_hdl). It goes through --build's machinery on
# purpose: the variant's stages, lock, record and report then live under that
# root, and the design's own status board -- its pyCircuit runs -- is not
# touched. FLOW_HDL is what every stage script's `design.py env` reads.
if [ -n "${HDL}" ]; then
    case "${HDL}" in
        *[!a-z0-9]*|pycircuit) die "--hdl ${HDL}: name a front end a design declares as rtl-<name>: (e.g. spire); pyCircuit is what no --hdl means" ;;
    esac
    export FLOW_HDL="${HDL}"
    if [ -z "${BUILD_ROOT}" ]; then
        _hdl_env="$("${PYTHON}" "${REPO_DIR}/scripts/design.py" env "${DESIGN}")" \
            || die "--hdl ${HDL}: ${DESIGN} cannot be read in that front end (above)"
        BUILD_ROOT="$(eval "${_hdl_env}" && printf '%s' "${REPO_DIR}/${DESIGN_BUILD}")"
    fi
fi
if [ -n "${BUILD_ROOT}" ]; then
    case "${BUILD_ROOT}" in
        /*) ;;
        *)  BUILD_ROOT="${INVOKED_FROM}/${BUILD_ROOT}" ;;
    esac
    mkdir -p "${BUILD_ROOT}" 2>/dev/null \
        || die "--build ${BUILD_ROOT}: that directory cannot be created"
    BUILD_ABS="$(cd "${BUILD_ROOT}" && pwd)"
    # A root that contains this repository would have the run write its output
    # over the sources it measured, and the tree snapshot below could no longer
    # tell a tree that MOVED from a tree that was written to by the run
    # measuring it. The pattern matches equality too, `*` matching the empty
    # string: --build over the repository root itself is this same refusal.
    case "${REPO_DIR}/" in
        "${BUILD_ABS}"/*) die "--build ${BUILD_ABS} contains this repository.
       A build root holds what a run GENERATES; one that holds the tree as well
       cannot be told apart from it, and the run would write over the sources
       it measured." ;;
    esac
    FLOW_BUILD_ROOT="$("${PYTHON}" -c \
        'import os,sys; print(os.path.relpath(sys.argv[1], sys.argv[2]))' \
        "${BUILD_ABS}" "${REPO_DIR}")" \
        || die "--build ${BUILD_ABS}: cannot be expressed relative to ${REPO_DIR}"
    export FLOW_BUILD_ROOT
    case "${FLOW_BUILD_ROOT}" in
        ..*) BUILD_SHOWN="${BUILD_ABS}" ;;
        *)   BUILD_SHOWN="${FLOW_BUILD_ROOT}" ;;
    esac
fi

# ---------------------------------------------------------------- the design
# One call, one eval: designs/<name>/design.yaml owns the top module, the Python
# source root, the build root, the test root and the per-stage applicability, so
# nothing below writes any one design's path out by hand.
# stdout only: stderr goes straight to the terminal, so a diagnostic can never
# be evaluated as shell. The same holds for the stage-env and freshness calls.
DESIGN_ENV="$("${PYTHON}" "${REPO_DIR}/scripts/design.py" env "${DESIGN}")" || {
    die "no design manifest for '${DESIGN}' — scripts/flow.sh --designs"
}
eval "${DESIGN_ENV}"

# And one more, for the shape of the flow itself: harness.yaml's `stages:` and
# `artifacts:` blocks as FLOW_* assignments — the stage order, the command each
# stage runs, its fail policy, the MISSING body of a stage nobody implemented,
# and what the run collector keeps. The values hold `${...}` deliberately and are
# expanded where they are USED: ${PNR_VARIANT} is rewritten mid-run by the
# relax-clock search, and a value expanded here would be the one that was true
# when the run started (TODO #91).
STAGE_ENV="$("${PYTHON}" "${REPO_DIR}/scripts/harness.py" stage-env "${DESIGN}")" || {
    die "harness.yaml does not describe the flow — scripts/harness.py check"
}
eval "${STAGE_ENV}"
STAGES=(${FLOW_STAGES})
SOFT_FAIL=(${FLOW_SOFT_FAIL})
PARTIAL_STAGES=(${FLOW_PARTIAL})
# A manifest that says a stage's logic lives here, over a function that does not,
# used to reach `fn="stage_${s//-/_}"` and land as "command not found" — a FAIL
# for a stage that was never run. Asked once, at the top, by name.
for s in ${FLOW_BODY_SHELL}; do
    declare -F "stage_${s//-/_}" >/dev/null \
        || die "harness.yaml gives ${s} a shell body and stage_${s//-/_}() is not in this file"
done

# ${BUILD_ABS} when --build named one: the same directory that
# ${REPO_DIR}/${DESIGN_BUILD} resolves to, written without the ../-walk back out
# of the tree, so that everything this file derives from it -- the lock, the
# run's record, the GDS it looks for, every path it prints -- reads as the
# directory a person named. The stage scripts compose their own from
# ${DESIGN_BUILD}, which is why that one has to stay relative to the repository.
OUT_DIR="${OUT_DIR:-${BUILD_ABS:-${REPO_DIR}/${DESIGN_BUILD}}}"
GEN_DIR="${GEN_DIR:-${OUT_DIR}/backends}"
# What the terminal and the report call the build root. Identical to
# ${DESIGN_BUILD} for every run but one written outside the tree, where that
# variable is the ../-walk the stage scripts need and this is the path a reader
# would type. Set here for the default root; --build set it already.
BUILD_SHOWN="${BUILD_SHOWN:-${DESIGN_BUILD}}"

# Where this run's own record goes: under the design that produced it, beside
# the build root whose artifacts it describes. Repo-relative, because both
# collect_run and flow_report.py write into it and a report that names an
# absolute path is a report only this host can read.
#
# It follows --build for the reason the artifacts do. A run written to another
# root is not a measurement of what designs/<name>/build/ holds, and filing its
# report with the runs that ARE would put a report about another tree at the top
# of the design's own status directory -- where status_archive.py sorts by time
# and the newest is read as the current state of the design.
if [ -n "${BUILD_ROOT}" ]; then
    REPORTS_DIR="${REPORTS_DIR:-${BUILD_SHOWN}/reports/status}"
else
    REPORTS_DIR="${REPORTS_DIR:-${DESIGN_DIR}/reports/status}"
fi
mkdir -p "${OUT_DIR}"
export DESIGN OUT_DIR GEN_DIR
# scripts/ndf-check.sh writes here; without this it would write one design's copy
# whichever design was measured, which is exactly the mixing --design exists to stop.
export NDF_LINT_REPORT="${OUT_DIR}/ndf-lint.txt"

# ------------------------------------------------ the tree this run reads (#156)
# Everything above was read from the checkout; everything below is read from a
# frozen copy of it, taken now (scripts/src_copy.sh). A land into the checkout
# while the run goes on rewrites files there and none here, so a run's numbers
# belong to the tree it started from however long it takes, and `wt.sh land`
# fast-forwards main under it without waiting. Before this, the run read the
# live checkout, snapshotted it again at the end and renamed itself `_moved_`
# when its inputs had changed, and lands queued behind every such run.
#
# Two roots from here on, and the split is by what a path IS, not by which
# variable names it:
#
#   REPO_DIR     the copy — every source a stage reads; the cwd of every stage
#   CHECKOUT     the real tree — where the copy came from, and what meta.tsv
#                names as the run's repository
#
# Output reaches the real tree through links: the copy links every ignored path
# of the checkout, and below, this run's own build root and board and the
# top-level build/ (the DRC control cache), created in the checkout first so
# that a root no run has written yet is a link and not a directory that dies
# with the copy. So `${REPO_DIR}/${DESIGN_BUILD}`, which nine stage scripts
# compose, still names the real build root, and the stamps harness.py writes
# keep the repo-relative keys the next run's freshness check looks up.
#
# OUT_DIR, the lock and the run's record stay at their real paths: they are the
# checkout's, and `wt.sh` and `harness.py worktrees` look for a live run there.
#
# A stage that invokes flow.sh again is already in a copy (FLOW_SRC_ROOT), and
# does not copy the copy.
CHECKOUT="${FLOW_CHECKOUT:-${REPO_DIR}}"
export FLOW_CHECKOUT="${CHECKOUT}"
if [ "${FLOW_SRC_ROOT:-}" != "${REPO_DIR}" ] && [ ! -f "${REPO_DIR}/.flow-src-complete" ]; then
    bash scripts/src_copy.sh --prune "${CHECKOUT}" >/dev/null 2>&1 || true
    SRC_DIR="$(bash scripts/src_copy.sh "${CHECKOUT}")" \
        || die "could not take the frozen copy of ${CHECKOUT} this run reads (scripts/src_copy.sh)"
    _links=(build)
    case "${DESIGN_BUILD}" in /*|..*) ;; *) _links+=("${DESIGN_BUILD}") ;; esac
    case "${REPORTS_DIR}" in  /*|..*) ;; *) _links+=("${REPORTS_DIR}") ;; esac
    bash scripts/src_copy.sh --link "${CHECKOUT}" "${SRC_DIR}" "${_links[@]}" \
        || die "could not link this run's output roots into ${SRC_DIR}"
    unset _links
    REPO_DIR="${SRC_DIR}"
    FLOW_SRC_ROOT="${SRC_DIR}"
    export FLOW_SRC_ROOT
    echo "$$" >> "${SRC_DIR}/.flow-src-pids"
    cd "${REPO_DIR}"
    # A --build root outside the tree reaches the stage scripts as a ../-walk
    # out of REPO_DIR, which is now the copy and one level deeper.
    if [ -n "${BUILD_ROOT}" ]; then
        case "${FLOW_BUILD_ROOT}" in
            ..*) FLOW_BUILD_ROOT="$("${PYTHON}" -c \
                     'import os,sys; print(os.path.relpath(sys.argv[1], sys.argv[2]))' \
                     "${BUILD_ABS}" "${REPO_DIR}")"
                 export FLOW_BUILD_ROOT ;;
        esac
    fi
    # The manifests again, from the copy: the copy is what the stages will read,
    # and the checkout may have moved in the second between the read above and
    # the copy. A design.yaml that moved its build root in that second would
    # leave the root linked above unused; say so rather than write into the copy.
    _build_was="${DESIGN_BUILD}"
    DESIGN_ENV="$("${PYTHON}" "${REPO_DIR}/scripts/design.py" env "${DESIGN}")" \
        || die "the frozen copy has no manifest for '${DESIGN}': ${DESIGN_ENV}"
    eval "${DESIGN_ENV}"
    STAGE_ENV="$("${PYTHON}" "${REPO_DIR}/scripts/harness.py" stage-env "${DESIGN}")" \
        || die "harness.yaml in the frozen copy does not describe the flow: ${STAGE_ENV}"
    eval "${STAGE_ENV}"
    STAGES=(${FLOW_STAGES})
    SOFT_FAIL=(${FLOW_SOFT_FAIL})
    PARTIAL_STAGES=(${FLOW_PARTIAL})
    [ -z "${BUILD_ROOT}" ] && [ "${DESIGN_BUILD}" != "${_build_was}" ] \
        && die "${DESIGN}'s build root moved from ${_build_was} to ${DESIGN_BUILD} while this run started; run again"
    unset _build_was
fi

# ------------------------------------------------- the clock this run measures
# The variant is DERIVED HERE and passed down, rather than each stage forming its
# own opinion: `pnr` writes into it, `signoff` reads out of it, the report renders
# it and the run is named after it, and four independent derivations of one
# directory name is four chances to publish a report about a different run than
# the one on disk. The rule is hdl/scripts/pnr.sh's and has to stay in step with
# it — same rounding, same tag — which is why the awk below is its awk verbatim.
#
# Note the rule tags whenever the flag is GIVEN, even at the design's own period:
# `--clock-ns 2` on a design whose target IS 2 ns is clk2000ps and not base. That is pnr.sh's
# behaviour, and matching it matters more than being clever, because a flow.sh
# that predicted `base` while pnr.sh wrote `clk1000ps` would render the previous
# run's numbers under this run's name.
CLOCK_PS=""
VARIANT_TAG=""
# harness.yaml's `constraints` role declares where a design's SDC lives, and
# FLOW_SDC is that role resolved for this design. The fallback is the same path
# the role derives, for a run whose manifest has no constraints role at all.
DESIGN_SDC="${FLOW_SDC:-${DESIGN_DIR}/pnr/constraint.sdc}"
CLOCK_TARGET_PS=""
[ -n "${DESIGN_TOP:-}" ] && [ -f "${DESIGN_SDC}" ] && CLOCK_TARGET_PS="$(
    sed -nE 's/^set[[:space:]]+clk_period[[:space:]]+([0-9.]+).*/\1/p' "${DESIGN_SDC}" | head -1)"
if [ -n "${CLOCK_NS}" ]; then
    case "${CLOCK_NS}" in
        ''|*[!0-9.]*|*.*.*) die "--clock-ns wants a number of nanoseconds, got '${CLOCK_NS}'" ;;
    esac
    CLOCK_PS=$(ns_to_ps "${CLOCK_NS}")
    [ "${CLOCK_PS}" -gt 0 ] || die "--clock-ns ${CLOCK_NS} rounds to ${CLOCK_PS} ps — pick a period ORFS can use"
    # Fail here, not seventy minutes into a route. pnr.sh refuses a swap it cannot
    # make, and the whole point of this flag is that the run it starts is worth
    # waiting for -- so the same refusal belongs before stage 1 rather than at
    # stage 16, where it would have cost every stage before it.
    [ -f "${DESIGN_SDC}" ] || die "--clock-ns has nothing to swap: ${DESIGN_SDC} does not exist.
       The period is swapped INTO this design's committed SDC, so a design
       without one has no constraints to explore from (see the pnr stage)."
    [ -n "${CLOCK_TARGET_PS}" ] || die "--clock-ns has nothing to swap: no \`set clk_period\` in ${DESIGN_SDC}"
    PNR_VARIANT="clk${CLOCK_PS}ps"
    VARIANT_TAG="_${PNR_VARIANT}"
    # Two flags, two questions, and no sensible reading of both at once:
    # --clock-ns fixes the clock, --relax-clock searches for one. Refusing here
    # costs nothing; guessing which the caller meant would cost a route.
    [ "${RELAX_CLOCK}" = 1 ] && die "--clock-ns and --relax-clock ask different questions:
       --clock-ns ${CLOCK_NS} measures AT ${CLOCK_NS} ns and reports whether it closed there;
       --relax-clock starts from ${DESIGN_SDC}'s own target and searches for a clock
       that closes. Pick one."
fi

# ------------------------------------------------------------- what is current
# What an earlier run already wrote, and whether it still stands. `harness.yaml`
# already names the file every stage WRITES and the files it was MADE FROM, so
# the answer is a walk of that graph and not a new declaration: a stage whose
# outputs are all present and none of them older than any input has nothing left
# to compute (TODO #104). `scripts/harness.py freshness` is the whole of the
# model, for the reason every other manifest question is answered there -- one
# reader, and no second opinion about which file a stage owns.
#
# MEASURED ONCE, HERE, AND NOT AGAIN. The verdicts have to describe the tree the
# run STARTED from: a stage re-measured after `rtl` had rewritten the Verilog
# would find its own inputs newer and call itself stale for the rest of time,
# and one re-measured after `synth` would call itself current on a netlist this
# run had just invalidated. The snapshot is also what makes the report
# reproducible -- it is the same list the reused rows were written from.
#
# --relax-clock is why this is below the clock section and not above it: the
# variant decides which directory `pnr` and `signoff` write into, so a snapshot
# taken before it would stat `base` and answer for a run measuring clk8000ps.
# The search's own re-targeting mid-run cannot be anticipated here, which is
# exactly why a relax run does not reuse `pnr` -- see the refusal below.
fresh_of()  { local v="FLOW_FRESH_${1//-/_}";    printf '%s' "${!v:-unknown}"; }
fresh_why() { local v="FLOW_FRESHWHY_${1//-/_}"; printf '%s' "${!v:-}"; }
fresh_at()  { local v="FLOW_FRESHAT_${1//-/_}";  printf '%s' "${!v:-—}"; }

[ "${FRESH_ARTIFACTS}" = 1 ] && [ "${SHOW_FRESHNESS}" = 0 ] \
    && warn "--artifacts says how to print --freshness and this run was not asked for one"

# `--relax-clock` rewrites ${PNR_VARIANT} mid-run, and every verdict below was
# measured against the variant this line can see. Reusing a physical stage under
# it would sign off whichever directory happened to be current when the run
# started -- the same class of mistake as sorting a named stage list by hand
# (TODO #91) -- so the search and the reuse do not combine.
if [ "${REUSE}" = 1 ] && [ "${RELAX_CLOCK}" = 1 ]; then
    die "--reuse and --relax-clock ask incompatible things of the same directory:
       the search rewrites the pnr variant while the run is going, and the
       freshness snapshot --reuse acts on was taken against ${PNR_VARIANT}.
       Run the search, then reuse what it settled on."
fi

if [ "${SHOW_FRESHNESS}" = 1 ] || [ "${REUSE}" = 1 ] || [ -n "${FROM}" ] \
   || [ "${#WANT[@]}" -gt 0 ] || [ "${#EXCLUDE[@]}" -gt 0 ]; then
    FRESH_ARGS=(--build "${DESIGN_BUILD}" --variant "${PNR_VARIANT}")
    if [ "${SHOW_FRESHNESS}" = 1 ]; then
        [ "${FRESH_ARTIFACTS}" = 1 ] && FRESH_ARGS+=(--artifacts)
        "${PYTHON}" "${REPO_DIR}/scripts/harness.py" freshness "${DESIGN}" "${FRESH_ARGS[@]}"
        exit $?
    fi
    # A freshness check that cannot run is a warning and never a failure: it is
    # an optimisation over running the stage, and the fallback -- run it -- is
    # the behaviour every invocation had before this existed.
    if ! FRESH_ENV="$("${PYTHON}" "${REPO_DIR}/scripts/harness.py" freshness \
                      "${DESIGN}" "${FRESH_ARGS[@]}" --shell)"; then
        warn "freshness could not be measured — nothing is reused and nothing is vouched for"
        FRESH_ENV=""
        REUSE=0
    fi
    eval "${FRESH_ENV}"
fi

# ---------------------------------------------------------------- stop safety
# Killing the driver used to orphan its work: a pkill of flow.sh matched this
# script and not the sweep it was running, which ran on for another fourteen
# minutes and, beside a fresh run, produced a false regression (TODO #58).
# Each stage now runs in a process group of its own; a trapped INT/TERM/HUP is
# forwarded to that whole group and the stage is recorded as KILLED. A second
# signal escalates to SIGKILL, for a stage that ignores the polite one.
STAGE_PGID=""
STOPPED=""
on_stop() {
    if [ -n "${STOPPED}" ]; then
        [ -n "${STAGE_PGID}" ] && kill -KILL -- "-${STAGE_PGID}" 2>/dev/null
        return 0
    fi
    STOPPED="$1"
    [ -n "${STAGE_PGID}" ] && kill -TERM -- "-${STAGE_PGID}" 2>/dev/null
    return 0
}
trap 'on_stop INT'  INT
trap 'on_stop TERM' TERM
trap 'on_stop HUP'  HUP

# ------------------------------------------------------------ the memory floor
# The other half of stopping a run: the host runs out of memory and something
# else decides who dies (TODO #100). See the --mem-floor note in the header for
# the measurement that prompted this and why the floor is armed by default.
#
# The watcher does NOT kill the stage itself. It signals the DRIVER, exactly as
# a human's `kill` would, and everything after that is the path above: on_stop
# forwards TERM to the stage's process group, the stage is recorded KILLED in
# run.tsv, the sequence stops and the lock is released. A second kill path would
# have to re-derive all of that and would be the one that rots, because nothing
# routine exercises it.
#
# Why a file and not a variable: the watcher is a background subshell, so what
# it learns cannot reach the driver by assignment. The reason file is also what
# separates "the host ran out" from "somebody pressed ^C" in the report — both
# arrive as STOPPED=TERM and they are not the same finding.
mem_avail_kib() { awk '/^MemAvailable:/ { print $2; exit }' /proc/meminfo 2>/dev/null; }

mem_floor_gib_fmt() { awk -v k="$1" 'BEGIN { printf "%.1f", k / 1048576 }'; }

# Off, and SAYING SO, beats a floor that silently never fires. Each refusal
# names itself so `meta mem_floor` can carry the reason into the report.
mem_floor_why_off() {
    case "${MEM_FLOOR_GIB}" in
        0|0.0|0.00) printf 'off (--mem-floor 0)'; return 0 ;;
    esac
    [ -n "${SLURM_JOB_ID:-}" ] && {
        printf 'off (SLURM_JOB_ID=%s — /proc/meminfo reports the node, not this job)' \
            "${SLURM_JOB_ID}"; return 0; }
    [ -n "$(mem_avail_kib)" ] || { printf 'off (no MemAvailable in /proc/meminfo)'; return 0; }
    return 1
}

mem_floor_arm() {
    local why floor_kib
    if why="$(mem_floor_why_off)"; then
        meta mem_floor "${why}"
        step "mem-floor: ${why}"
        return 0
    fi
    floor_kib="$(awk -v g="${MEM_FLOOR_GIB}" 'BEGIN { printf "%d", g * 1048576 }')"
    [ "${floor_kib}" -gt 0 ] 2>/dev/null \
        || die "--mem-floor was given '${MEM_FLOOR_GIB}', which is not a size in GiB"
    meta mem_floor "${MEM_FLOOR_GIB} GiB"
    step "mem-floor: armed at ${MEM_FLOOR_GIB} GiB (host has $(mem_floor_gib_fmt "$(mem_avail_kib)") GiB now)"
    # $$ inside a subshell is the DRIVER's pid, not the subshell's — which is
    # the pid this wants. The watcher outlives no run: cleanup kills it, and it
    # also stops itself the moment the reason file exists, so a driver that is
    # already shutting down is not signalled twice.
    (
        trap '' INT HUP
        while :; do
            sleep "${MEM_FLOOR_POLL_S}"
            [ -e "${RUN_DIR}/.mem-floor" ] && exit 0
            avail="$(mem_avail_kib)"
            [ -n "${avail}" ] || continue
            [ "${avail}" -ge "${floor_kib}" ] && continue
            printf '%s\t%s\n' "$(mem_floor_gib_fmt "${avail}")" "${MEM_FLOOR_GIB}" \
                > "${RUN_DIR}/.mem-floor"
            kill -TERM "$$" 2>/dev/null
            exit 0
        done
    ) &
    MEM_FLOOR_PID=$!
    return 0
}

mem_floor_disarm() {
    [ -n "${MEM_FLOOR_PID:-}" ] || return 0
    kill -TERM "${MEM_FLOOR_PID}" 2>/dev/null
    MEM_FLOOR_PID=""
    return 0
}

# "" when the run was stopped by anything else, so the caller can tell the two
# apart without knowing how the watcher records itself.
mem_floor_fired() {
    [ -e "${RUN_DIR}/.mem-floor" ] || return 1
    cut -f1 "${RUN_DIR}/.mem-floor" 2>/dev/null
    return 0
}

# ------------------------------------------------------------ what a stage cost
# A result without its cost cannot be compared, and wall-clock seconds alone are
# not the cost: a stage that took ten minutes on 32 threads and one that took ten
# minutes on one are not the same job, and the memory a stage needed is what the
# next run of it has to be placed by (how-to-work-here's 48 GiB rule asks for a
# measured peak, not a guess). So every stage that runs gets two more columns in
# run.tsv, after the reason column (empty on such a row):
#
#   stage  verdict  wall_s  why  cpu_s  peak_rss_kib
#
# Both come from getrusage(RUSAGE_CHILDREN) of the subshell that ran the stage,
# taken after the stage has exited and been reaped:
#
#   cpu_s         user + system CPU seconds of every process the stage ran and
#                 waited for, summed over the whole tree -- core-seconds.
#   peak_rss_kib  the peak resident set of the stage's LARGEST single process
#                 (ru_maxrss, KiB on Linux). Not the sum of processes that ran
#                 at once: a stage that ran eight 4 GiB jobs side by side reads
#                 4 GiB. For the stages that matter here one tool dominates
#                 (OpenROAD, Yosys, Verilator's compile, KLayout), so it is the
#                 figure the next estimate needs, and it is exact rather than
#                 sampled. memory.peak of a cgroup would be the tree's, but the
#                 cluster nodes' kernel has none and this has to read the same
#                 everywhere.
#
# A process the stage started and did not wait for (a daemon) is in neither.
#
# How it is read. bash has no way to report its children's rusage, and a
# python child would see only its OWN children. But rusage survives execve(2),
# so the subshell that ran the stage EXECs the interpreter as its last act and
# the interpreter reads the usage the shell accumulated. It runs after the
# stage's exit code is on disk, so an interpreter that cannot start costs the
# row its two figures and nothing else. A stage that was KILLED never gets that
# far, and its row has no cost: what it would say is how much of the stage ran
# before the stop, which is not the stage's cost.
cost_rusage_exec() {
    exec "${PYTHON}" -c 'import resource, sys
r = resource.getrusage(resource.RUSAGE_CHILDREN)
with open(sys.argv[1], "w") as f:
    f.write("%.1f\t%d\n" % (r.ru_utime + r.ru_stime, r.ru_maxrss))' \
        "${RUN_DIR}/.stage-rusage" 2>/dev/null
}

# The two cost columns for run.tsv, with the empty reason column before them --
# "\t\t<cpu_s>\t<peak_rss_kib>" -- or nothing when the stage left no figure.
# Consumes the file, so a later stage cannot inherit this one's.
cost_cols() {
    local f="${RUN_DIR}/.stage-rusage" cpu="" rss=""
    [ -s "${f}" ] && IFS=$'\t' read -r cpu rss < "${f}"
    rm -f "${f}"
    [[ "${cpu}" =~ ^[0-9]+(\.[0-9]+)?$ && "${rss}" =~ ^[0-9]+$ ]] || return 0
    printf '\t\t%s\t%s' "${cpu}" "${rss}"
}

# One line under the stage's own banner: what it cost, as the row records it.
cost_say() {   # $1 stage, $2 wall seconds, $3 what cost_cols printed
    [ -n "$3" ] || return 0
    # Fields 3 and 4 of "\t\t<cpu>\t<rss>": awk keeps empty fields, read does not.
    printf '%s\n' "$3" | awk -F'\t' -v s="$1" -v w="$2" '{
        printf "\033[90m[flow] %s cost: %d s wall, %.0f s CPU (%.2f core-h), peak RSS %.2f GiB\033[0m\n",
               s, w, $3, $3 / 3600, $4 / 1048576 }'
}

cleanup() {
    mem_floor_disarm
    [ -n "${STAGE_PGID:-}" ] && kill -TERM -- "-${STAGE_PGID}" 2>/dev/null
    [ -n "${WT_PATCH:-}" ] && rm -f "${WT_PATCH}"
    [ "${OWN_LOCK:-0}" = 1 ] && rm -f "${LOCK}"
    flow_self_rm
    return 0
}
trap cleanup EXIT

# One live run per design (TODO #58). Everything under ${OUT_DIR} sits at a
# fixed path — backends/, synth/, flow-logs/<name>/run.tsv — so a second
# concurrent run of the same design overwrites the first's evidence while both
# are still writing it: two concurrent sweeps once reported PASS 22 and PASS 20
# from the same tree. The lock is a pid, so one left behind by a dead run
# (reboot, kill -9) identifies itself and is taken over without ceremony.
LOCK="${OUT_DIR}/.flow.pid"
OWN_LOCK=0
if [ -f "${LOCK}" ]; then
    OTHER="$(cat "${LOCK}" 2>/dev/null)"
    if [ -n "${OTHER}" ] && grep -aq flow.sh "/proc/${OTHER}/cmdline" 2>/dev/null; then
        die "another flow run (pid ${OTHER}) is measuring ${BUILD_SHOWN} right now.
       Two runs of one design share every artifact path under that root and
       garble each other's evidence. Wait for it — or stop it with
       'kill ${OTHER}', which also stops the stage it is running."
    fi
    [ -n "${OTHER}" ] && warn "stale lock ${LOCK#"${CHECKOUT:-${REPO_DIR}}/"} (pid ${OTHER} is gone) — taking it over"
fi
# An experiment writes the same paths (`scripts/experiment.py`, TODO #116), and
# it already refuses to start under a live flow run; this is the other
# direction. The one holder that is not a collision is an ancestor: an
# experiment whose run.sh calls this script is the writer, not a rival.
EXP_LOCK="${OUT_DIR}/.experiment.pid"
if [ -f "${EXP_LOCK}" ]; then
    OTHER="$(cat "${EXP_LOCK}" 2>/dev/null)"
    if [ -n "${OTHER}" ] && grep -aq experiment.py "/proc/${OTHER}/cmdline" 2>/dev/null; then
        anc=$$
        while [ -n "${anc}" ] && [ "${anc}" -gt 1 ] && [ "${anc}" != "${OTHER}" ]; do
            anc="$(awk '/^PPid:/ {print $2}' "/proc/${anc}/status" 2>/dev/null)"
        done
        [ "${anc}" = "${OTHER}" ] || die "an experiment (pid ${OTHER}) is measuring ${BUILD_SHOWN} right now.
       It writes the same artifact paths under that root a run does, so the
       two would garble each other's evidence. Wait for it — or stop it with
       'kill ${OTHER}' — or give this run a root of its own with --build."
    else
        # Not ours to keep, and experiment.py removes only a lock it still holds.
        [ -n "${OTHER}" ] && warn "stale lock ${EXP_LOCK#"${CHECKOUT:-${REPO_DIR}}/"} (pid ${OTHER} is gone) — removing it"
        rm -f "${EXP_LOCK}"
    fi
fi
printf '%s\n' "$$" > "${LOCK}"
OWN_LOCK=1

# A stage this design does not have, and the reason its manifest gives.
# DESIGN_NA is the list; DESIGN_NA_<STAGE> is the sentence. DESIGN_UNSERVED is
# the subset the design IS owed and this repository cannot serve: skipped the
# same way, recorded as `unserved` rather than `n/a` (TODO #144d).
na_stage()  { case " ${DESIGN_NA} " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }
unserved_stage() { case " ${DESIGN_UNSERVED:-} " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }
na_reason() { local v="DESIGN_NA_${1^^}"; v=${v//-/_}; printf '%s' "${!v:-not applicable to this design}"; }

# ── what a verification stage DROVE, not just whether it passed ──────────────
#
# "ok" is the same word for a stage that compared sixteen cycles and one that
# compared six and a half million, and the difference is the whole question a
# verification stage is asked. So a stage that has an oracle writes a tally, in
# one shape, and the summary states it beside the verdict:
#
#   compared   comparisons made against an INDEPENDENT oracle
#   matched    of those, the ones that agreed
#   <other>    that stage's own context — streams, cycles, samples, traces
#
# The two required fields are the contract; everything else is optional and is
# printed as context when it is there. A stage that writes no tally prints
# nothing: silence is "this stage did not record what it drove", and a row of
# zeros would say "it drove nothing", which is a different and false claim.
#
# The file is written by whoever made the measurement — the suite for the
# conform legs (hdl/scripts/conform.sh documents the shape), verify_rtl.py for
# its own — for the same reason `synth` writes area.txt: the stage that measured
# is the stage that gets to state it.
stimulus_path() {                # stage -> tally path, or "" if it has none
    # The artifact this stage writes that `harness.yaml` marks `records:
    # stimulus`. A stage with none prints nothing — the five program-driven
    # stages have no tally because nothing here runs them, and a stage that
    # cannot drive anything cannot record what it drove.
    local v="FLOW_TALLY_${1//-/_}"
    [ -n "${!v:-}" ] && eval "printf '%s' \"${!v}\""
    return 0
}

# What the comparison was made against. `independent` — a model written apart
# from the design — means a disagreement is a finding about the design.
# `co-generated` means two lowerings of one MLIR checked against each other,
# which cannot in principle disagree with the source they came from. The totals
# below are kept apart on it, because adding them would let a million
# co-generated cycles read as a million checks of the design. A tally with no
# `oracle` line is independent: every writer that predates the field is one.
stim_oracle() {
    local v; v="$(awk -F'\t' '$1 == "oracle" { print $2 }' "$1" 2>/dev/null)"
    printf '%s' "${v:-independent}"
}

stim_group() { printf '%s' "$1" | rev | sed 's/[0-9]\{3\}/& /g' | rev | sed 's/^ //'; }

# stage -> "<compared> compared · <pct>% matched[ · drove …]", or "" for none.
stimulus_line() {
    local f c m pct ctx="" k v
    f="$(stimulus_path "$1")"
    [ -n "${f}" ] && [ -f "${f}" ] || return 0
    c="$(awk -F'\t' '$1 == "compared" { print $2 }' "${f}")"
    m="$(awk -F'\t' '$1 == "matched"  { print $2 }' "${f}")"
    [ -n "${c}" ] && [ "${c}" -gt 0 ] 2>/dev/null || return 0
    # Three decimals, and never rounded UP to 100.000 from below it. One
    # mismatch in six million is the finding the stage exists to catch, and a
    # summary that prints it as 100 % has thrown that finding away.
    pct="$(awk -v m="${m:-0}" -v c="${c}" 'BEGIN {
        p = 100 * m / c
        if (m < c && p > 99.999) p = 99.999
        printf "%.3f", p }')"
    for k in streams traces cycles samples; do
        v="$(awk -F'\t' -v k="${k}" '$1 == k { print $2 }' "${f}")"
        [ -n "${v}" ] && [ "${v}" != 0 ] && ctx="${ctx}${ctx:+, }$(stim_group "${v}") ${k}"
    done
    printf '%s compared · %s%% matched%s' \
        "$(stim_group "${c}")" "${pct}" "${ctx:+ · drove ${ctx}}"
}

# The run's total for ONE oracle kind. Summing `compared` across stages is
# legitimate and summing percentages is not, which is why the ratio is
# recomputed from the totals rather than averaged.
stimulus_total() {               # kind -> "compared<TAB>matched<TAB>stages" or ""
    local kind="$1" c=0 m=0 n=0 f ci mi
    for s in "${SELECTED[@]}"; do
        [ "${STATUS[$s]:-}" = ok ] || [ "${STATUS[$s]:-}" = FAIL ] || continue
        f="$(stimulus_path "$s")"
        [ -n "${f}" ] && [ -f "${f}" ] || continue
        [ "$(stim_oracle "${f}")" = "${kind}" ] || continue
        ci="$(awk -F'\t' '$1 == "compared" { print $2 }' "${f}")"
        mi="$(awk -F'\t' '$1 == "matched"  { print $2 }' "${f}")"
        [ -n "${ci}" ] && [ "${ci}" -gt 0 ] 2>/dev/null || continue
        c=$((c + ci)); m=$((m + mi)); n=$((n + 1))
    done
    [ "${n}" -gt 0 ] || return 0
    printf '%s\t%s\t%s' "${c}" "${m}" "${n}"
}

# One line per oracle kind, never one line for both.
stimulus_summary() {
    local kind label total c m n pct colour
    for kind in independent co-generated; do
        total="$(stimulus_total "${kind}")"
        [ -n "${total}" ] || continue
        c="${total%%$'\t'*}"; total="${total#*$'\t'}"
        m="${total%%$'\t'*}"; n="${total##*$'\t'}"
        pct="$(awk -v m="${m}" -v c="${c}" 'BEGIN {
            p = 100 * m / c; if (m < c && p > 99.999) p = 99.999; printf "%.3f", p }')"
        colour=32; [ "${m}" = "${c}" ] || colour=31
        case "${kind}" in
            independent)  label="against an independently written model" ;;
            co-generated) label="between the two generated backends" ;;
        esac
        printf '  \033[%sm stimulus: %s compared %s over %s stage(s) — %s matched (%s%%)\033[0m\n' \
            "${colour}" "$(stim_group "${c}")" "${label}" "${n}" "$(stim_group "${m}")" "${pct}"
    done
}

has()   { local n="$1" e; shift; for e in "$@"; do [ "$e" = "$n" ] && return 0; done; return 1; }
known() { has "$1" "${STAGES[@]}"; }
for s in "${WANT[@]:-}" "${EXCLUDE[@]:-}" ${FROM:-} ${TO:-}; do
    [ -z "$s" ] && continue
    known "$s" || die "unknown stage: $s (see --list)"
done

# Selection: explicit stage list, or the --from/--to window, or everything.
#
# A named list runs in the MANIFEST's order and not the order it was typed.
# `flow.sh --relax-clock signoff pnr` used to sign off `base` while pnr routed an
# exploration, because the variant the search adopts is adopted after pnr runs
# and nothing re-sorted the request (TODO #91).
SELECTED=()
if [ "${#WANT[@]}" -gt 0 ]; then
    for s in "${STAGES[@]}"; do
        for w in "${WANT[@]}"; do
            [ "$w" = "$s" ] && { SELECTED+=("$s"); break; }
        done
    done
else
    started=0
    for s in "${STAGES[@]}"; do
        [ -n "${FROM}" ] && [ "${started}" = 0 ] && [ "$s" != "${FROM}" ] && continue
        started=1
        SELECTED+=("$s")
        [ -n "${TO}" ] && [ "$s" = "${TO}" ] && break
    done
fi

# --exclude SUBTRACTS, from whatever the lines above selected -- the whole flow,
# a --from/--to window, or a named list. Subtraction rather than a mode of its
# own, because "everything except pnr" is not a window --from and --to can spell,
# and it is the shape a re-run has after one stage was fixed: the run that proves
# the fix is still the whole flow, minus the three-quarter-hour stage whose
# artifacts are already on disk and still good.
#
# It never turns a stage into a skip the report can be read as excusing: an
# excluded stage is simply not in this run, exactly as `--to` leaves the stages
# after it, and stages_selected is what the figure and the artifact collector
# both read. n/a, unserved and MISSING are claims about the DESIGN and the
# repository; --exclude is a claim about one invocation and outlives nothing.
if [ "${#EXCLUDE[@]}" -gt 0 ]; then
    for x in "${EXCLUDE[@]}"; do
        has "$x" "${SELECTED[@]}" || warn "--exclude ${x}: this run was not going to run it"
    done
    kept=()
    for s in "${SELECTED[@]}"; do has "$s" "${EXCLUDE[@]}" || kept+=("$s"); done
    SELECTED=("${kept[@]}")
    [ "${#SELECTED[@]}" -gt 0 ] || die "--exclude left no stages to run"
fi

# WHAT THIS RUN SKIPS, AND WHETHER THE FILES IT WILL READ INSTEAD ARE ANY GOOD.
# `--from pnr` says "the netlist is already there"; `--exclude synth` says "that
# one is still good". Both are the invocation's own claim and this file has
# never disputed either, which is right -- naming a stage is the caller's call.
# What it can do is say when the claim is false, because the alternative is the
# defect of 2026-09-01: ORFS reported its routed artifacts up to date over a
# netlist with 142 ports against the RTL's 96, and every number in the report
# that followed described a design that had stopped existing.
#
# Only the stages BEFORE the last selected one. The stages after `--to rtl` are
# not being stood on by anything in this run, and warning about them would be
# noise loud enough to hide this. A warning and never a refusal: the run goes
# ahead, and its report says which stages it rested on without measuring.
if [ -n "${FRESH_ENV:-}" ] && [ "${#SELECTED[@]}" -gt 0 ]; then
    STALE_SKIPPED=()
    last=""
    for s in "${STAGES[@]}"; do has "$s" "${SELECTED[@]}" && last="$s"; done
    for s in "${STAGES[@]}"; do
        [ "$s" = "${last}" ] && break
        has "$s" "${SELECTED[@]}" && continue
        case "$(fresh_of "$s")" in
            stale|absent) STALE_SKIPPED+=("$s") ;;
        esac
    done
    if [ "${#STALE_SKIPPED[@]}" -gt 0 ]; then
        warn "this run skips ${#STALE_SKIPPED[@]} stage(s) whose artifacts are NOT current:"
        for s in "${STALE_SKIPPED[@]}"; do
            warn "  ${s} — $(fresh_why "$s")"
        done
        warn "  The stages below them will read what is on disk. Nothing here refuses"
        warn "  that — it is what --from and --exclude are for — but the numbers this"
        warn "  run produces describe those files and not the tree they came from."
        warn "  scripts/flow.sh --design ${DESIGN} --freshness is the whole picture."
    fi
fi

# ---------------------------------------------------------------- provenance
# The whole working tree as one patch against HEAD, built in a throwaway index
# so the real one is untouched. Untracked files are included — most of a
# work-in-progress lives there — and this run's own status artifacts are
# excluded, or every run would change its own patch id. A function because it
# runs twice: here, and again after the last stage, to catch a tree that was
# edited while the run measured it (TODO #58).
#
# It prints TWO fields, `<tree-sha> <patch-id>`, because the two snapshots have
# two different jobs. The patch id answers "did the tree move?" — it is the
# run's identity and its name. The tree object answers "WHICH paths moved?":
# `git diff-tree` between the two trees is the list of files that were edited
# while the run measured, and that list is what a report withdrawing its own
# numbers has to name, or a reader is left diffing two patch files to find out
# whether the flow moved under itself or a parallel session touched one script
# (TODO #98). The patch id field is empty when the tree is clean.
# What a snapshot must not see: this run's own output. `git add -A` already
# skips whatever .gitignore skips, which covers designs/*/build and
# designs/*/reports/status; the first entry makes that guard this file's rather
# than .gitignore's, and a --build root the tree has no ignore rule about needs
# the same. Without it a run writing into an unignored directory rewrites the
# tree it is measuring, the two snapshots disagree for that reason alone, and
# every such run renames its own report `_moved_` and withdraws numbers that
# nothing was wrong with.
#
# Only a root git does NOT already ignore. An ignored one needs no exclusion --
# `git add -A` skips it -- and it must not get one: the snapshot is taken in the
# run's frozen copy, where a design's `build/` is a symlink to the checkout's,
# and git refuses an exclude pathspec that lies beyond a symbolic link
# ("fatal: ... is beyond a symbolic link"). The add then stages nothing, the
# patch comes out empty, and a dirty tree was recorded as clean -- every
# `--build designs/<name>/build/<x>` run, and every `--hdl` run (its root is
# `<build>/<hdl>`), until this check.
TREE_EXCLUDE=(':(exclude)designs/*/reports/status/*')
[ -n "${BUILD_ROOT}" ] && case "${FLOW_BUILD_ROOT:-}" in
    ..*|'') ;;                       # outside the tree: git never looks there
    *)      git -C "${CHECKOUT}" check-ignore -q -- "${FLOW_BUILD_ROOT}" 2>/dev/null \
                || TREE_EXCLUDE+=(":(exclude)${FLOW_BUILD_ROOT}/*") ;;
esac

snapshot_tree() {   # $1: file for the patch
    # `id` is initialised and not merely declared: `local id` leaves it UNSET,
    # and the last line reads it whether or not the clean-tree path assigned it
    # — which under this script's `set -u` is an unbound variable, i.e. every
    # run over a clean tree dying in provenance.
    local out="$1" tmp_index tree id=""
    tmp_index="$(mktemp)"
    GIT_INDEX_FILE="${tmp_index}" git read-tree HEAD
    # In the frozen copy a submodule's path is a link to the checkout's, not the
    # gitlink's directory (scripts/src_copy.sh); marked as the copy's own index
    # marks it, so the link is not read as a type change of every submodule.
    GIT_INDEX_FILE="${tmp_index}" git ls-files -s -z \
        | awk -v RS='\0' -v ORS='\0' '$1 == "160000" { sub(/^[^\t]*\t/, ""); print }' \
        | GIT_INDEX_FILE="${tmp_index}" xargs -0 -r git update-index --skip-worktree --
    # The `/*` is load-bearing: a wildcard pathspec is wildmatch'd against the
    # whole path, so `:(exclude)designs/*/reports/status` matches the directory
    # and nothing inside it — the exclusion this comment claims was being done
    # by .gitignore alone. No tracked file lives under there, so adding it
    # changes no id today; it makes the guard real if one ever does.
    GIT_INDEX_FILE="${tmp_index}" git add -A -- . \
        "${TREE_EXCLUDE[@]}" >/dev/null 2>&1 || true
    tree="$(GIT_INDEX_FILE="${tmp_index}" git write-tree 2>/dev/null || true)"
    GIT_INDEX_FILE="${tmp_index}" git diff --cached --binary HEAD > "${out}" || true
    rm -f "${tmp_index}"
    if [ -s "${out}" ]; then
        id="$(git patch-id --stable < "${out}" 2>/dev/null | awk '{print substr($1,1,12)}')"
        [ -n "${id}" ] || id="$(sha1sum "${out}" | cut -c1-12)"
    fi
    printf '%s %s' "${tree}" "${id}"
}

BRANCH="$(git rev-parse --abbrev-ref HEAD)"
COMMIT="$(git rev-parse --short HEAD)"
PATCH_FILE=""
WT_PATCH="$(mktemp)"
read -r START_TREE PATCH_ID <<<"$(snapshot_tree "${WT_PATCH}")"
if [ -n "${PATCH_ID}" ]; then
    DIRTY=yes
    NAME="status_${DESIGN}${HDL:+_${HDL}}${VARIANT_TAG}_${COMMIT}_dirty${PATCH_ID}"
    PATCH_FILE="${REPORTS_DIR}/logs/patches/${PATCH_ID}.patch"
else
    DIRTY=no
    NAME="status_${DESIGN}${HDL:+_${HDL}}${VARIANT_TAG}_${COMMIT}"
fi

# The design is in the name as well as in the directory: a report copied out of
# the tree, or attached to a message, has to say which design it measured
# without its path, and two designs measured at one commit are two different
# measurements.
#
# ${VARIANT_TAG} is there for the same reason one step in: a 10 ns exploration and
# the 1 ns target run measure the same design at the same commit and are still two
# different measurements, and the one that finished last must not be the only one
# a reader can find. An exploration is status_<design>_clk<ps>ps_<sha>...; the
# target run keeps the plain name it has always had.
RUN_DIR="${RUN_DIR:-${OUT_DIR}/flow-logs/${NAME}}"
mkdir -p "${RUN_DIR}"
# The bytes this run is executing, kept beside the numbers they produce. The
# interpreter is reading ${FLOW_SELF} and not this file, which is the point:
# this one is a record, and a record is something a later run may overwrite.
# 644 for the reason the patch file below is: mktemp made it 0600, and a run's
# record is read by whoever reads the report.
[ -n "${FLOW_SELF}" ] && { cp -f "${FLOW_SELF}" "${RUN_DIR}/flow.sh"
                           chmod 644 "${RUN_DIR}/flow.sh"; }
: > "${RUN_DIR}/run.tsv"

meta() { printf '%s\t%s\n' "$1" "$2" >> "${RUN_DIR}/meta.tsv"; }

# ---- the report, as the run goes --------------------------------------------
# Re-rendered before each stage starts, from the rows already in run.tsv, so the
# evidence a run has established is readable WHILE it runs rather than only after
# it ends. A full `pnr` is two and a half hours during which the twelve stages
# before it had already answered and nothing showed them; the same is true of any
# run someone wants to look in on.
#
# `running` is what makes the intermediate file honest: flow_report.py leads with
# it, and derives a `pending` row for every selected stage run.tsv has not reached
# yet, so a half-finished report cannot be read as a flow with fewer stages in it.
# It is cleared after the loop, which is what turns the last of these into the
# final report.
#
# A render costs ~0.2 s against stages measured in minutes, so it is not worth a
# flag of its own -- `--no-report` already says "no report" and is honoured here.
# It can never fail the run: a report that cannot be written is not a finding
# about the design, and the run is the thing worth protecting.
live_report() {
    [ "${WRITE_REPORT}" = 1 ] && [ "${DRY_RUN}" = 0 ] || return 0
    meta running "${1:-}"
    "${PYTHON}" scripts/flow_report.py --run-dir "${RUN_DIR}" \
        --out-dir "${REPORTS_DIR}" >/dev/null 2>&1 || true
    return 0
}
: > "${RUN_DIR}/meta.tsv"
meta name           "${NAME}"
meta design         "${DESIGN}"
meta design_title   "${DESIGN_TITLE}"
meta design_ndf     "${DESIGN_NDF}"
meta design_rtl     "${DESIGN_RTL_ROOT}"
meta design_hdl     "${DESIGN_HDL:-}"
meta design_top     "${DESIGN_TOP}"
meta design_oracle  "${DESIGN_ORACLE:-}"
meta design_build   "${BUILD_SHOWN}"
# Which P&R directory this run's numbers came out of. flow_report.py reads
# pnr.txt for `base` and pnr-<variant>.txt otherwise, so this one row is what
# stops the report quoting the target run's slack under an exploration's name.
meta pnr_variant    "${PNR_VARIANT}"
[ -n "${CLOCK_TARGET_PS}" ] && meta clock_target_ps "${CLOCK_TARGET_PS}"
[ -n "${CLOCK_NS}" ] && { meta clock_ns "${CLOCK_NS}"; meta clock_ps "${CLOCK_PS}"; }
meta repo           "${CHECKOUT}"
meta src            "${REPO_DIR}"
meta branch         "${BRANCH}"
meta commit         "${COMMIT}"
meta dirty          "${DIRTY}"
[ "${DIRTY}" = yes ] && { meta patchid "${PATCH_ID}"; meta patch "${PATCH_FILE}"; }
# Written now and not at the end: the status file is live from the first stage,
# and it names this patch from the first render on.
if [ "${DIRTY}" = yes ] && [ "${WRITE_REPORT}" = 1 ] && [ "${DRY_RUN}" = 0 ]; then
    mkdir -p "${REPORTS_DIR}/logs/patches"
    cp "${WT_PATCH}" "${PATCH_FILE}"
    chmod 644 "${PATCH_FILE}"          # mktemp gives 0600; this is a shared artifact
fi
meta date           "$(date -u '+%Y-%m-%d %H:%M UTC')"
meta invocation     "scripts/flow.sh ${FLOW_ARGS:-}"
# What the run is for, as its launcher said: `harness.py inflight` names it beside
# the run while it goes. The record only, never the report.
if [ -z "${FLOW_ITEM:-}" ] && [[ "${MERIDIAN_AGENT_ID:-}" =~ -(R?[0-9]+[a-z0-9]*)$ ]]; then
    FLOW_ITEM="#${BASH_REMATCH[1]}"
fi
[ -n "${FLOW_ITEM:-}" ] && meta item "${FLOW_ITEM}"
# Whether this run read a copy of flow.sh or the tree's own file (TODO #101).
# `no` is the run a mid-run edit can still corrupt, and it is the run whose
# record holds no flow.sh to compare against.
meta flow_copy      "$([ -n "${FLOW_SELF}" ] && echo yes || echo no)"
meta stages_selected "${SELECTED[*]}"
# Whether this run was allowed to skip a stage on the strength of what an
# earlier one left on disk. The report leads with it, because "every stage is
# green" and "every stage is green and four of them are last week's" are
# different claims about the same board (TODO #104).
meta reuse          "$([ "${REUSE}" = 1 ] && echo yes || echo no)"
# The front end the flow builds with: its checkout, revision and gitlink. For
# pyCircuit also its compiler (`pycc` keeps its key, so older records still
# read); for Spire the interpreter of its venv and the reset style it attached.
if [ "${DESIGN_HDL:-}" = spire ]; then
    meta spire_root     "${SPIRE_ROOT}"
    meta spire_rev      "$(git -C "${SPIRE_ROOT}" rev-parse --short HEAD 2>/dev/null || echo '?')"
    meta spire_pin      "$(git rev-parse --short ":toolchains/spire" 2>/dev/null || echo 'not pinned')"
    meta spire_python   "${SPIRE_PYTHON}"
    meta design_reset   "${DESIGN_RESET}"
else
    _pyc_root="${PYCIRCUIT_ROOT}" _pyc_sub=toolchains/pycircuit6 _pyc_cc="${PYCIRCUIT_BIN}/pycircuit"
    meta pycircuit_root "${_pyc_root}"
    meta pycircuit_rev  "$(git -C "${_pyc_root}" rev-parse --short HEAD 2>/dev/null || echo '?')"
    meta pycircuit_pin  "$(git rev-parse --short ":${_pyc_sub}" 2>/dev/null || echo 'not pinned')"
    meta pycc           "${_pyc_cc}"
fi
meta orfs           "$(git -C "${OPENROAD_ROOT}" rev-parse --short=8 HEAD 2>/dev/null || echo '?') ${OPENROAD_ROOT#"${CHECKOUT:-${REPO_DIR}}/"}"
meta orfs_pin       "$(git rev-parse --short=8 :toolchains/openroad 2>/dev/null || echo 'not pinned')"
meta python         "$(${PYTHON} --version 2>&1)"
# The Yosys on PATH, as CLI-FLOW-002 defines the key -- which is gen-rtl.sh's
# --check and ndf2rtl.py's gate (impl-gate, rtl), not what synth.sh, lec.sh and
# ORFS run (YOSYS_EXE). That one is `yosys_flow`, below, read from tools.tsv.
meta yosys          "$(yosys -V 2>/dev/null | head -1 | sed 's/ (git sha1.*//' || echo 'not on PATH')"
meta verilator      "$(verilator --version 2>/dev/null || echo 'not on PATH')"
meta gpp            "$(g++ --version 2>/dev/null | head -1 || echo 'not on PATH')"
meta cmake          "$(command -v cmake >/dev/null 2>&1 && cmake --version | head -1 || echo 'not on PATH')"
meta pandoc         "$(pandoc --version 2>/dev/null | head -1 || echo 'not on PATH')"
# Every tool the stages run, as the stage scripts resolve it -- version, path,
# revision and pin, and which stages run it. One row per binary, so two Yosys
# builds are two rows. flow_report.py renders it as the run's tool table; `deps`
# prints it. Written for every run, not only one that runs `deps`: a `--from pnr`
# run is as much a claim about OpenROAD as a full one.
# The script lists an absent tool as a row and exits 0; a run with no table at
# all is rendered from meta.tsv's rows, as a run from before it is.
"${REPO_DIR}/hdl/scripts/tool-versions.sh" --hdl "${DESIGN_HDL:-}" > "${RUN_DIR}/tools.tsv" 2>/dev/null || true
# The Yosys the measurement stages run -- synth.sh, lec.sh, and ORFS under pnr
# and signoff -- as tool-versions.sh resolved it (YOSYS_EXE), with its path:
# "<version> (<path>)". Read out of the row just written rather than probed a
# second time, so meta.tsv and the tool table cannot name two different
# binaries. The row is `Yosys` when PATH's yosys is the same binary,
# `Yosys (YOSYS_EXE)` when it is not (CLI-FLOW-002, docs/ndf-harness D-0031).
meta yosys_flow     "$(awk -F'\t' '$1 == "Yosys" || $1 == "Yosys (YOSYS_EXE)" { print $2 " (" $3 ")"; f = 1; exit }
                                    END { if (!f) print "not recorded: no Yosys row in tools.tsv" }' \
                         "${RUN_DIR}/tools.tsv" 2>/dev/null || echo 'not recorded: no tools.tsv')"
meta host           "$(uname -n)"
meta kernel         "$(uname -sr)"
meta cores          "${PNR_CORES:-$(nproc 2>/dev/null || echo '?') (every core; no --cores)}"


# ---------------------------------------------------------------- run
printf '\033[1;36m[flow]\033[0m %s: NDF → GDS · %s @ %s%s\n' \
    "${DESIGN}" "${BRANCH}" "${COMMIT}" "$([ "${DIRTY}" = yes ] && echo " (dirty, patch ${PATCH_ID})")"
step "design: ${DESIGN_TITLE}"
step "stages: ${SELECTED[*]}"
step "build:  ${BUILD_SHOWN}"
step "logs:   ${RUN_DIR#"${CHECKOUT:-${REPO_DIR}}/"}"
if [ -n "${CLOCK_NS}" ]; then
    warn "EXPLORATORY clock ${CLOCK_NS} ns (${CLOCK_PS} ps), not ${DESIGN_SDC}'s ${CLOCK_TARGET_PS} ps target"
    warn "  pnr and signoff measure variant ${PNR_VARIANT}; base is left untouched"
    warn "  synth still maps against the SDC — its area.txt has no variant to write into"
fi

FAILED=0
MISSING_N=0
NA_N=0
UNSERVED_N=0
PARTIAL_N=0
REUSED_N=0
# Armed here and not earlier: everything above this line is argument parsing and
# provenance, which costs seconds and no memory, and a floor that fired during it
# would stop a run that had not yet started measuring anything.
rm -f "${RUN_DIR}/.mem-floor"
mem_floor_arm
for s in "${SELECTED[@]}"; do
    [ -n "${STOPPED}" ] && break     # a stop that landed between two stages
    # A stage this design does not have. Reported by name and with the reason,
    # and counted separately from MISSING: MISSING means the repository owes this
    # design that stage, n/a means it does not. Collapsing the two would make the
    # gap list wrong in the direction that flatters it. An `unserved` stage is
    # skipped the same way and is that gap: owed, and nothing here serves it. Its
    # row says `unserved`, never `n/a`, or the board files it under "not gaps".
    if na_stage "$s"; then
        if unserved_stage "$s"; then
            skip="unserved"; UNSERVED_N=$((UNSERVED_N + 1))
        else
            skip="n/a"; NA_N=$((NA_N + 1))
        fi
        head1 "$s" "${skip}"
        printf '\033[90m  ↳ %s\033[0m\n' "$(na_reason "$s")" | tee "${RUN_DIR}/${s}.log"
        STATUS[$s]="${skip}"; SECS[$s]=0
        printf '%s\t%s\t%s\t%s\n' "$s" "${skip}" "0" "$(na_reason "$s")" >> "${RUN_DIR}/run.tsv"
        continue
    fi
    # A stage whose manifest names a predecessor it cannot act without, where that
    # predecessor ran in THIS run and did not stand behind its result. Recorded
    # not-run and skipped: `signoff` on a layout `pnr` routed and did not close
    # spends hours to answer a question the design cannot act on yet, and it is the
    # stage that took a run down with it on 2026-09-17.
    #
    # Only a verdict from this run gates. A run that does not include the
    # predecessor at all -- `--from signoff`, or a named-stage invocation -- has no
    # verdict to read and is an explicit request for this stage, so it proceeds and
    # meets the stage's own artifact test instead. `n/a` does not gate either: a
    # design that does not do P&R has no GDS, and `signoff` reporting MISSING against
    # the path it looked for is the more useful of the two answers.
    need_var="FLOW_AFTER_${s//-/_}"
    need_stage="${!need_var:-}"
    # One exception, declared per stage (`admits-partial: by-block`, harness
    # D-0039): a design hardened BY BLOCK reports `pnr` PARTIAL while its top is
    # unassembled, though every block it reports was routed and closed on its
    # own. A stage that reads each block's layout, as `ir-em` and `antenna` do,
    # acts on those, so that PARTIAL admits it. A flat design's PARTIAL never does.
    admit_var="FLOW_ADMITS_${s//-/_}"
    by_block=0
    [ "${!admit_var:-}" = by-block ] && [ -x "${DESIGN_DIR:-}/hw/pnr/blocks-status.sh" ] && by_block=1
    if [ -n "${need_stage}" ] \
       && [ -n "${STATUS[$need_stage]:-}" ] \
       && ! { [ "${by_block}" = 1 ] && [ "${STATUS[$need_stage]}" = PARTIAL ]; } \
       && [ "${STATUS[$need_stage]}" != ok ] \
       && [ "${STATUS[$need_stage]}" != reused ] \
       && [ "${STATUS[$need_stage]}" != "n/a" ] \
       && [ "${STATUS[$need_stage]}" != unserved ]; then
        blocked_why="${need_stage} returned ${STATUS[$need_stage]} in this run, and ${s} cannot act on a ${need_stage} its own stage did not stand behind"
        head1 "$s" "not-run"
        printf '\033[90m  ↳ %s\033[0m\n' "${blocked_why}" | tee "${RUN_DIR}/${s}.log"
        STATUS[$s]="not-run"; SECS[$s]=0
        printf '%s\t%s\t%s\t%s\n' "$s" "not-run" "0" "${blocked_why}" >> "${RUN_DIR}/run.tsv"
        continue
    fi
    # A stage whose outputs are already on disk and still current against
    # everything the manifest says they were made from (TODO #104). Skipped, and
    # recorded `reused` -- which is a fourth claim and not a quieter `ok`:
    #
    #   ok       this run ran the stage and it stood behind its result
    #   reused   this run did NOT run it; the files it would have written were
    #            there, and the freshness check vouched for them with the dates
    #            it vouched on. The row carries those dates, because the one
    #            thing the 2026-09-01 defect could not be argued with about was
    #            a bare "up to date" with nothing behind it
    #   not-run  it was selected and never ran, and the report claims nothing
    #   n/a      the design has no need of what it does
    #
    # After the needs-stage gate above, deliberately: a `signoff` whose `pnr`
    # FAILED in THIS run must not be reused on the strength of a snapshot taken
    # before that failure. The gate reads this run's verdicts and outranks the
    # snapshot; the snapshot only ever answers for a stage the gate let through.
    if [ "${REUSE}" = 1 ] && [ "$(fresh_of "$s")" = current ]; then
        reuse_why="written $(fresh_at "$s") — $(fresh_why "$s")"
        head1 "$s" "reused"
        printf '\033[90m  ↳ %s\033[0m\n' "${reuse_why}" | tee "${RUN_DIR}/${s}.log"
        STATUS[$s]="reused"; SECS[$s]=0; REUSED_N=$((REUSED_N + 1))
        printf '%s\t%s\t%s\t%s\n' "$s" "reused" "0" "${reuse_why}" >> "${RUN_DIR}/run.tsv"
        continue
    fi
    # Before the stage, not after it: what a reader wants during a two-hour `pnr`
    # is everything that came before it, under a line saying `pnr` is what they
    # are waiting on. The row for this stage reaches the report at the next
    # stage's render, or at the final one.
    live_report "$s"
    head1 "$s"
    unstamp_stage "$s"
    t0=${SECONDS}
    # Each stage runs in a subshell with -e (one failing step aborts its stage)
    # and everything it prints is teed into its own log, which is what the status
    # report quotes back rather than re-deriving the numbers.
    #
    # The pipeline is a BACKGROUND job under `set -m`, and the driver waits.
    # Both halves of that are signal delivery (TODO #58): bash sits on a trapped
    # signal until the foreground pipeline finishes — a TERM during a
    # fourteen-minute sweep would wait out the sweep — while `wait` returns the
    # moment one arrives; and -m gives the job a process group of its own, which
    # is the handle on_stop kills. The stage's exit code travels through a file
    # because PIPESTATUS does not survive backgrounding.
    # The cost is read by the same subshell, after the exit code is safe on disk
    # (cost_rusage_exec, under *what a stage cost*).
    rm -f "${RUN_DIR}/.stage-rc" "${RUN_DIR}/.stage-rusage"
    set -m
    { ( set -e; run_stage "$s" ); printf '%s' "$?" > "${RUN_DIR}/.stage-rc"; cost_rusage_exec; } \
        </dev/null 2>&1 | tee "${RUN_DIR}/${s}.log" &
    STAGE_PGID="$(ps -o pgid= -p "$!" 2>/dev/null | tr -d ' ')"
    set +m
    wait "$!" 2>/dev/null            # interrupted at once by a trapped signal
    if [ -n "${STOPPED}" ]; then
        wait "$!" 2>/dev/null        # reap the group on_stop just killed
        STAGE_PGID=""
        mem_floor_disarm
        SECS[$s]=$((SECONDS - t0))
        STATUS[$s]=KILLED
        # A stop the host forced and a stop a human asked for both arrive as
        # SIGTERM, and a run.tsv that cannot tell them apart makes the first one
        # look like somebody changing their mind. The reason goes in the fourth
        # column, where `n/a` already puts one.
        KILLED_WHY=""
        if avail="$(mem_floor_fired)"; then
            KILLED_WHY="host memory fell to ${avail} GiB, below the ${MEM_FLOOR_GIB} GiB --mem-floor"
            warn "mem-floor: ${KILLED_WHY} — stopped ${s} after ${SECS[$s]}s"
            warn "  The run stopped ITSELF. Nothing was OOM-killed and no neighbouring process"
            warn "  was touched, which is the whole difference this makes: run.tsv, meta.tsv and"
            warn "  every stage log are intact and name the cause. Like any stopped run it"
            warn "  still writes a report, and it leads with this stop — what the run had"
            warn "  measured before the floor fired is exactly what the floor exists to save."
            warn "  --mem-floor 0 disarms it, and a host that then runs out is left to"
            warn "  systemd-oomd, which kills on pressure across the whole user slice and not"
            warn "  only this run — that is how one run took three of another project's"
            warn "  shells with it (TODO #100)."
        fi
        if [ -n "${KILLED_WHY}" ]; then
            printf '%s\t%s\t%s\t%s\n' "$s" "KILLED" "${SECS[$s]}" "${KILLED_WHY}" >> "${RUN_DIR}/run.tsv"
        else
            printf '%s\t%s\t%s\n' "$s" "KILLED" "${SECS[$s]}" >> "${RUN_DIR}/run.tsv"
        fi
        break
    fi
    STAGE_PGID=""
    rc="$(cat "${RUN_DIR}/.stage-rc" 2>/dev/null || echo 1)"
    rm -f "${RUN_DIR}/.stage-rc"
    COST="$(cost_cols)"
    # The stage's exit code, read through the one convention (hdl/scripts/verdict.sh).
    # A 2 is PARTIAL only from a stage that declares `on-exit-2: partial`. A 42 is
    # always MISSING here: run_stage has already turned a command's 42 from a
    # stage that does not speak that protocol into a failure.
    speaks_2=0
    # A loop, not `printf | grep -q`: under pipefail a grep that matches and
    # exits can SIGPIPE printf, and a stage's PARTIAL was then recorded FAIL (P-0036).
    for _p in "${PARTIAL_STAGES[@]}"; do [ "${_p}" = "$s" ] && speaks_2=1; done
    verdict="$(verdict_of_rc "${rc}" "${speaks_2}" 1)"
    if [ "${verdict}" = ok ]; then
        STATUS[$s]=ok
        stamp_stage "$s"
    elif [ "${verdict}" = MISSING ]; then
        STATUS[$s]=MISSING; MISSING_N=$((MISSING_N + 1))
    elif [ "${verdict}" = PARTIAL ]; then
        # Not green and not a finding: the stage ran, answered part of its
        # question and said which part it could not reach. Its own log names the
        # modules; this row must not claim more or less than that.
        STATUS[$s]=PARTIAL; PARTIAL_N=$((PARTIAL_N + 1))
        printf '\033[33m[flow] %s did not answer its whole question — continuing, and the run still exits non-zero\033[0m\n' "$s"
    else
        STATUS[$s]=FAIL; FAILED=$((FAILED + 1))
        printf '\033[31m[flow] %s failed\033[0m\n' "$s"
        soft=0
        for sf in "${SOFT_FAIL[@]}"; do [ "$sf" = "$s" ] && soft=1; done
        [ "${soft}" = 1 ] && printf '\033[33m[flow] %s is soft-fail — continuing, and the run still exits non-zero\033[0m\n' "$s"
        [ "${KEEP_GOING}" = 1 ] || [ "${soft}" = 1 ] || {
            SECS[$s]=$((SECONDS - t0))
            cost_say "$s" "${SECS[$s]}" "${COST}"
            printf '%s\t%s\t%s%s\n' "$s" "${STATUS[$s]}" "${SECS[$s]}" "${COST}" >> "${RUN_DIR}/run.tsv"
            break
        }
    fi
    SECS[$s]=$((SECONDS - t0))
    cost_say "$s" "${SECS[$s]}" "${COST}"
    printf '%s\t%s\t%s%s\n' "$s" "${STATUS[$s]}" "${SECS[$s]}" "${COST}" >> "${RUN_DIR}/run.tsv"
    # And after it: the status says what this stage just established the moment
    # it is established, not when the next stage starts (or, for the last one,
    # after the summary and the collection).
    live_report ""
    # Which variant the rest of the run measures, decided by --relax-clock's
    # search inside the subshell that has just exited. Must happen before
    # conform-pnr and signoff, and it does: they come after pnr in STAGES.
    [ "$s" = pnr ] && [ "${RELAX_CLOCK}" = 1 ] && adopt_relax_variant || true
done

# Nothing is running any more. meta.tsv is append-and-last-wins, so this is what
# the final report reads and it is what stops it leading with a stage that has
# already finished.
meta running ""

# Every stage is done and what remains is the summary, the second provenance
# snapshot and the report — seconds of work, and the part of a run that must not
# be lost (TODO #101). A floor that fired here would take the evidence with it,
# which is the failure the floor exists to prevent.
mem_floor_disarm

# ---------------------------------------------------------------- summary
printf '\n\033[1;36m[flow] ── summary ──\033[0m\n'
reached=""
for s in "${SELECTED[@]}"; do
    st="${STATUS[$s]:-not-run}"
    case "${st}" in
        ok)      colour=32; reached="$s" ;;
        reused)  colour=36; reached="$s" ;;
        MISSING) colour=33 ;;
        PARTIAL) colour=33 ;;
        FAIL)    colour=31 ;;
        KILLED)  colour=31 ;;
        *)       colour=90 ;;
    esac
    if [ "${st}" = "n/a" ] || [ "${st}" = unserved ]; then
        printf '  \033[90m%-12s %-8s\033[0m %s\n' "$s" "${st}" "$(na_reason "$s")"
    elif [ "${st}" = reused ]; then
        printf '  \033[36m%-12s %-8s\033[0m %s\n' "$s" "${st}" \
            "written $(fresh_at "$s") — not re-run"
    else
        printf '  \033[%sm%-12s %-8s\033[0m %ss\n' "${colour}" "$s" "${st}" "${SECS[$s]:-0}"
        # What the stage drove, under the verdict it drove it for. Only a stage
        # that recorded a tally prints one — see stimulus_line.
        stim="$(stimulus_line "$s")"
        [ -n "${stim}" ] && printf '  \033[90m%-12s %s\033[0m\n' "" "${stim}"
    fi
done
printf '  reached: %s\n' "${reached:-nothing}"
# The run's stimulus. A flow that reaches every stage and compares nothing is a
# green board over an unexercised design, and this is the number that says so.
stimulus_summary
[ "${NA_N}" -gt 0 ] && printf '  \033[90m%s stage(s) do not apply to %s — see designs/%s/design.yaml\033[0m\n' \
    "${NA_N}" "${DESIGN}" "${DESIGN}"
[ "${UNSERVED_N}" -gt 0 ] && printf '  \033[33m%s stage(s) unserved — %s is owed them and this repository cannot run them; see designs/%s/design.yaml\033[0m\n' \
    "${UNSERVED_N}" "${DESIGN}" "${DESIGN}"
# Said out loud in the summary and not only in the rows, because it is the one
# sentence that changes what the rest of the summary MEANS: a green board where
# six of the stages were not run by this run is a different board, and a reader
# who skims to `reached:` has to be told before they act on it.
[ "${REUSED_N}" -gt 0 ] && printf '  \033[36m%s stage(s) reused — this run did not re-measure them; scripts/flow.sh --design %s --freshness shows what they rest on\033[0m\n' \
    "${REUSED_N}" "${DESIGN}"

# A stopped run writes a report too, and that is a change of mind. The old rule
# was that its measurement ends mid-stage, so there was nothing to publish. This
# is the third time the same loss has been paid for -- TODO #101 was a run that
# died before writing its report, and the fix there was to stop corrupting the
# interpreter, not to stop losing the report. What it actually cost is what a run
# exists to produce: a run of 2026-09-17 spent 2h36m reaching a routed 450 MB GDS, then lost every
# number it had established because KLayout's DRC was killed 3h31m into
# `signoff`. Twelve green stages, a routed design and its slack were all on disk
# in run.tsv and nothing rendered them. A stopped run HAS measured everything
# before the stage it stopped in, and a stop is not a reason to withhold it.
#
# What the old rule was right about is that such a report must not read as a
# complete flow, and that is bought here rather than by silence: meta.tsv carries
# `stopped` and `stopped_stage`, and every stage the run never reached gets a
# not-run row with its reason. flow_report.py leads the bottom line with the stop.
if [ -n "${STOPPED}" ]; then
    # Named, not merely reported: "stopped by SIGTERM" over a run nobody signalled
    # sends its reader looking for a human who does not exist. The exit code stays
    # 143, because the floor stops the run the way a TERM does and rc_word already
    # calls that KILLED; what the floor adds is in run.tsv and meta.tsv, which is
    # where a reader asking WHY a run ended looks anyway.
    if avail="$(mem_floor_fired)"; then
        # Recorded HERE and not in the KILLED branch above, because a floor can
        # also fire in the gap between two stages — the loop breaks at its top
        # then and writes no KILLED row at all. Both paths arrive here.
        STOP_WHY="the ${MEM_FLOOR_GIB} GiB --mem-floor (host was at ${avail} GiB), not a signal from anyone"
        meta mem_floor_fired "${avail} GiB, below ${MEM_FLOOR_GIB} GiB${reached:+, after ${reached}}"
    else
        STOP_WHY="SIG${STOPPED}"
    fi
    warn "stopped by ${STOP_WHY}"
    meta stopped "${STOP_WHY}"
    # The stage the run died IN, which is the one carrying the KILLED row. A floor
    # that fires in the gap between two stages writes no KILLED row at all, so this
    # stays empty and the report says the run stopped between stages rather than
    # naming an innocent one.
    STOP_STAGE=""
    for s in "${SELECTED[@]}"; do
        [ "${STATUS[$s]:-}" = KILLED ] && STOP_STAGE="$s"
    done
    [ -n "${STOP_STAGE}" ] && meta stopped_stage "${STOP_STAGE}"
    # Every stage the run never reached, recorded rather than left out. Absence
    # from run.tsv is indistinguishable from a stage that was never selected, so a
    # report that simply omits `esl` and `model` reads as a design that
    # has no such stages instead of a run that was stopped before them. The reason
    # goes in the fourth column, where `n/a` and KILLED already put one.
    for s in "${SELECTED[@]}"; do
        [ -n "${STATUS[$s]:-}" ] && continue
        STATUS[$s]="not-run"
        printf '%s\t%s\t%s\t%s\n' "$s" "not-run" "0" \
            "the run was stopped by ${STOP_WHY}${STOP_STAGE:+ during ${STOP_STAGE}} before this stage" \
            >> "${RUN_DIR}/run.tsv"
    done
    warn "  the report covers what the run established BEFORE the stop — it is not a complete flow"
    warn "  the partial record and its reason are ${RUN_DIR#"${CHECKOUT:-${REPO_DIR}}/"}"
fi

# ---------------------------------------------------------------- collection
# Every artifact the flow writes lives at a FIXED path under the design's build
# root and is overwritten by the next run, so a status report a week old
# described files that no longer exist. Collect the run's evidence beside its
# report instead.
#
# Small artifacts are copied. The three big ones -- the Verilog, the MLIR and the
# yosys log, about 12 MB together -- are not: they are fingerprinted into
# MANIFEST.tsv by size and sha256, which is what a later reader actually needs.
# The question is never "can I have the netlist back" (regenerate it: gen-rtl.sh is
# deterministic) but "is the netlist I am holding the one this report measured",
# and a hash answers that for 64 bytes instead of 7 MB.
collect_run() {
    local dest="${REPORTS_DIR}/logs/runs/${NAME}"
    mkdir -p "${dest}/logs"
    # -p: a stage log's mtime is when the stage finished, and a board rebuilt
    # from this record (scripts/slurm/pull.sh) dates the stage by it.
    cp -fp "${RUN_DIR}"/*.log "${dest}/logs/" 2>/dev/null || true
    # flow.sh is the copy this run executed, not the tree's current file: a
    # report is read long after the script has moved on, and "which flow.sh
    # produced this" is a question only the run itself can answer (TODO #101).
    for f in run.tsv meta.tsv flow.sh; do
        [ -f "${RUN_DIR}/${f}" ] && cp -f "${RUN_DIR}/${f}" "${dest}/${f}"
    done
    # And the tools it ran (hdl/scripts/tool-versions.sh): a later board shows a
    # stage from this run beside the version this run recorded for its tools.
    [ -f "${RUN_DIR}/tools.tsv" ] && cp -f "${RUN_DIR}/tools.tsv" "${dest}/tools.tsv"

    # Every path is under this design's build root and named with its top module,
    # so the same list serves every design and no run can collect another design's
    # artifacts by accident. B is the root relative to the repository.
    local B="${DESIGN_BUILD}" T="${DESIGN_TOP:-top}"

    # Each entry is `stage:path` -- the stage that WRITES that file, and the file.
    # Naming the writer is load-bearing, not decoration: these paths are fixed, so
    # a file left by an earlier run is still on disk when a later run does not
    # reach the stage that writes it. Collecting it anyway puts a stale artifact
    # in a report that never produced one, which is the exact failure this whole
    # directory exists to prevent. A stage that was n/a, MISSING or never selected
    # contributes nothing; a stage that FAILED still does, because a file its
    # producing stage refused to stand behind is a claim the report makes.
    #
    # Both lists are `harness.yaml`'s `collect: keep` and `collect: stamp`,
    # tagged there with the stage that writes each file — the same `by:` the
    # figure draws its arrows from. They were written out twice here.
    local -a keep=() stamp=()
    local grp st f v
    for grp in KEEP STAMP; do
        v="FLOW_COLLECT_${grp}"
        while IFS=$'\t' read -r st f; do
            [ -n "${st}" ] || continue
            eval "f=\"${f}\""
            [ "${grp}" = KEEP ] && keep+=("${st}:${f}") || stamp+=("${st}:${f}")
        done <<< "${!v}"
    done

    local sha=""
    command -v sha256sum >/dev/null 2>&1 && sha=sha256sum

    {
        printf '# Artifacts of run %s, behind %s/status%s.html — collected %s\n' "${NAME}" "${REPORTS_DIR}" "${STATUS_TAG}" "$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
        printf '# kept=yes is in this directory; kept=no is fingerprinted only, because it is\n'
        printf '# large and regenerable. Compare the hash to check a file you still have.\n'
        printf '# A file whose writing stage did not run in THIS run is listed not-run and not\n'
        printf '# collected, however recently an earlier run left one on disk. The one\n'
        printf '# exception is kept=reused: --reuse measured that exact file against what the\n'
        printf '# manifest says it was made from, and run.tsv carries the dates it rests on.\n'
        printf '#\n# artifact\tstage\tbytes\tsha256\tkept\n'
        for entry in "${keep[@]}" "${stamp[@]}"; do
            local st="${entry%%:*}" f="${entry#*:}"
            local kept=no
            case " ${keep[*]} " in *" ${entry} "*) kept=yes ;; esac
            case "${STATUS[$st]:-not-run}" in
                # Every verdict of a stage that ran: a PARTIAL `lec` wrote the
                # table that says which part it answered, and a KILLED stage's
                # leftovers are named so they cannot pass for a later run's.
                ok|FAIL|PARTIAL|KILLED) ;;
                # Not written by this run, and named by it anyway: --reuse
                # looked at this exact file, found it current against
                # everything the manifest says it was made from, and the report
                # above quotes its numbers. The `kept` column says `reused`
                # rather than yes/no so a reader can tell the two apart without
                # opening run.tsv, and the file is still copied when it is one
                # of the small ones.
                reused)
                    if [ -f "${f}" ]; then
                        local h="-"; [ -n "${sha}" ] && h=$(${sha} "${f}" | cut -d' ' -f1)
                        printf '%s\t%s\t%s\t%s\treused\n' "${f}" "${st}" "$(stat -c %s "${f}")" "${h}"
                        [ "${kept}" = yes ] && cp -f "${f}" "${dest}/$(basename "${f}")"
                    else
                        printf '%s\t%s\t-\t-\tabsent\n' "${f}" "${st}"
                    fi
                    continue ;;
                *) printf '%s\t%s\t-\t-\tnot-run\n' "${f}" "${st}"; continue ;;
            esac
            if [ -f "${f}" ]; then
                local h="-"
                [ -n "${sha}" ] && h=$(${sha} "${f}" | cut -d' ' -f1)
                printf '%s\t%s\t%s\t%s\t%s\n' "${f}" "${st}" "$(stat -c %s "${f}")" "${h}" "${kept}"
                [ "${kept}" = yes ] && cp -f "${f}" "${dest}/$(basename "${f}")"
            else
                printf '%s\t%s\t-\t-\tabsent\n' "${f}" "${st}"
            fi
        done
    } > "${dest}/MANIFEST.tsv"
    # This run folded itself into the board as it went. scripts/slurm/pull.sh
    # folds every record WITHOUT this marker -- one pushed back or pulled from
    # the cluster -- and never copies the marker across.
    : > "${dest}/.folded"

    step "artifacts ${dest}/ ($(du -sh "${dest}" | cut -f1), $(grep -cv '^#' "${dest}/MANIFEST.tsv") artifact(s), $(ls "${dest}/logs" | wc -l) stage log(s))"
}

# ------------------------------------------------- provenance, measured again
# The run read a frozen copy (above, TODO #156), so nothing a land or an edit
# did to the checkout meanwhile can have reached it: the commit and the patch
# taken before stage 1 own these numbers, and the run keeps its name. Until
# then the checkout was snapshotted again here and a run whose inputs had moved
# was renamed `_moved_` (TODO #58, #98); records of that kind still render.
#
# What can still move is the copy itself, if a stage writes into its own
# sources. That is a defect of the stage, not of the run's provenance -- the
# bytes the stages read were the bytes the copy started with until the moment
# that stage wrote them -- so it is reported by path and recorded, and the
# name stands.
if [ "${DRY_RUN}" = 0 ]; then
    END_PATCH="$(mktemp)"
    read -r END_TREE END_PATCH_ID <<<"$(snapshot_tree "${END_PATCH}")"
    if [ -n "${START_TREE}" ] && [ -n "${END_TREE}" ] && [ "${START_TREE}" != "${END_TREE}" ]; then
        mapfile -t SRC_WRITTEN < <(git diff-tree -r --name-only \
            "${START_TREE}" "${END_TREE}" 2>/dev/null)
        warn "a stage wrote into this run's own sources (${#SRC_WRITTEN[@]} path(s)) -- a stage must write only under its build root:"
        warn "  $(printf '%s ' "${SRC_WRITTEN[@]:0:6}")$([ "${#SRC_WRITTEN[@]}" -gt 6 ] && echo …)"
        meta src_written_n "${#SRC_WRITTEN[@]}"
        meta src_written   "$(printf '%s, ' "${SRC_WRITTEN[@]}" | sed 's/, $//')"
    fi
    rm -f "${END_PATCH}"
fi

# ---------------------------------------------------------------- report
# The patch is the provenance for a dirty run: without it, "measured at 051eb3f"
# is false and there is no way back to what was actually measured.
if [ "${WRITE_REPORT}" = 1 ] && [ "${DRY_RUN}" = 0 ]; then
    if [ "${DIRTY}" = yes ]; then
        step "patch    ${PATCH_FILE} — $(grep -c '^diff --git' "${PATCH_FILE}") file(s), id ${PATCH_ID}"
    fi
    # The board this run writes: status.md for the design at its own clock,
    # status-<variant>.md for an exploration (flow_report.py derives the same
    # name from meta.tsv's pnr_variant, which --relax-clock may have moved).
    STATUS_TAG=""
    [ "${PNR_VARIANT:-base}" != base ] && STATUS_TAG="-${PNR_VARIANT}"
    # The run's record first, so the final render can link it from the history.
    collect_run
    if "${PYTHON}" scripts/flow_report.py --run-dir "${RUN_DIR}" --out-dir "${REPORTS_DIR}"; then
        [ -f "${REPORTS_DIR}/status${STATUS_TAG}.html" ] && step "status   ${REPORTS_DIR}/status${STATUS_TAG}.html"
    else
        warn "status report could not be written"
    fi
    # The candidate ledger: every headline figure the board's runs hold, each with
    # its run, commit and command. Ignored, like the board; `results_ledger.py
    # record` in a worktree maps its commits to main's and makes it the tracked
    # designs/<d>/RESULTS.tsv, so a run here never edits a tracked file.
    # A run under --build measures another root, not the design's (see REPORTS_DIR).
    if [ -z "${BUILD_ROOT}" ]; then
        if "${PYTHON}" scripts/results_ledger.py collect --design "${DESIGN}" --root "${REPO_DIR}" \
                --out "${REPORTS_DIR}/RESULTS.tsv" >/dev/null; then
            step "results  ${REPORTS_DIR}/RESULTS.tsv — record it: scripts/results_ledger.py record --design ${DESIGN}"
        else
            warn "the candidate results ledger could not be written"
        fi
    fi
fi
# "does not reach GDS" was true of every run until 2026-08-28 and is now a claim
# that has to be checked rather than asserted: `fir` reaches 6_final.gds with
# `signoff` still MISSING, and printing the old line under a GDS that exists on
# disk would be the report lying in the safe direction.
if [ "${MISSING_N}" -gt 0 ]; then
    _gds="${OUT_DIR}/pnr/results/asap7/${DESIGN_TOP}/${PNR_VARIANT}/6_final.gds"
    # PARTIAL counts here as much as ok (TODO #71): a design that routed and did
    # not close still HAS a GDS, and this line is about whether one exists, not
    # about whether it closed. Testing `ok` alone would have made the timing gate
    # print "this flow does not reach GDS" over a 267 MB .gds on disk.
    case "${STATUS[pnr]:-}" in ok|PARTIAL) _has_gds=1 ;; *) _has_gds=0 ;; esac
    if [ "${_has_gds}" = 1 ] && [ -f "${_gds}" ]; then
        printf '  \033[33m%s stage(s) unimplemented — a GDS exists, but nothing has signed it off\033[0m\n' "${MISSING_N}"
    else
        printf '  \033[33m%s stage(s) unimplemented — this flow does not reach GDS\033[0m\n' "${MISSING_N}"
    fi
fi
if [ "${PARTIAL_N}" -gt 0 ]; then
    printf '  \033[33m%s stage(s) answered part of their question — see the stage detail for which part\033[0m\n' \
        "${PARTIAL_N}"
fi
# The stop outranks every verdict below it. A run stopped inside `signoff` may
# have no FAIL and no MISSING in it at all, and exiting 0 or 3 on that would tell
# a caller the flow ran to the end. The codes are the shell's own for a signalled
# process, unchanged from when this exited here directly.
if [ -n "${STOPPED}" ]; then
    case "${STOPPED}" in INT) exit 130 ;; HUP) exit 129 ;; *) exit 143 ;; esac
fi
# Then 1 for any FAIL, 2 for any MISSING or unserved stage, 3 for any PARTIAL.
# `unserved` is the same kind of claim as MISSING -- the design is owed the stage
# and this repository cannot give it -- so it costs the run its exit 0 the same
# way. `n/a` does not: the design has no need of the stage. Exiting 0 on both
# would collapse exactly the distinction the two verdicts exist to keep.
exit "$(verdict_run_rc "${FAILED}" "${MISSING_N}" "${UNSERVED_N}" "${PARTIAL_N}" "${ALLOW_MISSING}")"
