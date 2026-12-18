#!/usr/bin/env bash
#
# What this host has that the hooks, the gates, the tests and the flow need:
# every tool scripts/doctor.tsv declares, found or not, its version against the
# expected one, and what is skipped or refused without it.
#
#   scripts/doctor.sh               # the table, what each gap costs, a verdict
#   scripts/doctor.sh --tsv         # tool need verdict version expect where without
#   scripts/doctor.sh --slurm-job   # as a cluster job sees the host: scripts/slurm/
#                                   # cluster.env's conda env and PATH_EXTRA first,
#                                   # the way scripts/slurm/batch.sh sets them
#                                   # (a --chroot job brings its own tools: not this)
#
# DOCTOR_TABLE and DOCTOR_LOCAL_ENV replace scripts/doctor.tsv and hdl/scripts/local.env
# (its tests use them).
#
# Verdicts, one per tool:
#
#   ok        found, and its version is the expected one or above the floor
#   differs   found, not the reference host's version (`=` in the table)
#   old       found, below the floor (`>=`)
#   unread    found, but it printed no version to compare
#   env-only  a hooks, verify or tests tool found only through hdl/scripts/local.env,
#             which pytest and the hooks do not read: export it, or put it on PATH
#   fails     a `run:` probe (a toolchain's own `check`) refused; its last line says why
#   missing   not found
#
# Exit 0 when every hooks and verify row is ok or differs; 1 when one is not, so
# this host cannot commit or cannot run `scripts/wt.sh verify`; 2 on a usage error.
# A tests row that is not ok is a test that skips here, so a green suite on this
# host claims less than on the reference one: the verdict line names each.
#
# WHY. gitleaks, trufflehog, Verilator, KLayout, ORFS's Yosys and OpenROAD, eqy,
# slang, bsc... were declared nowhere a new host could check, so "verify is green"
# on two hosts did not mean the same thing. hdl/scripts/tool-versions.sh records
# what a flow run used; this says, before anything runs, what a host lacks.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (scripts/tests/test_parse_whole.py).

set -uo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_DIR="${REPO_DIR:-$(cd "${HERE}/.." && pwd)}"
TABLE="${DOCTOR_TABLE:-${HERE}/doctor.tsv}"
LOCAL_ENV="${DOCTOR_LOCAL_ENV:-${REPO_DIR}/hdl/scripts/local.env}"

TSV=0 SLURM=0
while [ $# -gt 0 ]; do
    case "$1" in
        --tsv) TSV=1; shift ;;
        --slurm-job) SLURM=1; shift ;;
        -h|--help) awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"; exit 0 ;;
        *) printf 'doctor.sh: unknown argument %s\n' "$1" >&2; exit 2 ;;
    esac
done
[ -f "${TABLE}" ] || { printf 'doctor.sh: no table at %s\n' "${TABLE}" >&2; exit 2; }
cd "${REPO_DIR}" || exit 2

if [ "${SLURM}" = 1 ]; then
    [ -f scripts/slurm/cluster.env ] || {
        printf 'doctor.sh: --slurm-job needs scripts/slurm/cluster.env (see its .example)\n' >&2; exit 2; }
    . scripts/slurm/cluster.env
    set +u
    if [ -n "${SLURM_CONDA:-}" ] && [ -f "${SLURM_CONDA}/../../etc/profile.d/conda.sh" ]; then
        . "${SLURM_CONDA}/../../etc/profile.d/conda.sh"
        conda activate "${SLURM_CONDA}" 2>/dev/null || export PATH="${SLURM_CONDA}/bin:${PATH}"
    elif [ -n "${SLURM_CONDA:-}" ]; then
        export PATH="${SLURM_CONDA}/bin:${PATH}"
    fi
    set -u
    [ -n "${SLURM_PATH_EXTRA:-}" ] && export PATH="${SLURM_PATH_EXTRA}:${PATH}"
fi

