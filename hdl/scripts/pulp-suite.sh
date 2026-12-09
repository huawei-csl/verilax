#!/usr/bin/env bash
#
# The PULP benchmark suite's prepared designs — fetched, checked and named, at
# the pin, outside the repository.
#
#   hdl/scripts/pulp-suite.sh fetch            # download, verify, extract the allowed designs (idempotent)
#   hdl/scripts/pulp-suite.sh check [design]   # refuse unless the extracted tree is the pinned one
#   hdl/scripts/pulp-suite.sh where [design]   # the package root, or one design's directory in it
#   hdl/scripts/pulp-suite.sh env              # shell assignments: eval "$(... env)"
#   hdl/scripts/pulp-suite.sh designs          # verilax design, package directory, variant
#   hdl/scripts/pulp-suite.sh simulator <design>  # build/install that design's pinned Verilator; print its path
#   hdl/scripts/pulp-suite.sh deps             # install the solver and host libraries the testbenches link
#   hdl/scripts/pulp-suite.sh testbench <design> [--reuse] [--test <t>] [testcase…]  # the suite's testbenches
#   hdl/scripts/pulp-suite.sh sources <design> <dir>  # the synthesis file list, for ORFS's slang front end
#   hdl/scripts/pulp-suite.sh sdc <design>     # the path of the variant's ASAP7 SDC
#
# WHAT IS PINNED. The simulation archive of pulp-platform/eda-benchmarks
# release v0.2.2 (a GitHub release asset, so immutable), by SHA-256. It holds
# each design's patched RTL (main/, dependencies/, support/), its variants'
# wrappers, ASAP7 SDC and Yosys flows, and its Verilator testbenches with
# firmware and test data. After extraction every directory taken is checked
# again against a digest of its content, so a tree edited by hand is refused.
#
# ONLY AN ALLOW-LIST IS EXTRACTED. The archive bundles every design of the
# suite. Some of them are outside what this repository may read: one design in
# this repository is a clean-room reproduction from its paper alone (see
# .agents/clean-room-sources.txt). So this script never unpacks the archive
# whole: tar is handed the allowed members by name, and the archive is deleted
# as soon as they are out. Adding a design means adding a row
# to DESIGNS and a digest to TREE_SHA256 below, nothing else.
#
# WHY IT IS NOT VENDORED. About 1 500 files per fetch, and the testbench data
# carries firmware linked against GCC's runtime (GPL-3.0 with the runtime
# exception) and compliance tests under CC terms. The RTL itself is SHL-0.51,
# Apache-2.0 or BSD; nothing of it is copied into git. THIRD_PARTY_LICENSES
# lists the suite under the material fetched, not redistributed.
#
# THE PACKAGE IS HOST-LOCAL AND NOT IN GIT. It defaults to
# ${XDG_DATA_HOME:-~/.local/share}/verilax/pulp-suite, so every worktree shares
# one copy; PULP_SUITE_ROOT overrides it. Nothing is ever written under the
# repository by this script.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (scripts/tests/test_parse_whole.py).
set -euo pipefail

VERSION="0.2.2"
URL="https://github.com/pulp-platform/eda-benchmarks/releases/download/v${VERSION}/pulp-benchmarks-v${VERSION}-simulation.tar.gz"
ARCHIVE_SHA256="2928502ffe7d748b2ccb304cd734486741fcfb98f78040e794cc954894eaac50"
TOP="pulp-benchmarks-v${VERSION}"

# verilax design -> package directory, variant
declare -A PKG_DIR=(
  [serial-link]=serial_link
  [cvfpu-fma]=cvfpu
  [ibex]=ibex
  [cv32e40p]=cv32e40p
)
declare -A VARIANT=(
  [serial-link]=default
  [cvfpu-fma]=fp32_fma
  [ibex]=minimal
  [cv32e40p]=default
)
DESIGNS=(serial-link cvfpu-fma ibex cv32e40p)

# Directories taken from the archive, and the digest of each one's content:
# sha256 over `sha256sum` of every file, paths sorted bytewise (see tree_sha256).
declare -A TREE_SHA256=(
  [serial_link]=cf1bac3441e4c18f85a14a9a54446572a04a1d83026bf5d81f89c098cd945639
  [cvfpu]=cf20d8b912b76c42175e1165ca60a14876ab7af4f8f681480f62b7f9951e9722
  [ibex]=068c1ce4e0569573cb9784f01e70d006e3202af43ab4a424aacb11b8f869fb39
  [cv32e40p]=4d103a85983f5b439393ca7502ad81f5029e705a630c1774950b896e8a811526
  [common]=2623a28149efad0c922e25bb33395551d5b090969136b064fb1fe91642c38bf0
  [tools]=1389e8de663734b5bb9e6cd765e65b2926da51f8eb5b8f3fb6ed6ff96161730c
  [technologies]=519038a3960505f5fba006ae83b385345f60fb03d9cdbd357eb96633b4ddde7a
)
SHARED_DIRS=(common tools technologies)
# The package's top-level files: its licence notice, the flow entry point, the
# target lists, its README and its provenance stamps.
TOP_FILES=(LICENSE LICENSE.Apache-2.0 LICENSE.SHL-0.51 Makefile targets.mk testbenches.mk
           README.md VERSION SOURCE_URL PACKAGE_KIND)
