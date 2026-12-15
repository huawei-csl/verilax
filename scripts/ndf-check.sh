#!/usr/bin/env bash
#
# The NDF gate: lint against a per-rule budget, plus the coverage report
# VER-COV-001 asks for. This is `scripts/flow.sh`'s `spec` stage (TODO #33).
#
#   scripts/ndf-check.sh                  # gate the default tree (scripts/ndf.py's)
#   scripts/ndf-check.sh --design fir     # gate a sibling tree under designs/
#   scripts/ndf-check.sh --changed <files...>   # gate the trees those files belong to
#   scripts/ndf-check.sh --update         # re-baseline the budget (deliberate act)
#   scripts/ndf-check.sh --no-coverage    # lint only
#   scripts/ndf-check.sh --strict         # any error fails — what flow.sh runs
#
# Writes <the design's build root>/ndf-lint.txt (NDF_LINT_REPORT to move it): the per-rule counts
# against their budget, then EVERY finding grouped by severity and rule, then the
# coverage summary. The flow's figure has always had a node for this report; until
# TODO #33 it was drawn as "no such report", because there wasn't one.
#
# The findings section is what makes this file's own PARTIAL message true. It had
# always said `ndf-lint.txt names each one` of the owed clauses, and the file held
# nothing but counts -- so the one sentence pointing a reader at an answer pointed
# at a file that did not contain it. The console gets the same listing, because the
# flow tees this stage into `spec.log` and a log reading "29 owed" names nothing.
#
# Why a budget and not "must be clean". The linter reports twelve rules and nine
# are non-zero on this tree, so wiring `ndf.py check` in unfiltered would fail
# every run -- a gate that always fails gates nothing, and would be turned off
# within a week. The budget in designs/<design>/ndf-lint-budget.tsv gates *regression*: a
# rule may not exceed its recorded count. The standing debt stays visible and
# countable instead of being hidden behind a disabled check.
#
# A rule below budget is reported, not passed over. TODO #57 took `duplicate-id`
# to zero and nothing recorded it; only a test that happened to pin the old
# behaviour noticed. Tighten the budget in the change that earns it.
#
# --strict refuses ANY error, budget or no budget, and the two callers differ on
# purpose. pre-commit runs the budget: a commit is asked not to make the tree
# worse, which is a gate a person can pass today. scripts/flow.sh runs --strict:
# a flow run is asked whether this tree is sound end to end, and a specification
# with lint errors is not, however well-budgeted those errors are. So `spec` is
# red until the standing errors are decided, and flow.sh treats it as soft-fail
# so the rest of the board still runs.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

REPO_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
. "${REPO_DIR}/hdl/scripts/verdict.sh"   # the 0 / 2 / 42 convention
PYTHON=${PYTHON:-python3}
DESIGN=""
UPDATE=0
STRICT=0
COVERAGE=1
CHANGED=0
FILES=()
while [ $# -gt 0 ]; do
    case "$1" in
        --design)      DESIGN=${2:?--design needs a tree name or path}; shift 2 ;;
        --changed)     CHANGED=1; shift ;;
        --update)      UPDATE=1; shift ;;
        --strict)      STRICT=1; shift ;;
        --no-coverage) COVERAGE=0; shift ;;
        -h|--help)     sed -n '2,35p' "${BASH_SOURCE[0]}" | sed 's/^# \?//'; exit 0 ;;
        -*)            echo "ndf-check: unknown argument $1" >&2; verdict_exit FAIL ;;
        *)             FILES+=("$1"); shift ;;
    esac
done