# The repository's own toolchain resolution (ORFS_DIR, PYCIRCUIT_ROOT, ...) holds in
# both contexts: it is this checkout's layout, not the host's environment.
. "${REPO_DIR}/hdl/scripts/toolchains.sh"

# The Python pytest and the gates run: wt.sh verify's choice.
BARE_PY=python3; [ -x "${REPO_DIR}/.venv/bin/python" ] && BARE_PY="${REPO_DIR}/.venv/bin/python"

# ---- probing ----------------------------------------------------------------------

# load_env — the flow's context: local.env sourced, its assignments exported so a
# `run:` probe's child sees them as the stage scripts (which source it) do.
load_env() {
    if [ -f "${LOCAL_ENV}" ]; then set -a; set +u; . "${LOCAL_ENV}"; set -u; set +a; fi
    PY="${PYTHON:-python3}"
}

expand() { local __v; set +u; eval "__v=\"$1\""; set -u; printf '%s' "${__v}"; }

# first_line <cmd...> — the first line it prints that carries a dotted number, else
# the first with a digit, else the first non-blank one; bounded in time. Not simply
# the first line: llvm-objcopy leads with a banner, and Verilator's perl with a
# locale warning when the host lacks the user's locale.
first_line() {
    local all
    all=$({ timeout 30 "$@" </dev/null 2>&1 || true; } | tr -d '\r' \
        | sed -n '/[^[:space:]]/{s/^[[:space:]]*//;s/[[:space:]]*$//;p;}' | head -20)
    { grep -m1 -E '[0-9]+\.[0-9]+' <<<"${all}" || grep -m1 '[0-9]' <<<"${all}" \
        || head -1 <<<"${all}"; } 2>/dev/null
}

strip_ansi() { sed 's/\x1b\[[0-9;]*m//g'; }

# probe <find> <version> — one line: found|missing|fails, the version line, and where it
# was found or why not; separated
# by US (\x1f), since `read` would fold a run of tabs and lose an empty field.
probe() {
    local spec="$1" vargs="$2" kind arg alt c path="" line="" out rc mod dist
    local -a alts va=()
    kind="${spec%%:*}"; arg="${spec#*:}"
    [ "${vargs}" = - ] || [ "${vargs}" = out ] || read -r -a va <<<"${vargs}"
    case "${kind}" in
        bin)
            IFS='|' read -r -a alts <<<"${arg}"
            for alt in "${alts[@]}"; do
                c=$(expand "${alt}")
                [ -n "${c}" ] || continue
                case "${c}" in
                    */*) [ -x "${c}" ] && [ ! -d "${c}" ] && path="${c}" ;;
                    *)   path=$(command -v "${c}" 2>/dev/null || true) ;;
                esac
                [ -n "${path}" ] && break
            done
            if [ -z "${path}" ]; then
                c=$(expand "${alts[0]}")
                case "${c}" in */*) c="no ${c}" ;; *) c="no ${c} on PATH" ;; esac
                printf 'missing\x1f\x1f%s\n' "${c}"; return
            fi
            [ ${#va[@]} -gt 0 ] && line=$(first_line "${path}" "${va[@]}")
            printf 'found\x1f%s\x1f%s\n' "${line}" "${path}" ;;
        py)
            mod="${arg%%=*}"; dist="${arg#*=}"
            out=$(timeout 60 "${PY}" -c '
import importlib, sys
importlib.import_module(sys.argv[1])
try:
    import importlib.metadata as m
    print(m.version(sys.argv[2]))
except Exception:
    print("installed")' "${mod}" "${dist}" 2>/dev/null </dev/null)
            if [ $? -eq 0 ]; then printf 'found\x1f%s\x1f%s\n' "${out}" "${PY}"
            else printf 'missing\x1f\x1f%s cannot import %s\n' "${PY}" "${mod}"; fi ;;
        path)
            c=$(expand "${arg}")
            if [ -e "${c}" ]; then printf 'found\x1f\x1f%s\n' "${c}"; else printf 'missing\x1f\x1fno %s\n' "${c}"; fi ;;
        run)
            out=$(timeout 120 bash -c "${arg}" </dev/null 2>&1); rc=$?
            out=$(printf '%s\n' "${out}" | strip_ansi | tr -d '\r' \
                | sed -n '/[^[:space:]]/{s/^[[:space:]]*//;s/[[:space:]]*$//;p;}')
            if [ "${rc}" -ne 0 ]; then
                # why: its first line that says error, else its last
                c=$(printf '%s\n' "${out}" | grep -m1 -i error || printf '%s\n' "${out}" | tail -1)
                printf 'fails\x1f\x1f%s\n' "$(printf '%s' "${c}" | cut -c1-160)"; return
            fi
            line=$(printf '%s\n' "${out}" | head -1)
            if [ ${#va[@]} -gt 0 ]; then
                path="${line}"; line=$(first_line "${path}" "${va[@]}")
                printf 'found\x1f%s\x1f%s\n' "${line}" "${path}"
            else
                printf 'found\x1f%s\x1f-\n' "${line}"
            fi ;;
        *)  printf 'missing\x1f\x1fdoctor.tsv: unknown find kind %s\n' "${kind}" ;;
    esac
}

