#!/usr/bin/env bash
#
# Build this repository's checkout on the cluster from nothing. Idempotent:
# every step checks before it acts, so rerunning it is how you repair a cluster
# that has drifted, not just how you create one.
#
#   scripts/slurm/setup.sh              # everything below, in order
#   scripts/slurm/setup.sh --check      # report what exists, change nothing
#   scripts/slurm/setup.sh --env-only   # just the conda environment
#
# What it puts there, and why each piece cannot come from somewhere else:
#
#   1. ~/projects/verilax, a git repo seeded by push over SSH.
#      this repository's remote is not reachable from the cluster and the cluster holds no GitHub
#      credential, deliberately -- see the note in sync.sh.
#   2. The five submodules, cloned by the cluster from their own public GitHub
#      URLs. toolchains/openroad is 1.1 GB of ASAP7 and is what synth reads its
#      liberty from; without it hdl/scripts/synth.sh stops with a clear error.
#   3. A conda env on /storage (the compute nodes mount it; the cluster's /home
#      they do not) carrying python 3.13 + click, pyyaml, pytest, pre-commit and
#      the tools the flow shells out to: yosys, verilator, cmake, ninja, pandoc.
#   4. The prebuilt pyCircuit, rsynced. It links libLLVM.so.22.1 and there is no
#      MLIR prefix on the cluster to rebuild it from; the binary needs at most
#      GLIBC_2.34 and bundles its own libstdc++, so the local build runs on the
#      cluster's older Ubuntu unchanged.
#   5. hdl/scripts/local.env, WRITTEN not copied. It is per-host by definition:
#      the local one points PYTHON at a repo .venv and YOSYS_EXE/OPENROAD_EXE at
#      builds in a sibling project that do not exist on the cluster.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${HERE}/../.." && pwd)"
cd "${REPO_DIR}"
. "${HERE}/cluster.env"

die()  { printf '\033[31m[setup] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[setup]\033[0m %s\n' "$*"; }
ok()   { printf '\033[32m[setup]  ok\033[0m %s\n' "$*"; }
bad()  { printf '\033[31m[setup] gap\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[setup] warn:\033[0m %s\n' "$*" >&2; }

usage() { awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"; }

MODE=all
while [ $# -gt 0 ]; do
    case "$1" in
        --check)     MODE=check;    shift ;;
        --env-only)  MODE=env;      shift ;;
        -h|--help)   usage; exit 0 ;;
        *) die "unknown argument: $1 (see --help)" ;;
    esac
done

R() { ssh -o BatchMode=yes "${SLURM_HOST}" "$@"; }
RD() { ssh -o BatchMode=yes "${SLURM_HOST}" "cd ${SLURM_DIR} && $*"; }

# Which of PY_MODULES the cluster env cannot import, by IMPORT name. Defined
# once with three callers -- the top-up test, the pip leg and the report --
# because three copies of a module list is how a report comes to disagree with
# the installer that was supposed to satisfy it.
py_absent() {
    local out
    # `?` on PY_MODULES, not `:-`: an unset list must be a crash here and not an
    # empty answer, because an empty answer from this function is indistinguishable
    # from "nothing is missing".
    out="$(R "${SLURM_CONDA}/bin/python -c \"
import importlib.util, sys
print(' '.join(m for m in sys.argv[1:] if importlib.util.find_spec(m) is None))
\" ${PY_MODULES?PY_MODULES must be set before py_absent is called}" 2>/dev/null)" || {
        printf '<probe failed>'
        return 1
    }
    printf '%s' "${out}"
}

# --------------------------------------------------------------------- check
# One report, run either standalone or as this script's final verification.
# IMPORT names, which is what a generator actually asks for and therefore the
# only list worth checking. It spans both installers on purpose: a module is
# present or it is not, and which tool put it there is not the question `soc`
# asks.
#
# Declared HERE, above report(), and not beside PIP_PKGS where it is installed
# from: --check returns before the install section ever runs, so a declaration
# down there left py_absent reading an unset variable and printing nothing --
# which report() then read as every module being present. A false green about a
# missing prerequisite is the exact failure this file exists to catch.
PY_MODULES="hjson mako tabulate semantic_version mistletoe yaml systemrdl peakrdl_systemrdl Crypto"