# --changed: gate the trees the given files belong to, and only those.
#
# This is what pre-commit needs. Its file filter matches `designs/*/ndf/**`, so
# before this an edit to fir's tree ran the gate against another design's — a budget
# with nothing to do with the tree that changed. A shared file (the linter, the
# gate) still means every tree, because a change there can move any of them.
if [ "${CHANGED}" = 1 ]; then
    designs=""
    all=0
    for f in ${FILES[@]+"${FILES[@]}"}; do
        case "${f}" in
            # One branch for a tree and for its budget: both are designs/<name>/…,
            # so the name comes out of the path the same way. While the budget
            # lived in scripts/ this needed a second branch that stripped a
            # filename prefix instead -- two ways to answer one question.
            designs/*/ndf/*|designs/*/ndf-lint-budget.tsv)
                name=${f#designs/}; name=${name%%/*}
                case " ${designs} " in *" ${name} "*) ;; *) designs="${designs} ${name}" ;; esac ;;
            scripts/ndf.py|scripts/ndf-check.sh) all=1 ;;
        esac
    done
    if [ "${all}" = 1 ]; then
        # `ndf.py designs` prints `name<TAB>designs/<name>/ndf`; the loop below wants
        # the names only. Without the cut, `tr` flattened both columns into the word
        # list, so every tree was gated twice -- once by name (fine) and once by path,
        # whose basename is `ndf`, looking for designs/ndf/ndf-lint-budget.tsv, which
        # cannot exist. That made `pre-commit run --all-files` fail on four "no budget"
        # errors whenever the batch happened to include scripts/ndf.py or this file.
        designs=$("${PYTHON}" "${REPO_DIR}/scripts/ndf.py" designs | cut -f1 | tr '\n' ' ')
    fi
    [ -n "${designs// /}" ] || { echo "[ndf-check] no NDF tree affected"; exit 0; }
    rc=0
    for name in ${designs}; do
        printf '\033[36m[ndf-check]\033[0m tree %s\n' "${name}"
        args=(--design "${name}")
        [ "${STRICT}" = 1 ] && args+=(--strict)
        [ "${COVERAGE}" = 0 ] && args+=(--no-coverage)
        bash "${BASH_SOURCE[0]}" "${args[@]}" || rc=1
    done
    exit ${rc}
fi

# One budget per design tree, and one lint report per design build root. A
# sibling tree's counts have nothing to do with this one's -- checking one
# against the other reports every rule as "below budget", which is noise dressed
# as progress -- and a shared report file means whichever design ran last is the
# one the status report quotes.
#
# scripts/design.py owns both names (Design.budget, the build root), and asking
# it rather than re-deriving them here is what keeps one answer in one place.
# There is no longer an exception to ask about, and no longer a name to get
# right: the budget was `scripts/ndf-lint-budget.<design>.tsv` (and, for the
# first tree, unsuffixed until TODO #85). It is designs/<name>/ndf-lint-budget.tsv
# now -- one per design directory, so the filename carries neither a design nor
# the history of one.
#
# The bare invocation is not an exception either. It lints `scripts/ndf.py`'s
# DEFAULT_DESIGN -- read out of that file rather than written again here, so
# the linter and its gate cannot disagree about which tree "no --design" means
# -- and resolves that design through the manifest exactly like a named one.
DEFAULT_DESIGN=$(sed -nE 's/^DEFAULT_DESIGN = "(.*)"$/\1/p' "${REPO_DIR}/scripts/ndf.py" | head -1)
DEFAULT_DESIGN=${DEFAULT_DESIGN:-fir}
DESIGN_BUILD=""
DESIGN_BUDGET=""
_for=$(basename "${DESIGN:-${DEFAULT_DESIGN}}")
if _env=$("${PYTHON}" "${REPO_DIR}/scripts/design.py" env "${_for}" 2>/dev/null); then
    eval "${_env}"
fi
BUDGET=${NDF_LINT_BUDGET:-${REPO_DIR}/${DESIGN_BUDGET:-designs/${_for}/ndf-lint-budget.tsv}}

step() { printf '\033[36m[ndf-check]\033[0m %s\n' "$*"; }
bad()  { printf '\033[31m[ndf-check] %s\033[0m %s\n' "$1" "$2" >&2; }

ndf_args=()
[ -n "${DESIGN}" ] && ndf_args=(--design "${DESIGN}")

cd "${REPO_DIR}"

# `check` exits non-zero whenever it has findings, which is almost always; the
# budget decides pass/fail here, so capture the report rather than trusting $?.
report=$("${PYTHON}" scripts/ndf.py "${ndf_args[@]}" check --all 2>&1) || true
counts=$(printf '%s\n' "${report}" | grep -E '^[a-z-]+: [0-9]+$' || true)

# Per-rule severity, counted from the findings. The `rule: N` summary lines give the
# rule *list* (zero-count rules included, which is what catches a rule with no budget
# line); the severity split has to come from the findings, because one combined
# total lets one kind hide behind another that disappeared in the same change --
# edge-target was 1 error + 13 warnings under a single budget of 14.
#
# Three severities since the owed split: `error` is something written that is wrong,
# `owed` is a clause nobody has written yet. They are budgeted in separate columns
# for the same reason error and warning are, and --strict treats them differently --
# an error refuses the tree, an owed count records how much of it is still to write.
sev=$(printf '%s\n' "${report}" | grep -oE '(error|owed|warning)\[[a-z-]+\]' \
      | sed 's/\[/ /; s/\]//' | awk '{print $2"\t"$1}' | sort | uniq -c \
      | awk '{print $2"\t"$3"\t"$1}' || true)
