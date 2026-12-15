# shellcheck shell=bash
# hdl/scripts/verdict.sh — what a stage's exit code says, in one place.
#
# Sourced by scripts/flow.sh, which reads every stage's exit code through
# verdict_of_rc, and by each stage script that answers in anything but 0 and 1.
# scripts/verdict.py is the same convention for the Python stages, and
# scripts/tests/test_stage_verdict.py runs one table of cases through both.
#
#   exit  verdict   meaning
#   0     ok        the stage ran and stands behind its result
#   2     PARTIAL   it ran and answered part of its question, and said which part
#                   it could not reach — only from a stage whose manifest says
#                   `on-exit-2: partial`; from any other stage a 2 is a FAIL
#   42    MISSING   this repository owes the design the stage and has not written
#                   it — only from a stage whose manifest says `on-exit-42:
#                   missing` (and from flow.sh's own missing()); elsewhere a FAIL
#   else  FAIL      a finding, an error, a usage mistake, a signal
#
# The rule every helper below keeps: a result that cannot be vouched for is never
# ok. A suite in which every test skipped checked nothing; a child that died left
# no answer, and the record on disk is the previous run's; a check with no report
# has nothing to stand behind; a proof whose top was never reached is open. Each
# was once a green row (2026-12-02), and each is a case of the shared test.

VERDICT_OK=0
VERDICT_FAIL=1
VERDICT_PARTIAL=2
VERDICT_MISSING=42

# verdict_code <ok|PARTIAL|MISSING|FAIL> — the exit code for a verdict.
verdict_code() {
    case "$1" in
        ok|OK)                echo "${VERDICT_OK}" ;;
        partial|PARTIAL)      echo "${VERDICT_PARTIAL}" ;;
        missing|MISSING)      echo "${VERDICT_MISSING}" ;;
        *)                    echo "${VERDICT_FAIL}" ;;
    esac
}

# verdict_exit <verdict> — end the stage with that verdict's exit code.
verdict_exit() { exit "$(verdict_code "$1")"; }

# verdict_of_rc <rc> [speaks-2] [speaks-42] — the verdict an exit code stands for,
# from a stage that does (1) or does not (0, the default) speak each protocol.
verdict_of_rc() {
    local rc=$1 p=${2:-0} m=${3:-0}
    if   [ "${rc}" = 0 ];                         then echo ok
    elif [ "${rc}" = 2 ]  && [ "${p}" = 1 ];      then echo PARTIAL
    elif [ "${rc}" = 42 ] && [ "${m}" = 1 ];      then echo MISSING
    else                                               echo FAIL
    fi
}

# verdict_of_counts <passed> <failed> [unanswered] — a check that counts its
# answers. Any failure is FAIL. Nothing passed — every case skipped, none
# collected, none ran — is PARTIAL: it checked nothing, which is not a pass. So
# is any question left unanswered (a timeout, a top not proven transitively).
verdict_of_counts() {
    local passed=${1:-0} failed=${2:-0} open=${3:-0}
    if   [ "${failed}" -gt 0 ];                   then echo FAIL
    elif [ "${passed}" -eq 0 ] || [ "${open}" -gt 0 ]; then echo PARTIAL
    else                                               echo ok
    fi
}

# verdict_of_record <rc> <record> <started> — whether a child's record is its
# answer. <started> is the epoch second the child was started.
#   fresh   the child exited 0 or 2 and wrote the record
#   reused  the child exited 0 and kept an older record on purpose (a reuse path)
#   died    the child exited otherwise: whatever is on disk is not its answer
#   stale   the record predates the child, which did not exit 0
#   none    the child wrote no record
verdict_of_record() {
    local rc=$1 rec=$2 started=$3
    case "${rc}" in 0|2) ;; *) echo died; return 0 ;; esac
    [ -f "${rec}" ] || { echo none; return 0; }
    if [ "$(date -r "${rec}" +%s)" -lt "${started}" ]; then
        [ "${rc}" = 0 ] && echo reused || echo stale
    else
        echo fresh
    fi
}

# verdict_worst <verdict>... — one verdict for a stage made of several legs. Any
# FAIL is FAIL; every leg MISSING is MISSING; otherwise any PARTIAL or MISSING
# leg makes the whole PARTIAL — part of the question went unanswered. No legs
# at all is PARTIAL: nothing was checked.
verdict_worst() {
    [ $# -gt 0 ] || { echo PARTIAL; return 0; }
    local v fail=0 miss=0 part=0
    for v in "$@"; do
        case "${v}" in
            ok|OK) ;;
            PARTIAL|partial) part=1 ;;
            MISSING|missing) miss=$((miss + 1)) ;;
            *) fail=1 ;;
        esac
    done
    if   [ "${fail}" = 1 ];            then echo FAIL
    elif [ "${miss}" = $# ];           then echo MISSING
    elif [ "${part}" = 1 ] || [ "${miss}" -gt 0 ]; then echo PARTIAL
    else                                    echo ok
    fi
}

# verdict_run_rc <failed> <missing> <unserved> <partial> [allow-missing] — a
# flow run's own exit code from its counts: 1 any FAIL; 2 any MISSING or
# unserved stage (both are owed and not served; --allow-missing waives them,
# n/a never counts); 3 any PARTIAL; else 0.
verdict_run_rc() {
    local failed=$1 missing=$2 unserved=$3 partial=$4 allow=${5:-0}
    if   [ "${failed}" -gt 0 ]; then echo 1
    elif [ "${allow}" = 0 ] && [ $((missing + unserved)) -gt 0 ]; then echo 2
    elif [ "${partial}" -gt 0 ]; then echo 3
    else echo 0
    fi
}