report() {
    local rc=0
    R "test -d ${SLURM_DIR}/.git" 2>/dev/null \
        && ok "repo        ${SLURM_HOST}:${SLURM_DIR}" \
        || { bad "repo        no git repo at ${SLURM_HOST}:${SLURM_DIR}"; rc=1; }

    local subs
    # A submodule on SLURM_SKIP_SUBMODULES is absent BY DECISION, not by failure,
    # and the two must not print the same way: one is an item of work and the
    # other is the tooling doing what it was told: a submodule whose remote needs a
    # credential the cluster must never be given is skipped on purpose, and a
    # report that called that a gap would ask a reader to go and fix it.
    subs="$(RD "git submodule status 2>/dev/null" 2>/dev/null)"
    while IFS= read -r line; do
        [ -z "${line}" ] && continue
        local path_ skip_ s_
        path_="$(printf '%s' "${line}" | awk '{print $2}')"
        skip_=no
        for s_ in ${SLURM_SKIP_SUBMODULES:-}; do [ "${path_}" = "${s_}" ] && skip_=yes; done
        if [ "${skip_}" = yes ]; then
            ok "submodule   ${path_} — skipped on purpose, not fetchable from the cluster"
            continue
        fi
        case "${line}" in
            -*) bad  "submodule   ${line#-} — not checked out" ; rc=1 ;;
            +*) warn "submodule   ${line#+} — off its pin" ;;
            *)  ok   "submodule   ${path_}" ;;
        esac
    done <<< "${subs}"

    local tools
    tools="$(R "for t in python yosys verilator cmake ninja pandoc; do
                    p=${SLURM_CONDA}/bin/\$t
                    if [ -x \"\$p\" ]; then echo \"\$t ok\"; else echo \"\$t MISSING\"; fi
                done" 2>/dev/null)"
    while IFS=' ' read -r t s; do
        [ -z "${t}" ] && continue
        [ "${s}" = ok ] && ok "conda       ${t}" || { bad "conda       ${t} missing from ${SLURM_CONDA}"; rc=1; }
    done <<< "${tools}"

    # `-x` and "runs" are different claims, and the gap between them is the whole
    # risk with a mirrored binary: pyCircuit loads libLLVM from its own install
    # tree, so a copy that lost the hardlink step is executable and still dies on
    # the first invocation. Ask it to run rather than asking the filesystem.
    local absent
    absent="$(py_absent)"
    if [ -z "${absent}" ]; then
        ok "python      reggen modules present — soc can run"
    else
        bad "python      reggen modules missing: ${absent} — soc stops on its prerequisite check"
        rc=1
    fi

    PYC_R="${SLURM_DIR}/toolchains/pycircuit6/.pycircuit_out/toolchain/install/bin/pycircuit"
    if R "test -x ${PYC_R}" 2>/dev/null; then
        R "${PYC_R} --help >/dev/null 2>&1" \
            && ok "pycircuit   runs" \
            || { bad "pycircuit   present but will not start — re-mirror, and see toolchains/README.md"; rc=1; }
    else
        bad "pycircuit   not mirrored — scripts/slurm/sync.sh --toolchain"; rc=1
    fi

    R "test -f ${SLURM_DIR}/hdl/scripts/local.env" 2>/dev/null \
        && ok "local.env   present" \
        || { bad "local.env   missing — rerun scripts/slurm/setup.sh"; rc=1; }

    # Per-CHECKOUT prerequisites for the vendored-RTL designs. Both are things a
    # fresh checkout lacks even when every tool is installed, and both were found
    # the expensive way -- one queued rtlsim failing on each, a round trip apiece.
    #
    # Derived from the tree, not named per design: a design has these questions
    # if it has the directories, which is the same rule design-consistency.py
    # uses. A design without them contributes no rows.
    local hw_ d_
    for hw_ in $(RD "ls -d designs/*/hw/ara/hardware 2>/dev/null" 2>/dev/null); do
        d_="${hw_#designs/}"; d_="${d_%%/*}"
        R "test -d ${SLURM_DIR}/${hw_}/deps/cva6" 2>/dev/null \
            && ok "bender      ${d_}: dependencies checked out" \
            || { bad "bender      ${d_}: deps not fetched — cd ${hw_} && bender checkout (~3 min, 8 deps)"; rc=1; }
    done
    for hw_ in $(RD "ls designs/*/hw/ara-patches/apply.sh 2>/dev/null" 2>/dev/null); do
        d_="${hw_#designs/}"; d_="${d_%%/*}"
        # --check writes nothing and exits 1 naming what is unapplied.
        R "cd ${SLURM_DIR} && ${hw_} --check >/dev/null 2>&1" \
            && ok "ara-patches ${d_}: all applied" \
            || { bad "ara-patches ${d_}: unapplied — run ${hw_} (AFTER bender checkout)"; rc=1; }
    done

    # Tools a STAGE needs that this script does not install, resolved the way
    # batch.sh resolves them -- the env's bin, then SLURM_PATH_EXTRA. They are a
    # warn and not a gap because they are not conda-forge's to give: bender is a
    # Rust release and the RISC-V compiler an xPack tarball. Named anyway, each
    # with the stage it stops, because a report that stays quiet about a known
    # absence turns it into a stage failure someone has to read a log to explain.
    local t_ stage_ found_
    for t_ in bender:rtlsim riscv-none-elf-gcc:fw openroad:pnr; do
        stage_="${t_#*:}"; t_="${t_%%:*}"
        found_="$(R "PATH=\"${SLURM_CONDA}/bin:${SLURM_PATH_EXTRA:-}:\$PATH\" command -v ${t_} 2>/dev/null" 2>/dev/null)"
        if [ -n "${found_}" ]; then
            ok "tool        ${t_} — ${stage_} can run"
        else
            warn "tool        ${t_} absent — the ${stage_} stage stops here"
        fi
    done

    return ${rc}
}

