# Where this checkout's toolchains are — sourced, never run.
#
#   . "${REPO_DIR}/hdl/scripts/toolchains.sh"     # needs REPO_DIR
#
# Sets and exports, each only if the caller has not set it already:
#
#   PYCIRCUIT_ROOT   the pyCircuit 4 checkout (frontend, runtime/verilog, pycc)
#   PYCIRCUIT6_ROOT  the pyCircuit 6 checkout (PTO-ISA: compile, link, emit)
#   OPENROAD_ROOT    the ORFS checkout
#   ORFS_DIR         ${OPENROAD_ROOT}/flow — what make -C and the platform paths read
#   SPIRE_ROOT       the Spire HDL checkout (src/spire, requirements.txt)
#   SPIRE_VENV       Spire's host-local venv: its pinned native-wheel deps, never
#                    Spire itself (hdl/scripts/spire-toolchain.sh says why)
#   SPIRE_PYTHON     ${SPIRE_VENV}/bin/python; run it with PYTHONPATH=${SPIRE_ROOT}/src
#                    (`spire-toolchain.sh python` does that)
#
# A checkout's own `toolchains/<name>` wins when it is populated. A git worktree
# of this repository (scripts/wt.sh new) has its submodules UNinitialised — an
# empty directory each — and cloning ORFS (1.1 GB of ASAP7) and rebuilding pycc
# into every agent's worktree is neither cheap nor useful: the tools are read,
# never written (ORFS works under the design's build root; pnr.sh checks the
# submodule stays clean). So an empty one falls back to the MAIN checkout's —
# the directory the shared git dir belongs to — and the flow's provenance
# records the path and revision it actually used, which is what makes a run
# reproducible when that revision is not the gitlink's.
#
# Not a symlink over the submodule path: git would show the gitlink as a type
# change, and `wt.sh verify` refuses an uncommitted tree.

#
# A flow run's stages see REPO_DIR as the run's frozen copy (scripts/src_copy.sh,
# TODO #156), a git repository of its own whose submodule paths are links into
# the checkout. So the main checkout is found from FLOW_CHECKOUT, the tree the
# copy was taken from, when flow.sh has set it; and a linked toolchain is named
# by where it really is, which is what the run's provenance should record.
_tc_main=""
if _tc_common="$(git -C "${FLOW_CHECKOUT:-${REPO_DIR}}" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)"; then
    _tc_main="$(dirname "${_tc_common}")"
fi

# toolchain_dir <name> — the populated toolchains/<name>, own checkout first.
toolchain_dir() {
    local own="${REPO_DIR}/toolchains/$1"
    [ -L "${own}" ] && own="$(readlink -f "${own}")"
    if [ -n "$(ls -A "${own}" 2>/dev/null)" ]; then
        printf '%s\n' "${own}"
    elif [ -n "${_tc_main}" ] && [ "${_tc_main}" != "${REPO_DIR}" ] \
         && [ -n "$(ls -A "${_tc_main}/toolchains/$1" 2>/dev/null)" ]; then
        printf '%s\n' "${_tc_main}/toolchains/$1"
    else
        printf '%s\n' "${own}"        # unpopulated everywhere: callers say so
    fi
}

PYCIRCUIT_ROOT="${PYCIRCUIT_ROOT:-$(toolchain_dir pycircuit)}"
PYCIRCUIT6_ROOT="${PYCIRCUIT6_ROOT:-$(toolchain_dir pycircuit6)}"
OPENROAD_ROOT="${OPENROAD_ROOT:-$(toolchain_dir openroad)}"
ORFS_DIR="${ORFS_DIR:-${OPENROAD_ROOT}/flow}"
SPIRE_ROOT="${SPIRE_ROOT:-$(toolchain_dir spire)}"
SPIRE_VENV="${SPIRE_VENV:-${XDG_DATA_HOME:-${HOME:-}/.local/share}/verilax/spire-venv}"
SPIRE_PYTHON="${SPIRE_PYTHON:-${SPIRE_VENV}/bin/python}"
export PYCIRCUIT_ROOT PYCIRCUIT6_ROOT OPENROAD_ROOT ORFS_DIR SPIRE_ROOT SPIRE_VENV SPIRE_PYTHON
unset _tc_common

# pycircuit_version <design> — the pyCircuit a design is written in: its
# design.yaml's `rtl.pycircuit:`, 4 when it says nothing (TODO #152). The two
# sit side by side until no design is on 4: each pyc4-only script is kept as
# `<name>-pyc4.*` beside the canonical one, which hands a pyc4 design to it.
pycircuit_version() {
    local v
    v="$("${PYTHON:-python3}" "${REPO_DIR}/scripts/design.py" env "$1" 2>/dev/null \
         | sed -n 's/^DESIGN_PYCIRCUIT=//p')"
    printf '%s\n' "${v:-4}"
}