sev_of() {
    printf '%s\n' "${sev}" | awk -F'\t' -v r="$1" -v k="$2" '$1==r && $2==k {print $3; f=1} END {if(!f) print 0}'
}

# ---- the findings themselves, and why they were ever thrown away -------------
# `ndf.py check --all` produces every finding with its file, line, clause and
# message. This script has always captured all of it in ${report} -- it has to,
# because the severity split is counted out of those lines -- and then printed
# `tail -3` and dropped the rest. So a run reported "29 owed, 44 warning(s)" and
# named not one of the 73, and `ndf-lint.txt`, whose own PARTIAL message promised
# it "names each one", carried per-rule COUNTS and no finding at all.
#
# A count answers how much a tree owes. Only the list answers WHICH clause, in
# which file, at which line -- and that is the whole of what a reader needs in
# order to go and close one. Both consumers get the same rendering from here: the
# console (and so the flow's spec.log) and the report file.

findings_of() {                        # severity -> its finding lines, unindented
    printf '%s\n' "${report}" | sed -n "/: $1\[/{s/^[[:space:]]*//;p;}"
}

rules_of() {                           # severity -> the rules that produced one
    findings_of "$1" | sed -E 's/.*: [a-z]+\[([a-z-]+)\].*/\1/' | sort -u
}

# Grouped severity -> rule -> finding, each rule carrying its own count so a
# reader can see which rule owns the bulk of a number before reading any of it.
# `$2` prefixes every line, which is what lets one renderer serve both the
# console and the file without a second copy of the layout drifting from this one.
emit_findings() {                      # severity, line prefix
    local sev="$1" pre="$2" rule n total
    total=$(findings_of "${sev}" | grep -c . || true)
    [ "${total}" -gt 0 ] || return 0
    printf '%s%s — %s\n' "${pre}" "${sev}" "${total}"
    for rule in $(rules_of "${sev}"); do
        n=$(findings_of "${sev}" | grep -cF "${sev}[${rule}]" || true)
        printf '%s  %s (%s)\n' "${pre}" "${rule}" "${n}"
        findings_of "${sev}" | grep -F "${sev}[${rule}]" | sed "s|^|${pre}    |"
    done
}

if [ -z "${counts}" ]; then
    bad "error" "scripts/ndf.py check produced no per-rule counts — did its output format change?"
    printf '%s\n' "${report}" | tail -20 >&2
    exit 1
fi

printf '%s\n' "${report}" | tail -3