# in_ctx bare|flow <find> <version> — probe as pytest and the hooks see the host,
# or as a flow stage does.
in_ctx() {
    ( if [ "$1" = flow ]; then load_env; else PY="${BARE_PY}"; fi
      probe "$2" "$3" )
}

# vnum <text> — the version number in a line: the first dotted one, else a bare integer.
vnum() {
    local v
    v=$(grep -oE '[0-9]+(\.[0-9]+)+' <<<"$1" | head -1)
    [ -n "${v}" ] || v=$(grep -oE '[0-9]+' <<<"$1" | head -1)
    printf '%s' "${v}"
}

# judge <expect> <version line> — ok | differs | old | unread
judge() {
    local want="$1" line="$2" w v
    [ "${want}" = - ] && { echo ok; return; }
    [ -n "${line}" ] || { echo unread; return; }
    case "${want}" in
        '>='*) w="${want#>=}"; v=$(vnum "${line}")
               [ -n "${v}" ] || { echo unread; return; }
               if printf '%s\n%s\n' "${w}" "${v}" | sort -V -C; then echo ok; else echo old; fi ;;
        '='*)  w="${want#=}"
               if [[ "${w}" =~ ^[0-9]+(\.[0-9]+)*$ ]]; then
                   v=$(vnum "${line}")
                   [ -n "${v}" ] || { echo unread; return; }
                   [ "${v}" = "${w}" ] && echo ok || echo differs
               else
                   [[ "${line}" == *"${w}"* ]] && echo ok || echo differs
               fi ;;
        *) echo unread ;;
    esac
}

# ---- the table --------------------------------------------------------------------

declare -a T_TOOL=() T_NEED=() T_VERDICT=() T_VER=() T_EXPECT=() T_WHERE=() T_WITHOUT=()
header_seen=0
while IFS=$'\t' read -r tool need find vargs expect without; do
    case "${tool}" in ''|'#'*) continue ;; esac
    [ "${header_seen}" = 0 ] && { header_seen=1; continue; }
    ctx=bare; [ "${need}" = flow ] && ctx=flow
    IFS=$'\x1f' read -r status line where < <(in_ctx "${ctx}" "${find}" "${vargs}")
    if [ "${status}" = found ]; then
        verdict=$(judge "${expect}" "${line}")
        [ "${find%%:*}" = py ] && [ "${line}" = installed ] && [ "${expect}" != - ] && verdict=unread
    elif [ "${ctx}" = bare ] && [ -f "${LOCAL_ENV}" ] \
         && IFS=$'\x1f' read -r s2 l2 w2 < <(in_ctx flow "${find}" "${vargs}") && [ "${s2}" = found ]; then
        verdict=env-only; line="${l2}"; where="${w2#-}"; where="${where:+${where} }(local.env)"
    else
        verdict="${status}"
    fi
    T_TOOL+=("${tool}"); T_NEED+=("${need}"); T_VERDICT+=("${verdict}")
    T_VER+=("${line}"); T_EXPECT+=("${expect}"); T_WHERE+=("${where}"); T_WITHOUT+=("${without}")
