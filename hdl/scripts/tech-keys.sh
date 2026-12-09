# The technology a stage mapped, timed or measured against, as key<TAB>value rows
# for its own record (synth/area.txt, pnr/pnr.txt, power/power.txt). Sourced,
# never run.
#
#   . "${HERE}/tech-keys.sh"
#   tech_keys <vt> <corner> <orfs-corner> <liberty>...     # rows on stdout
#   liberty_pvt <liberty>                                   # "0.7 25 PVT_0P7V_25C"
#
# ONE WRITER, because three stages state the same facts and a report compares
# them: if synth called the corner TT and pnr called it TC, the report could not
# tell a mismatch from a spelling. `corner` is the liberty's name for it (TT, FF,
# SS) in every record, `orfs_corner` ORFS's (TC, BC, WC).
#
# The voltage and temperature are read out of the LIBERTY, not out of ORFS's
# platform config: the cells were characterised at the library's own nominal
# conditions, and that is what every number timed or powered against it means.
# The two do not agree on ASAP7 as ORFS vendors it -- its config.mk has
# TC_TEMPERATURE = 0C and BC_TEMPERATURE = 25C, while the TT liberty says 25 C
# and the FF one 0 C. pnr.sh and signoff.sh therefore hand ORFS the liberty's
# figures (orfs_temperature_args, below), and pnr.sh still records the value
# ORFS resolved as `orfs_temperature`, beside this one: a run from before the
# override says 0C there, and the report flags it.

# liberty_pvt <liberty> — "<volts> <celsius> <operating-conditions>", from the
# library's nom_voltage, nom_temperature and default_operating_conditions. A
# missing file or field prints `?` in its place; .lib.gz is read as well.
liberty_pvt() {
    local f="$1"
    [ -f "${f}" ] || [ -f "${f}.gz" ] || { printf '? ? ?\n'; return 0; }
    [ -f "${f}" ] || f="${f}.gz"
    { gzip -cdf "${f}" 2>/dev/null || true; } | awk '
        /nom_voltage[ \t]*:/          { v = $0; sub(/.*:[ \t]*/, "", v); sub(/[ \t;]*$/, "", v) }
        /nom_temperature[ \t]*:/      { t = $0; sub(/.*:[ \t]*/, "", t); sub(/[ \t;]*$/, "", t) }
        /default_operating_conditions[ \t]*:/ {
            o = $0; sub(/.*:[ \t]*/, "", o); sub(/[ \t;]*$/, "", o) }
        v != "" && t != "" && o != "" { exit }
        END { printf "%s %s %s\n", (v == "" ? "?" : v), (t == "" ? "?" : t), (o == "" ? "?" : o) }'
}

# tech_keys <vt> <corner> <orfs-corner> <liberty>...
#   platform, cell library and track height, the Vt flavour, the corner in both
#   spellings, the library's voltage and temperature, and the liberty files by
#   name (space-separated; paths say where this host keeps them, names say
#   which characterisation was read).
tech_keys() {
    local vt="$1" corner="$2" orfs="$3"
    shift 3
    local pvt names="" l
    pvt=$(liberty_pvt "$1")
    for l in "$@"; do names="${names:+${names} }$(basename "${l}")"; done
    printf 'platform\tasap7\n'
    printf 'cell_library\tasap7sc7p5t\n'
    printf 'cell_tracks\t7.5\n'
    printf 'vt\t%s\n' "${vt}"
    printf 'corner\t%s\n' "${corner}"
    printf 'orfs_corner\t%s\n' "${orfs}"
    printf 'voltage_v\t%s\n' "$(printf '%s' "${pvt}" | cut -d' ' -f1)"
    printf 'temperature_c\t%s\n' "$(printf '%s' "${pvt}" | cut -d' ' -f2)"
    printf 'operating_conditions\t%s\n' "$(printf '%s' "${pvt}" | cut -d' ' -f3)"
    printf 'liberty\t%s\n' "${names}"
}

