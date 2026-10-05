#!/usr/bin/env bash
#
# The ASAP7 behavioural cell models a gate-level simulation needs, for the
# threshold flavour a design actually built at. Sourced, not executed.
#
#   . hdl/scripts/asap7-cells.sh
#   asap7_cell_models "${REPO_DIR}" "${DERIVE_DIR}" "${DESIGN_VT}" || exit 1
#   verilator ... "${ASAP7_CELL_V[@]}"
#
# Sets ASAP7_CELL_V (array of .v paths) and ASAP7_VT_TAG (R / L / SL).
#
# ONE OWNER, because two of them drift. `conform.sh` drives the mapped and
# routed netlists against the oracle and `power.sh` drives the routed netlist to
# get switching activity; both need the same models of the same cells, and
# D-0008's argument against writing a gate-level setup down twice applies to
# this as much as to the verilator flags it was written about.
#
# ── WHY MODELS ARE DERIVED AT ALL ─────────────────────────────────────────
# ASAP7 publishes behavioural Verilog for RVT ALONE -- the stdcell README says
# the files are unmodified upstream, plus ORFS's own dff.v/empty.v. A design
# whose `vt:` is LVT or SLVT maps to cells named `..._ASAP7_75t_L` / `_SL`, and
# a simulator then cannot find a module for any of them: verilator fails at
# elaboration with MODMISSING, having measured nothing.
#
# The models are derived rather than sourced, and what makes that sound is that
# the threshold flavour changes TIMING AND POWER ONLY. Checked against the
# platform's own liberty rather than assumed: RVT and SLVT declare the same 169
# cells and the same 956 pin facts -- every pin direction and every boolean
# `function` attribute identical across the flavours, differing only in the VT
# suffix on the cell name. A verilator run is zero-delay and functional, so it
# reads exactly the part that does not vary; a POWER run reads the liberty for
# the part that does, which is why power.sh annotates activity onto the real
# library rather than onto these.
#
# `_ASAP7_75t_R` is the only VT suffix anywhere in the four model files, so one
# global rename produces the whole set. Derived copies land in the caller's own
# build root and never in the vendored submodule (pnr.sh's rule, TODO #15).

# asap7_cell_models <repo-dir> <derive-dir> <vt>
#
# <vt> is RVT / LVT / SLVT, or empty for the platform default (RVT).
asap7_cell_models() {
    local repo="$1" derive="$2" vt="${3:-RVT}"
    local cells="${ORFS_DIR:-${repo}/toolchains/openroad/flow}/platforms/asap7/verilog/stdcell"

    local -a base=(
        "${cells}/asap7sc7p5t_AO_RVT_TT_201020.v"
        "${cells}/asap7sc7p5t_INVBUF_RVT_TT_201020.v"
        "${cells}/asap7sc7p5t_OA_RVT_TT_201020.v"
        "${cells}/asap7sc7p5t_SIMPLE_RVT_TT_201020.v"
        "${cells}/dff.v"
        "${cells}/empty.v"
    )

    local v
    for v in "${base[@]}"; do
        [ -f "$v" ] || {
            printf 'asap7_cell_models: cell model missing: %s\n' "${v#"${repo}/"}" >&2
            printf '  the ASAP7 platform is not populated\n' >&2
            return 1
        }
    done

    case "${vt}" in
        RVT|"") ASAP7_VT_TAG=R ;;
        LVT)    ASAP7_VT_TAG=L ;;
        SLVT)   ASAP7_VT_TAG=SL ;;
        *)      printf 'asap7_cell_models: vt %s is not RVT, LVT or SLVT\n' "${vt}" >&2
                return 1 ;;
    esac

    if [ "${ASAP7_VT_TAG}" = R ]; then
        ASAP7_CELL_V=("${base[@]}")
        return 0
    fi

    mkdir -p "${derive}"
    local out
    ASAP7_CELL_V=()
    for v in "${base[@]}"; do
        out="${derive}/$(basename "${v%.v}")_as_${ASAP7_VT_TAG}.v"
        # Only when the source is newer, so a rebuild does not re-derive six
        # files on every leg of every run.
        if [ ! -f "${out}" ] || [ "$v" -nt "${out}" ]; then
            {
                printf '// DERIVED by hdl/scripts/asap7-cells.sh from %s.\n' "${v#"${repo}/"}"
                printf '// ASAP7 ships behavioural Verilog for RVT only; %s is the same\n' "${vt}"
                printf '// function under a different threshold, so this is that file with\n'
                printf '// _ASAP7_75t_R renamed to _ASAP7_75t_%s. Do not edit; do not commit.\n' "${ASAP7_VT_TAG}"
                sed "s/_ASAP7_75t_R\b/_ASAP7_75t_${ASAP7_VT_TAG}/g" "$v"
            } > "${out}"
        fi
        ASAP7_CELL_V+=("${out}")
    done
    return 0
}