done < "${TABLE}"

n=${#T_TOOL[@]}
if [ "${TSV}" = 1 ]; then
    printf 'tool\tneed\tverdict\tversion\texpect\twhere\twithout\n'
    for ((i = 0; i < n; i++)); do
        printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "${T_TOOL[$i]}" "${T_NEED[$i]}" "${T_VERDICT[$i]}" \
            "${T_VER[$i]:--}" "${T_EXPECT[$i]}" "${T_WHERE[$i]:--}" "${T_WITHOUT[$i]}"
    done
else
    rev=$(git -C "${REPO_DIR}" rev-parse --short=8 HEAD 2>/dev/null || echo "no git")
    printf 'doctor: %s, %s @ %s, local.env %s%s, %s\n\n' "$(hostname -s 2>/dev/null || hostname)" \
        "${REPO_DIR}" "${rev}" "$([ -f "${LOCAL_ENV}" ] && echo present || echo absent)" \
        "$([ "${SLURM}" = 1 ] && echo ', as a cluster job')" "$(date '+%Y-%m-%d %H:%M')"
    printf '%-9s %-23s %-7s %-34s %s\n' verdict tool need found expected
    for ((i = 0; i < n; i++)); do
        ver="${T_VER[$i]}"; [ -n "${ver}" ] || ver="${T_WHERE[$i]}"
        case "${T_VERDICT[$i]}" in missing|fails) ver=- ;; esac
        [ ${#ver} -gt 34 ] && ver="${ver:0:33}…"
        printf '%-9s %-23s %-7s %-34s %s\n' "${T_VERDICT[$i]}" "${T_TOOL[$i]}" "${T_NEED[$i]}" \
            "${ver}" "${T_EXPECT[$i]}"
    done
    gaps=0
    for ((i = 0; i < n; i++)); do
        [ "${T_VERDICT[$i]}" = ok ] && continue
        [ "${gaps}" = 0 ] && printf '\nwhat each gap costs:\n'
        gaps=1
        printf '  %s (%s): %s\n' "${T_TOOL[$i]}" "${T_VERDICT[$i]}" "${T_WITHOUT[$i]}"
        w="${T_WHERE[$i]}"; [ "${w}" = - ] && w=""
        if [ "${T_VERDICT[$i]}" = missing ] || [ "${T_VERDICT[$i]}" = fails ]; then
            [ -n "${w}" ] && printf '      %s\n' "${w}"
        else
            sep=", "; [ "${w#(}" != "${w}" ] && sep=" "
            ver="${T_VER[$i]}"; [ ${#ver} -gt 80 ] && ver="${ver:0:79}…"
            printf '      found: %s\n' "${ver:+${ver}${w:+${sep}}}${w}"
        fi
    done
fi

# ---- the verdict --------------------------------------------------------------------
rc=0 summary=""
for g in hooks verify tests flow; do
    bad=""; total=0
    for ((i = 0; i < n; i++)); do
        [ "${T_NEED[$i]}" = "${g}" ] || continue
        total=$((total + 1))
        v="${T_VERDICT[$i]}"
        [ "${v}" = ok ] && continue
        bad="${bad:+${bad}, }${T_TOOL[$i]} ${v}"
        case "${g}:${v}" in hooks:differs|verify:differs) ;; hooks:*|verify:*) rc=1 ;; esac
    done
    summary="${summary:+${summary} · }${g}: ${bad:-ok (${total})}"
done
if [ "${TSV}" = 0 ]; then
    printf '\nverdict: %s\n' "${summary}"
    if [ "${rc}" = 1 ]; then
        printf 'this host cannot commit or cannot run scripts/wt.sh verify as the reference host does\n'
    fi
fi
exit "${rc}"
}; exit
