# Lifted spans — the parts of `flow.sh` the suite runs on their own

[[CLI-SRC-001]] lists the anchors. Five of them bound a span that a test cuts
out of `flow.sh` and runs in a small script of its own. The test supplies only
a few variables and helper functions, so a span that reaches for anything else
fails, however right its logic is.

Each clause gives three things:

- **anchors:** where the span starts and ends;
- **given:** what the test provides;
- **does:** what the span has to do.

The span MUST NOT need anything beyond what is given.

## The sequencer {#CLI-SPAN-001}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-FLOW-001
     derived-from=scripts/flow.sh -->

**Anchors:** from `rc_word() {` to the line `    exit "${worst}"` and the `}`
after it. The span defines `rc_word`, `rc_colour`, `rc_severity` and
`run_sequence`, in that order.

**Given:**

- `set -uo pipefail`;
- the functions `die`, `head1` and `warn`;
- `PYTHON`, an executable;
- `REPO_DIR`;
- `FLOW_ORIGIN`, the script one run executes;
- the arrays `DESIGNS` and `REST`.

**Does:** `run_sequence` MUST do the following, in order, and never return:

1. **Validate every name before any run starts.** An empty name, or a name
   given twice, MUST `die`. For each name, run
   `"${PYTHON}" "${REPO_DIR}/scripts/design.py" env <d>` with stdout
   discarded. If it fails, print its stderr, then `die` naming the design.
2. **Trap the stop signals.** Trap INT, TERM and HUP, each setting
   `SEQ_STOPPED` to the signal's name.
3. **Run the designs.** For each design, in order, call
   `head1 "design <i>/<n>" <d>`, then run
   `"${BASH:-bash}" "${FLOW_ORIGIN}" --design <d> "${REST[@]}"` and record its
   code and seconds.
4. **Keep the worst code.** It is the code with the highest severity, and an
   earlier code wins a tie. `rc_severity` maps 0→0, 3→1, 2→2, 1→3 and
   anything else →4.
5. **Stop on a signal.** If a run exits with 128 or more, `warn` and stop.
   If `SEQ_STOPPED` is set after a run, `warn`, and unless the worst
   severity is already 4, make the worst code 130 for INT, 129 for HUP and
   143 otherwise. Then stop.
6. **Print the summary.** One row per design, with `rc_word`'s word: `ok`,
   `FAIL`, `MISSING`, `PARTIAL`, `KILLED` for 129, 130 or 143, and `exit <n>`
   otherwise. A design that never started gets the row `not-run`.
7. **`exit` with the worst code.**

## The `needs-stage` gate {#CLI-SPAN-002}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=STG-STAGE-004
     derived-from=scripts/flow.sh -->

**Anchors:** from the line `    need_var="FLOW_AFTER_${s//-/_}"` to the next
line that is exactly `    fi`. The span sits at four spaces of indentation in
the stage loop.

**Given:**

- `set -uo pipefail`;
- `declare -A STATUS SECS`;
- `RUN_DIR`;
- `FLOW_AFTER_<s>`;
- `FLOW_ADMITS_<s>` and `DESIGN_DIR`, either of which may be unset;
- a `head1` function;
- `s`, the stage.

**Does:** read the predecessor from `FLOW_AFTER_<s>`. The gate closes when the
predecessor is set, `STATUS` has a verdict for it, and that verdict is none of
`ok`, `reused` and `n/a`, except that a `PARTIAL` does not close it when
`FLOW_ADMITS_<s>` is `by-block` and `${DESIGN_DIR}/hw/pnr/blocks-status.sh` is
executable (a design hardened by block, D-0039). When it closes, the span MUST
do all of these:

- call `head1 "$s" "not-run"`;
- write a reason naming the predecessor and its verdict, through `tee`, into
  `${RUN_DIR}/${s}.log`;
- set `STATUS[$s]="not-run"` and `SECS[$s]=0`;
- append `<s><TAB>not-run<TAB>0<TAB><reason>` to `${RUN_DIR}/run.tsv`;
- `continue`.

Otherwise it MUST change nothing.

## The snapshot exclusions {#CLI-SPAN-003}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-RUN-001
     derived-from=scripts/flow.sh -->

**Anchors:** from `TREE_EXCLUDE=(` at column one to the next `esac` at column
one.

**Given:** `set -u`, `BUILD_ROOT` and `FLOW_BUILD_ROOT`.

**Does:** the span MUST set the array `TREE_EXCLUDE` to `:(exclude)designs/*/reports/status/*`.
When `BUILD_ROOT` is non-empty, and `FLOW_BUILD_ROOT` is neither empty nor
begins with `..`, append `:(exclude)${FLOW_BUILD_ROOT}/*`.

## `snapshot_tree` {#CLI-SPAN-004}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-RUN-001
     derived-from=scripts/flow.sh -->

**Anchors:** from `snapshot_tree() {` to the first `}` at column one.

**Given:** `set -uo pipefail`, and a git repository as the working directory.
`TREE_EXCLUDE` may be unset, and the function MUST work when it is.

**Does:** what [[CLI-RUN-001]] says a snapshot is. Write the patch to `$1` and
print `<40-hex tree> <patch-id>`. The id is empty for a clean tree, and the
function MUST still print the tree then. All of its variables MUST be `local`
and initialised. The function MUST NOT touch the repository's own index. It
MUST mark every gitlink of its temporary index skip-worktree, since the frozen
copy holds each submodule as a link.

## The self-copy {#CLI-SPAN-005}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-FLOW-002
     derived-from=scripts/flow.sh -->

**Anchors:** from `FLOW_SELF="${FLOW_SELF:-}"` to `trap flow_self_rm EXIT`,
each on a line of its own.

**Given:** only `set -uo pipefail` and the script's own arguments. The test
then rewrites the script on disk, in place, while it runs.

**Does:** unless `BASH_SOURCE[0]` is already `FLOW_SELF`, the span MUST:

1. set `FLOW_ORIGIN` to the script's absolute path;
2. copy the script to `mktemp "${TMPDIR:-/tmp}/flow.sh.$$.XXXXXX"`;
3. `export FLOW_SELF FLOW_ORIGIN`;
4. `exec "${BASH:-bash}" "${FLOW_SELF}" "$@"`.

If no copy can be made, the span MUST warn and carry on in the original. It
then defines `flow_self_rm`, which removes the copy, and installs it as the
EXIT trap. An edit to the original during the run therefore never reaches the
interpreter.

## The order of the stage loop {#CLI-SPAN-006}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=STG-STAGE-004
     derived-from=scripts/flow.sh -->

In `flow.sh`'s text, these MUST appear in this order:

1. the `needs-stage` gate ([[CLI-SPAN-002]]);
2. the `--reuse` skip,
   `if [ "${REUSE}" = 1 ] && [ "$(fresh_of "$s")" = current ]; then`;
3. `live_report "$s"`;
4. the bare line `head1 "$s"`;
5. the stage's own run, `{ ( set -e; run_stage "$s" ); `.

After the loop comes `meta running ""`. The order is what makes the gate
outrank the freshness snapshot: a `signoff` whose `pnr` FAILed in this run
must not be reused. It also lets a reader see everything before a long stage
while that stage runs.