if [ "${MODE}" = check ]; then step "checking ${SLURM_HOST}"; report; exit $?; fi

# ------------------------------------------------------------ 3. conda env
# Built first: it is the slowest step and the one most likely to already exist.
if [ ! -d "$(dirname "${SLURM_CONDA}")" ]; then
    R "test -d $(dirname "${SLURM_CONDA}")" || die "no conda prefix at $(dirname "${SLURM_CONDA}") on ${SLURM_HOST}"
fi
# Versions pinned to what this repository is developed against, so a cluster
# result and a local result come out of the same tools. verilator is pinned and
# MATCHES this host exactly, which is what makes a conform-* or check-pycc
# verdict from the cluster the same simulator's answer as a local one.
#
# yosys is deliberately NOT pinned, and the pin that used to be here was worse
# than no pin: it named 0.51, inherited from another project, while cluster.env
# points at an env carrying 0.69 -- so re-running setup.sh to repair anything
# would have downgraded yosys underneath whatever was queued. The local 0.63 is
# a source build conda-forge does not carry, so the two cannot be made to match
# at all; what closes the gap is the resolved version in every job log header,
# not a pin that only looks like it agrees. Cell counts and areas from the
# cluster are not comparable cell-for-cell with local ones.
CONDA_PKGS="python=3.13 verilator=5.044 yosys cmake ninja pandoc \
            click pyyaml pytest pre-commit"

# reggen's dependencies, and they are the `soc` stage's whole prerequisite list.
# Measured, not guessed: cluster job 4800373 ran the flow to `soc`, which stops
# at its own prerequisite check BEFORE reading the spec tree and named what was
# missing -- so nothing half-built was left behind and the list below is the
# log's, not a reconstruction.
#
# Three of the nine are pip-only at this opentitan pin, and their PIP names are
# not their IMPORT names, which is exactly how a missing one gets found a
# traceback at a time instead of by a check:
#
#   systemrdl-compiler    -> systemrdl
#   peakrdl-systemrdl     -> peakrdl_systemrdl
#   pycryptodome          -> Crypto
#
# ALL of them go through pip rather than being split across the two installers,
# and that is a deliberate reversal of the obvious design. Querying conda-forge
# for each of the eight says hjson, systemrdl-compiler and peakrdl-systemrdl are
# absent and the rest are present -- but the split is not worth encoding, for two
# reasons. `mamba install` is all-or-nothing: ONE name conda-forge does not carry
# aborts the whole transaction, so a channel that drops a package turns a missing
# module into a failed environment build. And these are pure-Python leaves, which
# is the one case where pip inside a conda env costs nothing. The gate below is
# the import, not the installer, so this stays correct however the channels move.
PIP_PKGS="hjson mako tabulate semantic_version mistletoe \
          systemrdl-compiler peakrdl-systemrdl pycryptodome"

# IMPORT names, which is what a generator actually asks for and therefore the
# only list worth checking. It spans both installers on purpose: a module is
# present or it is not, and which tool put it there is not the question `soc`
# asks.

