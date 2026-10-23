# run_inputs.sh — the tracked paths a flow run of one design reads. Sourced.
#
# A run snapshots its tree at start and end; a path that moved in between
# changes what the run measured only if the run reads it. So a run in the main
# checkout survives a land that touches TODO.md, docs/ or another design, and
# is renamed `_moved_` only when one of these paths moved (flow.sh); and
# `wt.sh land` refuses to move main under a live run only for the same paths.
# Both read this one list, so the two cannot disagree.
#
# Generous on purpose: a path listed here that a stage never reads costs a land
# a wait, a path missing from it costs a run its provenance. Ignored output
# (build roots, status boards) never enters a snapshot, so it is not excluded.
#
#   run_inputs <design>    one git pathspec per line

run_inputs() {
    local d=$1
    printf '%s\n' \
        "designs/${d}" \
        harness.yaml \
        hdl \
        toolchains \
        scripts \
        ':(exclude)scripts/tests' \
        ':(exclude)scripts/wt.sh' \
        ':(exclude)scripts/slurm'
}