# orfs_corner_of <TT|FF|SS> — the liberty's corner name in ORFS's spelling.
orfs_corner_of() {
    case "$1" in TT) printf 'TC' ;; FF) printf 'BC' ;; SS) printf 'WC' ;; *) printf '%s' "$1" ;; esac
}

# orfs_temperature_args <asap7-platform-dir> — `TC_TEMPERATURE=25C` and its BC
# and WC siblings, one make command-line argument per line, each read out of
# that corner's RVT liberty (nom_temperature). A corner whose liberty cannot be
# read prints nothing, and ORFS keeps its own figure for it.
#
# WHY. toolchains/openroad/flow/platforms/asap7/config.mk (ORFS, unchanged
# upstream as of 2026-12) sets BC_TEMPERATURE = 25C and TC_TEMPERATURE = 0C:
# swapped, against asap7sc7p5t_*_TT_* (PVT_0P7V_25C) and *_FF_* (0.77 V, 0 C).
# ORFS derives TEMPERATURE = $($(CORNER)_TEMPERATURE) from them. At the pinned
# ORFS no flow script, platform script or OpenROAD step reads TEMPERATURE or
# the per-corner variables -- the corner's liberty files carry the conditions
# the cells were timed and powered at -- so the swap mislabels a corner and
# changes no figure. It is corrected here, on the command line (which beats
# config.mk's `export ... =` and survives UNSET_AND_MAKE as COMMAND_LINE_ARGS),
# not in the submodule, so any ORFS step that starts reading it reads the
# right value. docs/ndf-harness D-0032.
orfs_temperature_args() {
    local dir="$1/lib/NLDM" c f t
    for c in TT FF SS; do
        f=$(ls "${dir}"/asap7sc7p5t_SIMPLE_RVT_"${c}"_nldm_*.lib* 2>/dev/null | head -1 || true)
        [ -n "${f}" ] || continue
        t=$(liberty_pvt "${f}" | cut -d' ' -f2)
        case "${t}" in ''|'?') continue ;; esac
        printf '%s_TEMPERATURE=%sC\n' "$(orfs_corner_of "${c}")" "$(awk -v t="${t}" 'BEGIN { printf "%g", t }')"
    done
}

# orfs_vt_source <orfs-flow-dir> <config.mk> <work-home> <repo-dir> [make-arg]...
#   -> the `vt_from` row: which file gave ASAP7_USE_VT its value.
# The resolved value cannot say: ORFS fills ASAP7_USE_VT from its own
# variables.yaml default (scripts/variables.mk), so it is never empty, and a
# config that names no flavour used to read as one that did. make's database
# (-p) records above each variable where its last assignment came from -- a
# file and line, `environment` or `command line` -- which is the answer.
orfs_vt_source() {
    local orfs=$1 config=$2 work=$3 repo=$4 src f
    shift 4
    src=$(make -C "${orfs}" DESIGN_CONFIG="${config}" WORK_HOME="${work}" "$@" \
              -p --eval='print-nothing: ; @:' print-nothing -s 2>/dev/null \
          | awk '/^# /{c=$0; next} /^(export )?ASAP7_USE_VT :?= /{print c; exit}' || true)
    case "${src}" in
        "# makefile (from '"*)
            f=${src#"# makefile (from '"}; f=${f%"', line "*}
            case "${f}" in
                "${orfs}"/*) echo "platform default (ASAP7_USE_VT unset in ${config#"${repo}/"})" ;;
                *)           echo "ASAP7_USE_VT in ${f#"${repo}/"}" ;;
            esac ;;
        "# environment"*)  echo "ASAP7_USE_VT from the environment" ;;
        "# command line"*) echo "ASAP7_USE_VT on the make command line" ;;
        *)                 echo "not recorded (make did not report ASAP7_USE_VT)" ;;
    esac
}