TOP_FILES_SHA256="2516671dd3c2c3bffd523576da222eeb783c52666cf571334a7020e965322b36"

# The pinned simulators: the package's own tools/install-verilator.sh, run from
# a copy (it writes its source checkout next to itself, which would break the
# tools/ digest) and installed under one host-local root shared by every
# worktree. Two pins are source builds with clang-18, one is a pip package in a
# venv; the script decides which per design.variant.
#
# The testbenches need more than the simulator: Verilator's constrained
# randomisation calls the Z3 binary (the suite pins 4.13.3), CVFPU's reference
# model links MPFR and GMP, and Ibex's links libelf and co-simulates against
# Spike. `deps` installs those into the same root without touching the system:
# Z3 from its PyPI wheel, the libraries as a conda-forge environment at the
# versions below, Spike by the suite's tools/install-spike.sh (lowRISC's CI
# build at the commit Ibex pins, checked by SHA-256), run from a copy.
Z3_VERSION="4.13.3.0"
HOSTLIBS=(mpfr=4.2.2 gmp=6.3.0 elfutils=0.197 pkg-config=0.29.2)
sim_root() { printf '%s\n' "${PULP_SIM_ROOT:-${XDG_DATA_HOME:-$HOME/.local/share}/verilax/verilator}"; }

die() { printf 'pulp-suite: %s\n' "$*" >&2; exit 1; }

root() { printf '%s\n' "${PULP_SUITE_ROOT:-${XDG_DATA_HOME:-$HOME/.local/share}/verilax/pulp-suite}"; }
pkg() { printf '%s/%s\n' "$(root)" "${TOP}"; }

known() {
  local d=$1
  [ -n "${PKG_DIR[$d]:-}" ] || die "unknown design '$d' (known: ${DESIGNS[*]})"
}

tree_sha256() {  # <dir>
  (cd "$1" && LC_ALL=C find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -c1-64)
}

top_files_sha256() {
  (cd "$(pkg)" && LC_ALL=C sha256sum "${TOP_FILES[@]}" | sha256sum | cut -c1-64)
}

taken_dirs() {
  local d
  for d in "${DESIGNS[@]}"; do printf '%s\n' "${PKG_DIR[$d]}"; done
  printf '%s\n' "${SHARED_DIRS[@]}"
}

check_dir() {  # <package directory>
  local dir=$1 p got
  p="$(pkg)/${dir}"
  [ -d "$p" ] || die "${p} is missing; run: hdl/scripts/pulp-suite.sh fetch"
  [ -z "$(find "$p" -type l -print -quit)" ] || die "${p} holds a symbolic link; the archive has none"
  got=$(tree_sha256 "$p")
  [ "$got" = "${TREE_SHA256[$dir]}" ] ||
    die "${p} is not the pinned tree (content ${got}, pinned ${TREE_SHA256[$dir]}); run fetch again"
}

check_top() {
  local got
  got=$(top_files_sha256) || die "$(pkg): top-level files missing; run fetch"
  [ "$got" = "$TOP_FILES_SHA256" ] || die "$(pkg): top-level files are not the pinned ones"
}