# An env that exists but is a package short is the normal state after this list
# grows, and `mamba create` cannot fix it -- it refuses an existing prefix. So
# top it up instead: `install` into the existing env is what makes this script a
# repair tool rather than only a build tool.
# A tool missing OR a module missing is the same verdict -- the env is not
# complete -- because `soc` fails just as hard on an absent hjson as `synth`
# does on an absent yosys. Testing only the binaries is what let an env look
# finished and then stop a stage.
MISSING="$(R "for t in python yosys verilator cmake ninja pandoc; do
                  [ -x ${SLURM_CONDA}/bin/\$t ] || echo \$t
              done" 2>/dev/null)"
MISSING_PY="$(py_absent)"
if R "test -d ${SLURM_CONDA}" 2>/dev/null; then
    if [ -z "${MISSING}${MISSING_PY}" ]; then
        step "conda    ${SLURM_CONDA} — already complete"
    else
        step "conda    topping up ${SLURM_CONDA}: $(printf '%s ' ${MISSING} ${MISSING_PY})"
        R "mamba install -y -n $(basename "${SLURM_CONDA}") -c conda-forge ${CONDA_PKGS}" \
            || die "conda top-up failed"
    fi
else
    step "conda    building ${SLURM_CONDA} (several minutes)"
    R "mamba create -y -n $(basename "${SLURM_CONDA}") -c conda-forge ${CONDA_PKGS}" \
        || die "conda env creation failed"
fi

# The pip leg, and it runs only when an import is actually still absent. pip into
# a conda env is a thing to do sparingly; these three are pure-Python leaves that
# conda-forge does not carry at this opentitan pin, and the alternative is a
# `soc` stage failing on the cluster for a reason setup.sh could have closed.
LEFT="$(py_absent)"
if [ -n "${LEFT}" ]; then
    step "pip      still absent after conda: $(printf '%s ' ${LEFT}) — installing ${PIP_PKGS}"
    R "${SLURM_CONDA}/bin/python -m pip install -q ${PIP_PKGS}" \
        || warn "pip install failed — soc will stop on its own prerequisite check"
fi
[ "${MODE}" = env ] && { report; exit $?; }

# --------------------------------------------------------------- 1. the repo
step "repo     ${SLURM_HOST}:${SLURM_DIR}"
R "mkdir -p ${SLURM_DIR} && cd ${SLURM_DIR} && { test -d .git || git init -q -b main .; }" \
    || die "could not create ${SLURM_HOST}:${SLURM_DIR}"

# Seed it. sync.sh owns the push, the checkout and the identity check, so this
# script does not carry a second copy of that logic.
"${HERE}/sync.sh" || die "the initial sync failed"

# --------------------------------------------------------------- 2. submodules
# Git refuses to clone a submodule into a directory that is not empty, and the
# pyCircuit mirror below writes .pycircuit_out INTO toolchains/pycircuit6. So the
# clone has to come first, and if it does not happen the mirror must not run --
# otherwise it creates the very directory that blocks the clone, and the next
# run of this script fails in a way that reads like a git bug.
step "submodules — cloning from public GitHub, ~2 GB, several minutes"
# Through sync.sh, which owns the skip list, rather than a bare `--init` here.
# A bare init reaches for EVERY submodule .gitmodules declares, including the
# one hosted behind a credential the cluster must never be given; it fails on
# that one and leaves the rest half-initialised. One implementation of "which
# submodules may be fetched", in cluster.env, read by one caller.
#
# Its exit status is deliberately not the verdict: like every sync mode it ends
# with the identity check, and a drift there is not a failed clone. report()
# below is what judges, from the submodules actually on disk.
"${HERE}/sync.sh" --submodules 2>&1 | sed 's/^/  /' || true

# ------------------------------------------------- 3b. bender deps, then patches
# THE ORDER HERE IS LOAD-BEARING AND EASY TO GET BACKWARDS. `bender checkout`
# re-checks-out the dependency trees, which REVERTS anything ara-patches has
# applied to the CVA6 side -- the divsqrt half, the verilator-compat rewrite, the
# tech_cells sram patch. So patches run AFTER the checkout, never before, and a
# run in the wrong order looks like it worked and leaves the source unpatched.
#
# Both are idempotent: bender checkout is a no-op once deps are there, and
# apply.sh is marker-guarded, so re-running this script costs nothing. Neither
# is done by the rtlsim stage on purpose -- a build stage quietly mutating
# vendored source is what the patch discipline exists to make visible, and the
# stage naming the command is what got both of these found in the first place.
for hw_ in $(RD "ls -d designs/*/hw/ara/hardware 2>/dev/null" 2>/dev/null); do
    if R "test -d ${SLURM_DIR}/${hw_}/deps/cva6" 2>/dev/null; then
        step "bender   ${hw_}: dependencies already checked out"
    else
        step "bender   ${hw_}: fetching dependencies (~3 min, 8 deps)"
        RD "cd ${hw_} && PATH=\"${SLURM_CONDA}/bin:\$PATH\" bender checkout 2>&1 | tail -5" \
            | sed 's/^/  /' || warn "bender checkout did not complete — rtlsim will stop on its own check"
    fi