if [ "${UPDATE}" = 1 ]; then
    step "re-baselining ${BUDGET#"${REPO_DIR}/"}"
    tmp=$(mktemp)
    # keep the header comments; rewrite the data lines from this run
    if [ -f "${BUDGET}" ]; then
        grep '^#' "${BUDGET}" > "${tmp}" || true
    else
        printf '# Per-rule finding budget for scripts/ndf-check.sh.\n# rule<TAB>max_errors<TAB>max_owed<TAB>max_warnings<TAB>note\n# See another design'"'"'s ndf-lint-budget.tsv for the rationale, and for what the\n# error/owed split means: an error is something written that is wrong, an owed\n# finding is a clause nobody has written yet.\n# Created by --update for design: %s\n' "${_for}" > "${tmp}"
    fi
    while IFS= read -r line; do
        rule=${line%%:*}
        n=${line##*: }
        # $5, not $4. The row is rule/errors/owed/warnings/note -- the same
        # order the printf below writes and the same one the gate reads at
        # `budget_of` -- so $4 is max_warnings, and a re-baseline used to copy
        # that count into the note column. Every rule's note was replaced by a
        # number, silently, by the one command whose job is to rewrite the file.
        note=$(awk -F'\t' -v r="${rule}" '$1==r {print $5}' "${BUDGET}" 2>/dev/null || true)
        printf '%s\t%s\t%s\t%s\t%s\n' "${rule}" "$(sev_of "${rule}" error)" \
            "$(sev_of "${rule}" owed)" "$(sev_of "${rule}" warning)" "${note}" >> "${tmp}"
    done <<< "${counts}"
    # cat, not mv: mktemp creates 0600 and mv carries that mode onto the
    # budget, so every re-baselined file came out 0600 while the rest of the
    # tree is 0664. Redirecting keeps an existing file's mode and gives a new
    # one the umask's.
    cat "${tmp}" > "${BUDGET}" && rm -f "${tmp}"
    step "budget updated — commit it with the change that earned it"
    exit 0
fi

if [ ! -f "${BUDGET}" ]; then
    bad "error" "no budget for ${_for} at ${BUDGET#"${REPO_DIR}/"}"
    echo "  create it once, deliberately, from a tree you have looked at:" >&2
    echo "    scripts/ndf-check.sh ${DESIGN:+--design ${DESIGN} }--update" >&2
    exit 1
fi

REPORT=${NDF_LINT_REPORT:-${REPO_DIR}/${DESIGN_BUILD:-designs/${_for}/build}/ndf-lint.txt}
mkdir -p "$(dirname "${REPORT}")"
{
    printf '# NDF lint + coverage — %s\n' "${_for}"
    printf '# scripts/ndf-check.sh%s, budget %s\n' \
        "$([ "${STRICT}" = 1 ] && echo ' --strict')" "$(basename "${BUDGET}")"
    if [ "${STRICT}" = 1 ]; then
        printf '# --strict: ANY error fails the gate. Owed findings do NOT -- a clause\n'
        printf '# nobody has written yet is a gap the tree records, not a defect, and the\n'
        printf '# gate reports PARTIAL (exit 2) for a tree whose only findings are owed.\n'
        printf '# The budget still catches owed and warning regressions, and a rule under\n'
        printf '# budget still means tighten it.\n'
    else
        printf '# A rule over budget fails the gate; under budget means tighten it.\n'
    fi
    printf '#\n# rule\terrors\tmax_err\towed\tmax_owed\twarnings\tmax_warn\tverdict\n'
} > "${REPORT}"

over=0
strict_hit=0
owed_total=0
under=0
missing_rule=0
bad_format=0
while IFS= read -r line; do
    rule=${line%%:*}
    n=${line##*: }
    ne=$(sev_of "${rule}" error)
    no=$(sev_of "${rule}" owed)
    nw=$(sev_of "${rule}" warning)
    read -r me mo mw <<< "$(awk -F'\t' -v r="${rule}" '$1==r {print $2, $3, $4; found=1} END {if (!found) print "- - -"}' "${BUDGET}")"

    if [ "${me}" = "-" ]; then
        bad "NEW RULE" "${rule}: ${ne} error(s), ${no} owed, ${nw} warning(s) and no budget line — add one to $(basename "${BUDGET}")"
        printf '%s\t%s\t-\t%s\t-\t%s\t-\tNO BUDGET\n' "${rule}" "${ne}" "${no}" "${nw}" >> "${REPORT}"
        missing_rule=1
        continue
    fi

    # A pre-owed budget line has three columns, not four, so `mw` comes back
    # empty and every comparison below it becomes `[: : integer expression
    # expected` -- printed to stderr while the gate goes on to report PASS. That
    # is the shape of failure this repository refuses (see the markdownlint pin
    # in .pre-commit-config.yaml): a check that did not run must not read as a
    # check that found nothing. Say which file, and name the migration.
    # Each column separately: concatenating them hides the case that actually
    # happens, a three-column line whose note is empty, where the missing column
    # reads as "" and "0"+"0"+"" still looks like a number.
    bad_budget=0
    for col in "${me}" "${mo}" "${mw}"; do
        case "${col}" in ''|*[!0-9]*) bad_budget=1 ;; esac
    done
    if [ "${bad_budget}" = 1 ]; then
        bad "BAD BUDGET" "${rule}: budget line is not three counts (got '${me}' '${mo}' '${mw}') — $(basename "${BUDGET}") predates the owed column"
        echo "    migrate it once, deliberately:" >&2
        echo "      scripts/ndf-check.sh ${DESIGN:+--design ${DESIGN} }--update" >&2
        printf '%s\t%s\t?\t%s\t?\t%s\t?\tBAD BUDGET\n' "${rule}" "${ne}" "${no}" "${nw}" >> "${REPORT}"
        bad_format=1
        continue
    fi

    owed_total=$((owed_total + no))
    v="at budget"
    if [ "${STRICT}" = 1 ] && [ "${ne}" -gt 0 ]; then
        bad "ERROR" "${rule}: ${ne} error(s) — --strict allows none (budget ${me})"
        v="STRICT"; strict_hit=$((strict_hit + ne))
    elif [ "${ne}" -gt "${me}" ]; then
        bad "OVER" "${rule}: ${ne} error(s) > ${me} — an ERROR regression"
        v="OVER err"; over=1
    elif [ "${no}" -gt "${mo}" ]; then
        # A growing owed count is still a regression: the tree owes more than it
        # did. It is not a --strict failure, because nothing here is wrong.
        bad "OVER" "${rule}: ${no} owed > ${mo} — the tree owes more clauses than it did"
        v="OVER owed"; over=1
    elif [ "${nw}" -gt "${mw}" ]; then
        bad "OVER" "${rule}: ${nw} warning(s) > ${mw} — a warning regression"
        v="OVER warn"; over=1
    elif [ "${ne}" -lt "${me}" ] || [ "${no}" -lt "${mo}" ] || [ "${nw}" -lt "${mw}" ]; then
        printf '\033[32m[ndf-check] under\033[0m %s: %s/%s err, %s/%s owed, %s/%s warn — tighten the budget in this change\n' \
            "${rule}" "${ne}" "${me}" "${no}" "${mo}" "${nw}" "${mw}"
        v="under"; under=1
    fi
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "${rule}" "${ne}" "${me}" "${no}" "${mo}" "${nw}" "${mw}" "${v}" >> "${REPORT}"
done <<< "${counts}"

# Every finding, to the console and to the report -- the console because the
# flow tees this stage into `spec.log` and a log that says "29 owed" without
# naming one sends its reader back to a tool they have to know to re-run, the
# report because its own PARTIAL message has always claimed it "names each one".
if [ -n "$(findings_of error)$(findings_of owed)$(findings_of warning)" ]; then
    step "findings — every one, by severity then rule"
    for _sev in error owed warning; do
        emit_findings "${_sev}" "  "
    done
fi
{
    printf '\n# findings — every one this run produced, by severity then rule.\n'
    printf '# error   something the tree says that is wrong\n'
    printf '# owed    a clause nobody has written yet -- a gap the tree records, not a defect\n'
    printf '# warning within budget and worth tightening\n'
    printf '#\n'
    for _sev in error owed warning; do
        emit_findings "${_sev}" ""
    done
} >> "${REPORT}"

if [ "${COVERAGE}" = 1 ]; then
    step "coverage (VER-COV-001)"
    cov=$("${PYTHON}" scripts/ndf.py "${ndf_args[@]}" coverage 2>&1 || true)
    printf '%s\n' "${cov}" | tail -8
    {
        printf '\n# coverage — VER-COV-001\n'
        printf '%s\n' "${cov}" | sed 's/^/# /'
    } >> "${REPORT}"
fi

step "report  ${REPORT#"${REPO_DIR}/"}"

if [ "${strict_hit}" -gt 0 ]; then
    bad "FAIL" "${strict_hit} lint error(s) — --strict allows none; fix them or drop --strict to gate on the budget"
    exit 1
fi

# A budget this script cannot read is not a verdict about the tree, and must not
# be reported as one: the findings above were counted correctly and simply have
# nothing to be measured against.
if [ "${bad_format}" = 1 ]; then
    bad "FAIL" "$(basename "${BUDGET}") could not be read — the gate did not run, and this is NOT a finding about the NDF"
    exit 1
fi

if [ "${over}" = 1 ] || [ "${missing_rule}" = 1 ]; then
    bad "FAIL" "lint budget exceeded — fix the findings, or justify the new number in the commit"
    exit 1
fi

# Nothing is wrong and something is unwritten: PARTIAL, exit 2. This is the
# distinction the gate exists to keep -- an OWED finding is a clause the tree
# does not have yet, and reporting it as an error told a reader the specification
# was broken when what it was, was incomplete. scripts/flow.sh maps exit 2 to
# PARTIAL for this stage exactly as it does for lec, pnr and signoff, and the
# figure draws the ndf-lint.txt box amber rather than red.
#
# Only under --strict. The pre-commit caller asks "did this change make the tree
# worse", and the answer for a tree that owes the same clauses it owed yesterday
# is no -- turning that into a non-zero exit would fail every commit.
if [ "${STRICT}" = 1 ] && [ "${owed_total}" -gt 0 ]; then
    printf '\033[33m[ndf-check] PARTIAL\033[0m %s clause(s) owed, 0 errors — the tree is sound as far as it goes\n' "${owed_total}"
    step "         owed = a clause nobody has written yet, not a defect; ${REPORT#"${REPO_DIR}/"} names each one"
    verdict_exit PARTIAL
fi

if [ "${under}" = 1 ]; then
    step "PASS — and at least one rule is below budget; see 'under' above"
else
    step "PASS — every rule within budget"
fi
}; exit