cmd_check() {
  local d
  check_top
  for d in "${SHARED_DIRS[@]}"; do check_dir "$d"; done
  if [ $# -gt 0 ]; then
    for d in "$@"; do known "$d"; check_dir "${PKG_DIR[$d]}"; done
  else
    for d in "${DESIGNS[@]}"; do check_dir "${PKG_DIR[$d]}"; done
  fi
  printf 'pulp-suite: %s is the pinned v%s\n' "$(pkg)" "$VERSION"
}

cmd_fetch() {
  # A subshell: check's refusals exit, and here a refusal means "fetch".
  if (cmd_check) >/dev/null 2>&1; then cmd_check; return; fi
  local r tgz members=() m
  r=$(root); mkdir -p "$r"
  FETCH_TMP=$(mktemp -d "${r}/.fetch.XXXXXX")
  trap 'rm -rf "${FETCH_TMP:-}"' EXIT
  local tmp=$FETCH_TMP
  tgz="${tmp}/suite.tar.gz"
  curl --proto '=https' --tlsv1.2 --fail --location --silent --show-error --max-time 900 \
       -o "$tgz" "$URL"
  echo "${ARCHIVE_SHA256}  ${tgz}" | sha256sum -c --status ||
    die "digest mismatch: the release asset is not the pinned one"
  while read -r m; do members+=("${TOP}/${m}"); done < <(taken_dirs)
  for m in "${TOP_FILES[@]}"; do members+=("${TOP}/${m}"); done
  mkdir -p "${tmp}/x"
  # Named members only; tar refuses absolute and .. paths by default.
  tar -xzf "$tgz" -C "${tmp}/x" --no-same-owner --no-same-permissions "${members[@]}"
  rm -f "$tgz"
  rm -rf "$(pkg)"
  mv "${tmp}/x/${TOP}" "$(pkg)"
  cmd_check
}

cmd_where() {
  if [ $# -eq 0 ]; then pkg; return; fi
  known "$1"
  printf '%s/%s\n' "$(pkg)" "${PKG_DIR[$1]}"
}

cmd_env() {
  printf 'PULP_SUITE_ROOT=%q\n' "$(root)"
  printf 'PULP_SUITE_PKG=%q\n' "$(pkg)"
}

cmd_designs() {
  local d
  for d in "${DESIGNS[@]}"; do printf '%s\t%s\t%s\n' "$d" "${PKG_DIR[$d]}" "${VARIANT[$d]}"; done
}

cmd_simulator() {
  [ $# -eq 1 ] || die "usage: simulator <design>"
  known "$1"
  check_top; check_dir tools
  local r spec
  r=$(sim_root); spec="${PKG_DIR[$1]}.${VARIANT[$1]}"
  mkdir -p "${r}/installer"
  cp "$(pkg)/tools/install-verilator.sh" "${r}/installer/install-verilator.sh"
  JOBS="${JOBS:-$(nproc)}" bash "${r}/installer/install-verilator.sh" "$spec" "$r"
}

cmd_deps() {
  local r; r=$(sim_root)
  if [ ! -x "${r}/z3/bin/z3" ]; then
    python3 -m venv "${r}/z3" >&2
    "${r}/z3/bin/pip" install -q "z3-solver==${Z3_VERSION}" >&2
  fi
  if [ ! -f "${r}/hostlibs/lib/pkgconfig/mpfr.pc" ]; then
    conda create -y -q -p "${r}/hostlibs" -c conda-forge --override-channels "${HOSTLIBS[@]}" >&2
  fi
  if [ ! -f "${r}/spike/.complete" ]; then
    check_top; check_dir tools
    mkdir -p "${r}/installer"
    cp "$(pkg)/tools/install-spike.sh" "${r}/installer/install-spike.sh"
    bash "${r}/installer/install-spike.sh" "${r}/spike" >&2
    rm -rf "${r}/installer/downloads"   # the 430 MB archive, checked and unpacked
  fi
  "${r}/z3/bin/z3" --version >&2
}

# The suite's runner writes build/ and logs/ next to the sources, so it runs in
# a copy: <root>/runs/<package directory>, made from the checked package and
# kept, so a rebuild can be skipped with --reuse. It prints one line per case,
# `<case> pass|fail`, and exits non-zero if any case failed.
cmd_testbench() {
  [ $# -ge 1 ] || die "usage: testbench <design> [--reuse] [--test <t>] [testcase…]"
  local d=$1 mode=all r run spec dir verilator log c status=0 cases=() test=(TEST=)
  shift; known "$d"
  if [ "${1:-}" = --reuse ]; then mode=run; shift; fi
  if [ "${1:-}" = --test ]; then [ $# -ge 2 ] || die "--test needs a name"; test=(TEST="$2"); shift 2; fi
  (cmd_check "$d") >/dev/null || cmd_check "$d"
  cmd_deps 2>/dev/null
  verilator=$(cmd_simulator "$d" 2>/dev/null) || die "no simulator for ${d}; run: $0 simulator ${d}"
  r=$(sim_root); dir=${PKG_DIR[$d]}; spec="${dir}.${VARIANT[$d]}"
  run="$(root)/runs/${dir}"
  if [ "$mode" = all ] || [ ! -d "$run" ]; then
    rm -rf "$run"; mkdir -p "$(root)/runs"
    cp -a "$(pkg)" "$run"; mode=all
  fi
  local tc=() path=$PATH
  [ $# -eq 0 ] || tc=(TESTCASE="$*")
  # The PyPI pin's verilator-cli runs the first `verilator` on PATH and falls
  # back to its own only when there is none, so another Verilator on PATH would
  # silently replace the pin: drop every PATH entry that holds one.
  if [ "${verilator##*/}" = verilator-cli ]; then
    path=$(printf '%s' "$PATH" | tr ':' '\n' | while IFS= read -r p; do
             [ -n "$p" ] && [ ! -x "$p/verilator" ] && printf '%s:' "$p"; done)
    path=${path%:}
  fi
  (cd "$run" && PATH="${r}/z3/bin:${path}" \
     PKG_CONFIG_PATH="${r}/spike/lib/pkgconfig:${r}/hostlibs/lib/pkgconfig" \
     LIBRARY_PATH="${r}/hostlibs/lib" CPLUS_INCLUDE_PATH="${r}/hostlibs/include" \
     LD_LIBRARY_PATH="${r}/spike/lib:${r}/hostlibs/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
     make -k verilator DESIGN="$spec" VERILATOR_MODE="$mode" VERILATOR_COMMAND="$verilator" \
          TIMEOUT="${TIMEOUT:-1800}" "${test[@]}" "${tc[@]}" -j"${JOBS:-$(nproc)}") \
     >"${run}/make.log" 2>&1 || true
  while IFS= read -r log; do
    c=$(basename "$(dirname "$log")")
    if grep -Fxq 'TEST PASSED' "$log"; then printf '%s\tpass\n' "$c"; else printf '%s\tfail\n' "$c"; status=1; fi
    cases+=("$c")
  done < <(find "${run}/${dir}/variants/${VARIANT[$d]}/logs/verilator/${test[0]#TEST=}" -name run.log |
           LC_ALL=C sort)
  [ ${#cases[@]} -gt 0 ] || die "no case ran; see ${run}/make.log"
  return "$status"
}

# The variant's synthesis file list, resolved into the fetched package, as the
# three token files a design's pnr/config.mk reads (designs/cva6-ara's format):
# <top>.files.f (one source per line), <top>.defines.f (`-D NAME[=V]` tokens)
# and <top>.incdirs.f (one directory per line). <top> is the variant's top as
# targets.mk names it. The files are read, never copied: they stay in the
# package, under its digest.
cmd_sources() {
  [ $# -eq 2 ] || die "usage: sources <design> <dir>"
  local d=$1 out=$2 v top line
  known "$d"
  (cmd_check "$d") >/dev/null || cmd_check "$d"
  v="$(pkg)/${PKG_DIR[$d]}/variants/${VARIANT[$d]}"
  top=$(sed -n "s/^${PKG_DIR[$d]}\.${VARIANT[$d]}\.TOP := //p" "$(pkg)/targets.mk")
  [ -n "$top" ] || die "targets.mk names no top for ${PKG_DIR[$d]}.${VARIANT[$d]}"
  mkdir -p "$out"
  : > "${out}/${top}.files.f"; : > "${out}/${top}.defines.f"; : > "${out}/${top}.incdirs.f"
  while IFS= read -r line || [ -n "$line" ]; do
    line=${line%%#*}; line=${line//[[:space:]]/}
    case "$line" in
      '') ;;
      +incdir+*) realpath -m "${v}/${line#+incdir+}" >> "${out}/${top}.incdirs.f" ;;
      +define+*) printf -- '-D %s\n' "${line#+define+}" >> "${out}/${top}.defines.f" ;;
      +*) die "unexpected file-list option ${line} in ${v}/filelist.f" ;;
      *) realpath -m "${v}/${line}" >> "${out}/${top}.files.f" ;;
    esac
  done < "${v}/filelist.f"
  printf '%s\n' "$top"
}

cmd_sdc() {
  [ $# -eq 1 ] || die "usage: sdc <design>"
  known "$1"
  printf '%s/%s/variants/%s/asap7/default.sdc\n' "$(pkg)" "${PKG_DIR[$1]}" "${VARIANT[$1]}"
}

case "${1:-}" in
  fetch) shift; cmd_fetch "$@" ;;
  check) shift; cmd_check "$@" ;;
  where) shift; cmd_where "$@" ;;
  env) cmd_env ;;
  designs) cmd_designs ;;
  simulator) shift; cmd_simulator "$@" ;;
  deps) cmd_deps ;;
  testbench) shift; cmd_testbench "$@" ;;
  sources) shift; cmd_sources "$@" ;;
  sdc) shift; cmd_sdc "$@" ;;
  -h|--help|'') sed -n '2,15p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' ;;
  *) die "unknown command '$1' (fetch, check, where, env, designs, simulator, deps, testbench, sources, sdc)" ;;
esac
}; exit