done
for hw_ in $(RD "ls designs/*/hw/ara-patches/apply.sh 2>/dev/null" 2>/dev/null); do
    step "patches  ${hw_}"
    RD "${hw_} 2>&1 | tail -3" | sed 's/^/  /' || warn "ara-patches did not apply cleanly"
done

# ---------------------------------------------------------- 4. the pyCircuit
if R "test -e ${SLURM_DIR}/toolchains/pycircuit6/.git" 2>/dev/null; then
    # Judge the mirror by the ARTIFACT, never by sync.sh's exit status. --toolchain
    # ends with the identity check like every other sync mode, and that check
    # reports drift -- which is the normal state here, since the submodule init
    # two steps above has just moved gitlinks the local tree has not seen. Reading
    # that as a mirror failure is how one setup run said "the pycc mirror did not
    # complete" and "pycc present" about the same rsync, in that order (pycc was
    # pyCircuit 4's compiler; pyCircuit 6's tools are `pycircuit`).
    "${HERE}/sync.sh" --toolchain >/dev/null 2>&1 || true
    R "test -x ${SLURM_DIR}/toolchains/pycircuit6/.pycircuit_out/toolchain/install/bin/pycircuit" \
        2>/dev/null || warn "the pyCircuit mirror did not complete — no pycircuit at .pycircuit_out/"
else
    warn "toolchains/pycircuit6 is not checked out — skipping the pyCircuit mirror"
    warn "  (mirroring into an empty submodule directory is what blocks its clone)"
fi

# ------------------------------------------------------------- 5. local.env
# Written on the cluster, not synced: gitignored on purpose, and every path in
# it differs from the local host's.
step "local.env — writing the cluster's own"
R "cat > ${SLURM_DIR}/hdl/scripts/local.env" <<EOF
# Host paths for the flow ON the cluster. Generated by
# scripts/slurm/setup.sh; gitignored, like every local.env, because it describes
# one machine. Do not sync this file from a developer box -- every path below
# differs there.
#
# PYTHON is the conda env on /storage: the compute nodes mount /storage and do
# NOT mount the cluster's /home, so an interpreter under \$HOME runs on the login
# node and dies on a compute node. Same reason the EDA tools come from there.
PYTHON="\${PYTHON:-${SLURM_CONDA}/bin/python}"

export YOSYS_EXE="\${YOSYS_EXE:-${SLURM_CONDA}/bin/yosys}"

# Deliberately NOT set here, unlike the local host's local.env:
#
#   OPENROAD_EXE / OPENSTA_EXE / KLAYOUT_CMD -- the local file points these at
#   builds inside a sibling project (the SoC workspace) that do not exist on the cluster,
#   and the binaries themselves are built against a newer glibc (2.39) than
#   this machine carries (2.35). The pnr and signoff stages therefore do not run
#   here -- and note this is a CLUSTER gap, not a repository one: both stages are
#   implemented and both run on a developer host. Closing it is an OpenROAD build
#   on shared storage, which this script does not attempt.
#
#   PYCIRCUIT_ROOT -- the default already points at the pinned submodule
#   and the tools mirrored into it by scripts/slurm/sync.sh --toolchain.
#
#   MLIR_PREFIX -- left unset so a self-contained pyCircuit cannot silently pick its
#   LLVM up from somewhere else. The mirrored install bundles its own.
EOF

# The repository's own packages, so `import` of this repository's own modules works the same way it
# does in the local .venv. --no-deps: pyproject's one runtime dep is pyyaml, which the
# env already carries, with click.
step "install  verilax (editable) into ${SLURM_CONDA}"
RD "${SLURM_CONDA}/bin/python -m pip install -q -e . --no-deps" \
    || warn "editable install failed — each design's tests/conftest.py bootstraps its own paths anyway"

R "mkdir -p ${SLURM_DIR}/${SLURM_LOGDIR}"

step "verify"
report
